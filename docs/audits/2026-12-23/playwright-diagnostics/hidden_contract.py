"""Pinned pairedcss workload. Keep the untyped archive separate from live receipts."""

from collections import Counter

from testence.assurance import strict_step_edge
from testence.timing_waits import WaitOutcomes, wait_row

ENGINE = "testence.engine.playwright_cdp.PlaywrightCdpEngine"
PREFIX = "banquets.ru.core-"
DIALOG = "css='dialog[open]'"
CONTEXT_CASE = PREFIX + "463"
SAVES = {
    452: (61, 66, 71, 79, 85, 93, 100, 109, 117, 136),
    453: (68, 73, 78, 84, 91, 121),
    455: (78, 83, 88, 94, 101),
    465: (58, 63, 68, 78, 90, 102, 113, 125, 136, 183),
    463: (64, 69, 74),
    458: (57, 62, 67),
    459: (50, 55, 60, 68),
    454: (61, 66, 71),
}
TEXT = {(PREFIX + str(case), f"s{i + 1}") for case, ids in SAVES.items() for i in ids}
HIDDEN = {(PREFIX + str(case), f"s{i}"): DIALOG for case, ids in SAVES.items() for i in ids}
HIDDEN.update(
    {
        (PREFIX + "461", "s64"): DIALOG,
        (PREFIX + "465", "s215"): DIALOG,
        (PREFIX + "462", "s66"): "css='dialog.serving-dialog[open]'",
        (PREFIX + "459", "s80"): DIALOG,
        (PREFIX + "459", "s108"): """css='section[aria-label="Подтверждение отзыва"]'""",
        (PREFIX + "459", "s122"): """css='article.banquet-row:has(h3:text-is("Канапе ND442"))'""",
    }
)
OWNER = (
    "project_id",
    "case_id",
    "variant_id",
    "test",
    "attempt_id",
    "proof_id",
    "worker",
    "plan_digest",
    "test_digest",
    "policy_digest",
    "run",
    "run_id",
)


def owner(row):
    values = tuple(row[k] for k in OWNER)
    assert all(type(v) is str and v.strip() for v in values)
    return values


def operation(start, kind, token):
    op = dict(
        method="expect_hidden",
        producer="testence.dsl.steps.Actions.expect_hidden",
        engine_type=ENGINE,
        dispatch="not_called" if kind == "step.start" else "returned",
    )
    if start["case_id"] == CONTEXT_CASE:
        op["browser_context"] = token
    return op


def verify(events, *, typed):
    """Match both edges, the owning attempt and per-case successful waits."""
    if not __debug__:
        raise RuntimeError("Enable validation")
    tokens = {
        op["browser_context"]
        for e in events
        if (op := e.get("operation"))
        and op.get("method") != "expect_hidden"
        and "browser_context" in op
    }
    (token,) = tokens
    assert type(token) is str and token.strip()
    assert len(TEXT) == 44 and len(HIDDEN) == 50
    seen = set()
    expected: Counter[tuple[str, ...]] = Counter()
    measured = {}
    receipts = {}
    for i, e in enumerate(events):
        kind = e["kind"]
        if kind == "test.waits" and "expect_hidden" in e["by_op"]:
            key = owner(e)
            assert key not in measured
            outcome = WaitOutcomes()
            outcome.observe(e)
            row = wait_row([outcome], complete=True)
            assert row
            parts = row["by_op"]["expect_hidden"]
            n = parts["ok"]["n"]
            assert n > 0 and not parts["failed"]["n"] and not parts["unknown"]["n"]
            measured[key] = n
            if typed:
                probes = row["hidden_probes"]
                assert probes["measured"] == n and probes["unmeasured"] == 0
                receipts[e["case_id"]] = probes
            continue
        if kind not in ("step.start", "step.end"):
            continue
        pos = e["case_id"], e["step"]
        hidden = pos in HIDDEN
        if (e.get("operation") or {}).get("method") == "expect_hidden":
            assert typed and hidden
        if not hidden:
            continue
        if typed:
            assert e["operation"] == operation(e, kind, token)
        else:
            assert "operation" not in e
        assert strict_step_edge(e) and type(e["depth"]) is int and e["depth"] >= 0
        if kind == "step.start":
            assert pos not in seen and e["target"] == HIDDEN[pos]
            assert e["intent"] == f"expect {HIDDEN[pos]} gone"
            end = events[i + 1]
            assert end["kind"] == "step.end" and end["step"] == pos[1]
            assert owner(e) == owner(end) and e["depth"] == end["depth"]
            assert type(e["seq"]) is type(end["seq"]) is int and end["seq"] == e["seq"] + 1
            assert end["status"] == "ok" and type(end["children"]) is int and end["children"] == 0
            if typed:
                assert end.get("fingerprint_status") == "empty" and end.get("fingerprint") is None
                assert type(end["fingerprint_read_us"]) is int and end["fingerprint_read_us"] >= 0
            expected[owner(e)] += 1
            seen.add(pos)
        else:
            assert i and events[i - 1]["kind"] == "step.start" and pos in seen
            assert events[i - 1]["step"] == pos[1] and owner(events[i - 1]) == owner(e)
    assert seen == HIDDEN.keys() and expected == measured
    return token, receipts


def expected_view(baseline):
    """Only for deriving expected labels. Never write these rows or run assurance on them."""
    token, _ = verify(baseline, typed=False)
    return [
        dict(e, operation=operation(e, e["kind"], token))
        if e["kind"] in ("step.start", "step.end") and (e["case_id"], e["step"]) in HIDDEN
        else e
        for e in baseline
    ]
