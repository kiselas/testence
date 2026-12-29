"""Compare fresh diagnostics on the same Playwright row targets after navigation."""

import argparse
import json
import runpy
from pathlib import Path

from testence.engine import Target
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.evidence import EvidenceWriter

prior = runpy.run_path(str(Path(__file__).resolve().parents[1] / "ND-LAB-08/scoped.py"))
TARGETS = {
    "list": prior["TARGETS"]["list"],
    "record": Target("css", '.record:has(strong:text-is("Wanted")) .status'),
    "report": Target(
        "css", '.report-columns > div:last-child li:has(strong:text-is("#42 · XLSX")) .status-pill'
    ),
}


def markup(key, n):
    if key == "report":

        def row(label, tag):
            return f"<li><div><strong>{label}</strong></div><span class=status-pill id={tag}>Order</span></li>"

        return (
            "<main class=report-columns><div><ul>"
            + row("#42 · XLSX", "wrong")
            + "</ul></div><div><ul>"
            + row("#42 · XLSX old", "other") * n
            + row("#42 · XLSX", "picked")
            + "</ul></div></main>"
        )
    return (
        "<section class=record><strong>Other</strong><h2 class=status>Order</h2></section>" * n
        + "<section class=record><strong>Wanted</strong><h2 class=status id=picked>Order</h2></section>"
    )


def main(root, n, reverse):
    root.mkdir(exist_ok=False)
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    engine.defer_render_probe = True
    try:
        engine.start()
        page = engine.native_page()
        print(page.context.browser.version, flush=True)
        with EvidenceWriter(root, run_id="repeated", worker="", project_id="synthetic") as writer:
            for size in (1000, 100, 1) if reverse else (1, 100, 1000):
                paths = {}
                for name in TARGETS:
                    path = root / f"{size}-{name}.html"
                    path.write_text(
                        "<!doctype html><meta charset=utf-8>" + markup(name, size), encoding="utf-8"
                    )
                    paths[name] = path.as_uri()
                rows = {k: [] for k in TARGETS}
                for i in range(-1, n):
                    keys = list(TARGETS)
                    for key in keys[i % 3 :] + keys[: i % 3]:
                        arms = [None, None]
                        first = (i + reverse) % 2
                        for arm in (first, 1 - first):
                            case = f"{size}-{key}-{i}-{arm}"
                            arms[arm] = prior["trial"](
                                engine, writer, page, paths[key], TARGETS[key], case, 1, arm
                            )
                        assert arms[0][1] == arms[1][1]
                        if i >= 0:
                            rows[key].append([a[0] for a in arms])
                (root / f"{size}.json").write_text(json.dumps(rows, indent=2))
                for name, records in rows.items():
                    for k in ("first", "result", "cycle", "warm", "follow"):
                        prior["report"](f"{size}/{name}/{k}", [[a[k], b[k]] for a, b in records])
        entries = [
            json.loads(line)
            for line in (root / "repeated/run.jsonl").read_text(encoding="utf-8").splitlines()
        ]
        observations = [e for e in entries if e["kind"] == "assertion"]
        assert (
            len(observations)
            == len({e["test"] for e in observations})
            == 3 * len(TARGETS) * (n + 1) * 2
        )
        assert all(
            e["claim_id"] == "order" and e["assertion_id"] == "title" and e["outcome"] == "passed"
            for e in observations
        )
        assert [
            e["fingerprint"]["id"]
            for e in entries
            if e["kind"] == "step.end" and e.get("fingerprint")
        ] == ["picked"] * len(observations)
    finally:
        engine.stop()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("--pairs", type=int, default=12)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    main(args.out.resolve(), args.pairs, args.reverse)
