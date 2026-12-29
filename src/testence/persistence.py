"""Reviewed links between a browser mutation, its visible result and a fresh read."""

from __future__ import annotations

import hashlib
import json
import math
import re
from bisect import bisect_left
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Any, TypeGuard
from urllib.parse import urlsplit

from .assurance import UI_READ_METHODS, attempt_scope, strict_action_metadata
from .contracts._validation import ContractError, known_fields, mapping, text
from .engine.network import CaptureMark, capture_incomplete, network_since
from .engine.protocol import NetworkCaptureError, network_incomplete
from .identity import parameter_fingerprints

if TYPE_CHECKING:
    from .api import Response
    from .contracts.plan import PlanSpec
    from .engine import Engine, NetRecord
    from .evidence import EvidenceWriter

EXTENSION = "x-testence-persistence"
_SEGMENT = re.compile(r"[A-Za-z0-9._~-]+")
_PARAMETER = re.compile(r"\{([A-Za-z_][A-Za-z_0-9]*)\}")


def _path(template: str, params: Mapping[str, Any] | None) -> tuple[str, set[str]]:
    parts = template.split("/")
    names = set()
    if parts[0] or len(parts) < 2:
        raise ContractError("persistence paths must start with /")
    for i, part in enumerate(parts[1:], 1):
        if match := _PARAMETER.fullmatch(part):
            name = match[1]
            names.add(name)
            if params is None:
                continue
            value = params.get(name)
            if type(value) not in (str, int):
                raise ContractError(f"persistence path requires string or integer parameter {name}")
            parts[i] = part = str(value)
        if not _SEGMENT.fullmatch(part) or part in {".", ".."}:
            raise ContractError("persistence paths require non-empty, unambiguous URL segments")
    return "/".join(parts), names


