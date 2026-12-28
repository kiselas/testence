"""A suggested API check must never borrow a mock, another item or another attempt."""

import ast
import json

import pytest

from testence import oracle_suggest
from testence.engine import NetRecord
from testence.oracle_suggest import net_digest, render, suggest

BASE = "https://app.test/api/widgets"


def write(*, mocked=False, response='{"id":7,"name":"PRIVATE"}', url=BASE, method="POST"):
    return NetRecord(method, url, 201, 0, 1, '{"name":"PRIVATE"}', response, mocked=mocked)


def read(*, url=BASE + "/7", status=200, method="GET", **flags):
    return NetRecord(method, url, status, 5, 1, **flags)


def digest(*records, bodies=True, **identity):
    row = net_digest(list(records), bodies=bodies)
    assert row is not None
    return {"kind": "net", "test": "test_save", **row, **identity}


def old(*records, **identity):
    result = digest(*records, **identity)
    for mutation in result["mutations"]:
        mutation.pop("mocked")
        mutation.pop("read_match", None)
    return result


def test_a_mocked_201_never_becomes_a_suggested_save_even_with_a_real_get():
    row = digest(write(mocked=True), read())
    assert row["mutations"][0]["mocked"] is True
    result = suggest([row])
    assert not result["candidates"]
    assert "mocked" in render(result) and "save_and_verify_state" not in render(result)


@pytest.mark.parametrize("flag", [None, 0, "false", [], {}])
def test_malformed_mock_flag_is_not_a_real_response(flag):
    row = digest(write(), read())
    row["mutations"][0]["mocked"] = flag
    assert not suggest([row])["candidates"]


def test_mocked_and_real_requests_in_one_attempt_do_not_cancel_each_other():
    row = digest(write(mocked=True), read(), write(), read(), proof_id="A")
    result = suggest([row, {"kind": "network.mocked", "test": "test_save", "proof_id": "A"}])
    (candidate,) = result["candidates"]
    assert candidate["read_source"] == "traffic" and candidate["strength"] == "strong"
    assert "excluded 1" in render(result)
    assert "PRIVATE" not in json.dumps(result)


@pytest.mark.parametrize(
    "other",
    [
        read(mocked=True),
        read(method="HEAD"),
        read(method="OPTIONS"),
        read(status=404),
        read(status=204),
        read(status=None),
        read(failure="aborted"),
        read(url=BASE + "/8"),
        read(url=BASE + "/7?view=preview"),
        read(url=BASE.replace("app.", "other.") + "/7"),
        read(url=BASE.replace("https:", "http:") + "/7"),
    ],
)
def test_a_grouped_route_is_not_an_observation_of_this_entity(other):
    row = digest(write(), other)
    (candidate,) = suggest([row])["candidates"]
    assert candidate["read_source"] == "response id" and candidate["strength"] == "weak"


def test_an_earlier_get_and_one_after_another_mutation_do_not_support_this_save():
    row = digest(read(), write(), write(mocked=True), read())
    (candidate,) = suggest([row])["candidates"]
    assert candidate["read_source"] == "response id"


def test_truncated_mutations_cannot_attach_their_get_to_a_retained_save(monkeypatch):
    monkeypatch.setattr(oracle_suggest, "_MAX_MUTATIONS", 1)
    row = digest(write(), write(), read())
    (mutation,) = row["mutations"]
    assert mutation["reads_after"] == []
    assert suggest([row])["candidates"][0]["strength"] == "weak"


def test_match_survives_group_limit_and_does_not_depend_on_the_last_status():
    others = [read(url=BASE + f"/prefix-{i}") for i in range(35)]
    row = digest(write(), *others, read(), read(status=503))
    assert len(row["reads"]) == 30 and len(row["mutations"][0]["reads_after"]) == 5
    assert suggest([row])["candidates"][0]["read_source"] == "traffic"


def test_an_old_mock_warning_only_excludes_that_proof_and_order_does_not_matter():
    result = suggest(
        [
            old(write(), read(), proof_id="first"),
            old(write(), read(), proof_id="second"),
            {"kind": "network.mocked", "test": "test_save", "proof_id": "first"},
        ]
    )
    (candidate,) = result["candidates"]
    assert candidate["proof_id"] == "second" and candidate["strength"] == "weak"
    assert candidate["read_source"] == "response id"
    assert "legacy" in render(result) and "excluded 1" in render(result)


