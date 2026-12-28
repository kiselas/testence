"""Reviewed links between a browser mutation, its visible result and a fresh read."""

from __future__ import annotations

import hashlib
import json
import re
from bisect import bisect_left
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from operator import itemgetter
from typing import TYPE_CHECKING, Any

from .contracts._validation import ContractError, known_fields, mapping, text
from .engine.network import CaptureMark, capture_incomplete, network_since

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

    def declaration(self) -> dict[str, str]:
        # Keep the resolved parameters and the endpoint URLs out of this metadata.
        return dict(ui=self.ui, click=self.click, method=self.method, rule_digest=self.digest)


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
        known_fields(item, {"ui", "method", "write", "read"}, aid)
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
        write, write_keys = _path(text(item, "write", aid), params)
        read, read_keys = _path(text(item, "read", aid), params)
        if write_keys != read_keys:
            raise ContractError(f"{aid}: write and read must bind the same parameters")
        rules[aid] = Rule(anchor, actions[-1]["target"], method, write, read, _digest([aid, item]))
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

    def fresh(self, response: Response) -> None:
        self._fresh = self._reply is response

    def observe(self, read: Callable[[], Response]) -> Response:
        from .api import Response

        self._fresh = False
        self._reply = None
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
        self._issued = (
            [(row, row.method, row.url) for row in network_since(engine, start)]
            if type(start) is int and type(stop) is int and 0 <= start < stop
            else []
        )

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
        if not self.click or self.click[1] != rule.click:
            return ReadGuard(url, "", "missing reviewed click before read")
        step, _, mark, stop, capture = self.click
        if capture_incomplete(engine, capture):
            return ReadGuard(url, "", "incomplete network capture during click")
        if type(mark) is not int or type(stop) is not int or mark < 0 or stop < mark:
            return ReadGuard(url, "", "invalid network capture interval during click")
        endpoint = self.base + rule.write
        span = stop - mark
        rows = network_since(engine, mark)
        index = _write_index(rows, span, rule.method, endpoint)
        if index is None:
            return ReadGuard(
                url, "", "expected one browser mutation during click; check api_prefix"
            )
        record = rows[index]
        if len(self._issued) != span or any(
            rows[i] is not original or original.method != method or original.url != address
            for i, (original, method, address) in enumerate(self._issued)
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
            result = engine.wait_for_response(
                rule.write,
                method=rule.method,
                since=mark,
                timeout_ms=pending_ms,
                predicate=lambda candidate: candidate is record,
            )
            if capture_incomplete(engine, capture):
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
        return ReadGuard(url, f"{event.worker}:{event.seq}")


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
_attempt_identity = itemgetter(*_IDENTITY)


def persistence_errors(
    events: list[dict[str, Any]],
    rules: dict[str, dict[str, Any]],
    steps: dict[str, dict[str, Any]],
) -> dict[str, str]:
    """Resolve links inside a single attempt. Never infer a read from proximity."""
    from .assurance import READ_ONLY_API_METHODS, strict_action_metadata
    from .engine import BUILTIN_ENGINE_TYPES

    start = next((e for e in events if e["kind"] == "test.start"), {})
    if not start or not all(start.get(k) for k in _IDENTITY):
        return dict.fromkeys(rules, "missing attempt identity")
    identity = _attempt_identity(start)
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
        if kind == "api.request" and e.get("method") not in READ_ONLY_API_METHODS:
            client_writes.append(pos)
        # Remember every intervening step, even one with incomplete identity.
        # Notes and network observations can legitimately occur inside a click.
        previous_edge = last_edge
        if kind in ("step.start", "step.end"):
            last_edge = e
        try:
            if _attempt_identity(e) != identity:
                continue
        except KeyError:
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
        if (
            read.get("kind") != "api.request"
            or read.get("method") != "GET"
            or read.get("write_id") != write_id
            or _read_digest(read) != link.get("read_digest")
            or type(calls) is not int
            or calls < 1
            or read.get("attempts", 1) != calls
            or len(ids) != min(calls, 2)
            or ids[-1] != read_id
        ):
            return "missing or changed final fresh read"
        if calls > 1:
            if not _valid_first_poll(by_id[ids[0]], read, link):
                return "missing or changed first fresh read"
        elif "first_read_id" in link or "first_read_digest" in link:
            return "unexpected first fresh read link for one call"
        if observation.get("outcome") != "inconclusive" and (
            "error" in read or "response" not in read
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
        if (
            not isinstance(detail, dict)
            or oracle.get("persistence") != link
            or oracle.get("actual") != observation.get("actual")
            or oracle.get("expected") != observation.get("expected")
            or detail.get("outcome") != observation.get("outcome")
            or detail.get("attempts") != calls
        ):
            return "missing matching oracle"
        if not (
            positions[id(start)]
            < positions[id(click)]
            < positions[id(end)]
            < positions[id(write)]
            < positions[id(by_id[ids[0]])]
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
                first = client_writes[index]
                if first < positions[id(read)]:
                    return "unexpected test API request between click and fresh read"
                if anchor and first < positions.get(id(anchor), -1):
                    return "unexpected test API request between click and visible result"
        return ""

    errors = {}
    for aid, rule in rules.items():
        if aid in observed:
            reason = check(aid, rule, observed[aid])
            if reason:
                errors[aid] = reason
        elif aid in assertions:
            errors[aid] = "different attempt identity"
    return errors
