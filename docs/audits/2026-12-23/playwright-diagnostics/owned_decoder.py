"""Private pipe experiment. Attach the isolated gate before starting uv and its reader."""

import os
import signal
import subprocess
import sys
import time
from contextlib import contextmanager, suppress
from pathlib import Path


def gate():
    # Windows venv redirectors can have a different PID. Report the interpreter.
    ready = Path(sys.argv[1])
    pending = ready.with_suffix(".pending")
    pending.write_text(str(os.getpid()), encoding="ascii")
    pending.replace(ready)
    # Never buffer any following protocol bytes in this process.
    if os.read(0, 1) != b"1":
        return 1
    return subprocess.call(sys.argv[2:])


def release(process, ready, job):
    limit = time.monotonic() + 10
    while time.monotonic() < limit and process.poll() is None:
        try:
            actual = int(ready.read_text(encoding="ascii"))
        except (FileNotFoundError, PermissionError):
            time.sleep(0.01)
            continue
        job.assign(actual)
        if actual != process.pid:
            job.assign(process.pid)
        process.stdin.write(b"1")
        process.stdin.flush()
        return
    raise TimeoutError("Reader gate unavailable")


@contextmanager
def owned(command, env, *, cwd=None):
    from testence._process import _gate_directory, _WindowsJob

    with _gate_directory() as folder:
        ready = folder / "ready"
        options = dict(start_new_session=True)
        if os.name == "nt":
            options = dict(creationflags=subprocess.CREATE_NO_WINDOW)
            command = [
                sys.executable,
                "-I",
                "-S",
                str(Path(__file__).resolve()),
                str(ready),
                *command,
            ]
        with subprocess.Popen(
            command,
            env=env,
            cwd=cwd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            **options,
        ) as process:
            job = None
            try:
                if os.name == "nt":
                    job = _WindowsJob()
                    release(process, ready, job)
                yield process
            finally:
                # Close the job before waiting for a blocked read or closing buffered pipes.
                if job is not None:
                    job.close()
                if os.name != "nt":
                    with suppress(ProcessLookupError):
                        os.killpg(process.pid, signal.SIGKILL)
                if process.poll() is None:
                    process.kill()
                process.wait(timeout=10)
            # Only inspect trailing output on clean exit after all writers have gone.
            if process.stdout.read(1):
                raise ValueError("Unexpected reader output")


if __name__ == "__main__":
    sys.exit(gate())
