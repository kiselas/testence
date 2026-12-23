"""Exercise the audit-only fixture observer without a running NextDish instance."""

import json
from contextlib import contextmanager

from fixture_probe import observe, summarize


@contextmanager
def api():
    yield "private-value"


@contextmanager
def vite():
    yield


@contextmanager
def team():
    yield


@contextmanager
def reader():
    yield


def seed():
    return "private-value"


def main():
    functions = dict(api=api, vite=vite, team=team, reader=reader, seed=seed)
    with observe(functions) as events, api(), api(), vite(), team():
        assert seed() == "private-value"
        with reader():
            assert not summarize(events)["complete"]
    proof = summarize(events)
    assert proof["complete"] and len(proof["ms"]) == 11
    assert "private-value" not in json.dumps(proof)
    for i in range(len(events)):
        assert not summarize(events[:i] + events[i + 1 :])["complete"]
        assert not summarize(events[:i] + [events[i]] + events[i:])["complete"]
    assert not summarize([*events[:-1], ("api", "done", 0)])["complete"]
    assert not summarize([*events[2:], *events[:2]])["complete"]
    with observe(functions) as interrupted, api():
        assert not summarize(interrupted)["complete"]
    assert not summarize(interrupted)["complete"]
    print("complete trace and re-registration OK, missing/duplicate/reversed traces rejected")


if __name__ == "__main__":
    main()
