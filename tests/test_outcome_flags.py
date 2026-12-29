"""The isolated selector emits an ordered subset of duplicate and visibility flags."""

from itertools import combinations, product
from unittest.mock import Mock

import pytest

from testence.engine import outcome_snapshot as snapshot


def test_all_short_sequences_match_the_declaration_language():
    # Build the reference from ordered subsets of the four possible arms,
    # independent of the decoder's token parsing and index arithmetic.
    arms = ("d0", "v0", "d1", "v1")
    legal = {
        ",".join(seq): (
            [i for i in (0, 1) if f"v{i}" in seq],
            next((i for i in (0, 1) if f"d{i}" in seq), None),
        )
        for length in range(5)
        for seq in combinations(arms, length)
    }
    assert len(legal) == 16
    for length in range(6):
        for words in product(arms, repeat=length):
            raw = ",".join(words)
            if raw in legal:
                assert snapshot._decode(raw, 2) == legal[raw]
            else:
                with pytest.raises(AssertionError, match="invalid outcome snapshot"):
                    snapshot._decode(raw, 2)


@pytest.mark.parametrize(
    "raw,size,expected,first_duplicate",
    [
        ("", 0, [], None),
        ("", 8, [], None),
        ("d0", 1, [], 0),
        ("v9,d10,v10,d101,v119", 120, [9, 10, 119], 10),
        ("d0,v0,d1,v1,d2,v2", 3, [0, 1, 2], 0),
        ("v1,d10,d11,v12,v1000", 1001, [1, 12, 1000], 10),
        ("v1000000", 1000001, [1000000], None),
    ],
)
def test_complete_numeric_positions_including_hidden_twins(raw, size, expected, first_duplicate):
    assert snapshot._decode(raw, size) == (expected, first_duplicate)


BAD = [
    False,
    0,
    b"",
    ",",
    "v",
    "v+1",
    "v-0",
    "v01",
    "v０",
    "d١",
    "v1_0",
    "v 1",
    "v1 ",
    "v1\n",
    "v1\x00",
    "v1.0",
    "D1",
    "vv0",
    "d0,v0,",
    ",v0",
    "v0,,v1",
    "v10,d9",
    "v0,d10,d10",
    "v0,v10,d10",
    "d0,v1,d2,v20",
    "v0,x1",
]


@pytest.mark.parametrize("bad", BAD)
def test_bad_flags_never_become_an_empty_snapshot_or_a_partial_result(bad):
    with pytest.raises(AssertionError, match="invalid outcome snapshot"):
        snapshot._decode(bad, 20)


@pytest.mark.parametrize("raw", [None, ""])
def test_wake_requires_a_signal_and_confirmation_requires_a_string(raw):
    locator = Mock()
    locator.get_attribute.return_value = raw
    wake = snapshot.Wake(locator, flags="v0")
    with pytest.raises(AssertionError, match="missing outcome signal"):
        wake.read(50)
    assert wake.flags == raw
    if raw is None:
        with pytest.raises(AssertionError, match="missing outcome snapshot"):
            snapshot._decode(raw, 2)
    else:
        assert snapshot._decode(raw, 2) == ([], None)


@pytest.mark.parametrize(
    "raw,reason",
    [
        ("d2,v2,d10", "outcome 'opt2' is ambiguous"),
        ("v1,d10,v10", "outcome 'opt10' is ambiguous"),
        ("v2,v10", "conflicting outcomes visible at first observation"),
        ("v2,v10,v10", "invalid outcome snapshot"),
    ],
)
def test_wake_checks_all_tokens_before_classifying_conflicts(raw, reason):
    wake = snapshot.Wake(Mock(), flags=raw)
    with pytest.raises(AssertionError, match=reason):
        wake.check([f"opt{i}" for i in range(11)])


def test_excessive_index_is_rejected_before_integer_conversion():
    with pytest.raises(AssertionError, match="invalid outcome snapshot"):
        snapshot._decode("v0,d" + "9" * 5000, 20)
