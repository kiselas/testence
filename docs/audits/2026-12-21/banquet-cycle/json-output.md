# S8-164 · Preserve plan data on redirected Windows stdout

Windows 11, Python 3.13.11, Testence `0f961ef` plus the CLI fix and
regression test. NextDish `codex/nextdish-testence-local` at `d94d4564`.
This problem occurs before browser startup. The CLI changes do not
alter the plan, stored artifacts, acceptance rules or browser settings.

## Reproduction and change

Redirecting `testence plan validate specs/banquet-selection.md --json`
with the native cp1251 pipe failed at `src/testence/cli.py:1428`.
The title contains the multiplication sign in 390×844. With a
replacement error handler some streams silently change values instead.
The new helper at the 27 Unicode JSON print sites preserves literal
UTF-8 on UTF-8 streams and uses JSON escapes on legacy streams.
It keeps compact and indented formats separate. It does not reconfigure
stdout, bypass capture, change explicit file encodings or affect plain
text messages.

Before the fix, the new cp1251 strict, cp1252 replace and ASCII strict
tests failed. UTF-8 passed. After the fix all 34 contract tests passed,
including literal backslash escapes, quotes, an emoji and a Cyrillic file
name. The original NextDish command succeeded without a UTF-8 override
and matched the parsed reference exactly. Digest
`sha256:df730773dd37ccb78345d6e5b84020cac161e2779875482ae8afeaa52f87b8e8`.

In six new processes each CLI result was a single UTF-8 decodable JSON
line with the original values and no stderr. The UTF-8 output was 1814
bytes. On the five legacy configurations it was 1958 bytes, a size cost
for portability. The test only covers ASCII-compatible code pages and
UTF-8. It does not claim that a program explicitly requesting UTF-16
will produce UTF-8 bytes.

## Checks

From the Testence worktree use the test environment in [S8-161](author.md).
Local receipts in `outputs/s8155-20261221` include `red164.log`,
`green164.log`, `selection163-utf8-validate.json` (reference),
`selection164-validate.json`, `matrix164.json`, and `full164.log`.
Use new pytest temporary paths for subsequent checks.

The full suite passed 2493 tests in 1159.80 s with 4 skips and
one PytestWarning. Examples passed 5 tests in 7.91 s with 1 skip
(`ex164.log`). Ruff and mypy passed. The previous full run had
2489 passing tests. Timing differences under variable load do not
measure the performance of this change.

```powershell
$z='D:/Projects/testence-s873/outputs/s8155-20261221'
$env:TESTENCE_DEBUG_PORT='0'
uv run --no-sync pytest -q tests/test_contracts.py -k redirected_json --tb=short -p no:cacheprovider --basetemp="$z/red164"
uv run --no-sync pytest -q tests/test_contracts.py --tb=short -p no:cacheprovider --basetemp="$z/green164"
$env:PYTHONUTF8='1'
uv run --no-sync ruff format --check src tests bench scripts examples docs/audits/2026-12-21/banquet-cycle
uv run --no-sync ruff check --no-fix src tests bench scripts examples docs/audits/2026-12-21/banquet-cycle
uv run --no-sync mypy src scripts
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/pytest-full164" --tb=short
uv run --no-sync pytest examples -q --testence-headless -p no:cacheprovider --basetemp="$z/pytest-ex164" --tb=short
```

From NextDish `tests_e2e/testence` with the same `$tv` interpreter,
run the following against the existing UTF-8 reference.

```powershell
@'
import json, os, subprocess, sys
from pathlib import Path
out=Path(sys.argv[1])
expected=json.loads((out/"selection163-utf8-validate.json").read_bytes())
data=[]
for encoding in ['cp1251:strict','cp1251:replace','cp1252:strict','cp1252:replace','ascii:strict','utf-8:strict']:
 result=subprocess.run([sys.executable,'-m','testence.cli','plan','validate','specs/banquet-selection.md','--json'],env={**os.environ,'PYTHONIOENCODING':encoding},capture_output=True,timeout=20)
 if result.returncode or result.stderr: raise RuntimeError(f"CLI failure {encoding} {result.returncode}")
 assert json.loads(result.stdout.decode('utf-8'))==expected
 assert len(result.stdout.splitlines())==1
 assert result.stdout.isascii() != encoding.startswith('utf-8')
 data.append(dict(encoding=encoding,bytes=len(result.stdout),exact=True))
(out/"matrix164.json").write_text(json.dumps(data),encoding='utf-8')
print(data)
'@|& $tv - $z
```
