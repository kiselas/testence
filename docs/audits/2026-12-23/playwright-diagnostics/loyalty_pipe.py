"""Exercise the pinned loyalty guard against a synthetic pipe, without an app or a DB."""

import argparse
import json
import re
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from threading import Event
from unittest.mock import patch


def child(action, fault, numbered):
    # No account data, app imports, network, browser or persistent database.
    if not re.fullmatch(r"\+7000[0-9]{7}\n", sys.stdin.readline()):
        return 2
    if fault == "refused":
        print('{"absent":false}', flush=True)
        return 0
    print('{"absent":true}', flush=True)
    for index in (1, 2):
        command = sys.stdin.readline().rstrip("\n")
        if command == "retire":
            print('{"retired":true}', flush=True)
            return 0
        if command != action:
            return 3
        if index == 2 and fault == "displaced":
            # The previous duplicate replaces this missing response.
            break
        state = int(Path("counter").read_text(encoding="ascii"))
        with Path("queries").open("a", encoding="ascii") as output:
            output.write(str(state))
        row = {"counter": state}
        operation = "other" if fault == "wrong" and index == 2 else action
        payload = json.dumps([index, operation, row] if numbered else row)
        print(payload, flush=True)
        if index == 1 and fault in {"displaced", "extra"}:
            print(payload, flush=True)
    if sys.stdin.readline() != "retire\n":
        return 4
    print('{"retired":true}', flush=True)
    return 0


@contextmanager
def starting(manager):
    # The worker owns entry and exit. Caller keeps all browser-facing work.
    opened = Event()
    release = Event()
    values = []

    def hold():
        try:
            with manager as (_, read):
                values.append(read)
                opened.set()
                if not release.wait(10):
                    raise TimeoutError("caller did not finish")
        finally:
            opened.set()

    with ThreadPoolExecutor(max_workers=1) as pool:
        task = pool.submit(hold)

        def acquire():
            if release.is_set():
                raise RuntimeError("guest already closed")
            if not opened.wait(10):
                raise TimeoutError("guest startup")
            if not values:
                task.result()
                raise RuntimeError("guest did not start")
            return values[0]

        try:
            yield acquire
        finally:
            release.set()
            task.result()


def sample(guard, decode, root, action, fault, numbered):
    counter = root / "counter"
    queries = root / "queries"
    queries.write_text("", encoding="ascii")
    command = [
        sys.executable,
        "-IBS",
        str(Path(__file__).resolve()),
        "child",
        action,
        fault,
        str(int(numbered)),
    ]
    observed = []
    rejected = False
    cleanup_error = False
    refused = False
    with patch.object(guard, "guest_command", return_value=(root, command)) as launch:
        try:
            with starting(
                guard.guest(spend=action == "spend", privacy=action == "privacy")
            ) as acquire:
                # Prepare independent state before waiting for the worker.
                counter.write_text("1", encoding="ascii")
                if fault != "unused":
                    read = acquire()
                    for number in (1, 2):
                        if number == 2:
                            counter.write_text("2", encoding="ascii")
                        reply = read()
                        if numbered:
                            try:
                                # Reuse the production shape/sequence check after JSON parsing.
                                reply = decode(
                                    (json.dumps(reply) + "\n").encode("ascii"), number, action
                                )
                            except RuntimeError as err:
                                assert str(err) == "Missing or mismatched banquet read"
                                rejected = True
                                break
                        observed.append(reply["counter"])
        except RuntimeError as exc:
            if str(exc) == "Expected a new guest":
                refused = True
            elif str(exc) == "Guest retirement failed":
                cleanup_error = True
            else:
                raise
        launch.assert_called_once()
    states = queries.read_text(encoding="ascii")
    print(
        action,
        fault,
        "numbered" if numbered else "bare",
        states or "-",
        observed,
        rejected,
        cleanup_error,
        refused,
    )
    assert states == {"displaced": "1", "unused": "", "refused": ""}.get(fault, "12")
    assert refused == (fault == "refused")
    assert cleanup_error == (fault == "extra")
    assert rejected == (numbered and fault in {"displaced", "extra", "wrong"})
    if rejected:
        assert observed == [1]
    elif fault in {"unused", "refused"}:
        assert not observed
    else:
        assert observed == ([1, 1] if fault in {"displaced", "extra"} else [1, 2])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("suite", type=Path)
    args = parser.parse_args()
    sys.path.append(str(args.suite.resolve(strict=True)))
    import loyalty_guard as guard
    from stand.banquet_reader import decode

    assert Path(guard.__file__).resolve() == args.suite.resolve() / "loyalty_guard.py"
    print("action fault protocol source observed rejected cleanup_error refused")
    with tempfile.TemporaryDirectory() as work:
        for action in ("read", "spend", "privacy"):
            for fault in ("normal", "unused", "refused", "displaced", "extra", "wrong"):
                for numbered in (False, True):
                    sample(guard, decode, Path(work), action, fault, numbered)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Assertions required")
    if len(sys.argv) == 5 and sys.argv[1] == "child":
        raise SystemExit(child(sys.argv[2], sys.argv[3], sys.argv[4] == "1"))
    main()
