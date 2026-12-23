"""Add three table assertions to an isolated copy of the diagnostic project."""

import json
from pathlib import Path
from shutil import copyfile

from testence.contracts import load_plan

BASE = Path("stand/launch")
OUT = Path(".local/launch264")
SOURCE = "sha256:234e8dfbb3359689ca61b0faf5a727d5889815a39e2c396006ab017b094ca2a2"
CLAIM = "training-admin.ru.core-336.launch"


def prepare():
    source = BASE / "launch.md"
    if load_plan(source).digest != SOURCE:
        raise ValueError("review the source plan first")
    head, body = source.read_text(encoding="utf-8").split("```testence-planspec")
    plan = json.loads(body.split("```")[0])
    rules = plan["x-testence-ui"]
    for phase in ("before", "draft", "active"):
        rows = [
            ["Анна Соколова", "В процессе", "1 / 3"],
            ["Анна Соколова", "Завершено", "1 / 1"],
        ]
        if phase == "active":
            rows.append(["Анна Соколова", "Не начато", "0 / 1"])
        prefix = f"{CLAIM}.{phase}"
        key = prefix + ".table"
        rules[key] = {
            **rules[prefix + ".total"],
            "check": "expect_table",
            "target": "css='.enrollment-panel table'",
            "columns": [1, 2, 4],
            "rows": rows,
        }
        plan["assertions"].append({"id": key, "claim_id": CLAIM, "oracle": "ui", "required": True})
    test = (BASE / "probe_launch.py").read_text(encoding="utf-8")
    marker = "\n\n\ndef draft("
    if test.count(marker) != 1:
        raise ValueError("review where the new comparison should run")
    call = (
        '\n    ex.expect_table(Target("css", ".enrollment-panel table"), **proof(f"{phase}.table"))'
    )
    OUT.mkdir()
    for name in ("testence.json", "pytest.ini"):
        copyfile(BASE / name, OUT / name)
    (OUT / "probe_launch.py").write_text(test.replace(marker, call + marker), encoding="utf-8")
    content = json.dumps(plan, ensure_ascii=False, indent=2)
    (OUT / "launch.md").write_text(
        head + "```testence-planspec\n" + content + "\n```\n", encoding="utf-8"
    )
    print(load_plan(OUT / "launch.md").digest)


if __name__ == "__main__":
    prepare()
