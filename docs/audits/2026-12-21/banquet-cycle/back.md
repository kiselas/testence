# S8-172 to S8-174 · Staff returns, action coverage and missing readiness checks

21 December 2026. Windows 11, Python 3.13.11, Playwright 1.62.0,
Node 22.22.0, headless Chromium, single worker. Testence `e21a91c`.
NextDish application `04f436f9`, branch `codex/nextdish-testence-local`.
CORE-463 at `49b3d13a`, stronger CORE-461 and CORE-462 at `786573bd`.
These are local authoring checks on synthetic transport. They do
not establish live authentication, PostgreSQL, cleanup or assurance.

## S8-172 · Two returns with identical links

NextDish `tests_e2e/testence/test_banquet_template.py` and
`banquet_back.py` bind `banquets.ru.core-463` to 38 required assertions,
31 UI. Before each direct entrance set the saved venue to 0 as in
`frontend/tests/banquets/ux.mjs`. Verify the main-frame response,
title, venue and the visible link. Click «← Банкеты» and require
the right document link, list route, selected venue, list request,
status and 16770 ₽ total. Between returns reopen the row, seat 40
guests, distribute three dishes and fix version 1. Verify the five
commands, completed plan and immutable version independently in the
live case. After the print visit read both states again.

`stand/probe_editor.mjs` now builds the real Vue print route and
preserves the stale selection on direct entry. `stand/probe_back.py`
uses the same actions from template creation and a synthetic snapshot.
Before Vue starts it records the stale selection. Clean, stale after
print, clean took 16.666 s total with build at 1280×844 and 390×844
(`probe463-b.log`). The injected selection fault appeared twice while
the correct row remained visible. Separate controls detected a different
link, duplicate link, skipped direct navigation and absent, duplicate
or incorrect list requests. Restoring the original state is required.
A previous implementation took 15.200 s (`probe463-i.log`) with fewer
controls. Do not compare those whole-run timings as an optimization.

[back.py](back.py) compares independent reads of URL, storage and href
against one synchronous evaluation after the same required UI checks.
The evaluation also requires a single matching link. All reads are fresh.
Run ABBA for clean and stale selections at each width with 16 samples
per batch. The table shows summed seconds. The second benchmark measures
the cost of evaluating all 31 dispatch failures in a trace. Run ABBA with
16 complete matrices per batch at each width. Both experiments exclude
setup, application actions and the initial clean-trace preflight.

| Operation | Series B before / after | Series C before / after | Total reduction |
| --- | ---: | ---: | ---: |
| 256 page reads per side | 0.26877 / 0.12069 | 0.32572 / 0.15124 | 54.26% |
| 128 dispatch matrices per side | 0.90090 / 0.06254 | 0.91059 / 0.06109 | 93.18% |

These short measurements in `back172b.log` and `back172c.log` describe
the local return check and authoring audit only. They are not estimates
for a whole run or for browser execution of each variant.

## S8-173 · Refuse one click or fill at a time

The initial CORE-463 probe passed 31 UI checks, but only 18 of its 31
eligible actions were explicitly required (`back172.log`). Missing
actions were template setup and document inputs (`missing172.log`).
The PlanSpec now requires these in order. Withholding either return
click breaks exactly the corresponding four checks for heading,
document, status and total. Removing its steps or moving them to a
different worker, test or attempt must produce the same result.

[sensitivity.py](sensitivity.py) runs four synthetic journeys twice,
once per width. The reference copies the events, changes a single
dispatch to `not_called`, keeps the step boundaries and re-runs the
action checker. The faster implementation indexes original event
pairs once and hides one eligible pair from the matching bucket.
It checks affected rules against the original windows. Always start
from complete, successful UI bindings and compare exact violated IDs.
The index is specific to dispatch refusal with unchanged boundaries.
Do not use it to simulate arbitrary event edits or approve a run.

| Case | Clicks and fills per width | Initially unbound | Finally unbound |
| --- | ---: | ---: | ---: |
| CORE-460 | 13 | 0 | 0 |
| CORE-461 | 28 | 13 | 0 |
| CORE-462 | 31 | 12 | 0 |
| CORE-463 | 31 | 13 before its first commit | 0 |

