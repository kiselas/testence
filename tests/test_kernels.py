"""Kernel conformance suite.

Every registered backend runs these tests. When a native backend appears, it is
added to ``BACKENDS`` and must pass unchanged — that is the whole contract: the
reference implementation defines correctness, native ones only change speed.
"""

from __future__ import annotations

import json

import pytest

from testence import kernels
from testence.kernels import reference
from testence.kernels.contracts import KERNEL_ABI

BACKENDS = [reference]  # + native backend when installed


@pytest.fixture(params=BACKENDS, ids=lambda b: b.name)
def backend(request):
    previous = kernels.use_backend(request.param)
    yield request.param
    kernels.use_backend(previous)


def test_backend_declares_matching_abi(backend):
    assert backend.abi == KERNEL_ABI


def test_parse_ledger_roundtrip(backend):
    data = b"\n".join(
        [
            json.dumps({"v": "testence/1", "kind": "run.start", "seq": 1}).encode(),
            b"",  # blank lines are skipped, not an error
            json.dumps({"v": "testence/1", "kind": "note", "seq": 2, "text": "кир"}).encode(),
        ]
    )
    events = kernels.parse_ledger(data)
    assert [e["seq"] for e in events] == [1, 2]
    assert events[1]["text"] == "кир"


def test_parse_ledger_rejects_malformed(backend):
    with pytest.raises(ValueError):
        kernels.parse_ledger(b'{"v": "testence/1"}\n{not json}')


def test_ledger_keeps_independent_records_across_repeated_claims(backend):
    claims = ["a.visible", "a.visible", "a.stored"]
    rows = [
        {"v": "testence/2", "kind": "note", "claims": claims, "other": {"items": [i]}}
        for i in range(2)
    ]
    rows += [
        {"v": "testence/2", "claims": list(reversed(claims))},
        {"v": "testence/2", "claims": ["a.visible", {"unknown": []}]},
        {"v": "testence/2", "claims": ["a.visible", {"unknown": []}]},
        {"v": "testence/2", "claims": []},
        {"v": "testence/2", "claims": None},
    ]
    data = b"\n".join(json.dumps(row).encode() for row in rows)
    events = kernels.parse_ledger(data)
    assert events == rows
    events[0]["claims"].clear()
    events[0]["other"]["items"].append(42)
    events[3]["claims"][1]["unknown"].append("x")
    assert events[1] == rows[1] and events[4] == rows[4]


def test_ledger_parses_each_complete_record_separately(backend):
    first = b'{"v":"testence/2","text":"ok"}'
    other = '{"v":"testence/2","text":"Я"}'.encode("utf-8-sig")
    assert kernels.parse_ledger(first + b"\r\n" + other) == [json.loads(first), json.loads(other)]
    for corrupt in (first + b"," + first, first + b"\n" + first[:-1], first + b'\n{"text":"\xff"}'):
        with pytest.raises(ValueError):
            kernels.parse_ledger(corrupt)


def _binding():
    return dict(
        project_id="shop",
        case_id="save",
        variant_id="mobile",
        attempt_id="one",
        run_id="run",
        proof_id="bound",
        parameters={"filter": 'a,"quoted"\nЯ'},
        requirements=[],
        issues=[],
        plan={"path": "plans/path-with-a-long-name.json"},
        claims=["visible", "stored"],
        plan_digest="plan",
        test_digest="test",
        policy_digest="policy",
    )


def _record(doc):
    return json.dumps(doc, ensure_ascii=False, separators=(",", ":")).encode()


