"""Oracle discovery: what the app sent, turned into an API check to write.

A test that only looks at the screen cannot catch a UI that says "saved" over a lost
write; the API oracle can. Writing one needs the mutation's endpoint, the read that
proves it and the fields worth comparing. The browser already saw all of that while the
test ran. ``net_digest`` keeps a compact record of the API traffic (a ``net`` event per
test); ``suggest`` reads a finished run and proposes, per mutation, the
``save_and_verify_state`` call that would prove it.

The digest keeps names and shapes, not data: paths with identifiers templated, and the
top-level keys of a body when the project opted into body capture. The one value it
reads is the identifier that templates a path, and that never leaves this module.
"""

from __future__ import annotations

import json
import re
import urllib.parse
from pathlib import Path
from typing import Any

from testence.engine import NetRecord

#: Mutations and reads kept per test; a page that polls must not grow the ledger.
_MAX_MUTATIONS = 40
_MAX_READS = 30
_MAX_KEYS = 30

_SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
_ID_KEYS = ("id", "uuid", "pk", "key", "slug")
_ENVELOPE_KEYS = ("data", "result", "item", "payload", "record", "resource")
_UUID = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")


def _segment_is_identifier(segment: str) -> bool:
    return bool(
        segment.isdigit()
        or _UUID.match(segment)
        or (len(segment) >= 16 and re.fullmatch(r"[0-9a-fA-F]+", segment))
    )


def _template(path: str, known_ids: set[str]) -> str:
    parts = path.split("/")
    return "/".join(
        "{id}"
        if part
        and (
            part in known_ids
            or _segment_is_identifier(part)
            or ("%" in part and urllib.parse.unquote(part) in known_ids)
        )
        else part
        for part in parts
    )


def _json(text: str | None) -> Any:
    if not text:
        return None
    try:
        return json.loads(text)
    except ValueError:
        return None


def _keys(document: Any) -> list[str]:
    if isinstance(document, dict):
        return sorted(str(key) for key in document)[:_MAX_KEYS]
    return []


def _entity(document: Any) -> tuple[str | None, str | None]:
    """The dotted path of the identifier a response carries, and its value."""
    if not isinstance(document, dict):
        return None, None
    for key in _ID_KEYS:
        value = document.get(key)
        if isinstance(value, (str, int)) and not isinstance(value, bool) and str(value):
            return key, str(value)
    for wrapper in _ENVELOPE_KEYS:
        inner = document.get(wrapper)
        if isinstance(inner, dict):
            path, value = _entity(inner)
            if path is not None:
                return f"{wrapper}.{path}", value
    return None, None


def _read_target(
    parts: urllib.parse.SplitResult, path: str, value: str | None
) -> tuple[str, str, str] | None:
    """Keep the untemplated route only for correlation within this digest."""
    if parts.query:
        return None
    target = parts.path
    if value is not None:
        segment = urllib.parse.quote(value, safe="")
        if path.endswith("/{id}"):
            if not target.endswith("/" + segment):
                return None
        else:
            target += "/" + segment
    return parts.scheme, parts.netloc, target


