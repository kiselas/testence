# S8-218 · Fresh checks selected by explicit dependencies

23 December 2026, Windows RU. Testence codex/outcome-scopes based on
5a3b89b. NextDish application 04f436f9, frontend tree da400a5d, tests
0bd52d94 on codex/nextdish-testence-local. One read-only process at a
time, one HTTP worker, no browser or CI runs in the measured interval.

## Decision

Keep full preparation as the default. In Python, opt in with a reviewed
ReadinessScope. Validate the entire inventory before selecting any routes.
All file and environment checks and shared routes belong in common.
A failure there blocks every scenario. Check IDs must form an exact
partition. Reject undeclared, overlapping, unreferenced local probes,
missing and empty mappings, permissive mappings, and fix recipes. A
probe belongs to a scenario only if it is an independent read-only GET.
Run each selected check once per plan, even when the previous plan just
read the same URL. Report every effective dependency in declaration or
mapping order, including common checks. Schema and CLI defaults unchanged.

For NextDish see tests_e2e/testence/READINESS.md and stand/plan_scope.py.
The login page and the reference menu exercise frontend and API on every
plan. All eight environment checks are common. The other 22 HTTP probes
serve named fixtures including upload, demo, chat, menu variants and
two separate loyalty programs. A full batch must cover the entire inventory.
The adapter independently reconstructs the expected report. Scope
receipts bind the reviewed configuration and all pairs of files. Validate
plan digests against live specs and run events. A checksum records file
consistency and cannot attest to freshness of an external service.

## Trials

Plan preparation and receipt writing include the uv command, registry
check and static UI binding checks. Validation of the paired receipts
ran separately. Warm-up 391 took 10.229 s. Chronological order alternated.
Each trial used an unused folder. No network result or login was reused.

| Full | ms | Scoped | ms | Paired reduction |
| --- | ---: | --- | ---: | ---: |
| 392 | 60577.5 | 393 | 7195.9 | 88.12% |
| 395 | 59833.9 | 394 | 7190.6 | 87.98% |
| 396 | 61305.8 | 397 | 7519.4 | 87.73% |
| 399 | 61117.3 | 398 | 7340.1 | 87.99% |
| 400 | 57127.3 | 401 | 6633.0 | 88.39% |

Median 60577.5 → 7195.9 ms. Median of the five reductions 87.99%.
HTTP volume 2136 → 228 per suite, including 178 shared GETs. Environment
checks stayed at 712. In every pair [pairs.py](pairs.py) matched all
940 selected observations, statuses of 158 scenarios in 89 plans,
capabilities, oracle adapters, fixes, plan digests and summaries. All
32 check IDs were covered in each batch. This narrowly measures plan
preparation. It says nothing about total browser replay speed.

A transient outage of another fixture during an unrelated plan can be
missed. Keep full scans for that question. Scope cannot infer a missing
semantic dependency from a valid ID. A new endpoint, changed purpose
or additional tenant must trigger review before adoption.

## Reproduction

Use the exact NextDish test revision above in the disposable ND-058
checkout. Follow LOYALTY.md to set $app and $tv and start the built
stand. Set $fw to the Testence worktree. Run from tests_e2e/testence
with the reviewed credentials script loaded. Point $z to an unused
ignored directory in Testence. Choose unused run numbers together.

