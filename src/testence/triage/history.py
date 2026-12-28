"""Bounded, source-bound execution history for a single failed proof.

Read only the owning writer's flushed prefix. Never merge worker sequence numbers
or promote a successful generic intent-step into proof of a native interaction.
"""

from __future__ import annotations

import hashlib
import json
from collections import deque
from typing import Any

from testence.contracts.document import loads_document
from testence.contracts.versions import PACK_EVENTS_SCHEMA
from testence.evidence import EvidenceWriter, budgets_for, estimate_tokens
from testence.evidence.writer import _HistoryMemo

MAX_SOURCE_BYTES = 1024 * 1024
MAX_EVENTS = 64
#: Characters of an ``api.request`` body in the pack. The section budget is shared, and
#: ledger-sized bodies let a few seeds push the failing step out of the history; an
#: error answer fits, and the whole body stays in the ledger and in Allure.
CALL_BODY_LIMIT = 300
_IDENTITY = ("project_id", "case_id", "variant_id", "attempt_id", "run_id", "proof_id")
_DIGESTS = ("plan_digest", "test_digest", "policy_digest")
_KINDS = {
    "step.start",
    "step.end",
    "assertion",
    "oracle",
    "native.used",
    "network.mocked",
    "websocket.gated",
    "api.request",
}
_FIELDS = {
    "v",
    "kind",
    "worker",
    "event_id",
    "seq",
    "ts",
    "test",
    *_IDENTITY,
    *_DIGESTS,
    "step",
    "intent",
    "target",
    "status",
    "duration_ms",
    "depth",
    "children",
    "weakenings",
    "soft",
    "fingerprint",
    "error",
    "assertion_id",
    "claim_id",
    "oracle_kind",
    "outcome",
    "expected",
    "actual",
    "source",
    "name",
    "ok",
    "diff",
    "observation",
    "operation",
    "browser_context",
    "pattern",
    "content_type",
    "size",
    "method",
    "url",
    "request",
    "response",
    "role",
    "attempts",
    "action",
    "protocol",
    "custom_drop",
    "offline",
    "sockets",
    "dropped",
    "delivered",
    "drain_ms",
}


def _compact_call(projection: dict[str, Any]) -> dict[str, Any]:
    """Clip the bodies of an already redacted call to ``CALL_BODY_LIMIT`` characters."""
    for part in ("request", "response"):
        section = projection.get(part)
        if not isinstance(section, dict) or section.get("body") is None:
            continue
        body = section["body"]
        text = body if isinstance(body, str) else json.dumps(body, ensure_ascii=False)
        if len(text) > CALL_BODY_LIMIT:
            cut = len(text) - CALL_BODY_LIMIT
            projection[part] = {
                **section,
                "body": f"{text[:CALL_BODY_LIMIT]}<truncated:{cut} chars>",
            }
    return projection


def _encode(document: dict[str, Any]) -> str:
    return json.dumps(document, ensure_ascii=False, separators=(",", ":")) + "\n"


def _bounded_history(
    writer: EvidenceWriter,
    document: dict[str, Any],
    tail: deque[tuple[int, bytes, dict[str, Any]]],
    matched: int,
) -> str:
    """Find the longest fitting suffix, projecting each candidate at most once."""
    newest: list[dict[str, Any]] = []
    omitted = document["omitted"]
    memo = _HistoryMemo()

    def encode_suffix(count: int) -> str:
        while len(newest) < count:
            offset, line, event = tail.pop()
            projection = writer.sanitized(
                {key: value for key, value in event.items() if key in _FIELDS},
                _history=memo,
            )
            if projection.get("kind") == "api.request":
                projection = _compact_call(projection)
            newest.append(
                {
                    "offset": offset,
                    "bytes": len(line),
                    "sha256": hashlib.sha256(line).hexdigest(),
                    "event": projection,
                }
            )
        omitted["events"] = matched - count
        document["status"] = "partial" if any(omitted.values()) else "complete"
        document["events"] = list(reversed(newest[:count]))
        return _encode(document)

    # Each extra record adds more than the one digit the omission count can
    # lose. The kernel estimate is monotone. Measure the actual JSON each time
    # so UTF-8, escaping and the switch to "complete" are all accounted for.
    budget = budgets_for("events")
    low, high = 1, len(tail)
    # The 4k budget held 11–15 events on the long UI histories in S8-378.
    # This first probe also handles small histories in one encoding.
    count = min(16, high)
    best = None
    while low <= high:
        text = encode_suffix(count)
        if estimate_tokens(text) <= budget:
            best = text
            low = count + 1
        else:
            high = count - 1
        count = (low + high) // 2
    return best if best is not None else encode_suffix(0)


def execution_history(writer: EvidenceWriter, test_id: str, context: dict[str, Any]) -> str:
    """Return valid JSON within the section budget, with explicit omissions.

    The source digest binds a prefix, not the final ledger; byte offsets and line
    hashes locate each projection. Reading the tail bounds failure-path I/O even
    for very large runs. Absence here is never proof that an action did not run.
    """
    checkpoint = writer.ledger_checkpoint()
    binding = writer.sanitized({key: context[key] for key in _IDENTITY})
    expected = writer.sanitized({key: context[key] for key in _DIGESTS if context.get(key)})
    safe_test = writer.sanitized(test_id, limit=500)
    document: dict[str, Any] = {
        "schema": PACK_EVENTS_SCHEMA,
        "binding": binding,
        "source": checkpoint,
        "status": "complete",
        "omitted": {"source_prefix_bytes": 0, "events": 0, "invalid_records": 0},
        "events": [],
    }
    omitted = document["omitted"]
    end = checkpoint["bytes"]
    start = max(0, end - MAX_SOURCE_BYTES)
    try:
        with writer.path.open("rb") as stream:
            stream.seek(start)
            raw = stream.read(end - start)
        if len(raw) != end - start:
            raise ValueError("ledger prefix shortened")
        if start == 0 and hashlib.sha256(raw).hexdigest() != checkpoint["sha256"]:
            raise ValueError("ledger prefix digest mismatch")
    except (OSError, ValueError) as exc:
        document.update(status="unavailable", error=type(exc).__name__)
        return _encode(document)

    if start:
        # The first byte may be in the middle of a record. Skip that record even
        # if it happens to parse; its event envelope was not read from the start.
        cut = raw.find(b"\n") + 1
        if cut == 0:
            cut = len(raw)
        raw, start = raw[cut:], start + cut
        omitted["source_prefix_bytes"] = start
    # Validate the entire source window, including rows that will age out.
    # Only the newest MAX_EVENTS matches can ever reach the output.
    required = {**binding, **expected}
    tail: deque[tuple[int, bytes, dict[str, Any]]] = deque(maxlen=MAX_EVENTS)
    matched = 0
    offset = start
    for line in raw.splitlines(keepends=True):
        source_offset = offset
        offset += len(line)
        try:
            if not line.endswith(b"\n"):
                raise ValueError("unterminated record")
            event = loads_document(line, max_bytes=MAX_SOURCE_BYTES)
            if not isinstance(event, dict) or event.get("v") != "testence/2":
                raise ValueError("unsupported event envelope")
            if not isinstance(event.get("kind"), str):
                raise ValueError("invalid event kind")
        except (ValueError, UnicodeDecodeError, RecursionError):
            omitted["invalid_records"] += 1
            continue
        if (
            event.get("test") != safe_test
            or event.get("kind") not in _KINDS
            or any(event.get(key) != value for key, value in required.items())
        ):
            continue
        matched += 1
        tail.append((source_offset, line, event))
    return _bounded_history(writer, document, tail, matched)
