"""Compare live, ready list reads. Each sample has its own synthetic revision."""

from statistics import median
from time import perf_counter_ns

from testence.engine import Target
from testence.engine.playwright_cdp import PlaywrightCdpEngine


def sample(engine, count, pairs=32):
    target = Target("css", "#list > li")
    engine.evaluate(
        """count => {
            const rows = Array.from({length: count}, (_, i) => {
                const li = document.createElement('li');
                li.textContent = ' row ' + i + ' ';
                return li;
            });
            document.querySelector('#list').replaceChildren(...rows);
        }""",
        count,
    )
    expected = [f"row {i}" for i in range(count)]

    def previous():
        engine.wait_for_count(target, count)
        return engine.read_all_texts(target)

    def candidate():
        return engine.read_texts_at_least(target, count)

    samples = [[], []]
    for pair in range(-2, pairs):
        for which in (0, 1) if pair % 2 == 0 else (1, 0):
            revision = f"sample-{pair}-{which}"
            engine.evaluate(
                "text => { document.querySelector('#list').lastElementChild.textContent = text; }",
                f" {revision} ",
            )
            expected[-1] = revision
            read = (previous, candidate)[which]
            start = perf_counter_ns()
            actual = read()
            ms = (perf_counter_ns() - start) / 1e6
            assert actual == expected, (count, pair, which)
            if pair >= 0:
                samples[which].append(ms)
    before, after = map(median, samples)
    print(
        "rows",
        count,
        "pairs",
        pairs,
        "median_ms",
        round(before, 3),
        round(after, 3),
        "saving_pct",
        round(100 * (before - after) / before, 2),
        "wins",
        sum(a > b for a, b in zip(*samples, strict=True)),
        flush=True,
    )
    print("pairs_ms", [[round(a, 3), round(b, 3)] for a, b in zip(*samples, strict=True)])


def main():
    if not __debug__:
        raise RuntimeError("Enable assertions")
    engine = PlaywrightCdpEngine(headed=False)
    try:
        engine.start()
        engine.goto("data:text/html,%3Cul%20id%3Dlist%3E%3C%2Ful%3E")
        for size in (2, 128, 1000):
            sample(engine, size)
    finally:
        engine.stop()


if __name__ == "__main__":
    main()