```powershell
$env:PYTHONPATH="$pwd;$env:PYTHONPATH"
$ErrorActionPreference='Stop'
$record="$z/pairs218.jsonl"
if(Test-Path $record){throw 'used'}
foreach($i in 0..9) {
    $id=392+$i
    $dir=".local/nd058-$id-readiness"
    if(Test-Path $dir){throw 'used ID'}
    $scoped=($i % 4) -in 1,2
    $flags=@(if($scoped){'--scoped'})
    $t=[Diagnostics.Stopwatch]::StartNew()
    uv run --no-project --python $tv python registry.py --prepare $dir --read-only @flags *> "$z/$id-ready.log"
    $rc=$LASTEXITCODE
    $t.Stop()
    if($rc){throw "registry $id $rc"}
    $report=@(Get-ChildItem -LiteralPath $dir -Filter '*-prepare.json' -File|ForEach-Object {Get-Content $_.FullName -Raw|ConvertFrom-Json})
    if($report.Count -ne 89 -or @($report|Where-Object status -ne 'ready').Count -or @($report.checks|Where-Object ok -ne $true).Count){throw "reports $id"}
    $summary=[ordered]@{id=$id;scoped=$scoped;ms=[Math]::Round($t.Elapsed.TotalMilliseconds,1);plans=$report.Count;cases=$report.scenarios.Count;http=@($report.checks|Where-Object type -eq 'http').Count;env=@($report.checks|Where-Object type -eq 'env').Count}
    $row=$summary|ConvertTo-Json -Compress
    Add-Content -LiteralPath $record -Value $row -Encoding utf8
    $row
}
Get-Date -Format o
uv run --no-project --python $tv python "$fw/docs/audits/2026-12-23/loyalty/pairs.py" "$z/pairs218.jsonl"
```

Local receipts in .local/nd058-392-readiness through 401, timing records
under Testence outputs/s8155-20261221/pairs218.jsonl and compare218.log.
Use a checkout matching the recorded registry. Later additions correctly
invalidate these receipts. Stopped the two isolated servers and the three
ND-058 containers after 401.

## Faults and regressions

The initial focused test run before implementation failed 20 new cases
and passed 29 existing ones. After implementation 49 passed. Added fresh
file and environment removal controls and passed all 51 in 0.78 s.
A real loopback server saw fresh reads on successive preparations with
HTTP workers 1 and 2, recovery after a 503, and no unrelated traffic.
The two-scenario control distinguishes one local blocker from a shared
failure affecting both. Invalid inventories fail before probe dispatch.

NextDish passed 25 new controls, including mixed modes, stale plan,
changed settings or report, missing and unbound checks, and false-ready
verdicts. All 1624 offline checks passed in 12.28 s. Collected 158
browser tests in 9.84 s. See LOYALTY.md harness and collection commands
with suffix 218. Testence receipts in the same outputs directory include
ready218a.log, ready218b.log, ready218c.log, scoped218a.log, harness-218.log,
collect218.log and doc218.log.

## Testence regression

From the worktree root on Windows with TESTENCE_DEBUG_PORT=0, TEMP and
TMP in $z/tmp, and PYTHONUTF8=1, use new basetemp paths each time.

```powershell
uv run --no-sync ruff format --check src tests bench scripts examples docs/audits/2026-12-23/loyalty
uv run --no-sync ruff check --no-fix src tests bench scripts examples docs/audits/2026-12-23/loyalty
uv run --no-sync mypy src scripts
uv run --no-sync pytest -q tests/test_readiness.py tests/test_loopback.py -p no:cacheprovider --basetemp="$z/pytest-ready218d" --tb=short
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/pytest-full218b" --tb=short --durations=12
uv run --no-sync pytest examples -q --testence-headless -p no:cacheprovider --basetemp="$z/pytest-examples218b" --tb=short
```

Initial full218.log had 2518 passed, 4 skipped, 1 warning and one failure
in 1153.93 s. test_no_stdlib_server_is_constructed_in_repository_code
caught tests/test_readiness.py:509. The new local HTTP control constructed
ThreadingHTTPServer directly. Switched it to the project's LoopbackHTTPServer
to avoid reverse DNS during bind. No exception to the guard. All 55 focused
checks passed in 2.12 s. Fresh full218b.log passed 2519, skipped 4 with
one existing PytestWarning about IDs in test_secret_outside_values.py in
1079.85 s. examples218b.log passed 5, skipped 1 in 8.15 s. No speed claim
from comparing those runs. They used different loads and code revisions.
