"""Preserve late transient, strict, hidden and late-delivery controls per schedule."""

import argparse
from unittest.mock import patch

from pulse import sample
from tail import controls

from testence.engine import playwright_cdp
from testence.engine.playwright_cdp import PlaywrightCdpEngine


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--windows", type=int, choices=(1, 3), required=True)
    args = parser.parse_args()
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    engine.start()
    try:
        page = engine._require_page()
        windows = playwright_cdp._LONG_VISIBILITY_WINDOWS[: args.windows]
        with patch.object(playwright_cdp, "_LONG_VISIBILITY_WINDOWS", windows):
            controls(engine, page)
            assert sample(engine, page, False)
            assert sample(engine, page, False, delay=5250, budget=10000), "missed late 220 ms state"
    finally:
        engine.stop()


if __name__ == "__main__":
    main()
