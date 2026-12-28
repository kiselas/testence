"""Windows S8-362. A lab-owned profile with bounded sharing-violation recovery."""

import os
import shutil
import tempfile
from pathlib import Path
from time import monotonic, sleep

BUDGET = 0.250
MAX_ATTEMPTS = 6


class Profile:
    def __init__(self, root, *, prefix, clock=monotonic, pause=sleep):
        if prefix != "nd448-":
            raise ValueError("Unexpected guest prefix")
        self.root = root.resolve(strict=True)
        self.path = Path(tempfile.mkdtemp(prefix=prefix, dir=self.root))
        self.identity = self.path.stat(follow_symlinks=False)
        self.clock = clock
        self.pause = pause
        self.attempts = []
        self.failures = []
        self.removed = False

    def __enter__(self):
        return str(self.path)

    def remove_once(self):
        path = self.path
        if (
            path.parent != self.root
            or path.is_symlink()
            or path.is_junction()
            or path.resolve(strict=True) != path
            or not os.path.samestat(self.identity, path.stat(follow_symlinks=False))
        ):
            raise PermissionError("The original guest directory is no longer at this path")
        shutil.rmtree(path)
        self.removed = True

    def __exit__(self, kind, primary, traceback):
        start = self.clock()
        now = start
        until = start + BUDGET
        while True:
            self.attempts.append(now - start)
            try:
                self.remove_once()
            except OSError as cleanup:
                code = getattr(cleanup, "winerror", None)
                self.failures.append((type(cleanup).__name__, cleanup.errno, code))
                remaining = until - self.clock()
                if code == 32 and remaining > 0 and len(self.attempts) < MAX_ATTEMPTS:
                    self.pause(min(0.050, remaining))
                    now = self.clock()
                    if now < until:
                        continue
                if primary is None:
                    raise
            break
        self.elapsed = self.clock() - start
        if self.failures and primary is not None:
            state = "removed" if self.removed else "pending"
            name, number, code = self.failures[-1]
            primary.add_note(
                f"Guest cleanup {state}: {name} errno={number} winerror={code}, "
                f"attempts={len(self.attempts)}"
            )
        return False