@pytest.mark.parametrize("separator", [b"\n", b"\r\n", b"\n\n \t\r\n"])
@pytest.mark.parametrize("last", [b"", b"\n", b"\r\n"])
def test_ledger_ranges_are_local_to_each_attempt(backend, separator, last):
    a = _binding()
    b = dict(a, variant_id="desktop", proof_id="other", parameters={"mode": "compact"})
    items = [
        dict(a, kind="test.start"),
        dict(a, kind="step.start", intent="A\r\nB\u2028C🍲"),
        dict(a, kind="note", extra=["before", {"value": "\\n"}]),
        dict(a, kind="test.end"),
        dict(b, kind="test.start"),
        dict(b, kind="assertion", actual={"nested": [1, 2]}),
        dict(a, kind="note", text="unrelated binding"),
        dict(b, kind="test.end"),
    ]
    lines = list(map(_record, items))
    lines[2] = b"\xef\xbb\xbf" + lines[2]
    lines[6] = b"  " + lines[6] + b"\t"
    events = kernels.parse_ledger(b"\n\t\n" + separator.join(lines) + last)
    assert list(map(_record, events)) == list(map(_record, items))
    events[5]["parameters"].clear()
    assert events[4] == items[4] and events[7] == items[7]


@pytest.mark.parametrize("tail", [b"", b"\n", b"\r\n", b"\n{}\n"])
@pytest.mark.parametrize(
    "suffix", [b'"', b'"key":}', b'"key":"\xff"}', b'"key":0}{}', b'"key":1}\x00']
)
def test_late_bad_record_reports_original_line_not_sliced_suffix(backend, tail, suffix):
    binding = _binding()
    before = [_record(dict(binding, kind="test.start"))]
    before.extend([_record(dict(binding, kind="note", text="🍲" * 1024))] * 4)
    corrupt = _record(binding)[:-1] + b"," + suffix
    with pytest.raises((json.JSONDecodeError, UnicodeDecodeError)) as direct:
        json.loads(corrupt + (b"\r" if tail.startswith(b"\r") else b""))
    with pytest.raises(type(direct.value)) as actual:
        kernels.parse_ledger(b"\n".join(before + [corrupt]) + tail)
    assert str(actual.value) == str(direct.value)
    if isinstance(direct.value, json.JSONDecodeError):
        assert actual.value.doc == direct.value.doc
    else:
        assert actual.value.object == direct.value.object


@pytest.mark.parametrize("length", [65535, 65536, 65537])
def test_reference_binding_limit_is_measured_per_record(monkeypatch, length):
    binding = _binding()
    start = _record(dict(binding, kind="test.start", padding=""))
    start = start[:-2] + b"a" * (length - len(start)) + start[-2:]
    body = _record(dict(binding, kind="note"))
    seen = []
    original = reference._binding_prefix

    def observe(event):
        seen.append(event["proof_id"])
        return original(event)

    monkeypatch.setattr(reference, "_binding_prefix", observe)
    rows = reference.parse_ledger(b"\n" * 256 + start + b"\n" + body)
    assert rows == [json.loads(start), json.loads(body)]
    assert seen == (["bound"] if length <= 65536 else [])


def test_reference_reuses_only_immutable_binding_data():
    prefix = _binding()
    rows = [
        dict(prefix, kind="test.start", assertions=[{"id": "a"}]),
        dict(prefix, kind="note", extra={"items": []}),
        dict(prefix, kind="note", extra={"items": []}),
        dict(prefix, kind="test.end"),
    ]
    events = reference.parse_ledger(b"\n".join(map(_record, rows)))
    assert events == rows
    assert events[0]["plan"]["path"] is events[1]["plan"]["path"]
    for key in ("parameters", "requirements", "issues", "plan", "claims"):
        assert len({id(e[key]) for e in events}) == len(rows)
        events[1][key].clear()
    events[2]["extra"]["items"].append(42)
    assert events[0] == rows[0] and events[3] == rows[3]
    assert events[1]["extra"] == {"items": []}


