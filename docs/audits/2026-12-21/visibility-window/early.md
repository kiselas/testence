# S8-145 · First text read and end-to-end assertion budget

Base `8900c8e`, Windows 11 build 26300, CPython 3.13.11, Playwright
1.62.0, local Chromium 151.0.7922.34. Serial fresh processes with port 0.
Keep the schedule. Fix the deadline.

## Failed deadline control

The previous implementation started the text deadline after constructing
the filtered locator. This can include a pending render probe. The public
wait timer already included this work. The original implementation
allowed a full 250 ms budget after 125 ms of setup and accepted a match
even after setup alone had used 250 or 251 ms. All six filter controls
failed in `red145.log` with and without tracing. Five additional exploratory
failures concerned the proposed 95 ms schedule. They were not product
defects. The associated exploratory focused suites passed 106 and 108
tests in 14.08 s and 14.18 s respectively.

Start the deadline before compiling the matcher, resolving the target
and applying the filter. Deduct elapsed time again before confirming
rendered text. Reuse the same remaining-budget calculation as visibility,
rounding up to the nearest millisecond, preserving unlimited waits and
never dispatching zero on exhaustion. The final unrounded deadline
still governs a successful reply. There is one public wait observation.
A result at the deadline succeeds, a reply 1 ms late fails. The final
focused suite passed 105 tests in 17.33 s, including ten new deadline
cases and all original schedule checks. No change to strictness, exact
matching, rendered-text confirmation or error propagation.

## Why the first windows stay at 15 and 85 ms

[early.py](early.py) uses the [same list and CPU instrumentation](cost.md).
The baseline and each candidate share the public check and a 1500 ms
deadline. The only experimental variable in a pair is the schedule
for the initial text match. The rendered-text read stays independent.
The measured interval includes both. Require the exact final text and
label in the intended row after every successful check. These probes
address ready and delayed successes. See the [long timeout controls](cost.md)
for distinct workloads. Each second process reverses size and arm order.

* A/B rotated three arms through three blocks, each with 12 delays
  including three ready cases. C/D tested 15 positions with different
  delays, four ready positions and an additional 50-row list.
* E/F and G/H used the C/D positions in four blocks, two arms. I/J used
  four new seeded sets of six early and five later delays plus four ready
  positions, reversed between processes. The maximum clock uncertainty
  across all runs was 2.15 ms.
* Host savings below are computed from summed wall time for all
  observations at each size, including time until the page changes.
  Positive values are faster. Compare only within the same pair.
  Per-size sample counts are per arm over the two runs.

| Runs | First 300 ms of probe budgets | Samples | 1 row | 50 rows | 1000 rows |
| --- | --- | ---: | ---: | ---: | ---: |
| Baseline | 15, 85, 100, 100 | | | | |
| A/B | 95, 105, 100 | 72 | 1.25% | — | 3.88% |
| A/B | 65, 135, 100 | 72 | −2.78% | — | 1.92% |
| C/D | 95, 105, 100 | 90 | −2.01% | −1.40% | 4.97% |
| C/D | 65, 135, 100 | 90 | −4.09% | −4.23% | 4.85% |
| E/F | 50, 50, 100, 100 | 120 | 1.00% | 0.31% | 0.01% |
| G/H | 75, 25, 100, 100 | 120 | −1.96% | −0.12% | 0.34% |
| I/J | 75, 25, 100, 100 | 120 | 0.00% | 0.93% | −1.40% |

The costly first search was real. At 1000 rows C/D ready reads fell
from 72 to 48 over 24 checks. The 95 ms proposal saved 31.51% there.
E/F saved 721.97 ms on 32 ready checks but lost 722.95 ms on 48 arrivals
under 100 ms. I/J saved 31.30% when ready yet the p95 detection lag
over the whole large-list mix rose from 153.35 to 205.60 ms. Do not
change all callers to optimize the ready subset. Keep the smaller
positive results for future context-specific work. The next experiment
should isolate the cost of the row selector itself.

