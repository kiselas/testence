# Email masking at a DOM text boundary

Local NextDish replay `nd058-164`, app `04f436f9`, tests `3f101e0a`,
Testence `8b56ad9`. Windows 11 build 26300, Python 3.13.11, pytest 9.1.1,
Playwright 1.62.0, Chromium 151.0.7922.34 headless. Only synthetic accounts.

The project opted into `evidence.redact.pii = ["email"]`. In CORE-256,
`training-admin.ru.core-256.member`, a disabled membership selector included
an ASCII email immediately after a Cyrillic label. At event 1134
`fingerprint.text` contained the address in both `nd058-134` and `nd058-164`.
A search of 392 local files for the synthetic staff prefix in the latter run
found one file, `run.jsonl`. No such match was found in `nd058-154`.
A clean replay alone is insufficient to guard this rendering-dependent case.

Before `5c78d25`, the negative lookbehind treated Unicode letters as
part of the local address even though the body accepted only ASCII.
The left boundary now uses exactly the local part character class.
No rule changes when email masking is off. This recognizes the existing
ASCII subset only. An internationalized mailbox, arbitrary image data,
or a previously shared raw ledger is outside the scope of the fix.
Keep old artifacts private. Existing logs were left intact.

## Regression controls

On `codex/outcome-scopes`, use fresh temporary paths. Run the first command
with the tests from `5c78d25` against the previous sanitizer. Run subsequent
checks on the fixed tree. Test data include Cyrillic, Chinese, Japanese,
Arabic, accented Latin, an emoji, a bare address, adjacent addresses and
a legacy ARIA attachment exported through Allure.

```powershell
$z='D:/Projects/testence-s873/outputs/s8118-field-20261220'
$env:TESTENCE_DEBUG_PORT='0'
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
uv run --no-sync pytest -q tests/test_redaction_policy.py tests/test_evidence_leaks.py --basetemp="$z/pytest-mail-before" --tb=short *> "$z/mail-before.log"
uv run --no-sync pytest -q tests/test_redaction_policy.py tests/test_evidence_leaks.py --basetemp="$z/pytest-mail-after" --tb=short *> "$z/mail-after.log"
uv run --no-sync ruff format --check src tests bench scripts examples
uv run --no-sync ruff check src tests bench scripts examples
uv run --no-sync mypy src scripts
uv run --no-sync pytest -q --basetemp="$z/pytest-mail-full" *> "$z/mail-full.log"
uv run --no-sync pytest examples -q --testence-headless --basetemp="$z/pytest-mail-examples" *> "$z/mail-examples.log"
```

Before the fix, seven failures and 57 passes in 7.54 s. Afterwards,
64 passes in 6.16 s. Formatting and lint passed across 409 files.
Mypy passed across 135 files.

The full run against the fixed code finished in 1,148.14 s with 2,353
passes, four skips, one warning and one failure. The local link check
in `tests/test_documentation.py` encountered three references to this
file while it was still being written. After saving the report, all 14
documentation tests passed separately in 0.25 s. The full suite was
not repeated after the documentation change. Examples had five passes
and one skip in 7.95 s.

```powershell
uv run --no-sync pytest -q tests/test_documentation.py -p no:cacheprovider --basetemp="$z/pytest-mail-doc-final" --tb=short *> "$z/mail-doc-final.log"
```

## Browser check

See NextDish `tests_e2e/testence/UI_REVIEW.md` at `92e51ce2` for the
commands and environment. With the new sanitizer `nd058-165` verified
CORE-256 in 6.33 s. Event 163 retained the masked label. The synthetic
address was absent. All 49 sources, outcomes and expectations matched
the corresponding case from `nd058-164`. This was a targeted check.
The full 125-case run used the earlier sanitizer.

Verify the relevant event without printing field contents from the two
local logs. Run inside the NextDish suite with its `$tv` interpreter.

```powershell
@'
from pathlib import Path
import json
from testence.evidence import REDACTED
from stand.compare import read, expectations
paths = [Path(f"runs/nd058-{n}") for n in (164,165)]
result = expectations(*(read(p) for p in paths))
assert result["same_proof"] == 49 and not result["changes"]
for path, seq, masked in zip(paths,(1134,163),(False, True),strict=True):
    with (path / "run.jsonl").open(encoding="utf-8") as stream:
        row = next(e for line in stream if (e := json.loads(line))["seq"] == seq)
    assert row["case_id"] == "training-admin.ru.core-256"
    assert row["operation"]["method"] == "expect_disabled"
    text = row["fingerprint"]["text"]
    assert (REDACTED in text) == masked
    assert ("nd058-staff-" in text) != masked and ("@" in text) != masked
'@ | uv run --no-project --python $tv python -
```
