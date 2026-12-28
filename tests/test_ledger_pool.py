"""Ordered keys may repeat across attempts. No evidence values may follow them."""

import json

import pytest

from testence.kernels import reference


def _encode(row):
    return json.dumps(row, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()


def _read(lines):
    events = reference.parse_ledger(b"\n".join(lines))
    # Equality alone conflates True with 1 and ignores object member order.
    assert [_encode(e) for e in events] == [_encode(json.loads(line)) for line in lines]
    return events


def _prefix(variant):
    return (
        _encode(
            dict(
                project_id="shop",
                case_id="save",
                variant_id=variant,
                attempt_id=variant + "-attempt",
                run_id="run",
                proof_id="bound",
                parameters={"mode": variant},
                requirements=["visible"],
                issues=[],
                plan={"path": "plan.json"},
                claims=["visible", "stored"],
                plan_digest="plan",
                test_digest="test",
                policy_digest="policy",
            )
        )[:-1]
        + b","
    )


@pytest.mark.parametrize("bound", [True, False])
def test_suffix_order_overrides_and_new_values(bound):
    lines = []
    for variant in ["mobile", "desktop"]:
        prefix = _prefix(variant) if bound else b"{"
        lines.append(prefix + b'"kind":"test.start"}')
        for fields in [
            rb'"proof_id":"one","proof\u005fid":"two","worker":"gw0"',
            rb'"worker":"gw1","proof_id":true',
            rb'"proof_id":"three","status":0',
            rb'"proof\u005fid":1,"worker":{"errors":["missing"]}',
            rb'"proof_id":null,"worker":false',
        ]:
            lines.append(prefix + b'"kind":"note",' + fields + b',"seq":1}')
        lines.append(prefix + b'"kind":"test.end"}')
    events = _read(lines)
    assert events[1]["proof_id"] == "two"
    assert events[2]["proof_id"] is True
    assert events[-2]["proof_id"] is None


def test_reused_keys_do_not_link_mutable_evidence():
    prefix = _prefix("mobile")
    line = prefix + b'"kind":"note","payload":{"items":[{"ok":true}]}}'
    events = _read([prefix + b'"kind":"test.start"}', line, line, line])
    events[2]["payload"]["items"][0].clear()
    events[2]["parameters"].clear()
    events[2]["requirements"].clear()
    events[2]["claims"].clear()
    assert events[1] == events[3] == json.loads(line)


@pytest.mark.parametrize("fields", [1, 31, 32, 33, 127, 128, 129])
@pytest.mark.parametrize("width", [127, 128, 129])
def test_ledger_keeps_all_names_and_types_across_limits(fields, width):
    name = "Я" * width
    other = {f"x{i}": i for i in range(fields - 1)}
    _read([_encode({name: v, **other}) for v in ["a" * 256, "a" * 257, 1, True, 1.0, None]])


def test_common_keys_and_values_stay_correct_across_pool_rotation():
    key = "common-repeated-key"
    lines = [_encode({key: str(i), "seq": i}) for i in range(4200)]
    lines.extend(_encode({f"dynamic-{i}": i}) for i in range(80))
    lines.extend([_encode({key: "last", "seq": 0}), _encode({"dynamic-79": False})])
    events = _read(lines)
    assert next(iter(events[0])) is next(iter(events[1]))
    assert events[-2][key] == "last"
    assert events[-1]["dynamic-79"] is False


@pytest.mark.parametrize("tail", [b'{"item":', b'{"item":true}{}', b'{"item":"\xff"}'])
def test_bad_row_after_repeated_shape_keeps_its_original_diagnostic(tail):
    prefix = _prefix("desktop")
    good = prefix + b'"kind":"note","payload":{"item":1}}'
    corrupt = prefix + b'"kind":"note","payload":' + tail + b"}"
    with pytest.raises(ValueError) as direct:
        json.loads(corrupt)
    with pytest.raises(type(direct.value)) as parsed:
        reference.parse_ledger(
            b"\n".join([prefix + b'"kind":"test.start"}', *([good] * 100), corrupt, good])
        )
    assert str(parsed.value) == str(direct.value)
    if isinstance(direct.value, json.JSONDecodeError):
        assert isinstance(parsed.value, json.JSONDecodeError)
        assert parsed.value.doc == direct.value.doc
    else:
        assert isinstance(direct.value, UnicodeDecodeError)
        assert isinstance(parsed.value, UnicodeDecodeError)
        assert parsed.value.object == direct.value.object
