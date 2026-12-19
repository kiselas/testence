# S8-73. Reading several outcomes in one document

Base `4648f3b69467e81883a9445e0303308575abca6f` (0.1.0 plus its release
receipts). Windows 11 build 26300, Ryzen 7 8845HS, Python 3.13.11,
pytest 9.1.1, Playwright 1.62.0 with its Chromium. All local runs were
sequential. The source change is limited to [outcome_snapshot.py](../../../../src/testence/engine/outcome_snapshot.py)
and [playwright_cdp.py](../../../../src/testence/engine/playwright_cdp.py).

## Failure and scope

Separate reads of three outcomes could produce these incorrect decisions.

1. Accept saved when the screen always showed a conflict. The other result
   switched from rejected to error after reading error.
2. Report a conflict when saved changed to error and only one was ever visible.
3. Allow a click when error changed to saved and an old result was always visible.

[The tests](../../../../tests/test_outcome_snapshot.py) change the synthetic
screen after a real browser read. All nine new combinations failed on the
base and pass after the change. The three shapes are a mix of role and test ID,
a test ID within a panel, and test IDs inside an iframe. Only a trusted click
can change the action counter. A rejected precondition must leave it at zero.

The selector markers and all arms now share the same live page or frame
locator. Playwright resolves the common frame prefix and performs visibility
and duplicate detection. No frame handle or earlier result is reused.
The snapshot answers what was visible **at the instant of the query**.
It cannot prove a transient result that appeared between polls. Raw CSS
and explicit positions anywhere in a target chain retain separate reads.
They remain susceptible to transitions between those reads.

All 23 focused cases passed on Playwright 1.49.0 (Python 3.10.19),
1.62.0 and 1.66.1 (Python 3.13.11). Controls include hidden duplicates,
aliasing, replacement and duplication of frames, a nested frame in a real
trace, no observed DOM mutation, and the original deadline. A text search
for the selector name also matched its registration on the base version.
The final test correlates two completed calls by ID with the expected flags.
This additional trace check also fails on the base. The change
does not broaden the optional pre-action signal for six or more test IDs.

## Time per strict three-way read

[Paired results](receipt.json). Four pairs of fresh processes, alternating
which build ran first. Each shape had nine warmups and 120 timed reads per
process, cycling which single result was visible and verifying every answer.
Columns show medians of the four process statistics. Savings use the median
of the four paired percentages. Browser setup, page changes and external
verification were outside the timed interval.

| Shape | p50 before → after, ms | p50 time saved | p95 before → after, ms |
|---|---:|---:|---:|
| Role and test IDs | 5.072 → 3.662 | 26.71% | 7.126 → 5.254 |
| Within a panel | 4.485 → 3.365 | 24.98% | 6.955 → 5.145 |
| Inside an iframe | 9.550 → 4.633 | 52.01% | 11.968 → 6.314 |
| Existing top-level test IDs | 3.336 → 4.092 | −21.04% | 4.986 → 5.920 |

The control got slower in all four independent process pairs. In a separate
check using both implementations in one browser, 600 alternating pairs
on the same page gave 2.3705 and 2.3719 ms p50, 3.3484 and 3.3952 ms p95.
The median paired difference was +0.0178 ms. The cause of the discrepancy
is unresolved. Measure this control again across processes before drawing
conclusions about small changes. No suite-wide speedup is inferred.

## Live controls

The synthetic invoice plan uses `visible`, `items`, `tax`, `total` and
`stored` with the revision suffix, each with a separate `a.*` assertion.
The action changes the UI and the persistence oracle performs a fresh read.

| Run | Result | pytest / assurance exit | Process, s |
|---|---|---|---:|
| invoice-defect-conflict | 4 inconclusive at s11 | 1 / 10 | 6.918 |
| invoice-defect-tax | 4 violated at s15 | 1 / 10 | 14.193 |
| invoice-defect-lost | 4 violated at a.stored.2 | 1 / 10 | 7.104 |
| invoice-controls | 4 verified, 20 writes | 0 / 0 | 8.932 |

The conflict cases block acceptance without attributing a product defect.
The invoice controls exercise the existing top-level path. Coverage of the
new shapes comes from the focused browser tests above.

## Regression

The full Windows suite (`r-20261219-114340-0f7e76`) passed 2,144 cases
in 1,088.46 s. Two link checks lacked Windows privileges, two process checks
were platform-specific and one synthetic test intentionally exposed a
parameter in its ID. Examples (`r-20261219-120149-38175b`) passed five
cases in 6.75 s, with the intentional failure example excluded by default.
Ruff checked 394 files and mypy checked 131. After strengthening the trace
assertion alone, 74 snapshot, timing and documentation tests passed in
3.06 s. All 23 snapshot tests also passed again on 1.49.0 and 1.66.1.

## Reproduce

Run from the candidate checkout with a fresh output directory. The commands
create a separate clean base checkout. Keep identical locked dependencies
for both arms.