def _digest(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


@dataclass(frozen=True)
class Rule:
    ui: str
    click: str
    method: str
    write: str
    read: str
    digest: str
    row_id: str | None = None
    row_value: str | int | None = None
    row_from: str | None = None

    def declaration(self) -> dict[str, str]:
        # Keep the resolved parameters and the endpoint URLs out of this metadata.
        result = dict(ui=self.ui, click=self.click, method=self.method, rule_digest=self.digest)
        if self.row_id is not None:
            result["row_id"] = self.row_id
        if self.row_from is not None:
            result["row_from"] = self.row_from
        return result


def persistence_rules(
    plan: PlanSpec, params: Mapping[str, Any] | None = None, claims: tuple[str, ...] | None = None
) -> dict[str, Rule]:
    extensions = plan.extensions or {}
    raw = mapping(extensions.get(EXTENSION, {}), EXTENSION)
    if not raw:
        return {}
    from .ui_policy import ui_rules

    try:
        ui = ui_rules(plan)
    except ValueError as exc:
        raise ContractError(str(exc)) from exc
    required = {a.id: a.claim_id for a in plan.assertions if a.required}
    known_fields(
        raw, {a.id for a in plan.assertions if a.required and a.oracle == "api"}, EXTENSION
    )
    rules = {}
    for aid, spec in raw.items():
        item = mapping(spec, aid)
        known_fields(item, {"ui", "method", "write", "read", "row_id", "row_from"}, aid)
        anchor = text(item, "ui", aid)
        actions = ui.get(anchor, {}).get("actions", [])
        if not actions or actions[-1]["method"] != "click":
            raise ContractError(f"{aid}: ui must reference a required UI check with a final click")
        cases = [c for c in plan.scenarios if required[aid] in c.claims]
        if not cases or any(required[anchor] not in c.claims for c in cases):
            raise ContractError(
                f"{aid}: persistence checks require a UI result in the same scenario"
            )
        if claims is not None:
            if required[aid] not in claims:
                continue
            if required[anchor] not in claims:
                raise ContractError(f"{aid}: missing UI claim for {anchor}")
        method = text(item, "method", aid)
        if method not in {"POST", "PUT", "PATCH", "DELETE"}:
            raise ContractError(f"{aid}: expected a mutation method")
        write_template = text(item, "write", aid)
        read_template = text(item, "read", aid)
        read, read_keys = _path(read_template, params)
        row_id = text(item, "row_id", aid) if "row_id" in item else None
        row_from = text(item, "row_from", aid) if "row_from" in item else None
        if row_from is not None:
            source = raw.get(row_from)
            if (
                method != "DELETE"
                or row_id is not None
                or write_template != read_template + "/{row.id}"
                or not isinstance(source, Mapping)
                or text(source, "method", row_from) != "POST"
                or text(source, "ui", row_from) == anchor
                or text(source, "write", row_from) != read_template
                or text(source, "read", row_from) != read_template
                or any(required[row_from] not in c.claims for c in cases)
                or (claims is not None and required[row_from] not in claims)
            ):
                raise ContractError(
                    f"{aid}: row_from requires a separate reviewed POST and read of the same "
                    "collection in this scenario, then DELETE ending in /{row.id}"
                )
            rules[aid] = Rule(
                anchor,
                actions[-1]["target"],
                method,
                read + "/{row.id}",
                read,
                _digest([aid, item]),
                row_from=row_from,
            )
            continue
        write, write_keys = _path(write_template, params)
        if row_id is not None:
            if (
                method != "DELETE"
                or write_template != read_template + "/{" + row_id + "}"
                or row_id in read_keys
                or write_keys != read_keys | {row_id}
            ):
                raise ContractError(
                    f"{aid}: row_id requires DELETE on a distinct final parameter of the exact read collection"
                )
        elif write_keys != read_keys:
            raise ContractError(f"{aid}: write and read must bind the same parameters")
        value = params[row_id] if params is not None and row_id is not None else None
        rules[aid] = Rule(
            anchor, actions[-1]["target"], method, write, read, _digest([aid, item]), row_id, value
        )
    return rules


def _read_digest(fields: Mapping[str, Any]) -> str:
    # Hash only evidence after masking and clipping, never the unredacted body.
    return _digest(
        {
            k: fields.get(k)
            for k in ("method", "url", "status", "response", "error", "attempts", "write_id")
        }
    )


def _valid_first_poll(first: dict[str, Any], last: dict[str, Any], link: dict[str, Any]) -> bool:
    # Earlier ledgers have no first-read link. The retained request must still
    # describe the same GET. Its response may change or a transport error clear.
    if (
        first.get("method") != "GET"
        or not isinstance(first.get("url"), str)
        or not first["url"]
        or first["url"] != last.get("url")
        or "attempts" in first
    ):
        return False
    if "error" in first:
        if (
            not isinstance(first["error"], str)
            or not first["error"]
            or "response" in first
            or "status" in first
        ):
            return False
    else:
        status = first.get("status")
        response = first.get("response")
        if type(status) is not int or not 100 <= status <= 599:
            return False
        if (
            not isinstance(response, dict)
            or not {"content_type", "bytes", "body"} <= response.keys()
        ):
            return False
    if "first_read_id" not in link and "first_read_digest" not in link:
        return True
    return link.get("first_read_id") == first["event_id"] and link.get(
        "first_read_digest"
    ) == _read_digest(first)


class ReadGuard:
    """One oracle observation. All polls must return their own original response."""

    def __init__(self, url: str, write_id: str, error: str = ""):
        self.url = url
        self.write_id = write_id
        self.error = error
        self.calls = 0
        self.first_read_id = ""
        self.first_read_digest = ""
        self.read_id = ""
        self.digest = ""
        self._reply: Response | None = None
        self._snapshot: tuple[Any, ...] = ()
        self._fresh = False
        self.source_read_id = ""
        self.publish: Callable[[str | int, str], None] | None = None
        self._issued: str | int | None = None

    def reject(self, reason: str) -> None:
        self.error = self.error or reason

    def capture(self, fields: dict[str, Any], response: Response | None) -> None:
        self.calls += 1
        if fields["method"] != "GET" or fields["url"] != self.url:
            self.reject("unexpected read method, origin or entity")
        if response is not None and response._redirected:
            self.reject("redirected read")
        if self.write_id:
            fields["write_id"] = self.write_id
        self._reply = response
        if response is not None:
            self._snapshot = (response.status, response.body, tuple(response.headers))

    def recorded(self, event_id: str, payload: dict[str, Any]) -> None:
        self.read_id = event_id
        self.digest = _read_digest(payload)
        if self.calls == 1:
            self.first_read_id = event_id
            self.first_read_digest = self.digest
        if self.publish is not None:
            self._issued = (
                _issued_id(payload)
                if payload.get("method") == "GET"
                and payload.get("url") == self.url
                and payload.get("write_id") == self.write_id
                and type(payload.get("attempts", 1)) is int
                and payload.get("attempts", 1) == self.calls
                else None
            )

    def accept(self, actual: Any) -> None:
        if self.publish is None or self.error or not self.read_id or not self.calls:
            return
        if self._issued is not None and _same_json(_singleton_id(actual), self._issued):
            self.publish(self._issued, self.read_id)

    def fresh(self, response: Response) -> None:
        self._fresh = self._reply is response

    def observe(self, read: Callable[[], Response]) -> Response:
        from .api import Response

        self._fresh = False
        self._reply = None
        # A previous poll must never supply the ID if the final recorder is absent.
        self._issued = None
        before = self.calls
        try:
            actual = read()
        finally:
            if self.calls != before + 1:
                self.reject("expected one recorded read per observation")
        if type(actual) is not Response or actual is not self._reply or not self._fresh:
            self.reject("read must return the original get_fresh response")
        elif self._snapshot != (actual.status, actual.body, tuple(actual.headers)):
            self.reject("read response was modified")
        return actual

    def evidence(self) -> dict[str, Any]:
        if self.error:
            return {"error": self.error}
        if not self.read_id or not self.calls:
            return {"error": "missing recorded fresh read"}
        link = dict(
            write_id=self.write_id, read_id=self.read_id, read_digest=self.digest, calls=self.calls
        )
        if self.calls > 1:
            link.update(first_read_id=self.first_read_id, first_read_digest=self.first_read_digest)
        return link


def _write_index(rows: list[NetRecord], span: int, method: str, url: str) -> int | None:
    """One exact match inside the click, with no later duplicate in this tail."""
    if not 0 < span <= len(rows):
        return None
    found = None
    for index, row in enumerate(rows):
        if row.method == method and row.url == url:
            if found is not None or index >= span:
                return None
            found = index
    return found


class PersistenceTracker:
    """Bound to one Actions instance. Observe the original write, never send it."""

    def __init__(self, rules: dict[str, Rule], base_url: str):
        self.rules = rules
        self.base = base_url.rstrip("/")
        self.click: tuple[str, str, int, int, CaptureMark] | None = None
        self._originals: list[tuple[NetRecord, str, str]] = []
        self._sources = {r.row_from for r in rules.values() if r.row_from is not None}
        self._issued: dict[str, tuple[str | int, str]] = {}

    def _resolve(self, rule: Rule) -> Rule:
        if rule.row_from is None:
            return rule
        source = self._issued.get(rule.row_from)
        if source is None:
            raise ValueError("missing reviewed single-row GET after issue")
        entity, _ = source
        return replace(rule, write=f"{rule.read}/{entity}", row_value=entity)

    def clicked(
        self,
        step: str,
        target: str,
        start: int,
        stop: int,
        *,
        engine: Engine,
        capture: CaptureMark = None,
    ) -> None:
        self.click = (step, target, start, stop, capture)
        # Keep only references to this click's records. Status and body are
        # filled in later, but a value-equal replacement cannot inherit the click.
        self._originals = (
            [(row, row.method, row.url) for row in network_since(engine, start)]
            if type(start) is int and type(stop) is int and 0 <= start < stop
            else []
        )

    def collection_preflight(
        self, assertion_id: str | None, url: str, write: str, entity: Any, entity_path: str
    ) -> ReadGuard | None:
        rule = self.rules.get(assertion_id or "")
        if not rule or (rule.row_id is None and rule.row_from is None):
            return None
        rule = self._resolve(rule)
        if (
            entity_path != "id"
            or type(entity) is not type(rule.row_value)
            or entity != rule.row_value
            or write != rule.write
            or url != self.base + rule.read
        ):
            raise ValueError(
                "the collection, DELETE path and typed row ID must match the reviewed rule"
            )
        guard = ReadGuard(url, "")
        if rule.row_from is not None:
            guard.source_read_id = self._issued[rule.row_from][1]
        return guard

    def begin(
        self,
        assertion_id: str | None,
        engine: Engine,
        writer: EvidenceWriter,
        test_id: str,
        *,
        pending_ms: int = 0,
        confirmed: NetRecord | None = None,
    ) -> ReadGuard | None:
        rule = self.rules.get(assertion_id or "")
        if not rule:
            return None
        url = self.base + rule.read
        aid = assertion_id or ""
        if aid in self._sources:
            self._issued.pop(aid, None)
        if rule.row_from is not None:
            try:
                rule = self._resolve(rule)
            except ValueError as exc:
                return ReadGuard(url, "", str(exc))
        if not self.click or self.click[1] != rule.click:
            return ReadGuard(url, "", "missing reviewed click before read")
        step, _, mark, stop, capture = self.click
        if capture_incomplete(engine, capture):
            return ReadGuard(url, "", "incomplete network capture during click")
        if type(mark) is not int or type(stop) is not int or mark < 0 or stop < mark:
            return ReadGuard(url, "", "invalid network capture interval during click")
        if network_incomplete(engine, mark):
            return ReadGuard(url, "", "incomplete network capture during browser mutation")
        endpoint = self.base + rule.write
        span = stop - mark
        rows = network_since(engine, mark)
        index = _write_index(rows, span, rule.method, endpoint)
        if index is None:
            return ReadGuard(
                url, "", "expected one browser mutation during click; check api_prefix"
            )
        record = rows[index]
        if len(self._originals) != span or any(
            rows[i] is not original or original.method != method or original.url != address
            for i, (original, method, address) in enumerate(self._originals)
        ):
            return ReadGuard(url, "", "original browser mutation changed after click")
        if confirmed is not None and confirmed is not record:
            return ReadGuard(url, "", "response does not identify the reviewed browser mutation")
        if (
            pending_ms > 0
            and record.status is None
            and record.mocked is False
            and record.failure is None
        ):
            # Status is published last. A callback can update it even when
            # the wait itself timed out, so require a positive confirmation.
            try:
                result = engine.wait_for_response(
                    rule.write,
                    method=rule.method,
                    since=mark,
                    timeout_ms=pending_ms,
                    predicate=lambda candidate: candidate is record,
                )
            except NetworkCaptureError:
                return ReadGuard(url, "", "incomplete network capture during response wait")
            if capture_incomplete(engine, capture) or network_incomplete(engine, mark):
                return ReadGuard(url, "", "incomplete network capture during response wait")
            rows = network_since(engine, mark)
            if result is not record or index >= len(rows) or rows[index] is not record:
                return ReadGuard(url, "", "original browser mutation response was not confirmed")
            if _write_index(rows, span, rule.method, endpoint) != index:
                return ReadGuard(url, "", "repeated browser mutation during response capture")
        if (
            record.mocked is not False
            or record.failure is not None
            or type(record.status) is not int
            or not 200 <= record.status < 300
        ):
            return ReadGuard(url, "", "missing successful unmocked browser mutation")
        event = writer.emit(
            "persistence.write",
            test=test_id,
            step=step,
            method=rule.method,
            status=record.status,
            rule_digest=rule.digest,
            assertion_ref=assertion_id,
        )
        guard = ReadGuard(url, f"{event.worker}:{event.seq}")
        if aid in self._sources:

            def remember(entity: str | int, read_id: str) -> None:
                self._issued[aid] = (entity, read_id)

            guard.publish = remember
        return guard


_IDENTITY = (
    "run_id",
    "project_id",
    "worker",
    "test",
    "case_id",
    "variant_id",
    "attempt_id",
    "proof_id",
)


def _same_json(left: Any, right: Any) -> bool:
    """Compare recorded JSON without serializing it or aliasing true, 1 and 1.0."""
    if type(left) is not type(right):
        return False
    if isinstance(left, dict):
        return left.keys() == right.keys() and all(_same_json(v, right[k]) for k, v in left.items())
    if isinstance(left, list):
        return len(left) == len(right) and all(
            _same_json(a, b) for a, b in zip(left, right, strict=True)
        )
    return bool(left == right)


def _singleton_id(rows: Any) -> str | int | None:
    if not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict):
        return None
    value = rows[0].get("id")
    if type(value) not in (str, int) or value in {".", ".."} or not _SEGMENT.fullmatch(str(value)):
        return None
    return value