## Verification

The full suite passed 2424 in 1104.41 s. Two link permission tests and
two process semantics tests skipped on Windows. The parameter ID control
raised its expected pytest warning. Headless examples passed 5 in 6.93 s,
skipping the opt-in failure demo. The assertion benchmark rejected hidden
text and duplicates on both paths. Actions text p50/p95 was 8.27/18.92 ms,
delayed text 43.97/52.30 ms. The SPA benchmark measured Actions fill at
8.11/19.60 ms and the mutation response at 35.42 ms. Ruff passed on 427
files including the next selector experiment, mypy on 136 source files
and 14 documentation checks passed in 0.40 s.

## Reproduction

Run in the Testence worktree with new output names. The committed probe
replays the rejected windows against the original production schedule.
During exploration C/D and G–J ran the respective 95 and 75 ms candidates
in the engine. A/B were before the deadline fix. The committed tool
uses the final deadline in both arms. The historical red check used
`-k "text_filter_time or slow_first_match"` before the engine change.
Reproduce the six defect controls alone with the command below and
the final test module against `8900c8e`, then switch to the new engine.

```powershell
$z='D:/Projects/testence-s873/outputs/s8143-20261221'
New-Item -ItemType Directory -Force "$z/tmp" | Out-Null
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-21/visibility-window'
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/red145" tests/test_text_wait_budget.py -k text_filter_time --tb=short *> "$z/red145.log"
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/green145final" tests/test_state_deadline.py tests/test_text_wait_budget.py tests/test_playwright_wait.py --tb=short *> "$z/green145final.log"
uv run --no-sync python "$d/early.py" "$z/early-a.jsonl" *> "$z/early-a.log"
uv run --no-sync python "$d/early.py" "$z/early-b.jsonl" --reverse *> "$z/early-b.log"
uv run --no-sync python "$d/early.py" "$z/early-c.jsonl" --holdout *> "$z/early-c.log"
uv run --no-sync python "$d/early.py" "$z/early-d.jsonl" --reverse --holdout *> "$z/early-d.log"
uv run --no-sync python "$d/early.py" "$z/early-e.jsonl" --holdout --pair balanced *> "$z/early-e.log"
uv run --no-sync python "$d/early.py" "$z/early-f.jsonl" --reverse --holdout --pair balanced *> "$z/early-f.log"
uv run --no-sync python "$d/early.py" "$z/early-g.jsonl" --holdout --pair shifted *> "$z/early-g.log"
uv run --no-sync python "$d/early.py" "$z/early-h.jsonl" --reverse --holdout --pair shifted *> "$z/early-h.log"
uv run --no-sync python "$d/early.py" "$z/early-i.jsonl" --holdout --pair shifted --jitter *> "$z/early-i.log"
uv run --no-sync python "$d/early.py" "$z/early-j.jsonl" --reverse --holdout --pair shifted --jitter *> "$z/early-j.log"
uv run --no-sync python docs/audits/2026-12-21/visibility-window/early_summary.py "$z" *> "$z/summary145.log"
uv run --no-sync python bench/assertion_latency.py *> "$z/assertion.log"
uv run --no-sync python bench/spa_latency.py *> "$z/spa.log"
uv run --no-sync pytest -q -rs -p no:cacheprovider --basetemp="$z/pytest-all145" --tb=short *> "$z/all145.log"
uv run --no-sync pytest examples -q -rs --testence-headless -p no:cacheprovider --basetemp="$z/pytest-ex145" --tb=short *> "$z/ex145.log"
uv run --no-sync ruff format --check src tests bench scripts examples docs/audits/2026-12-21/visibility-window
uv run --no-sync ruff check --no-fix src tests bench scripts examples docs/audits/2026-12-21/visibility-window
uv run --no-sync mypy src scripts
uv run --no-sync pytest -q tests/test_documentation.py -p no:cacheprovider --basetemp="$z/pytest-doc145" --tb=short *> "$z/doc145.log"
```
