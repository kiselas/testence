"""Compare native windows in ignored archives, leaving the installed runner intact."""

import subprocess
import sys
import zipfile
from pathlib import Path

REV = "d00bfbc"
ARMS = {"base": (15, 85, 100, 100), "sparse": (15, 185, 100), "merged": (99, 101, 100)}


def extract(root):
    path = root / "original.zip"
    assert not path.exists()
    subprocess.run(
        ["git", "archive", "--format=zip", "--output=" + str(path), REV, "src"], check=True
    )
    with zipfile.ZipFile(path) as archive:
        assert archive.comment.startswith(REV.encode())
        for name, windows in ARMS.items():
            dest = root / name
            dest.mkdir()
            archive.extractall(dest)
            engine = dest / "src/testence/engine/playwright_cdp.py"
            data = engine.read_bytes()
            anchor = b"(15, 85, 100, 100, first_late)"
            assert data.count(anchor) == 1 and sum(windows) == 300
            replacement = (str(windows)[:-1] + ", first_late)").encode()
            if name == "base":
                assert anchor == replacement
            else:
                engine.write_bytes(data.replace(anchor, replacement))


if __name__ == "__main__":
    assert __debug__
    extract(Path(sys.argv[1]).resolve())