At `49b3d13a` the cross-case run (`sensitivity173.log`) found gaps in
CORE-461 and CORE-462. Added 13 and 14 required action entries respectively.
The title input in CORE-462 supports three distinct outcomes. An ordered
subsequence check retained every original action. After removing the
additions the parsed plans matched their originals. Only insertions
appear in both plan diffs. The final regression (`sensitivity173b.log`)
matched all 206 refusal variants and rejected each in at least one
rule. It guards the eligible counts and fails on a new unbound action.
This diagnostic does not test the typed contents of fills, navigation,
selects, native operations, live login or unrecorded actions.

Final validation digests from `$z/<case>-173-validate.json` supersede the
earlier receipts for [isolation](isolation.md) and [dense](dense.md).

| Case | SHA-256 |
| --- | --- |
| first | `317bf153e95aed365087fbcf0d3c99d9dd8d3bfe1475aaa87abd74c346f72466` |
| isolation | `bf05d3b6be4281fb979f9f1d7e721158b21c686ca37fa6f7bde18105414829e2` |
| dense | `b9118b9de876ee5a4e1f05c065c253fbe35cdf06ef604b7de325ce5da0f58bd3` |
| back | `074c773b0385279f7805f3a7dafa0ed2be9f8bbf411dc574d2d21c3292069a10` |

The isolated snapshot suite passed 18 checks in 0.17 s
(`harness-172unit.log`). The harness group passed 977 in 8.05 s
(`harness-172.log`). Collected 144 in 4.79 s (`collect172.log`).
With the updated Vue bundle CORE-460 took 4.031 s (`probe460-172.log`),
CORE-461 caught both transient errors in 4.624, 4.397 and 4.267 s
per pair (`isolation172.log`) and CORE-462 took 7.291 s
(`probe462-172.log`). Run the full sensitivity audit again after any
plan or shared action change.

## S8-174 · Detect missing prerequisites before contacting the stand

At `786573bd`, 75 specifications declared 144 scenarios but the project
mapped only 140 to readiness checks. All four plans in the table passed
validation. Even collection missed the problem. Preparing CORE-460
returned exit 3 with a configuration blocker for a missing scenario
mapping after 40.687 s, of which 40.625 s were checks on the offline
stand (`first-173-prepare.json`). The original loop stopped on this first
failure. The new guard reproduced it in `registry174-red.log` before
writing PLAN.md. No live replay started.

NextDish `80cb1d55` adds login and team-fixture to all four entries in
`testence.json`. In `registry.py`, check every planned scenario before
rendering the matrix. Require a nonempty list of distinct known checks
and preserve both kinds of banquet prerequisites. The 17 cases in
`stand/check_registry_readiness.py` include another profile, another
suite with the same number, the wrong kind and a missing requirement.
The [timing probe](prerequisites.py) repeats each in-memory check 500
times. All 144 took 0.1115 and 0.1139 ms on average in two series.
Removing one of the four mappings took 0.0610–0.0828 ms to detect.
This excludes file I/O and network time. It does not replace preparation.

After checking the read-only local allowlist, prepare each case in
sequence with two concurrent GETs per process. Each ran all 26 checks.
Six environment checks passed and 20 HTTP checks failed. Only login
blocked each individual scenario. The team fixture passed, with no
configuration blocker. All four commands correctly exited 3. Timings
were 22.571, 22.434, 22.463 and 22.563 s respectively for first,
isolation, dense and back. Receipts in `$z` include
`<case>-174-prepare.json`, `prerequisites174.log`, `harness-174.log`
(994 passed in 7.57 s) and `collect174.log` (144 collected in 5.07 s).
Testence should expose a pre-network mapping diagnostic. Keep project
requirements in the project. Preserve all live readiness checks, fixes,
status and per-scenario reasons.

## Reproduction

Use [the environment and variables](author.md) from the NextDish suite.
Allocate new temporary paths on repetition.

