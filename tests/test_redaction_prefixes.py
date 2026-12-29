"""Fixed prefixes retain the original Unicode boundaries and exact match span."""

import pytest

from testence.evidence.sanitize import REDACTED, sanitize_text


@pytest.mark.parametrize(
    "token",
    [
        "ghp_" + "Z" * 20,
        "gho_" + "a" * 20,
        "ghu_" + "2" * 20,
        "ghs_" + "b" * 20,
        "ghr_" + "d" * 20,
        "github_pat_" + "Z_" * 10,
        "glpat-" + "2_ab-" * 4,
        "xoxa-" + "A" * 10,
        "xoxb-" + "1" * 10,
        "xoxp-" + "B" * 10,
        "xoxr-" + "2" * 10,
        "xoxs-" + "a-" * 5,
        "sk-" + "a_2-" * 5,
        "AKIA" + "A1" * 8,
        "sk_live_" + "x" * 10,
        "sk_test_" + "y" * 10,
        "rk_live_" + "z" * 10,
        "rk_test_" + "w" * 10,
        "AIza" + "q_2-A" * 7,
        "ya29." + "B_2-" * 5,
        "npm_" + "x" * 36,
        "https://hooks.slack.com/services/" + "T",
        "4111 1111 1111 1111",
        "4111-1111-1111-1111",
        "4111111111111111",
    ],
)
def test_start_boundary_and_later_occurrences(token):
    assert sanitize_text(token) == REDACTED
    for boundary in (" ", "\n", "。", ".", "🙂", "\x00", "\t", "\u0301"):
        assert sanitize_text(boundary + token + "!") == boundary + REDACTED + "!"
    for blocked in ("_", "-", "A", "0", "é", "Ж", "湾", "٢"):
        text = blocked + token + " " + token + "\n" + token
        assert sanitize_text(text) == blocked + token + " " + REDACTED + "\n" + REDACTED


@pytest.mark.parametrize(
    "value",
    [
        "ghp_" + "a" * 19,
        "ghx_" + "a" * 21,
        "github_pat_" + "_" * 19,
        "glpat-" + "a" * 19,
        "xoxb-" + "A" * 9,
        "sk-" + "a" * 19,
        "rk_test_" + "x" * 9,
        "AKIA" + "A" * 15 + "a",
        "AIza" + "a" * 34,
        "ya29X" + "a" * 20,
        "ya29." + "a" * 19,
        "npm_" + "a" * 35,
        "https://hooksXslack.com/services/T",
        "https://hooks.slack.com/services/",
        "4111111111111112",
        "4111111111111111-",
        "4111111111111111Ж",
        "4111111111111111_",
    ],
)
def test_near_matches_keep_diagnostic_text(value):
    assert sanitize_text(value) == value


def test_span_ends_at_the_fixed_length_or_last_allowed_character():
    values = [
        ("AKIA" + "A" * 16, "B"),
        ("AIza" + "1" * 35, "0"),
        ("npm_" + "X" * 36, "Y"),
        ("https://hooks.slack.com/services/" + "a/b-2_C", ".end"),
        ("ghp_" + "Z" * 22, ".end"),
    ]
    text = ", ".join(token + tail for token, tail in values)
    assert sanitize_text(text) == ", ".join(REDACTED + tail for _, tail in values)
