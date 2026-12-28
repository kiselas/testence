"""S8-344. Isolated endpoint publication probe for the ND-058 guest browser."""

import json
import sys
from pathlib import Path
from time import monotonic, sleep
from unittest.mock import patch


def endpoint(read, poll, *, clock=monotonic, pause=sleep):
    until = clock() + 15
    denied = None
    while clock() < until:
        if poll() is not None:
            raise ValueError("Local Chromium stopped before attach")
        try:
            text = read()
        except FileNotFoundError:
            pass
        except PermissionError as error:
            denied = error
        else:
            number, separator, _ = text.partition("\n")
            if (
                separator
                and number.isascii()
                and number.isdecimal()
                and len(number) <= 5
                and 0 < int(number) < 65536
            ):
                if poll() is not None:
                    raise ValueError("Local Chromium stopped before attach")
                if clock() < until:
                    return f"http://127.0.0.1:{int(number)}"
                break
        pause(min(0.025, max(0, until - clock())))
    raise TimeoutError("Local Chromium debug port unavailable") from denied


def install(config, folder, *, inject=True):
    from stand import banquet_tab

    rows = []

    def observed(profile, process):
        file = profile / "DevToolsActivePort"
        forced = False
        denied = 0
        start = monotonic()

        def read():
            nonlocal forced, denied
            if inject and not forced:
                if not file.is_file():
                    raise FileNotFoundError
                forced = True
                raise PermissionError("controlled contention")
            try:
                return file.read_text(encoding="ascii")
            except PermissionError:
                denied += 1
                raise

        ok = False
        try:
            value = endpoint(read, process.poll)
            ok = True
            return value
        finally:
            rows.append([forced, denied, ok, round((monotonic() - start) * 1000, 3)])

    def close():
        with (folder / "port-ready.json").open("x", encoding="utf-8") as file:
            json.dump(rows, file)

    config.add_cleanup(close)
    hook = patch.object(banquet_tab, "endpoint", observed)
    hook.start()
    config.add_cleanup(hook.stop)


def controls():
    valid = "41235\n/devtools/browser/mock"

    def run(sequence, *, stop=0, slow=False):
        now = 0
        attempts = 0

        def advance(duration):
            nonlocal now
            now += duration

        def read():
            nonlocal attempts
            item = sequence[min(attempts, len(sequence) - 1)]
            attempts += 1
            if slow:
                advance(15)
            if isinstance(item, type):
                raise item
            return item

        try:
            value = endpoint(
                read,
                lambda: 1 if stop and attempts >= stop else None,
                clock=lambda: now,
                pause=advance,
            )
        except TimeoutError as error:
            assert now == 15
            return type(error.__cause__)
        assert value == "http://127.0.0.1:41235"
        return attempts

    assert run([FileNotFoundError, PermissionError, "", "41", valid]) == 5
    assert run([PermissionError]) is PermissionError
    assert run(["4"]) is type(None)
    assert run([valid], slow=True) is type(None)
    assert run(["0\n", "65536\n", "-1\n", "text\n", valid]) == 5
    for sequence, stop, error in (
        ([""], 1, ValueError),
        ([valid], 1, ValueError),
        ([OSError], 0, OSError),
    ):
        try:
            run(sequence, stop=stop)
        except error as exc:
            assert type(exc) is error
        else:
            raise AssertionError("Expected a startup error")
    print("8 endpoint publication controls passed")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    if len(sys.argv) == 1:
        controls()
    else:
        rows = json.loads(Path(sys.argv[1]).read_bytes())
        assert rows and all(
            forced is True and ok is True and 0 < ms < 15000 and type(denied) is int and denied >= 0
            for forced, denied, ok, ms in rows
        )
        print(
            "controlled denials",
            len(rows),
            "OS denials",
            sum(row[1] for row in rows),
            "elapsed ms",
            [row[3] for row in rows],
        )