def net_digest(records: list[NetRecord], *, bodies: bool) -> dict[str, Any] | None:
    """The ``net`` event payload for one test's traffic, or ``None`` when it saw none."""
    if not records:
        return None
    # Discover identifiers across the entire log before templating any path.
    # Keep only bounded shapes, not a second copy of the parsed responses.
    known_ids: set[str] = set()
    shapes: list[tuple[str | None, str | None, list[str]]] = []
    for record in records:
        if record.method.upper() not in _SAFE_METHODS:
            response = _json(record.response_body)
            id_path, value = _entity(response)
            if value is not None:
                known_ids.add(value)
            if len(shapes) < _MAX_MUTATIONS:
                shapes.append((id_path, value, _keys(response)) if bodies else (None, None, []))
    mutations: list[dict[str, Any]] = []
    reads: dict[tuple[str, str], dict[str, Any]] = {}
    templates: dict[str, str] = {}
    current: dict[str, Any] | None = None
    expected_get: tuple[str, str, str] | None = None
    for record in records:
        parts = urllib.parse.urlsplit(record.url)
        path = templates.get(parts.path)
        if path is None:
            path = _template(parts.path, known_ids)
            if len(templates) < _MAX_READS:
                templates[parts.path] = path
        method = record.method.upper()
        if method in _SAFE_METHODS:
            key = (method, path)
            entry = reads.get(key)
            if entry is None and len(reads) < _MAX_READS:
                entry = reads[key] = {"method": method, "path": path, "n": 0}
            if entry is not None:
                entry["n"] += 1
                if record.status is not None:
                    entry["status"] = record.status
            if current is not None and method == "GET":
                if len(current["reads_after"]) < 5 and path not in current["reads_after"]:
                    current["reads_after"].append(path)
                # The grouped reads intentionally collapse ids, queries and
                # origins. Compare the actual route here, before losing them.
                if (
                    expected_get is not None
                    and not parts.query
                    and (parts.scheme, parts.netloc, parts.path) == expected_get
                    and record.mocked is False
                    and not record.failure
                    and type(record.status) is int
                    and record.status == 200
                ):
                    current["read_match"] = True
                    expected_get = None
            continue
        expected_get = None
        if len(mutations) >= _MAX_MUTATIONS:
            current = None
            continue
        id_path, value, keys = shapes[len(mutations)]
        current = {
            "method": method,
            "origin": f"{parts.scheme}://{parts.netloc}",
            "path": path,
            "status": record.status,
            "mocked": record.mocked,
            "request_keys": _keys(_json(record.request_body)) if bodies else [],
            "response_keys": keys,
            "reads_after": [],
        }
        if record.failure:
            current["failure"] = record.failure
        if id_path is not None:
            current["id_path"] = id_path
        if record.mocked is False and not record.failure and method in {"POST", "PUT", "PATCH"}:
            expected_get = _read_target(parts, path, value)
        mutations.append(current)
    return {
        "mutations": mutations,
        "reads": sorted(reads.values(), key=lambda entry: (entry["path"], entry["method"])),
        "bodies": bodies,
    }


def _server_owned(key: str) -> bool:
    """A response field the client did not send: identity, timestamps, versions."""
    lowered = key.lower()
    return (
        lowered in _ID_KEYS
        or lowered in {"revision", "version", "etag"}
        or lowered.endswith(("_id", "_at"))
        or bool(re.search(r"[a-z](Id|At)$", key))
    )


def _collection(path: str) -> str:
    return path[: -len("/{id}")] if path.endswith("/{id}") else path


def _identifier(text: str) -> str:
    words = re.findall(r"[A-Za-z0-9]+", text)
    return "_".join(word.lower() for word in words) or "value"


def _candidate(test: str, mutation: dict[str, Any]) -> dict[str, Any] | None:
    status = mutation.get("status")
    if type(status) is not int or not 200 <= status < 300 or mutation.get("failure"):
        return None
    method, path = str(mutation["method"]), str(mutation["path"])
    if method not in {"POST", "PUT", "PATCH", "DELETE"}:
        return None
    legacy = "mocked" not in mutation
    if not legacy and mutation["mocked"] is not False:
        return None
    matched = not legacy and mutation.get("read_match") is True
    collection = _collection(path)
    item = f"{collection}/{{id}}"
    on_item = path.endswith("/{id}")
    notes: list[str] = []
    if "{id}" in collection:
        notes.append("bind parent_id_1, parent_id_2, ... in path order from the test seed")
    if method == "DELETE" and on_item:
        read, source, expectation = item, "mutation path", "absent"
    elif on_item:
        read, source, expectation = item, "traffic" if matched else "mutation path", "fields"
    elif mutation.get("id_path"):
        read = item
        source = "traffic" if matched else "response id"
        expectation = "fields"
        notes.append(
            f"the response carries the new id at {mutation['id_path']!r}: use it as the "
            "entity id, or read the collection and match a value you sent"
        )
    else:
        read = collection
        source = "traffic" if matched else "mutation path"
        expectation = "fields"
        notes.append("the response has no id: read the collection and match a value you sent")
    if mutation["request_keys"]:
        compared = sorted(set(mutation["request_keys"]) & set(mutation["response_keys"]))
    else:
        # The request body was not captured (bodies off, not JSON, or over the cap). The
        # response still names what the server stored.
        compared = [key for key in mutation["response_keys"] if not _server_owned(key)]
        if expectation == "fields":
            notes.append(
                "the request body was not captured: the fields are the response's, keep "
                "the ones you typed into the form"
            )
    strength = "strong" if matched and read == item and method != "DELETE" else "weak"
    if legacy:
        notes.append("legacy digest has no per-request mock flag; confirm on an unmocked run")
    return {
        "test": test,
        "mutation": f"{method} {path}",
        "read": f"GET {read}",
        "read_source": source,
        "expect": expectation,
        "fields": compared,
        "strength": strength,
        "notes": notes,
        "snippet": _snippet(mutation, read, expectation, compared),
    }


