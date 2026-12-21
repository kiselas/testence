# S8-150 · Counting matches before the rendered-text check

On Testence `05e1114` the [earlier measurements](strict.md) showed extra
renderer work on delayed single-row updates. Can one selector union and
a numeric counter reduce that cost? An [isolated experiment](count_collection.py)
uses a reset arm, marks every content match and passes each node to a
second selector. With two or more matches it returns every node before
layout filtering. With one match it calls the same layout predicate.
The reference arm still uses the per-query array. The prototype exists
only in this process and both arms run with the same registered script.
No changes to polling frequency, user actions, assertions or product.

## Controls

Both arms retained all three nodes in a native strictness error, even
with the first match hidden inside a visible box. A hidden-only
confirmation timed out. Revealing the text let a subsequent independent
wait finish. Adding a second match during a pending wait failed with
both nodes in the diagnostic. Checks ran with both exact and substring
matching. Four late pulses were visible for 231.5, 225.2, 221.1 and
221.5 ms. All four were detected. The first Q attempt stopped at
instrument calibration before any timing rows. The new selector switch
had not included the old two-read control. The corrected switch delegates
that calibration to the original implementation.

## Commands

Same system as [S8-149](strict.md), headless Chromium 151.0.7922.34,
Playwright 1.62.0, single isolated tab and CDP port allocation. Each
pair ran in a separate process during idle time before the NextDish
login window opened. The stand was up, with no simultaneous replay.
Fresh paths required. The initial calibration failure is in
`count-qr0.log`. Results use `early-q.jsonl` through `early-t.jsonl`.

```powershell
$z='D:/Projects/testence-s873/outputs/s8149-20261221'
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$env:TESTENCE_DEBUG_PORT='0'
$script='docs/audits/2026-12-21/visibility-window/count_collection.py'
uv run --no-sync python $script "$z" qr --pulse *> "$z/pulse-150.log"
uv run --no-sync python $script "$z" qr *> "$z/count-v2-qr0.log"
uv run --no-sync python $script "$z" qr --reverse *> "$z/count-v2-qr1.log"
uv run --no-sync python $script "$z" qr --summary *> "$z/count-qr-summary.log"
uv run --no-sync python $script "$z" st --seed 8150 --redraw *> "$z/count-st0.log"
uv run --no-sync python $script "$z" st --seed 8150 --redraw --reverse *> "$z/count-st1.log"
uv run --no-sync python $script "$z" --pooled *> "$z/count-pooled.log"
```

## Decision

Reject the change. On the 40 later single-row pairs in Q/R renderer
CPU increased from 2193.7 to 2316.4 ms. In the corresponding redraw
pairs S/T it fell from 2634.3 to 2587.3 ms but p95 detection lag rose
from 34.87 to 47.52 ms, beyond the maximum 1.64 ms clock uncertainty
in S/T. Both conditions in the roadmap are required. No event was
discarded. The small CPU saving on medium lists does not compensate
for the increased work on short and long lists in this mix.

| Rows | Pairs | Wall ms array → count | Renderer CPU ms | p95 lag ms |
| --- | ---: | ---: | ---: | ---: |
| 1 | 240 | 26186.03 → 26254.05 | 7268.56 → 7366.00 | 33.47 → 32.91 |
| 50 | 240 | 26295.62 → 26349.14 | 12786.19 → 12652.78 | 34.08 → 32.94 |
| 1000 | 240 | 36675.44 → 37152.42 | 37379.66 → 38050.24 | 69.03 → 73.18 |
| All | 720 | 89157.09 → 89755.61 | 57434.41 → 58069.02 | 58.00 → 57.36 |

Elapsed time rose 0.67%, renderer CPU 1.10% and measured CSS
queries 4.31% (28439 → 29664). Next isolate the time until a
NextDish result becomes visible from the time between its display
and Testence confirming it. Keep the existing polling windows.
