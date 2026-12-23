import json
from collections import Counter
from pathlib import Path


def read(name):
    result = Counter()
    with (Path("runs") / name / "run.jsonl").open(encoding="utf-8") as src:
        for line in src:
            e = json.loads(line)
            if e["kind"] == "test.end":
                result[e["test"], e["status"]] += 1
    return result


before = read("r-20261223-155752-165ff9")
now = read("r-20261223-161902-57077f")
print(
    "retained",
    sum((before & now).values()),
    "new",
    sum((now - before).values()),
    "missing",
    sum((before - now).values()),
)
print(
    Counter(
        (s.split("::")[0], status) for (s, status), n in (now - before).items() for _ in range(n)
    )
)
assert not before - now and sum(before.values()) == 3161 and sum((now - before).values()) == 21
assert all(status == "passed" for test, status in (now - before))
