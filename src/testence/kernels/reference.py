"""Reference (pure-Python) kernel backend — normative semantics.

Everything here is deliberately straightforward: this implementation defines what
"correct" means, so it optimizes for readability over speed. Native backends chase
the speed; the conformance suite keeps them honest.
"""

from __future__ import annotations

import json
import re
from difflib import SequenceMatcher
from typing import Any

from .contracts import KERNEL_ABI

name = "reference"
abi = KERNEL_ABI

#: ``- button "add" [level=2]`` → depth from indent, role, accessible name.
_ARIA_LINE = re.compile(r'^(?P<indent>\s*)-\s*(?P<role>[\w-]+)(?:\s+"(?P<name>[^"]*)")?')

# Weighted by how much *identity* an attribute carries versus how likely it is to
# be the thing that drifted. Renaming a button changes its text and aria-label —
# precisely the attributes a test addresses it by — while tag, role and id hold.
# Weighting the volatile attributes highest would make every rename look like a
# deletion, which is the worst error this scoring can make (corpus item
# ui_change_button_renamed exists to keep that honest).
_FP_WEIGHTS = {
    "testid": 0.30,
    "id": 0.20,
    "ariaLabel": 0.15,
    "role": 0.15,
    "tag": 0.10,
    "text": 0.10,
    "classes": 0.05,
}


_BINDING_KEYS = (
    "project_id",
    "case_id",
    "variant_id",
    "attempt_id",
    "run_id",
    "proof_id",
    "parameters",
    "requirements",
    "issues",
    "plan",
    "claims",
    "plan_digest",
    "test_digest",
    "policy_digest",
)


def _binding_prefix(start: dict[str, Any]) -> tuple[bytes, dict[str, Any], list[str]] | None:
    """Reconstruct the writer's common fields, excluding the boundary-only inventory."""
    binding: dict[str, Any] = {}
    mutable = []
    for key in _BINDING_KEYS:
        value = start.get(key)
        if isinstance(value, (list, dict)):
            items = value.values() if isinstance(value, dict) else value
            if not all(isinstance(item, str) for item in items):
                return None  # Nested metadata would require deep copies.
            mutable.append(key)
        elif not isinstance(value, str):
            return None
        binding[key] = value
    encoded = json.dumps(binding, ensure_ascii=False, separators=(",", ":"))
    # Include the opening quote of the next key so a trailing comma cannot
    # turn into an empty, valid object when we decode just the remaining fields.
    prefix = encoded[:-1].encode("utf-8", "surrogatepass") + b',"'
    return prefix, binding, mutable


def parse_ledger(data: bytes) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    # Each JSON line gets fresh keys, repeated IDs and claims. Reuse only
    # immutable strings, scoped to this call. Never intern arbitrary ledger
    # data in the interpreter or share mutable event fields.
    pool: dict[str, str] = {}
    share = pool.setdefault
    last_claims: list[str] = []
    raw_decode = json.JSONDecoder().raw_decode
    binding = None
    # Match the binding in place. A bound row needs only the suffix, not
    # a copy of the full line followed by another copy without its LF.
    cursor, size = 0, len(data)
    while cursor < size:
        start = cursor
        stop = data.find(b"\n", start)
        if stop < 0:
            stop = size
        cursor = stop + 1
        # Match the entire serialized binding, never just a test or proof ID.
        # A reordered field, new digest or changed parameter takes the full path.
        reuse = binding if binding and data.startswith(binding[0], start, stop) else None
        if reuse:
            record = b'{"' + data[start + len(reuse[0]) : stop]
        else:
            record = data[start:stop]
            if not record or record.isspace():
                continue
        # Writer records start with an object key. Preserve json.loads'
        # encoding detection for BOMs and noncanonical input.
        if record.startswith(b'{"'):
            try:
                text = record.decode("utf-8", "surrogatepass")
                event, end = raw_decode(text)
            except ValueError:
                if not reuse:
                    raise
                # Preserve the original record and column in parser diagnostics.
                event = json.loads(data[start:stop])
                reuse = None
            else:
                # Writer records have no outer whitespace. Never accept a
                # second value or trailing junk after a complete object.
                if end != len(text) and text[end:].strip(" \t\r\n"):
                    event = json.loads(data[start:stop])
                    reuse = None
        else:
            event = json.loads(record)
        if reuse:
            _, shared, mutable = reuse
            complete = shared.copy()
            for key in mutable:
                complete[key] = shared[key].copy()
        else:
            complete = {}
        if isinstance(event, dict) and len(event) <= 128:
            if len(pool) >= 4096:
                pool.clear()
            for k, v in event.items():
                complete[share(k, k) if len(k) <= 128 else k] = (
                    share(v, v) if isinstance(v, str) and len(v) <= 256 else v
                )
            claims = event.get("claims")
            if isinstance(claims, list):
                if claims == last_claims:
                    complete["claims"] = last_claims.copy()
                elif all(isinstance(c, str) for c in claims):
                    last_claims = claims
            event = complete
        elif reuse:
            complete.update(event)
            event = complete
        if isinstance(event, dict):
            if event.get("kind") == "test.start":
                # Bound temporary allocations even for oversized metadata.
                binding = _binding_prefix(event) if stop - start <= 65536 else None
            elif event.get("kind") == "test.end":
                binding = None
        events.append(event)
    return events


