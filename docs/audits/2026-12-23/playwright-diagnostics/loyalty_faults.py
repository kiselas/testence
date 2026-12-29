"""Protocol and lifetime faults for a synthetic guest. No credentials or application."""

import io
import sys
import tempfile
import time
from builtins import BaseExceptionGroup
from pathlib import Path

if __name__ == "__main__" and len(sys.argv) > 1:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from loyalty_channel import ACTIONS, Endpoint, Unused, channel, check, decode, encode

PHONE = "+70000000000"


class Sink:
    def __init__(self, fault):
        self.fault = fault

    def write(self, raw):
        key, n, op, data = decode(raw)
        if self.fault == "duplicate" and n == 3:
            return
        if n == 3:
            if self.fault == "hang":
                time.sleep(2)
                Path("late").touch()
            if self.fault == "crash":
                sys.exit(7)
            if self.fault == "foreign":
                key = "0" * 32
            if self.fault == "wrong":
                op = "open"
            if self.fault == "offset":
                n += 1
        if op == "retire" and self.fault in {"bad_close", "both"}:
            n -= 1
        if op == "retire" and self.fault == "false_close":
            data = {"retired": 1}
        if op == "open" and self.fault == "existing":
            data = {"absent": False}
        if op == "open" and self.fault == "late_clock":
            data["ready_at"] = time.perf_counter_ns() + 10**12
        sys.stdout.buffer.write(encode([key, n, op, data]))
        if (self.fault == "duplicate" and n == 2) or (self.fault == "trailing" and op == "retire"):
            sys.stdout.buffer.write(raw)

    def flush(self):
        sys.stdout.buffer.flush()


def child(action, fault):
    if fault == "startup":
        sys.exit(9)
    endpoint = Endpoint(
        sys.stdin.buffer, Sink(fault), action, timed=fault in {"clock", "late_clock"}
    )
    try:
        first = endpoint.readline()
    except Unused:
        return
    check(first == PHONE + "\n")
    endpoint.send({"absent": True})
    while (line := endpoint.readline()) == action + "\n":
        value = int(Path("counter").read_text(encoding="ascii"))
        with Path("queries").open("a", encoding="ascii") as output:
            output.write(str(value))
        endpoint.send({"value": value})
    if line:
        check(line == "retire\n")
        Path("retired").touch()
        endpoint.send({"retired": True})


def rejects(function):
    try:
        function()
    except ValueError:
        return
    raise AssertionError("corruption accepted")


def server_checks():
    owner = "0" * 32
    first = encode([owner, 1, "open", PHONE])
    for n, op, data, key in [
        (1, "read", None, owner),
        (3, "read", None, owner),
        (2, "spend", None, owner),
        (2, "read", None, "a" * 32),
        (2, "retire", False, owner),
        (2, "read", {}, owner),
    ]:
        endpoint = Endpoint(io.BytesIO(first + encode([key, n, op, data])), io.BytesIO(), "read")
        check(endpoint.readline() == PHONE + "\n")
        endpoint.send({"absent": True})
        rejects(endpoint.readline)
    for line in (
        first[:-1],
        encode([owner, True, "open", PHONE]),
        first.replace(b"1,", b"1.0,"),
        encode([owner, 1, "read", {}]).replace(b"{}", b'{"v":1,"v":2}'),
        b"x" * (1024 * 1024) + b"\n",
    ):
        rejects(lambda line=line: decode(line))
    print("server and framing checks", 11, flush=True)


def trial(root, action, fault):
    cmd = [sys.executable, "-IBS", str(Path(__file__).resolve()), "child", action, fault]
    counter = root / "counter"
    counter.write_text("1", encoding="ascii")
    (root / "queries").touch()
    stats = {}
    seen = []
    begin = time.monotonic()
    issue = None
    try:
        with channel(root, cmd, action, stats, timeout=0.65 if fault == "hang" else 6) as start:
            if fault in {"unused", "startup"}:
                raise LookupError("setup")
            read = start(PHONE)
            if fault in {"operator", "both"}:
                raise ArithmeticError
            seen.append(read()["value"])
            counter.write_text("2", encoding="ascii")
            try:
                seen.append(read()["value"])
            except (ValueError, TimeoutError):
                rejects(read)
                raise
        rejects(read)
    except (ValueError, LookupError, ArithmeticError, TimeoutError, BaseExceptionGroup) as exc:
        issue = type(exc).__name__
        if fault == "both":
            assert [type(e) for e in exc.exceptions] == [ArithmeticError, ValueError]
        if fault == "startup":
            assert [type(e) for e in exc.exceptions] == [LookupError, ValueError]
    elapsed = time.monotonic() - begin
    expected = {
        "normal": None,
        "unused": "LookupError",
        "startup": "ExceptionGroup",
        "operator": "ArithmeticError",
        "both": "ExceptionGroup",
        "hang": "TimeoutError",
    }.get(fault, "ValueError")
    print(action, fault, seen, issue, round(elapsed, 3), flush=True)
    assert issue == expected
    opened = fault not in ("unused", "existing", "startup")
    healthy = fault in {"normal", "trailing", "bad_close", "false_close"}
    assert seen == (
        [1, 2] if healthy else [] if not opened or fault in {"operator", "both"} else [1]
    )
    if fault == "hang":
        assert elapsed < 2
    assert (root / "queries").read_text(encoding="ascii") == (
        "" if not opened or fault in {"operator", "both"} else "12"
    )
    assert (root / "retired").exists() == (healthy or fault in {"both", "operator"})
    assert not (root / "late").exists()


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    if len(sys.argv) > 1:
        child(*sys.argv[2:])
    else:
        server_checks()
        with tempfile.TemporaryDirectory() as work:
            for action in ACTIONS:
                for fault in (
                    "normal",
                    "unused",
                    "startup",
                    "operator",
                    "both",
                    "existing",
                    "duplicate",
                    "wrong",
                    "foreign",
                    "offset",
                    "bad_close",
                    "false_close",
                    "trailing",
                    "crash",
                    "hang",
                ):
                    root = Path(work) / (action + "-" + fault)
                    root.mkdir()
                    trial(root, action, fault)
            time.sleep(2.1)
            assert not list(Path(work).rglob("late"))
            print("45 trials without late writes")