```powershell
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$z='D:/Projects/testence-s873/outputs/s8155-20261221'
uv run --no-project --python $tv testence plan validate specs/banquet-back.md --json
uv run --no-project --python $tv python registry.py --write
uv run --no-project --python $tv python registry.py
uv run --no-project --python $tv python -m stand.probe_back
uv run --no-project --python $tv python -c "import runpy,sys;sys.path.append('$audit');runpy.run_path('$audit/back.py',run_name='__main__')" *> "$z/back172b.log"
uv run --no-project --python $tv python -c "import runpy,sys;sys.path.append('$audit');runpy.run_path('$audit/prerequisites.py',run_name='__main__')" *> "$z/prerequisites174.log"
uv run --no-project --python $tv python -c "import runpy,sys;sys.path.append('$audit');runpy.run_path('$audit/isolation.py',run_name='__main__')" *> "$z/isolation172.log"
uv run --no-project --python $tv python -m stand.probe_first
uv run --no-project --python $tv python -m stand.probe_dense
uv run --no-project --python $tv python -c "import runpy,sys;sys.path.append('$audit');runpy.run_path('$audit/sensitivity.py',run_name='__main__')" *> "$z/sensitivity173b.log"
$checks=@(Get-ChildItem -LiteralPath stand -Filter 'check_*.py' -File -Exclude 'check_kitchen.py'|Sort-Object Name|ForEach-Object {"stand/"+$_.Name})
uv run --no-project --python $tv python -m pytest --noconftest -p no:testence -p no:cacheprovider @checks -q --basetemp=.local/tmp/nd058-harness-172 --tb=short *> "$z/harness-172.log"
$q=(Get-Location).Path
. ./stand/local.ps1
Set-Location $q
$env:PYTHONUTF8='1'
$env:TEMP=(Resolve-Path .local/tmp).Path
$env:TMP=$env:TEMP
. ./stand/credentials.ps1 -AppRoot $Root -RunnerPython $tv
$prefix=@("run","--no-project","--python",$tv)
uv @prefix python -m pytest --collect-only -p no:cacheprovider -q --basetemp=.local/tmp/nd058-collect-172 *> "$z/collect172.log"
uv @prefix python -m pytest --noconftest -p no:testence -p no:cacheprovider @checks -q --basetemp=.local/tmp/nd058-harness-174 --tb=short *> "$z/harness-174.log"
uv @prefix python -m pytest --collect-only -p no:cacheprovider -q --basetemp=.local/tmp/nd058-collect-174 *> "$z/collect174.log"
uv @prefix python -c "from stand.readiness_scope import validate; from testence.config import Settings;from pathlib import Path; s=Settings.load(Path.cwd());validate(s.base_url,tuple(s.extra['readiness']['checks']))"
if($LASTEXITCODE){throw 'readiness scope'}
foreach($case in @('first','isolation','dense','back')){
  uv @prefix testence plan prepare "specs/banquet-$case.md" --http-workers 2 --json > "$z/$case-174-prepare.json"
}
```

From Testence, repeat the [format, lint and mypy commands](listeners.md).
The final checks covered 440 files for Ruff and 136 for mypy. PowerShell
parsed `run.ps1` without errors. The documentation run
`uv run --no-sync pytest -q tests/test_documentation.py -p no:cacheprovider --basetemp="$z/pytest-doc174" --tb=short`
passed 14 tests in 0.25 s (`doc174.log`).

## Pending live proof

Docker was unavailable after failed setup 257. Last live run 256 was
unrelated. After CORE-462 use free IDs, check the review and cleanup
on every run and compare the control. Only `paper.route` should
change. Verify fresh recovery.

```powershell
& "$audit/run.ps1" -RunnerPython $tv -RunId nd058-279 -Cases back -Reuse 0 -Reads 1
uv run --no-project --python $tv python -m stand.review_ui runs/nd058-279 specs/banquet-back.md
uv run --no-project --python $app python -m stand.banquet_residue nd058-279 back
& "$audit/run.ps1" -RunnerPython $tv -RunId nd058-280 -Cases back -Reuse 0 -Reads 1 -Control stale-print-venue
uv run --no-project --python $app python -m stand.banquet_residue nd058-280 back
uv run --no-project --python $tv python stand/compare.py runs/nd058-279 runs/nd058-280 --control-delta stale-print-venue
& "$audit/run.ps1" -RunnerPython $tv -RunId nd058-281 -Cases back -Reuse 0 -Reads 1
uv run --no-project --python $app python -m stand.banquet_residue nd058-281 back
```