def _literal(path: str, entity: str = "entity_id") -> str:
    """Only a terminal id denotes the entity. Earlier ids belong to its parents."""
    parts = path.split("/")
    if "{id}" not in parts:
        return json.dumps(path)
    parent = 0
    for index, part in enumerate(parts):
        if part != "{id}":
            parts[index] = part.replace("{", "{{").replace("}", "}}")
        elif index == len(parts) - 1:
            parts[index] = "{" + entity + "}"
        else:
            parent += 1
            parts[index] = f"{{parent_id_{parent}}}"
    return "f" + json.dumps("/".join(parts))


def _snippet(mutation: dict[str, Any], read: str, expectation: str, fields: list[str]) -> str:
    method, path = mutation["method"], mutation["path"]
    resource = _collection(path).rsplit("/", 1)[-1] or "resource"
    verb = {"POST": "create", "PUT": "update", "PATCH": "update", "DELETE": "delete"}.get(
        method, method.lower()
    )
    name = f"{_identifier(resource)} {verb}"
    id_path = mutation.get("id_path")
    # Bind to the entity this mutation answered with: an id chosen before the click can
    # only name a row that already existed, and that read proves nothing about the save.
    on_item = read.endswith("/{id}")
    bound = on_item and bool(id_path) and not path.endswith("/{id}")
    key = "created" if method == "POST" else "saved"
    entity = (
        key + "".join(f"[{part!r}]" for part in str(id_path).split(".")) if bound else "entity_id"
    )
    segment = f"quote(str({entity}), safe='')" if bound else entity
    url = _literal(read, segment)
    read_call = f"lambda{' ' + key if bound else ''}: testence_api.get_fresh({url})"
    # The snippet must paste as valid Python on 3.10: no comment inside an expression
    # (it swallowed the closing brackets) and no reused quotes inside an f-string.
    hint = "    # fill in the values the test entered\n"
    if expectation == "absent":
        hint = ""
        expected = f'ExpectedState.absent("{name} is gone", entity_id=entity_id)'
    elif not on_item:
        # A collection read: find the entry carrying what the test sent.
        checks = (
            " and ".join(f"item.get({field!r}) == {_identifier(field)}" for field in fields)
            or "item == expected_item"
        )
        expected = (
            f'ExpectedState(\n        "{name} is persisted",\n'
            f"        lambda items: any({checks} for item in items),\n    )"
        )
    else:
        values = ", ".join(f"{field!r}: {_identifier(field)}" for field in fields)
        state = (
            f'ExpectedState.fields(\n        "{name} is persisted",\n'
            f"        {{{values}}},\n        entity_id={entity},\n    )"
        )
        expected = f"lambda {key}: {state}" if bound else state
    imports = "from urllib.parse import quote\n" if bound else ""
    return (
        imports
        + "from testence.oracle import ExpectedState, RequestExpectation, save_and_verify_state\n\n"
        "save_and_verify_state(\n"
        f"    ex,\n    SAVE_TARGET,  # the control that sends {method} {path}\n"
        f'    name="{name}",\n'
        f'    request=RequestExpectation({_literal(path)}, "{method}"),\n'
        f"    read={read_call},\n"
        f"{hint}"
        f"    expected={expected},\n)\n"
        "# Also assert the visible result of this same click."
    )


