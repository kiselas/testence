"""Offline pilot for synthetic ND-058 QR checks. No target traffic or stored images."""

import json
import os
import runpy
import shutil
import struct
import subprocess
import sys
import warnings
import zlib
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, contextmanager
from importlib.metadata import version
from pathlib import Path
from statistics import median
from time import perf_counter_ns
from unittest.mock import patch

HEADER = struct.Struct("!III")
REPLY = struct.Struct("!IB")
MAX_LABEL = 4096
MAX_IMAGE = 4 << 20


def require(condition):
    if not condition:
        raise ValueError("Invalid QR exchange")


def serve(path, source, output):
    from PIL import Image

    require(version("zxing-cpp") == "3.2.2" and version("pillow") == "13.0.0")
    matches = runpy.run_path(str(path))["matches"]
    warnings.simplefilter("error", Image.DecompressionBombWarning)
    counter = 0
    while header := source.read(HEADER.size):
        counter += 1
        seq, n, size = HEADER.unpack(header)
        require(counter == seq and 0 < n <= MAX_LABEL and 0 < size <= MAX_IMAGE)
        expected = source.read(n)
        image = source.read(size)
        require(len(expected) == n and len(image) == size)
        result = matches(expected, image)
        require(type(result) is bool)
        output.write(REPLY.pack(seq, int(result)))
        output.flush()


def reply(frame, seq):
    require(len(frame) == REPLY.size)
    number, status = REPLY.unpack(frame)
    require(number == seq and status in (0, 1))
    return bool(status)


@contextmanager
def session(path):
    command = [
        shutil.which("uv"),
        "run",
        "--no-project",
        "--offline",
        "--python",
        sys.executable,
        "--with",
        "zxing-cpp==3.2.2",
        "--with",
        "pillow==13.0.0",
        "python",
        "-I",
        "-B",
        str(Path(__file__).resolve()),
        "--child",
        str(path.resolve()),
    ]
    require(command[0])
    env = {k: v for k, v in os.environ.items() if k.upper() != "PYTHONPATH"}
    with (
        ThreadPoolExecutor(max_workers=1) as pipe,
        subprocess.Popen(
            command,
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        ) as worker,
    ):
        seq = 0
        ready = True

        def exchange(frame):
            worker.stdin.write(frame)
            worker.stdin.flush()
            return worker.stdout.read(REPLY.size)

        def read(label, image):
            nonlocal seq, ready
            require(ready)
            ready = False
            seq += 1
            text = label.encode("ascii")
            require(0 < len(text) <= MAX_LABEL and 0 < len(image) <= MAX_IMAGE)
            frame = HEADER.pack(seq, len(text), len(image)) + text + image
            result = reply(pipe.submit(exchange, frame).result(timeout=30), seq)
            ready = True
            return result

        try:
            yield read
        finally:
            healthy = ready
            ready = False
            try:
                # Do not try to flush a blocked pipe if an exchange timed out.
                if not healthy:
                    if worker.poll() is None:
                        worker.kill()
                    worker.wait()
                    raise ValueError("Incomplete QR exchange")
                worker.stdin.close()
                require(worker.wait(timeout=30) == 0 and not worker.stdout.read(1))
            except BaseException:
                if worker.poll() is None:
                    worker.kill()
                    worker.wait()
                raise


def blank():
    def chunk(tag, data):
        return struct.pack("!I", len(data)) + tag + data + struct.pack("!I", zlib.crc32(tag + data))

    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack("!IIBBBBB", 33, 33, 8, 0, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress((b"\0" + b"\xff" * 33) * 33))
        + chunk(b"IEND", b"")
    )