def test_binding_drift_and_duplicate_fields_preserve_wire_values(backend):
    prefix = _binding()
    start = _record(dict(prefix, kind="test.start"))
    body = _record(dict(prefix, kind="note", text="Привет"))
    lines = [
        start,
        body,
        _record(dict(prefix, kind="note", plan_digest="changed")),
        _record(dict(prefix, kind="note", parameters={"filter": "other"})),
        _record(dict(reversed(list(dict(prefix, kind="note").items())))),
        body[:-1] + b',"proof_id":"different","claims":[{"key":1}]}',
        body[:-1] + b',"claims":[],"claims":["overridden"]}',
        _record(dict(prefix, kind="note", **{f"k{k}": k for k in range(150)})),
        b"\xef\xbb\xbf" + body,
        body,
        _record(dict(prefix, kind="test.end")),
        _record(dict(prefix, kind="test.start", variant_id="other")),
        body,
    ]
    actual = kernels.parse_ledger(b"\r\n \t\n".join(lines))
    assert [_record(row) for row in actual] == [_record(json.loads(line)) for line in lines]


@pytest.mark.parametrize(
    "nested", [{"requirements": [{"ids": ["nested"]}]}, {"parameters": {"data": [1]}}]
)
def test_nested_metadata_keeps_its_own_containers(backend, nested):
    binding = {**_binding(), **nested}
    rows = [_record(dict(binding, kind=kind)) for kind in ("test.start", "note", "note")]
    events = kernels.parse_ledger(b"\n".join(rows))
    if "requirements" in nested:
        events[1]["requirements"][0]["ids"].clear()
    else:
        events[1]["parameters"]["data"].clear()
    assert events[0] == json.loads(rows[0]) and events[2] == json.loads(rows[2])


@pytest.mark.parametrize("tail", [b"}", b'"key":}', b'"open":', b'"key":1}{}', b'"x":"\xff"}'])
def test_bad_suffix_preserves_the_original_error_position(backend, tail):
    binding = _binding()
    start = _record(dict(binding, kind="test.start"))
    corrupt = _record(binding)[:-1] + b"," + tail
    with pytest.raises((json.JSONDecodeError, UnicodeDecodeError)) as direct:
        json.loads(corrupt)
    with pytest.raises(type(direct.value)) as from_ledger:
        kernels.parse_ledger(start + b"\n" + corrupt + b"\n")
    assert str(from_ledger.value) == str(direct.value)


def test_truncated_and_damaged_binding_rows_match_the_json_decoder(backend):
    binding = _binding()
    start = _record(dict(binding, kind="test.start")) + b"\n"
    row = _record(dict(binding, kind="assertion", expected={"items": [True, 1, None]}))
    for i in range(len(row)):
        for sample in (row[:i], row[:i] + b"!" + row[i + 1 :]):
            if not sample.strip():
                continue
            try:
                decoded = json.loads(sample)
            except ValueError as exc:
                with pytest.raises(type(exc)):
                    kernels.parse_ledger(start + sample + b"\n")
            else:
                assert _record(kernels.parse_ledger(start + sample + b"\n")[1]) == _record(decoded)


def test_reference_does_not_carry_binding_to_another_ledger():
    prefix = _binding()
    body = _record(dict(prefix, kind="note"))
    left = reference.parse_ledger(_record(dict(prefix, kind="test.start")) + b"\n" + body)
    right = reference.parse_ledger(body)
    assert left[1] == right[0]
    assert left[1]["plan"]["path"] is not right[0]["plan"]["path"]


@pytest.mark.parametrize("bound", [True, False])
@pytest.mark.parametrize(
    "tail", ["", " ", "\r", "\t \r", "\u00a0", "\v", "\x00", "  true", "{}", " 食"]
)
def test_complete_object_must_consume_all_non_json_whitespace(backend, bound, tail):
    base = _binding()
    start = _record(dict(base, kind="test.start")) + b"\n" if bound else b""
    row = _record(dict(base, kind="note", text="Тест")) + tail.encode()
    try:
        expected = json.loads(row)
    except json.JSONDecodeError as direct:
        with pytest.raises(json.JSONDecodeError) as parsed:
            kernels.parse_ledger(start + row + b"\n")
        assert str(parsed.value) == str(direct)
    else:
        assert _record(kernels.parse_ledger(start + row + b"\n")[-1]) == _record(expected)