def _issued_id(read: dict[str, Any]) -> str | int | None:
    response = read.get("response")
    if (
        type(read.get("status")) is not int
        or read["status"] != 200
        or "error" in read
        or not isinstance(response, dict)
    ):
        return None
    return _singleton_id(response.get("body"))


def _recorded_row(read: dict[str, Any], entity: str | int) -> dict[str, Any] | None:
    """Recheck the selected row on recorded JSON. Clipped lists cannot verify it."""
    response = read.get("response")
    rows = response.get("body") if isinstance(response, dict) else None
    if (
        type(read.get("status")) is not int
        or read["status"] != 200
        or "error" in read
        or not isinstance(rows, list)
    ):
        return None
    selected = None
    for row in rows:
        if not isinstance(row, dict) or type(row.get("id")) is not type(entity):
            return None
        if row["id"] == entity:
            if selected is not None:
                return None
            selected = row
    return selected


def _collection_error(
    declaration: dict[str, Any],
    start: dict[str, Any],
    click: dict[str, Any],
    oracle: dict[str, Any],
    assertion: dict[str, Any],
    read: dict[str, Any],
    by_id: dict[str, dict[str, Any]],
    positions: dict[int, int],
) -> str:
    operation = oracle.get("operation")
    if not isinstance(operation, dict):
        return "missing reviewed collection operation"
    link = operation.get("preflight")
    key = link.get("read_id") if isinstance(link, dict) else None
    before = by_id.get(key) if isinstance(key, str) else None
    if (
        not before
        or not isinstance(link, dict)
        or before.get("kind") != "api.request"
        or before.get("method") != "GET"
        or "write_id" in before
        or "attempts" in before
        or not positions[id(start)] < positions[id(before)] < positions[id(click)]
        or link.get("read_digest") != _read_digest(before)
        or before.get("url") != read.get("url")
    ):
        return "missing or changed pre-click collection read"
    prior, expected = operation.get("before"), oracle.get("expected")
    entity = expected.get("entity_id") if isinstance(expected, dict) else None
    if (
        type(entity) not in (str, int)
        or not _SEGMENT.fullmatch(str(entity))
        or str(entity) in {".", ".."}
        or not isinstance(prior, dict)
        or type(prior.get("entity_id")) is not type(entity)
        or prior["entity_id"] != entity
    ):
        return "wrong typed collection parameter"
    if "row_id" in declaration:
        parameter = declaration["row_id"]
        params = start.get("parameters")
        if (
            "row_from" in declaration
            or "source_read_id" in link
            or not isinstance(parameter, str)
            or not _PARAMETER.fullmatch("{" + parameter + "}")
            or not isinstance(params, dict)
            or params.get(parameter) != parameter_fingerprints({parameter: entity})[parameter]
        ):
            return "wrong typed collection parameter"
    url = read.get("url")
    try:
        parts = urlsplit(url) if isinstance(url, str) else None
    except ValueError:
        parts = None
    if (
        not parts
        or parts.scheme not in {"http", "https"}
        or not parts.netloc
        or parts.query
        or parts.fragment
        or not parts.path
        or operation.get("method") != "DELETE"
        or type(operation.get("status")) is not int
        or operation["status"] != 204
        or type(operation.get("matching_requests")) is not int
        or operation["matching_requests"] != 1
        or operation.get("present_before") is not True
        or operation.get("collection_path") != parts.path
        or operation.get("path") != parts.path + "/" + str(entity)
    ):
        return "collection read does not match the reviewed DELETE"
    initial = _recorded_row(before, entity)
    if initial is None:
        return "missing unique initial collection row"
    if assertion.get("outcome") != "inconclusive":
        final = _recorded_row(read, entity)
        if final is None or not _same_json(final, oracle.get("actual")):
            return "missing or changed final collection row"
        if assertion.get("outcome") == "passed" and _same_json(initial, final):
            return "no recorded transition of the selected row"
    return ""


