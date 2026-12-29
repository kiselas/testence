"""Report data preserves both the HTML parser boundary and the original JSON."""

import json

import pytest

from testence.report.html import _script_json


@pytest.mark.parametrize(
    "text,expected",
    [
        ("<", r"\u003c"),
        (">", r"\u003e"),
        ("&", r"\u0026"),
        ("\u2028", r"\u2028"),
        ("\u2029", r"\u2029"),
        ("<>&\u2028\u2029", r"\u003c\u003e\u0026\u2028\u2029"),
        ("</ScRiPt>", r"\u003c/ScRiPt\u003e"),
        ("<!--", r"\u003c!--"),
        ("&amp;", r"\u0026amp;"),
        ("\\<", r"\\\u003c"),
        (r"\u003c", r"\\u003c"),
        ("__EVENTS____RUN_ID__", "__EVENTS____RUN_ID__"),
        ("Καφέ • Счёт 🍲", "Καφέ • Счёт 🍲"),
    ],
)
def test_literal_html_escapes(text, expected):
    encoded = _script_json(text)
    assert encoded == '"' + expected + '"'
    assert json.loads(encoded) == text


@pytest.mark.parametrize("leading", ["", "a", "Ё", "漢字", "🍲"])
@pytest.mark.parametrize("count", [1, 1024])
def test_multilingual_event_payload_matches_the_wire_format(leading, count):
    dangerous = "</script><!--<&>\u2028\u2029"
    marker = leading + dangerous
    payload = [
        {
            "kind": "note",
            "seq": 42,
            "text": marker * count,
            "context": {marker: ['quoted "', r"\u2028", None, False, 0.5]},
        },
        {"kind": "ledger.damage", "detail": leading + " & " + "x" * count + marker},
    ]
    reference = json.dumps(payload, ensure_ascii=False).translate(
        {
            ord("<"): r"\u003c",
            ord(">"): r"\u003e",
            ord("&"): r"\u0026",
            0x2028: r"\u2028",
            0x2029: r"\u2029",
        }
    )
    encoded = _script_json(payload)
    assert encoded.encode("utf-8") == reference.encode("utf-8")
    assert set("<>&\u2028\u2029").isdisjoint(encoded)
    assert json.loads(encoded) == payload


def test_each_escape_is_independent_of_order():
    from testence.report.html import _SCRIPT_ESCAPES

    keys = dict(_SCRIPT_ESCAPES)
    assert len(keys) == len(_SCRIPT_ESCAPES) == 5
    assert set(keys) == set("<>&\u2028\u2029")
    for literal, escape in _SCRIPT_ESCAPES:
        assert set(keys).isdisjoint(escape)
        assert json.loads('"' + escape + '"') == literal
