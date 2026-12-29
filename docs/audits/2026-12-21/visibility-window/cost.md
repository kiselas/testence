# S8-143 · CPU cost of long visibility and text waits

Follow-up to [S8-141](long-waits.md) and [the NextDish replay](nextdish.md).
Testence `b983187`, Windows 11 build 26300, CPython 3.13.11, Playwright
1.62.0, headless Chromium 151.0.7922.34. Serial fresh processes.
All pages are synthetic. No application, CI or release changes.

## Setup

[cost.py](cost.py) exercises the real engine with one row and 1000 rows.
The last row has the requested heading. Other rows already say Ready.
The target is `.record:has(strong:text-is("Wanted")) .status`, inspired by
CORE-266. The list is deliberately much larger than the three exports in
the field replay. Every sample first proves the targeted Pending state.
Then require exact visible text at 3 s, visibility at 8 s, or a timeout
at 10 s with an unchanged page. Verify the final state independently.
Each process alternates arms. The second reverses workload and arm order.

Use Chromium CDP Performance with `timeDomain=threadTicks` to measure
the TaskDuration delta on the page thread. Also sum renderer process CPU
deltas from SystemInfo, requiring an unchanged set of process IDs. This
includes other renderer work in that browser. It excludes the Python
and Node hosts. Renderer CPU includes the main thread, so do not sum
the two columns. Timings bracket the public check. Work counters include
arming the synthetic change and measurement overhead. No browser tracing.

Instrument only the synthetic tab's isolated world. Forward every native
query unchanged and count Document queries for `.status`. A ready
visibility check must add one read, a ready text check two. Counts include
the final text confirmation. Each fresh process also compares a 300 ms
idle timer with 300 ms of synchronous computation. The measured task
deltas were 1–3 ms idle and 298–299 ms busy. The maximum clock bracket
half-width was 1.51 ms. The observations are descriptive, with two samples
per arm per cell, no tail estimates and no worker scaling extrapolation.

## Original long call versus three bounded windows

A/B compare the original single remaining wait to the schedule after
S8-141. Each cell gives the mean before → after. Time columns are ms.

| Rows | Wait | Host | Page tasks | Renderer CPU | Reads |
| ---: | --- | --- | --- | --- | --- |
| 1 | Text | 3229 → 3065 | 57 → 61 | 78 → 82 | 175 → 180.5 |
| 1 | Missing text | 10010 → 10011 | 72 → 96 | 109 → 128 | 198.5 → 235 |
| 1 | Visible | 8338 → 8103 | 45 → 77 | 65 → 107 | 59 → 104 |
| 1 | Hidden throughout | 10009 → 10006 | 58 → 88 | 90 → 123 | 57 → 114 |
| 1000 | Text | 3400 → 3078 | 1022 → 1153 | 1274 → 1398 | 42 → 44.5 |
| 1000 | Missing text | 10006 → 10007 | 1292 → 2326 | 1615 → 2904 | 53.5 → 103.5 |
| 1000 | Visible | 8147 → 8108 | 1144 → 1991 | 1466 → 2482 | 47 → 82.5 |
| 1000 | Hidden throughout | 10010 → 10013 | 1237 → 2219 | 1516 → 2768 | 49.5 → 99.5 |

A complex target on a large DOM consumed about 1.25–1.29 additional
renderer CPU seconds per failed 10 s wait. The successful 8 s wait
saved only 39 ms on this phase while consuming about 1 s more CPU.

## One bounded window

C/D keep just the first 2450 ms window. Compare against a fresh original
baseline. At 1000 rows mean task time for missing text was 1115 → 1631 ms
and for continuously hidden content 1087 → 1335 ms. Detection lag after
appearance rose from 117 to 424 ms, worse in both orders. At one row
the lag decreased from 346 to 236 ms. The early 3 s text benefit remained
in both sizes. A shorter period of frequent reads shifts the polling phase.

[cost_controls.py](cost_controls.py) verifies the same hidden text, late
delivery, frame, duplicate and trace controls as S8-141, then measures
a 220 ms pulse at two phases. Both schedules saw the 2750 ms appearance.
The three-window engine also detected the 5250 ms pulse (220.9 ms visible).
The one-window variant **failed** on that phase. The page recorded
236.7 ms of actual visibility. Keep the failure in `control1.log`, exit 1.
Keep the three windows. Do not silently relax the transient control or
infer that any polling loop can detect every possible pulse.

The separate short text cost warrants its own experiment. Installed
Playwright 1.62.0 `lib/coreBundle.js` lines 23445–23465 drop every
nonzero backoff interval for timeouts below 100 ms. A short wait can
issue many queries. A costly query can itself exceed the first 15 ms
and be executed again on an already ready page. Next compare schedules
without changing user actions, text evidence or the final deadline.

The opt-in measurements leave the runtime unchanged. Ruff passed on
424 files including the next exploratory probe, mypy on 136 source files,
and 14 documentation checks passed in 0.28 s. The last full regression
for this runtime is recorded in [S8-141](long-waits.md).

## Reproduction on the measured revision

Use fresh output names for each run. Run in the Testence worktree.
A/B use three bounded windows and C/D use one. The second control
command deliberately exercises the rejected candidate.

```powershell
$z='D:/Projects/testence-s873/outputs/s8143-20261221'
New-Item -ItemType Directory -Force "$z/tmp" | Out-Null
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-21/visibility-window'
uv run --no-sync python "$d/cost.py" "$z/a.jsonl" *> "$z/a.log"
uv run --no-sync python "$d/cost.py" "$z/b.jsonl" --reverse *> "$z/b.log"
uv run --no-sync python "$d/cost.py" "$z/c.jsonl" --windows 1 *> "$z/c.log"
uv run --no-sync python "$d/cost.py" "$z/d.jsonl" --reverse --windows 1 *> "$z/d.log"
uv run --no-sync python "$d/cost_controls.py" --windows 3 *> "$z/control3.log"
uv run --no-sync python "$d/cost_controls.py" --windows 1 *> "$z/control1.log"
@'
from pathlib import Path
import json,sys,statistics
root=Path(sys.argv[1])
for names in ['ab','cd']:
 rows=[json.loads(line) for name in names for line in (root/f"{name}.jsonl").read_text().splitlines()]
 print(names,"uncertainty",round(max(r['uncertainty'] for r in rows),2))
 for n in (1,1000):
  for m in ['text','visible']:
   for ready in (True,False):
    pair=[[r for r in rows if r['size']==n and r['mode']==m and (r['delay'] is not None)==ready and r['old']==base] for base in [True,False]]
    assert all(len(p)==2 and len({r['reverse'] for r in p})==2 for p in pair)
    print(n,m,ready,*['/'.join(str(round(statistics.mean(r[k] for r in group),1)) for group in pair) for k in ('ms','task','cpu','reads')+ (('lag',) if ready else ())])
'@ |uv run --no-sync python - "$z"
uv run --no-sync ruff format --check src tests bench scripts examples docs/audits/2026-12-21/visibility-window
uv run --no-sync ruff check --no-fix src tests bench scripts examples docs/audits/2026-12-21/visibility-window
uv run --no-sync mypy src scripts
uv run --no-sync pytest -q tests/test_documentation.py -p no:cacheprovider --basetemp="$z/pytest-doc143" --tb=short *> "$z/doc143.log"
```