def _recorded_reply(read: dict[str, Any]) -> bool:
    """A poll may fail transiently. A response and an error are exclusive."""
    if "error" in read:
        return (
            "response" not in read
            and "status" not in read
            and isinstance(read["error"], str)
            and bool(read["error"])
        )
    status = read.get("status")
    response = read.get("response")
    return (
        type(status) is int
        and 100 <= status <= 599
        and isinstance(response, dict)
        and "body" in response
    )


def _finite_ms(value: Any) -> TypeGuard[int | float]:
    return type(value) is int or (type(value) is float and math.isfinite(value))


def _window_supported(
    expected: dict[str, Any],
    detail: dict[str, Any],
    link: dict[str, Any],
    first: dict[str, Any],
) -> bool:
    """Only matching samples count. Earlier ledgers kept just totals."""
    measured = "stable_reads" in detail or "stable_ms" in detail or "stability_ms" in link
    if "stability_ms" not in expected:
        return not measured
    window = expected["stability_ms"]
    if not _finite_ms(window) or window <= 0:
        return False
    if detail["outcome"] != "passed":
        return not measured
    elapsed = detail.get("elapsed_ms")
    # A transport error cannot be part of the final matching sequence.
    available = link["calls"] - int("error" in first)
    if available < 3 or not _finite_ms(elapsed) or elapsed < round(window, 1):
        return False
    if not measured:
        return True
    reads = detail.get("stable_reads")
    span = detail.get("stable_ms")
    return (
        _same_json(window, link.get("stability_ms"))
        and type(reads) is int
        and 3 <= reads <= available
        and _finite_ms(span)
        and span >= window
        and round(span, 1) <= elapsed
    )