@pytest.mark.parametrize(("proof", "mock"), [("A", ""), ("", "A"), ("", "")])
def test_incomplete_legacy_scope_is_conservative_for_the_affected_test(proof, mock):
    result = suggest(
        [
            old(write(), proof_id=proof),
            {"kind": "network.mocked", "test": "test_save", "proof_id": mock},
            {**old(write()), "test": "test_other"},
        ]
    )
    (candidate,) = result["candidates"]
    assert candidate["test"] == "test_other"


def test_do_not_collapse_variants_or_retries_and_prefer_a_matching_read_in_each():
    events = [
        digest(write(), write(), read(), variant_id=variant, attempt_id=attempt, proof_id=proof)
        for variant, attempt, proof in [("A", "1", "x"), ("A", "2", "y"), ("B", "1", "z")]
    ]
    result = suggest(events)
    assert [c["proof_id"] for c in result["candidates"]] == ["x", "y", "z"]
    assert all(c["strength"] == "strong" for c in result["candidates"])
    assert "[A 2 y]" in render(result) and "[B 1 z]" in render(result)


def test_an_id_in_an_envelope_is_bound_through_each_key_in_the_generated_python():
    row = digest(
        write(response='{"data":{"item":{"id":"opaque"}},"name":"PRIVATE"}'),
        read(url=BASE + "/opaque"),
    )
    (candidate,) = suggest([row])["candidates"]
    assert candidate["strength"] == "strong"
    assert "opaque" not in json.dumps(row)
    snippet = candidate["snippet"]
    ast.parse(snippet, feature_version=(3, 10))
    assert snippet.count("created['data']['item']['id']") == 2


@pytest.mark.parametrize("segment", ["private%2Fslug", "private%2fslug"])
def test_escaped_response_identifiers_never_reach_the_digest(segment):
    row = digest(write(response='{"id":"private/slug"}'), read(url=BASE + "/" + segment))
    assert "private" not in json.dumps(row)
    assert row["reads"][0]["path"] == "/api/widgets/{id}"
    snippet = suggest([row])["candidates"][0]["snippet"]
    ast.parse(snippet, feature_version=(3, 10))
    assert "quote(str(created['id']), safe='')" in snippet


def test_capture_off_keeps_identifier_masking_but_no_body_shape():
    row = digest(
        write(response='{"id":"opaque","name":"PRIVATE"}'), read(url=BASE + "/opaque"), bodies=False
    )
    (mutation,) = row["mutations"]
    assert not mutation["request_keys"] and not mutation["response_keys"]
    assert "id_path" not in mutation and "opaque" not in json.dumps(row)
    assert row["reads"][0]["path"] == "/api/widgets/{id}"


def test_parent_id_is_not_the_deleted_entity():
    row = digest(write(method="DELETE", url=BASE + "/31/parts/7", response=None))
    (candidate,) = suggest([row])["candidates"]
    snippet = candidate["snippet"]
    ast.parse(snippet, feature_version=(3, 10))
    assert snippet.count("/widgets/{parent_id_1}/parts/{entity_id}") == 2
    assert "ExpectedState.absent" in snippet and "entity_id=entity_id" in snippet


@pytest.mark.parametrize("bodies", [True, False])
def test_nested_creation_cannot_bind_parent_ids_to_the_response(bodies):
    collection = BASE + "/31/parts/42/subparts"
    row = digest(write(url=collection), read(url=collection + "/7"), bodies=bodies)
    (candidate,) = suggest([row])["candidates"]
    snippet = candidate["snippet"]
    ast.parse(snippet, feature_version=(3, 10))
    assert snippet.count("/widgets/{parent_id_1}/parts/{parent_id_2}/subparts") == 2
    if bodies:
        assert "/subparts/{quote(str(created['id']), safe='')}" in snippet
        assert candidate["strength"] == "strong"
    else:
        assert "lambda items: any(" in snippet and "entity_id=" not in snippet
        assert candidate["strength"] == "weak"


def test_repeated_paths_and_bodies_are_processed_once_per_digest(monkeypatch):
    paths, bodies = [], []
    template, parse = oracle_suggest._template, oracle_suggest._json

    def track_path(path, known):
        paths.append(path)
        return template(path, known)

    def track_body(value):
        bodies.append(value)
        return parse(value)

    monkeypatch.setattr(oracle_suggest, "_template", track_path)
    monkeypatch.setattr(oracle_suggest, "_json", track_body)
    save = write()
    row = digest(write(), *(read() for _ in range(100)))
    assert paths == ["/api/widgets", "/api/widgets/7"]
    assert bodies == [save.response_body, save.request_body]
    assert row["reads"] == [{"path": "/api/widgets/{id}", "n": 100, "method": "GET", "status": 200}]
    assert row["mutations"][0]["read_match"] is True