def suggest(events: list[dict[str, Any]]) -> dict[str, Any]:
    """Propose checks for eligible writes, preserving variant and retry boundaries."""
    candidates: list[dict[str, Any]] = []
    warnings: list[str] = []
    digests = []
    # Older writers dropped NetRecord.mocked. A route event may be the
    # only surviving warning, and its pattern need not identify one URL.
    mocked_proofs = set()
    mocked_tests = set()
    unscoped_tests = set()
    for event in events:
        if event.get("kind") == "net":
            digests.append(event)
        elif event.get("kind") == "network.mocked":
            label = str(event.get("test") or "")
            mocked_tests.add(label)
            if event.get("proof_id"):
                mocked_proofs.add(str(event["proof_id"]))
            else:
                unscoped_tests.add(label)
    if not digests:
        warnings.append(
            "this run recorded no API traffic: nothing under api_prefix was requested, or the "
            "run predates the net event"
        )
    bodiless = 0
    excluded = legacy = incomplete = 0
    for event in digests:
        if event.get("capture_incomplete", False) is not False:
            incomplete += 1
            continue
        test = str(event.get("test") or "")
        proof = str(event.get("proof_id") or "")
        ambiguous = test in unscoped_tests or (
            proof in mocked_proofs if proof else test in mocked_tests
        )
        seen: dict[tuple[str, str, bool], int] = {}
        if not event.get("bodies"):
            bodiless += 1
        for mutation in event.get("mutations", []):
            if mutation.get("mocked", ambiguous) is not False:
                excluded += 1
                continue
            candidate = _candidate(test, mutation)
            if candidate is None:
                continue
            key = (str(mutation.get("origin") or ""), candidate["snippet"], "mocked" in mutation)
            index = seen.get(key)
            if index is not None and (
                candidates[index]["read_source"] == "traffic"
                or candidate["read_source"] != "traffic"
            ):
                continue
            if "mocked" not in mutation:
                legacy += 1
            for field in ("case_id", "variant_id", "attempt_id", "proof_id"):
                if event.get(field):
                    candidate[field] = event[field]
            if index is None:
                seen[key] = len(candidates)
                candidates.append(candidate)
            else:
                candidates[index] = candidate
    if incomplete:
        warnings.append(f"excluded {incomplete} network digests with incomplete request capture")
    if excluded:
        warnings.append(f"excluded {excluded} mocked or ambiguous mutations; record without routes")
    if legacy:
        warnings.append(
            f"{legacy} legacy suggestions lack per-request provenance; confirm before use"
        )
    if digests and bodiless == len(digests):
        warnings.append(
            "bodies were not captured, so field names and ids are missing: set "
            '"capture_policy": {"network_bodies": true} in testence.json for an app with '
            "synthetic data and record the run again"
        )
    if digests and not candidates:
        warnings.append("no successful mutation eligible for a persistence suggestion")
    return {"candidates": candidates, "warnings": warnings}


def render(result: dict[str, Any]) -> str:
    """The readable form: one block per candidate, ASCII so any console prints it."""
    lines = [f"warning: {warning}" for warning in result["warnings"]]
    for candidate in result["candidates"]:
        scope = " ".join(
            str(candidate[key])
            for key in ("variant_id", "attempt_id", "proof_id")
            if candidate.get(key)
        )
        suffix = f" [{scope}]" if scope else ""
        lines.append(
            f"{candidate['test']}{suffix}: {candidate['mutation']} -> {candidate['read']} "
            f"({candidate['strength']}, read from {candidate['read_source']})"
        )
        lines.extend(f"  note: {note}" for note in candidate["notes"])
        lines.extend("  " + line for line in candidate["snippet"].splitlines())
    return "\n".join(lines) or "no candidates"


def suggest_run(run_dir: Path | str) -> dict[str, Any]:
    from testence.metrics import load_run

    return suggest(load_run(Path(run_dir)))