def controls(path):
    for frame in (b"", b"\1", REPLY.pack(2, 1), REPLY.pack(1, 2)):
        try:
            reply(frame, 1)
        except ValueError:
            continue
        raise AssertionError("Invalid reply accepted")
    with session(path) as read:
        assert not read("a", blank())
    try:
        read("a", blank())
    except ValueError:
        pass
    else:
        raise AssertionError("Use after exit")
    try:
        with session(path) as read:
            read("a", b"invalid")
    except ValueError:
        pass
    else:
        raise AssertionError("Missing decoder treated as a mismatch")
    print("controls: 4 malformed replies, closed session, damaged PNG")


def install(config, folder):
    """Measure paired readers on exactly the same synthetic screen. Keep original verdict."""
    import banquet_invitation
    from stand import invitation_reader

    original = banquet_invitation.valid_qr
    require(original is invitation_reader.valid_qr)
    target = folder / "qr-cost.json"
    require(not target.exists())
    decoder = Path(invitation_reader.__file__).with_name("invitation_qr.py")
    stack = ExitStack()
    read = None
    rows = []

    def paired(label, png):
        nonlocal read
        i = len(rows)
        pair = [0, 0]
        results = [None, None]
        for j in (i % 2, 1 - i % 2):
            start = perf_counter_ns()
            if j == 1 and read is None:
                read = stack.enter_context(session(decoder))
            results[j] = (read if j else original)(label, png)
            pair[j] = perf_counter_ns() - start
        require(type(results[0]) is bool and results[0] is results[1])
        # A stale successful answer must never pass the next request.
        require(read("ND058-invalid-synthetic-label", png) is False)
        rows.append([*pair, results[0]])
        return results[0]

    def close():
        start = perf_counter_ns()
        stack.close()
        stop = perf_counter_ns() - start
        with target.open("x", encoding="utf-8") as file:
            json.dump([rows, stop], file)

    config.add_cleanup(close)
    stack.enter_context(patch.object(banquet_invitation, "valid_qr", paired))


def report(path):
    rows, stop = json.loads(path.read_bytes())
    require(len(rows) == 14 and type(stop) is int and stop > 0)
    for a, b, result in rows:
        require(type(a) is type(b) is int and min(a, b) > 0 and result is True)
    old, new, _ = zip(*rows, strict=True)
    print(
        "screens",
        len(rows),
        "ms",
        "fresh, session incl stop, first, warm median, stop",
        *[round(t / 1e6, 3) for t in (sum(old), sum(new) + stop, new[0], median(new[1:]), stop)],
    )
    print("paired total saving %", round(100 * (1 - (sum(new) + stop) / sum(old)), 2))


def run(suite):
    sys.path.insert(0, str(suite))
    from stand import invitation_reader as reader

    path = suite / "stand/invitation_qr.py"
    samples = []

    def fixture(label, image):
        samples.append((label, image, not samples))
        return len(samples) == 1

    with patch.object(reader, "valid_qr", fixture):
        reader.probe()
    (label, image, _), (other, second, _) = samples
    assert label != other and second == image
    samples.append((label, blank(), False))
    controls(path)
    pairs = []
    for i in range(4):
        pair = [0, 0]
        cases = [samples[k] for k in (0, 1, 0, 2, 0, 2, 1, 0, 0, 1, 2, 0, 2, 0)]
        for j in (i % 2, 1 - i % 2):
            t = perf_counter_ns()
            if j:
                with session(path) as read:
                    for text, png, expected in cases:
                        assert read(text, png) is expected
            else:
                for text, png, expected in cases:
                    assert reader.valid_qr(text, png) is expected
            pair[j] = (perf_counter_ns() - t) / 1e6
        pairs.append(pair)
        print("pair", i, len(cases), "ms", *[round(x, 2) for x in pair])
    print("median per 14 ms", *[round(median(v), 2) for v in zip(*pairs, strict=True)])
    print("paired saving %", round(median(100 * (1 - b / a) for a, b in pairs), 2))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    if sys.argv[1] == "--child":
        serve(Path(sys.argv[2]), sys.stdin.buffer, sys.stdout.buffer)
    elif sys.argv[1] == "--report":
        report(Path(sys.argv[2]))
    else:
        run(Path(sys.argv[1]))