def estimate_tokens(text: str) -> int:
    # ~4 bytes per token for mixed Latin/Cyrillic prose and JSON.
    return max(1, len(text.encode("utf-8")) // 4)


def percentiles(values: list[float], pcts: list[float]) -> list[float | None]:
    if not values:
        return [None] * len(pcts)
    ordered = sorted(values)
    out: list[float | None] = []
    for pct in pcts:
        k = (len(ordered) - 1) * pct / 100
        lower = int(k)
        upper = min(lower + 1, len(ordered) - 1)
        frac = k - lower
        out.append(round(ordered[lower] * (1 - frac) + ordered[upper] * frac, 2))
    return out


def _parse_aria(snapshot: str) -> list[tuple[int, str, str]]:
    nodes: list[tuple[int, str, str]] = []
    for line in snapshot.splitlines():
        match = _ARIA_LINE.match(line)
        if not match:
            continue
        depth = len(match.group("indent")) // 2
        nodes.append((depth, match.group("role"), match.group("name") or ""))
    return nodes


def diff_aria(before: str, after: str) -> dict[str, Any]:
    old, new = _parse_aria(before), _parse_aria(after)
    matcher = SequenceMatcher(a=old, b=new, autojunk=False)
    added: list[dict[str, Any]] = []
    removed: list[dict[str, Any]] = []
    same = 0
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            same += i2 - i1
            continue
        for depth, role, node_name in old[i1:i2]:
            removed.append({"depth": depth, "role": role, "name": node_name})
        for depth, role, node_name in new[j1:j2]:
            added.append({"depth": depth, "role": role, "name": node_name})
    # A node present on both sides but at a different position moved rather than
    # appeared: a triage agent should not read reordering as a disappearance.
    removed_keys = {(n["role"], n["name"]) for n in removed}
    added_keys = {(n["role"], n["name"]) for n in added}
    moved_keys = removed_keys & added_keys
    return {
        "added": [n for n in added if (n["role"], n["name"]) not in moved_keys],
        "removed": [n for n in removed if (n["role"], n["name"]) not in moved_keys],
        "moved": len(moved_keys),
        "same": same,
    }


def _text_similarity(a: str, b: str) -> float:
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    return SequenceMatcher(a=a, b=b, autojunk=False).ratio()


def score_candidates(target: dict[str, Any], candidates: list[dict[str, Any]]) -> list[float]:
    scores: list[float] = []
    wanted_testid = target.get("testid")
    # One fixed baseline per ranking. Repeated row labels share only the
    # text comparison, never a candidate's identity or its overall score.
    similarities: dict[str, float] = {}
    for candidate in candidates:
        # A test id is not one signal among many: a human put it there precisely to
        # say "this is the element the test means". If it survived, the element
        # survived — even if the component was rewritten around it (tag, role,
        # text and classes may all differ after a refactor).
        if wanted_testid and candidate.get("testid") == wanted_testid:
            scores.append(1.0)
            continue
        total = 0.0
        weight_sum = 0.0
        for field, weight in _FP_WEIGHTS.items():
            expected, actual = target.get(field), candidate.get(field)
            if expected in (None, "", []) and actual in (None, "", []):
                continue  # field absent on both sides carries no signal
            weight_sum += weight
            if field == "classes":
                left, right = set(expected or []), set(actual or [])
                union = left | right
                total += weight * (len(left & right) / len(union) if union else 0.0)
            elif field == "text":
                label = str(actual or "")
                similarity = similarities.get(label)
                if similarity is None:
                    similarity = _text_similarity(str(expected or ""), label)
                    if len(label) <= 80 and len(similarities) < 256:
                        similarities[label] = similarity
                total += weight * similarity
            elif expected == actual:
                total += weight
        scores.append(round(total / weight_sum, 4) if weight_sum else 0.0)
    return scores