def persistence_errors(
    events: list[dict[str, Any]],
    rules: dict[str, dict[str, Any]],
    steps: dict[str, dict[str, Any]],
    *,
    late_after: set[int] | None = None,
) -> dict[str, str]:
    """Resolve links inside a single attempt. Never infer a read from proximity."""
    from .engine import BUILTIN_ENGINE_TYPES

    start = next((e for e in events if e["kind"] == "test.start"), {})
    if not start or not all(start.get(k) for k in _IDENTITY):
        return dict.fromkeys(rules, "missing attempt identity")
    scope = attempt_scope(start)
    positions = {}
    by_id: dict[str, dict[str, Any]] = {}
    opened: dict[str, dict[str, Any]] = {}
    closed: dict[str, tuple[dict[str, Any], dict[str, Any] | None]] = {}
    last_edge: dict[str, Any] | None = None
    observed = {}
    oracles = {}
    reads: dict[str, list[str]] = {}
    client_writes: list[int] = []
    assertions = {
        e["assertion_id"]
        for e in events
        if e.get("kind") == "assertion" and isinstance(e.get("assertion_id"), str)
    }
    for pos, e in enumerate(events):
        kind = e["kind"]
        if kind == "test.end":
            break
        # The caller already grouped this proof. A mismatched field cannot
        # make an intervening test-client write safe to ignore.
        # A late callback from a closed attempt can occur just after this
        # row on the same worker. Include only its position. The protected
        # interval includes the click and excludes the read or UI anchor.
        if (late_after and pos in late_after) or (
            kind == "api.request" and e.get("method") not in UI_READ_METHODS
        ):
            client_writes.append(pos)
        # Remember every intervening step, even one with incomplete identity.
        # Notes and network observations can legitimately occur inside a click.
        previous_edge = last_edge
        if kind in ("step.start", "step.end"):
            last_edge = e
        if attempt_scope(e) != scope:
            continue
        positions[id(e)] = pos
        key = e.get("event_id")
        if not isinstance(key, str) or not key or key in by_id:
            return dict.fromkeys(rules, "ambiguous event identity")
        by_id[key] = e
        step = e.get("step")
        if kind == "step.start" and isinstance(step, str):
            if step in opened:
                return dict.fromkeys(rules, "ambiguous action step")
            opened[step] = e
        elif kind == "step.end" and isinstance(step, str):
            if step in closed:
                return dict.fromkeys(rules, "ambiguous action step")
            closed[step] = e, previous_edge
        if kind == "assertion" and isinstance(e.get("assertion_id"), str):
            observed[e["assertion_id"]] = e
        if kind == "oracle" and isinstance(e.get("persistence"), dict):
            write_id = e["persistence"].get("write_id")
            if isinstance(write_id, str) and write_id:
                if write_id in oracles:
                    return dict.fromkeys(rules, "ambiguous oracle")
                oracles[write_id] = e
        if kind == "api.request" and isinstance(e.get("write_id"), str):
            reads.setdefault(e["write_id"], []).append(key)

    def check(aid: str, declaration: dict[str, Any], observation: dict[str, Any]) -> str:
        if not isinstance(declaration, dict) or not all(
            isinstance(declaration.get(k), str) and declaration[k]
            for k in ("ui", "click", "method", "rule_digest")
        ):
            return "invalid persistence rule"
        link = observation.get("persistence")
        if not isinstance(link, dict):
            return "use verify_state with the original get_fresh response"
        if link.get("error"):
            return str(link["error"])
        write_id = link.get("write_id")
        read_id = link.get("read_id")
        if not isinstance(write_id, str) or not isinstance(read_id, str):
            return "missing write or read ID"
        write = by_id.get(write_id, {})
        read = by_id.get(read_id, {})
        status = write.get("status")
        if (
            write.get("kind") != "persistence.write"
            or write.get("assertion_ref") != aid
            or write.get("method") != declaration.get("method")
            or write.get("rule_digest") != declaration.get("rule_digest")
            or type(status) is not int
            or not 200 <= status < 300
        ):
            return "missing matching browser mutation"
        calls = link.get("calls")
        ids = reads.get(write_id, [])
        url = read.get("url")
        if (
            read.get("kind") != "api.request"
            or read.get("method") != "GET"
            or not isinstance(url, str)
            or not url
            or read.get("write_id") != write_id
            or _read_digest(read) != link.get("read_digest")
            or type(calls) is not int
            or calls < 1
            or type(read.get("attempts", 1)) is not int
            or read.get("attempts", 1) != calls
            or len(ids) != min(calls, 2)
            or ids[-1] != read_id
        ):
            return "missing or changed final fresh read"
        first = by_id[ids[0]]
        if calls > 1:
            if not _valid_first_poll(first, read, link):
                return "missing or changed first fresh read"
        elif "first_read_id" in link or "first_read_digest" in link or "attempts" in first:
            return "unexpected first fresh read link or count for one call"
        if not _recorded_reply(read) or (
            observation.get("outcome") != "inconclusive" and "error" in read
        ):
            return "missing authoritative response"
        step = write.get("step")
        if not isinstance(step, str):
            return "missing click ID"
        click = opened.get(step, {})
        end, preceding = closed.get(step, ({}, None))
        op = end.get("operation")
        if (
            click.get("target") != declaration.get("click")
            or preceding is not click
            or not strict_action_metadata(click, end)
            or end.get("status") != "ok"
            or not isinstance(op, dict)
            or op.get("method") != "click"
            or op.get("producer") != "testence.dsl.steps.Actions.click"
            or op.get("dispatch") != "returned"
            or not isinstance(op.get("engine_type"), str)
            or op.get("engine_type") not in BUILTIN_ENGINE_TYPES
            or click.get("operation") != {**op, "dispatch": "not_called"}
        ):
            return "missing approved browser click"
        anchor = steps.get(str(declaration.get("ui")))
        if observation.get("outcome") == "passed" and (
            not anchor or positions.get(id(anchor), -1) <= positions[id(end)]
        ):
            return "missing visible result after click"
        at = positions[id(observation)]
        oracle = oracles.get(write_id, {})
        detail = oracle.get("observation")
        # _emit_observation records the same typed payload twice. Validate the
        # pair before using either copy for a collection or a dependent DELETE.
        if (
            not isinstance(detail, dict)
            or oracle.get("oracle_kind") != "api"
            or observation.get("oracle_kind") != "api"
            or oracle.get("ok") is not (observation.get("outcome") == "passed")
            or detail.get("outcome") != observation.get("outcome")
            or type(detail.get("attempts")) is not int
            or detail.get("attempts") != calls
            or not _same_json(oracle.get("persistence"), link)
            or not isinstance(oracle.get("expected"), dict)
            or not _same_json(oracle["expected"], observation.get("expected"))
            or "actual" not in oracle
            or "actual" not in observation
            or not _same_json(oracle["actual"], observation["actual"])
        ):
            return "missing matching oracle"
        if not _window_supported(oracle["expected"], detail, link, first):
            return "inconsistent stability window"
        if not (
            positions[id(start)]
            < positions[id(click)]
            < positions[id(end)]
            < positions[id(write)]
            < positions[id(first)]
            <= positions[id(read)]
            < positions[id(oracle)]
            < at
        ):
            return "invalid click, write, read or assertion order"
        if client_writes:
            # The save helper may read before checking the visible result.
            # ui_steps separately rejects writes inside the check itself.
            index = bisect_left(client_writes, positions[id(click)])
            if index < len(client_writes):
                write_position = client_writes[index]
                if write_position < positions[id(read)]:
                    return "unexpected test API request between click and fresh read"
                if anchor and write_position < positions.get(id(anchor), -1):
                    return "unexpected test API request between click and visible result"
        if "row_id" in declaration or "row_from" in declaration:
            if status != 204 or write.get("method") != "DELETE":
                return "expected a reviewed collection DELETE 204"
            return _collection_error(
                declaration, start, click, oracle, observation, read, by_id, positions
            )
        operation = oracle.get("operation")
        if isinstance(operation, dict) and "preflight" in operation:
            return "missing collection parameter declaration"
        return ""

    errors = {}
    linked = []
    for aid, rule in rules.items():
        if aid in observed:
            reason = check(aid, rule, observed[aid])
            if reason:
                errors[aid] = reason
            elif "row_from" in rule:
                linked.append((aid, rule))
        elif aid in assertions:
            errors[aid] = "different attempt identity"

    # Resolve only checked links, independent of plan and assertion declaration order.
    for aid, rule in linked:
        source = rule["row_from"]
        if (
            not isinstance(source, str)
            or source not in rules
            or source in errors
            or source not in observed
            or rules[source]["method"] != "POST"
            or rules[source]["ui"] == rule["ui"]
            or observed[source].get("outcome") != "passed"
        ):
            errors[aid] = "missing verified issuing POST"
            continue
        issued = observed[source]
        link = issued["persistence"]
        source_read = by_id[link["read_id"]]
        anchor = rules[source]["ui"]
        deletion = oracles[observed[aid]["persistence"]["write_id"]]
        preflight = deletion["operation"]["preflight"]
        before = by_id[preflight["read_id"]]
        entity = _issued_id(source_read)
        if (
            entity is None
            or not _same_json(entity, deletion["expected"]["entity_id"])
            or preflight.get("source_read_id") != link["read_id"]
            or source_read.get("url") != before.get("url")
            or not _same_json(source_read["response"]["body"], issued.get("actual"))
            or positions[id(issued)] >= positions[id(before)]
            or positions[id(steps[anchor])] >= positions[id(before)]
            or observed.get(anchor, {}).get("outcome") != "passed"
            or positions[id(observed[anchor])] >= positions[id(before)]
        ):
            errors[aid] = "missing or changed single-row read after issue"
    return errors
