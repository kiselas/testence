"""Paired cost of 1000 ordinary bound UI assertions, including step evidence."""

import argparse
import json
import statistics
import tempfile
from pathlib import Path

from probe import tick
from strict_collection import ARMS, select

from testence.assurance import ui_steps
from testence.dsl import Actions, StepFailed
from testence.engine import Target
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.evidence import EvidenceWriter

PAGE = """<section aria-label="Orders"><output data-testid="count">4</output>
    <output>48</output></section><section aria-label="Other"><output>4</output></section>"""
SCOPE = Target("role", "region", name="Orders")
FIELDS = (
    Target("testid", "count"),
    Target("role", "status", within=SCOPE),
    Target("css", "section:first-child output"),
    Target("css", "output", within=Target("css", "section:first-child")),
)


def validate(writer, count):
    rows = [json.loads(line) for line in writer.path.read_text(encoding="utf-8").splitlines()]
    steps = ui_steps(rows)
    assert len(steps) == count + 2
    checks = [row for row in rows if row["kind"] == "assertion"]
    assert len(checks) == len(steps)
    result = []
    for i, check in enumerate(checks):
        aid = f"count.{i}"
        step = steps[aid]
        expected = "passed" if i < count else "failed" if i == count else "inconclusive"
        assert check["claim_id"] == "count" and check["assertion_id"] == aid
        assert check["oracle_kind"] == "ui" and check["outcome"] == expected
        assert check["step"] == step["step"] and step["operation"]["method"] == "expect_text"
        field = FIELDS[i % len(FIELDS)] if i < count else FIELDS[2]
        assert check["expected"] == {"target": field.describe(), "text": "4", "exact": True}
        if i < count:
            assert check["actual"] == {"matched": True, "target": field.describe()}
        result.append((aid, step["step"], step["target"], check["outcome"]))
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    engine = PlaywrightCdpEngine(headed=False, debug_port=0, timeout_ms=1000)
    engine.start()
    try:
        page = engine._require_page()
        page.set_content(PAGE)
        for arm in ARMS:
            with select(arm):
                for field in FIELDS:
                    engine.expect_text(field, "4")
        count = 1000
        with tempfile.TemporaryDirectory() as directory:
            writers = {k: EvidenceWriter(Path(directory) / k, worker="") for k in ARMS}
            try:
                actions = {k: Actions(engine, writer, "counter") for k, writer in writers.items()}
                totals = {k: [] for k in ARMS}
                with args.out.open("x", encoding="utf-8") as stream:
                    for i in range(count):
                        order = ARMS[::-1] if bool((i // len(FIELDS)) % 2) != args.reverse else ARMS
                        for arm in order:
                            with select(arm):
                                start = tick()
                                actions[arm].expect_text(
                                    FIELDS[i % len(FIELDS)],
                                    "4",
                                    assertion_id=f"count.{i}",
                                    claim_id="count",
                                )
                                elapsed = tick() - start
                            totals[arm].append(elapsed)
                            print(json.dumps(dict(i=i, arm=arm, ms=elapsed)), file=stream)
                for i, markup in enumerate(
                    (
                        '<output style="display:block;height:20px"><i hidden>4</i></output>',
                        "<output>4</output><output hidden>4</output>",
                    ),
                    count,
                ):
                    page.set_content("<section>" + markup + "</section>")
                    for arm in ARMS:
                        with select(arm):
                            try:
                                actions[arm].expect_text(
                                    FIELDS[2], "4", assertion_id=f"count.{i}", claim_id="count"
                                )
                            except StepFailed as exc:
                                if i == count:
                                    assert isinstance(exc.__cause__, AssertionError)
                                else:
                                    assert "strict mode violation" in str(
                                        exc
                                    ) and "resolved to 2 elements" in str(exc)
                            else:
                                raise AssertionError("missed negative control")
            finally:
                for writer in writers.values():
                    writer.close()
            assert validate(writers["two"], count) == validate(writers["combined"], count)
            for key, ms in totals.items():
                print(
                    key,
                    len(ms),
                    round(sum(ms), 2),
                    round(statistics.median(ms), 2),
                    round(sorted(ms)[949], 2),
                )
            print(
                "paired wins",
                sum(a > b for a, b in zip(totals["two"], totals["combined"], strict=True)),
            )
    finally:
        engine.stop()


if __name__ == "__main__":
    main()