```powershell
uv sync --locked --extra dev --extra parallel --extra visual --python 3.13
uv run playwright install chromium
$env:TESTENCE_DEBUG_PORT='0'
$d=(New-Item -ItemType Directory -Path "outputs/s873-$([guid]::NewGuid())").FullName
uv run pytest -q tests/test_outcome_snapshot.py --basetemp="$d/pytest"
git worktree add --detach "$d/base" 4648f3b69467e81883a9445e0303308575abca6f
$base="$d/base"
if ((git -C $base rev-parse HEAD) -ne "4648f3b69467e81883a9445e0303308575abca6f" -or (git -C $base status --porcelain -- src)) {throw 'baseline'}
foreach ($pair in 1..4) {
    $arms=if ($pair%2) {"base","new"} else {"new","base"}
    foreach ($arm in $arms) {
        $env:PYTHONPATH=if ($arm -eq "base") {"$base/src"} else {(Resolve-Path src).Path}
        $path="$d/times-$pair-$arm.json"
        .venv/Scripts/python bench/outcome_scopes.py > $path
        if ($LASTEXITCODE) {throw $path}
        $r=Get-Content $path -Raw | ConvertFrom-Json
        "$pair $arm "+$r.source+" "+(($r.results.psobject.Properties | ForEach-Object {[math]::Round($_.Value.p50_ms,3)}) -join ' ')
    }
}
Remove-Item Env:PYTHONPATH
foreach($mode in "conflict","tax","lost"){
    .venv/Scripts/python bench/outcome_scale.py --out "$d/defect-$mode" --source src --cases 4 --steps 4 --mode $mode --fast-feedback *> "$d/defect-$mode.log"
    if ($LASTEXITCODE) {Get-Content "$d/defect-$mode.log" -Tail 8;throw "defect $mode"}
    "passed $mode"
}
.venv/Scripts/python bench/outcome_scale.py --out "$d/controls" --source src --cases 4 --steps 5 --timeline controls *> "$d/controls.log"
if ($LASTEXITCODE) {Get-Content "$d/controls.log" -Tail 8;throw "controls"}
"passed controls"
```

## Four-worker invoice follow-up (S8-74)

[Paired receipts](invoice.json). We ran 24 fresh pytest processes on the
same host, one at a time. Each process had four workers, eight isolated
variants and 24 revisions per variant. All **4,608** writes and **23,040**
bound checks passed, including a fresh persistence read on every revision.
The compared engines were `4648f3b` and `0b48e70`. No version was published.

| Scope | Strict read p50, ms | Paired p50 saving | Paired p95 saving | Paired total saving | Faster pairs by total |
|---|---:|---:|---:|---:|---:|
| Test IDs | 2.92 → 2.89 | −2.00% | 5.88% | 1.39% | 2/4 |
| Role and test IDs | 5.94 → 3.43 | 42.30% | 45.45% | 1.82% | 3/4 |
| iframe | 10.60 → 4.88 | 53.73% | 54.20% | 3.10% | 4/4 |

Strict reads measure the confirmation after the signal. Total time includes
the pytest process and CI assurance. Within each scope the order was
ABBA BAAB, with A the base. For each adjacent pair the saving is
`100 × (1 − candidate / base)`. Percentages are medians of those savings,
so they can differ in sign from the change between the two column medians.
Both new scopes improved strict p50 in every pair. The existing top-level
path is inconclusive. The last control process took 21.41 s including CI,
compared with 13.47 s for its paired base. Its busiest worker spent 7.92 s
creating pages, including setup, compared with 0.96 s on the base.
We retained this outlier. The underlying cause is unknown.

The initial benchmark wrapper looked for the form on the wrong object.
A second attempt truncated the iframe document at the injected JSON string.
All eight cases timed out at s4, so there was no valid timing comparison.
After correcting the fixture we checked the decoded document. The committed
benchmark substitutes fault values before HTML escaping. Its generated
tests match all 24 measured inputs. For both new scopes the final CLI also
blocked all four variants of each seeded conflict, tax error and lost write,
and verified four healthy variants under injected latency. A conflict at
s11 was inconclusive, a wrong tax at s15 or a lost write at a.stored.2
violated a bound assertion. No failed user action was retried.

To reproduce, use the same environment and base checkout as above.

```powershell
foreach ($scope in "page","frame","mixed") {
    $i=0
    foreach ($arm in "base","new","new","base","new","base","base","new") {
        $i++
        $source=if ($arm -eq "base") {"$base/src"} else {"src"}
        .venv/Scripts/python bench/outcome_scale.py --out "$d/$scope-$i-$arm" --source $source --scope $scope --cases 8 --steps 24 --fast-feedback --timeline observe
        if ($LASTEXITCODE) {throw "$scope $i $arm"}
    }
}
foreach($scope in "frame","mixed"){
    foreach($mode in "conflict","tax","lost"){
        $out="$d/s874-$scope-$mode"
        .venv/Scripts/python bench/outcome_scale.py --out $out --source src --scope $scope --cases 4 --steps 4 --mode $mode --fast-feedback
        if ($LASTEXITCODE) {throw $out}
    }
    $out="$d/s874-$scope-controls"
    .venv/Scripts/python bench/outcome_scale.py --out $out --source src --scope $scope --cases 4 --steps 5 --timeline controls
    if ($LASTEXITCODE) {throw $out}
}
```
