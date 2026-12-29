# S8-99 and S8-105 · Field values and mixed UI evidence

Local engineering check on 20 December 2026. Base Testence `3f8c9b0`,
branch `codex/outcome-scopes`. Windows 11 build 26300, Python 3.13.11,
pytest 9.1.1, Playwright 1.62.0, local Chromium 151.0.7922.34. One worker,
headless, no hosted run. NextDish `04f436f9` with local tests based on
`fbd269f7` in `codex/nextdish-testence-local`, disposable RU stand.
The reviewed CORE-268 replay and its independent API and SQL reads stay intact.

## Why this changed

In `nd058-130`, CORE-268 checked 21 days, 14 days after saving and 14 days
after reloading. Each point took a visibility check, a value check, a JS read
and a custom assertion. The control could change between these reads.
A single bound `Actions.expect_value` now observes uniqueness, visibility
and the native control value together. An own property returning 14 on a
control showing 21 produced a false pass in the first implementation.
Reading the native getter in Playwright fixes that case. This assumes a
trusted browser realm and intact platform prototypes. Layout visibility
does not establish pixel visibility through overlays. Parent frames must
be inspectable. Unsupported or ambiguous controls cannot pass.

A reviewed `x-testence-ui` value rule requires the exact public string
declared in the PlanSpec. The pytest plugin supplies the plan. The check
refuses a different literal before dispatch. Assertion, wait and fingerprint
text avoid recording the raw value. A declaration, selector, intent,
screenshot or trace can still disclose data. See [field checks](../../../en/ui-quality.md#verify-a-field-after-saving).

The low-level `ui_steps` matcher accepted 12 synthetic triples with an
inconsistent run, attempt ID, variant or plan/test/policy digest in either
the observation or the closing event. This result is scoped to the matcher.
It does not establish that a malformed full run passed every integrity gate.
The matcher now compares project identity too. The 14 combinations each
cover a changed and a missing identity. Legacy triples with the same absent
optional fields are still supported.

## Reproduction

Run from `D:/Projects/testence-s873`. Use a fresh output directory for
each repeat. Full regression and examples were separate, sequential processes.
Logs are under `$z` with the names below. Source in `tests/test_ui_values.py`
covers stale reload, hidden frame, open shadow root, wrong native value,
hidden duplicates, zero, empty and whitespace, transport failures, deadline,
proof identity, plan transitions, declaration mismatch and privacy.

```powershell
$z='D:/Projects/testence-s873/outputs/s899-20261220'
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$env:TESTENCE_DEBUG_PORT='0'
uv run --no-sync pytest -q tests/test_ui_values.py --basetemp=$z/red-temp --tb=short
uv run --no-sync pytest -q tests/test_ui_values.py -k 'proof_identity or wrong_declared or no_implicit or after_reload' --basetemp=$z/identity-temp --tb=short
uv run --no-sync pytest -q tests/test_ui_values.py -k 'script_property or parent_frame or late_answer' --basetemp=$z/spoof-temp --tb=short
uv run --no-sync pytest -q tests/test_ui_values.py tests/test_ui_assertions.py tests/test_ui_transitions.py --basetemp=$z/gate-temp --tb=short
uv run --no-sync ruff format --check src tests bench scripts examples
uv run --no-sync ruff check src tests bench scripts examples
uv run --no-sync mypy src scripts
uv run --no-sync pytest -q --basetemp=$z/unit-temp
uv run --no-sync pytest examples -q --testence-headless --basetemp=$z/examples-temp
```

| Log | Result at that stage | Time |
|---|---|---:|
| red.log | Initial 22 checks failed before implementation | 2.91 s |
| identity.log | Interim matcher missed 12 cases, 3 passed | 2.37 s |
| spoof.log | Interim native value case failed, 3 passed | 2.32 s |
| gate.log | 75 passed after fixes | 29.92 s |
| format.log, lint.log, mypy.log | All exited 0, wall times in gates.txt | 103, 79, 535 ms |
| unit.log | 2,282 passed, 4 skipped, 1 warning from the secret parameter ID test | 1,122.94 s |
| examples.log | 5 passed, 1 skipped | 7.50 s |

The archived local runs retained all 1,566 UI matches. This check reads
existing observations without replaying the browser or issuing new assurance.

```powershell
@'
import json
from collections import defaultdict
from pathlib import Path
from testence.assurance import ui_steps

root = Path("D:/Projects/ai_rest_gid_nd058/tests_e2e/testence/runs")
for n in (122,126,128,130):
    groups=defaultdict(list)
    for line in (root/f"nd058-{n}"/"run.jsonl").read_text(encoding="utf-8").splitlines():
        e=json.loads(line)
        if e.get("proof_id"):
            groups[e["proof_id"]].append(e)
    count=0
    for events in groups.values():
        ids=[e["assertion_id"] for e in events if e["kind"]=="assertion" and e["oracle_kind"]=="ui"]
        if len(ids)!=len(set(ids)) or ui_steps(events).keys()!=set(ids):
            raise ValueError(n)
        count+=len(ids)
    print(n,count)
'@ | uv run --no-sync python -
```

Expected counts are 758, 8, 17 and 783 in order.

## Live form benchmark

NextDish test sources committed as `07fe9636`. From the local suite root
after preparing the stand, with fresh directories and an available login window

```powershell
$q = (Get-Location).Path
$env:TEMP="$q/.local/tmp"
$env:TMP=$env:TEMP
. ./stand/local.ps1
$tv="D:/Projects/testence-s873/.venv/Scripts/python.exe"
Set-Location $q
. ./stand/credentials.ps1 -AppRoot $Root -RunnerPython $tv
$env:TESTENCE_DEBUG_PORT='0'
foreach ($i in 1..3) {
  uv run --no-project --python $tv python -m stand.bench_retention .local/retention-$i
  if ($LASTEXITCODE) {throw "retention $i"}
}
```

Each process used a new owner and one real edit, save and reload of the
coach form. For each of three states, one untimed ABBA warmup and seven
timed ABBA blocks compared the original helper with one bound UI check.
A pass-through observer on Playwright's internal Channel.send ran during
warmup only. It recorded method names without parameters. The 18 original
observations used eight driver sends each and all 18 bound checks used two
each, including fingerprint capture. These counts describe the Python
driver boundary. Browser protocol round trips can differ. The timed path
had no patch. All observations required their expected IDs and oracle kinds,
successful outcomes and bound fingerprints. Independent API and PostgreSQL
reads confirmed the settings. This diagnostic did not count toward coverage.

| Phase | Pairs | Original median ms | Bound median ms | Median paired saving |
|---|---:|---:|---:|---:|
| Initial 21 | 42 | 23.01 | 6.21 | 72.86% |
| Saved 14 | 42 | 21.61 | 6.51 | 71.87% |
| Reloaded 14 | 42 | 19.43 | 5.43 | 72.32% |
| All | 126 | 20.80 | 5.82 | 72.28% |

All 126 pairs were faster. The p95 changed from 29.08 to 8.74 ms.
The median paired difference was 14.90 ms. Per-process paired savings
were 71.91%, 72.32% and 72.38%. Samples on the same form are correlated.
Login, setup, save, reload, database reads and teardown were outside the
timed region. There is no suite-level speed estimate. Local receipts are
`.local/retention-{1,2,3}/{samples,driver}.json` and the respective
`.local/retention-{1,2,3}.log` under the NextDish suite.

The local preflight originally reported 3 failures against the new
signature. It now rejects partial proof IDs and tests both legacy and modern
signatures. All 310 local harness checks passed in 7.54 seconds. CORE-266
`nd058-131` verified 37/37 observations including 14 UI checks. Waiting
for real link expiry took 299.872 s out of 334.47 s. See the
[NextDish notes](../../../ru/nextdish-observations.md) for S8-106 to S8-108.

Next verify the field path with an independently reviewed value rule in a
new application plan. Keep existing reviewed custom assertions intact.
For regression rerun the three-file gate above with a new basetemp.