def test_reference_pool_does_not_change_records_on_turnover():
    rows = [
        {"v": "testence/2", "id": str(i), "text": "test-" + str(i % 11), "claims": ["c.1", "c.2"]}
        for i in range(4300)
    ]
    data = b"\n".join(json.dumps(row).encode() for row in rows)
    events = reference.parse_ledger(data)
    assert events == rows
    assert events[0]["claims"] is not events[1]["claims"]
    assert events[0]["claims"][0] is events[1]["claims"][0]
    assert events[0]["text"] is events[11]["text"]


def test_estimate_tokens_monotonic_and_positive(backend):
    assert kernels.estimate_tokens("") >= 1
    assert kernels.estimate_tokens("word " * 100) > kernels.estimate_tokens("word")


def test_percentiles_semantics(backend):
    assert kernels.percentiles([], [50, 95]) == [None, None]
    assert kernels.percentiles([10.0], [50]) == [10.0]
    assert kernels.percentiles([100.0, 200.0, 300.0], [50]) == [200.0]
    p50, p95 = kernels.percentiles([1.0, 2.0, 3.0, 4.0], [50, 95])
    assert p50 < p95


def test_diff_aria_detects_added_and_removed(backend):
    before = '- button "save"\n- textbox "name"'
    after = '- button "save"\n- textbox "name"\n- alert "error"'
    diff = kernels.diff_aria(before, after)
    assert diff["added"] == [{"depth": 0, "role": "alert", "name": "error"}]
    assert diff["removed"] == []
    assert diff["same"] == 2


def test_diff_aria_identical_is_empty(backend):
    snapshot = '- button "a"\n  - text "b"'
    diff = kernels.diff_aria(snapshot, snapshot)
    assert diff["added"] == [] and diff["removed"] == []
    assert diff["same"] == 2


def test_diff_aria_reorder_is_moved_not_disappeared(backend):
    """A triage agent must not read reordering as an element vanishing —
    'gone' means real_bug, 'moved' does not."""
    before = '- button "a"\n- button "b"\n- button "c"'
    after = '- button "c"\n- button "a"\n- button "b"'
    diff = kernels.diff_aria(before, after)
    assert diff["removed"] == []
    assert diff["added"] == []
    assert diff["moved"] >= 1


def test_score_candidates_ranks_exact_match_first(backend):
    target = {
        "tag": "button",
        "role": "button",
        "ariaLabel": "save",
        "testid": "save-btn",
        "text": "Save",
        "id": "save",
        "classes": ["btn"],
    }
    candidates = [
        {
            "tag": "div",
            "role": None,
            "ariaLabel": None,
            "testid": None,
            "text": "unrelated",
            "id": "x",
            "classes": ["card"],
        },
        dict(target),
        {
            "tag": "button",
            "role": "button",
            "ariaLabel": "save",
            "testid": None,
            "text": "Save",
            "id": "save2",
            "classes": ["btn"],
        },
    ]
    scores = kernels.score_candidates(target, candidates)
    assert scores[1] == max(scores)
    assert scores[1] > scores[2] > scores[0]
    assert all(0.0 <= s <= 1.0 for s in scores)


def test_score_candidates_empty_list(backend):
    assert kernels.score_candidates({"tag": "button"}, []) == []


def test_active_backend_reported(backend):
    info = kernels.active_backend()
    assert info == {"name": backend.name, "abi": backend.abi}


def test_kernels_are_pure(backend):
    """Same input twice → identical output (no hidden state between calls)."""
    before, after = '- button "a"', '- button "b"'
    assert kernels.diff_aria(before, after) == kernels.diff_aria(before, after)
    target = {"tag": "button", "text": "x"}
    cands = [{"tag": "button", "text": "y"}]
    assert kernels.score_candidates(target, cands) == kernels.score_candidates(target, cands)
