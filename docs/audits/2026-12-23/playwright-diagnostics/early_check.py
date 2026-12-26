"""One real pipe per fixture. A synthetic counter replaces the database, never product evidence."""

import json
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4


def child():
    from stand.banquet_reader import serve

    def query(key, action):
        assert action == "read"
        with Path("orders").open("a", encoding="ascii") as output:
            output.write("read\n")
        return {"counter": int(Path("counter").read_text(encoding="ascii"))}

    serve(uuid4(), query, sys.stdin, sys.stdout)


def probe():
    from early_reader import overlap
    from stand import banquet_reader

    current = banquet_reader.session
    owner = uuid4()
    other = uuid4()
    commands = []
    steps = []
    rows = []
    live = []
    root = Path.cwd()

    @contextmanager
    def transport(key, directory, argv):
        assert key == owner and directory == root and not live
        steps.append("start")
        try:
            with current(key, directory, argv) as read:
                live.append(read)
                try:
                    yield read
                finally:
                    live.pop()
        finally:
            steps.append("closed")

    @contextmanager
    def team(key):
        assert key == owner
        try:
            yield
        finally:
            assert not live

    def command(module, who, action):
        assert (module, who, action) == ("data", owner.hex, "read-session")
        return root, [
            sys.executable,
            "-IB",
            str(Path(__file__).resolve()),
            str(sys.argv[1]),
            "child",
        ]

    def seed(key, action):
        assert key == owner and action == "seed" and len(live) == 1
        steps.append("seed")
        Path("counter").write_text("1", encoding="ascii")
        if fault == "seed":
            raise ArithmeticError
        return [1]

    stand = SimpleNamespace(
        team_session=team, command=command, database=seed, banquet_reader=banquet_reader
    )
    with patch.object(banquet_reader, "session", transport), overlap(stand, rows):
        for fault in (
            "healthy",
            "seed",
            "interrupted",
            "key",
            "argv",
            "duplicate",
            "stale",
            "write",
            "wrong-owner",
            "crash",
        ):
            steps.clear()
            Path("orders").write_text("", encoding="ascii")
            try:
                with stand.team_session(owner):
                    directory, argv = command("data", owner.hex, "read-session")
                    assert stand.database(owner, "seed") == [1]
                    if fault == "interrupted":
                        raise KeyboardInterrupt
                    with banquet_reader.session(
                        other if fault == "key" else owner,
                        directory,
                        argv + ["extra"] if fault == "argv" else argv,
                    ) as read:
                        if fault == "write":
                            read(owner, "seed")
                        elif fault == "wrong-owner":
                            read(other, "read")
                        elif fault == "duplicate":
                            with banquet_reader.session(owner, directory, argv):
                                raise AssertionError("borrowed twice")
                        elif fault == "crash":
                            Path("counter").write_text("invalid", encoding="ascii")
                            read(owner, "read")
                        else:
                            assert read(owner, "read") == {"counter": 1}
                            Path("counter").write_text("2", encoding="ascii")
                            assert read(owner, "read") == {"counter": 2}
                    if fault == "stale":
                        read(owner, "read")
            except (ArithmeticError, KeyboardInterrupt, ValueError, RuntimeError) as error:
                expected = {
                    "seed": ArithmeticError,
                    "interrupted": KeyboardInterrupt,
                    "key": ValueError,
                    "argv": ValueError,
                    "duplicate": ValueError,
                    "stale": RuntimeError,
                    "write": RuntimeError,
                    "wrong-owner": RuntimeError,
                    "crash": RuntimeError,
                }
                assert type(error) is expected.get(fault), fault
            else:
                assert fault == "healthy", fault
            assert not live and steps == ["start", "seed", "closed"], (fault, steps)
            lines = Path("orders").read_text(encoding="ascii").splitlines()
            count = 2 if fault in {"healthy", "stale"} else int(fault == "crash")
            assert lines == ["read"] * count
            commands.append(count)
    assert banquet_reader.session is current
    print(json.dumps({"fixtures": len(commands), "reads": commands, "closed": len(commands)}))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    sys.path.insert(0, str(Path(sys.argv[1]).resolve()))
    if len(sys.argv) > 2:
        child()
    else:
        from contextlib import chdir

        with tempfile.TemporaryDirectory() as folder, chdir(folder):
            probe()
