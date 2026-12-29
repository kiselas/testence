from unittest.mock import Mock

import pytest

from testence.dsl import Actions
from testence.oracle import OracleFailed


@pytest.mark.parametrize(
    ("expected", "actual", "side"),
    [
        (["private"], ["private"], "expected"),
        (None, {}, "expected"),
        (("private",), {}, "expected"),
        ({"field": 1}, ["private"], "actual"),
        ({}, [], "actual"),
        ({}, None, "actual"),
    ],
)
def test_invalid_views_never_emit_success(expected, actual, side):
    writer = Mock()
    ex = Actions(Mock(), writer, "invalid")
    with pytest.raises(TypeError, match=rf"{side}.*mapping.*items") as error:
        ex.verify("rows", expected, actual, claim_id="table", assertion_id="table.rows")
    assert "private" not in str(error.value)
    writer.emit.assert_not_called()


def test_wrapped_rows_preserve_order_types_and_top_level_subset():
    writer = Mock()
    ex = Actions(Mock(), writer, "rows")
    expected = {"items": [{"active": True}, {"active": False}]}
    ex.verify("rows", expected, {**expected, "total": 2})
    assert writer.emit.call_args.kwargs["ok"] is True
    for rows in (expected["items"][::-1], [{"active": 1}, {"active": 0}], []):
        with pytest.raises(OracleFailed):
            ex.verify("rows", expected, {"items": rows})
        assert writer.emit.call_args.kwargs["ok"] is False
