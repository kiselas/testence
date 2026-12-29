# S8-106 · what could fit inside the real report expiry wait?

NextDish local RU application 04f436f9, Windows 11, Chromium 151.0.7922.34,
Playwright 1.62.0, one pytest worker. Read only the local timing and
identity fields with [estimate.py](estimate.py). The calculation covers the
existing sequential order. No change to scheduling or link lifetime.

## Trial set

CORE-266 requires the original three signed links, both roles, a working
owner session and the report jobs. Its dedicated Vite and API processes
use ports 15166 and 18066. The banquet tests use the same ports.
Exclude those tests as well as jobs which sign in or change the menu.
The public menu suite includes an admin test, so grouping only by case
prefix would give a misleading estimate.

Choose the ten local cart tests CORE-146 through 155 and twelve public menu
tests CORE-122 through 128, 130, 135 through 138. These use guest contexts
on 15158. Leave out CORE-144 and 145 with request blocking or throttling.
This selection is a hypothesis about independence. Before live use, check
shared PostgreSQL, limits, analytics writes, browser lifecycle and teardown.

## Sequential observations

All times in seconds. Denominator is Testence `run.end.duration_ms`, which
differs slightly from the duration printed by pytest. The upper bound is
the smaller of the measured wait and the sum of those 22 test durations.
The passing subset of 16 is a sensitivity check. All six failed cases must
still run. Several include full timeout waits, so future clean runs could
offer much less useful work in this group.

| Run | Total | Real expiry wait | Cart | Menu | Passing subset | Upper bound | Share |
|---|---:|---:|---:|---:|---:|---:|---:|
| nd058-134 | 773.613 | 299.494 | 60.908 | 27.570 | 27.096 | 88.478 | 11.44% |
| nd058-154 | 978.220 | 294.857 | 85.705 | 26.040 | 22.967 | 111.745 | 11.42% |
| nd058-164 | 905.141 | 299.838 | 88.753 | 27.864 | 25.903 | 116.617 | 12.88% |
| nd058-173 | 891.914 | 299.782 | 88.315 | 27.339 | 25.331 | 115.654 | 12.97% |
| nd058-192 | 916.068 | 299.948 | 87.304 | 27.131 | 24.760 | 114.435 | 12.49% |
| nd058-203 | 959.080 | 299.788 | 87.280 | 27.359 | 24.802 | 114.639 | 11.95% |
| nd058-212 | 1023.950 | 299.284 | 89.283 | 27.055 | 25.977 | 116.339 | 11.36% |
| nd058-214 | 1006.090 | 299.877 | 88.928 | 27.059 | 25.436 | 115.987 | 11.53% |

Both 134-case runs used Testence `fa896f7` on NextDish application
`04f436f9`. The [first run](https://github.com/Kiselas-Co/ai_rest_gid/blob/105681f7/docs/testcases/runs/2026-12-20-testence-ru134.yaml)
missed 25 checks in CORE-263 outside the trial set. The
[second run](https://github.com/Kiselas-Co/ai_rest_gid/blob/105681f7/docs/testcases/runs/2026-12-20-testence-ru134-clock.yaml)
reached all 1,798. The 16 passing trial cases accounted for 2.53% of
the second run. Both used the login preparation option before pytest.
Neither overlapped guest tests with the report expiry step. To reproduce
the estimates, pass `runs/nd058-212` and `runs/nd058-214` separately.

The [133-case replay](https://github.com/Kiselas-Co/ai_rest_gid/blob/1e8b6dc1/docs/testcases/runs/2026-12-20-testence-ru133.yaml)
on NextDish `3ab8ac11` with Testence `3a0eccc` matched all 1,623 previous
outcomes and sources. The six failing guest cases still account for
89.837 seconds of the estimate. The 16 passing cases alone account for
2.59% of total time. The 248.225 seconds of login cooldown before pytest
are outside this window. See S8-134 for the separate readiness experiment.
Use the replay command below with `runs/nd058-203` to repeat the estimate.

The 130-case run on NextDish `64de7a1e` with Testence `76a8abd`
reproduced the change in CORE-128 in the opposite direction. Both
assertions kept their expectations. The 16 passing tests accounted
for 24.760 s (2.70% of the run). Treat 114.435 s as an upper bound
for this specific mix of successes and failures. The 205.648 s
waiting for login counters before pytest are outside this calculation.

Across 164 and 173, the same six tests failed in this group. Two individual
CORE-128 outcomes swapped. The card missed a different tag, while both
details views still showed all three. Comparing only the failure count
would miss that change. Keep the two assertion IDs distinct in the trial.

Each run has a single CORE-266 with 37 distinct passing observations.
In one run the same `attempt_id` identifies the first attempt of **each**
of the 24 cart and public menu cases in these two modules, including
the two network controls. A draft keyed only by attempt lost all but one
start. We now check the run and worker and join by case, variant and
attempt. Extra starts, missing report evidence, a different variant,
case duplication, mismatched attempts or workers, invalid durations,
skipped status and inconsistent ordering must fail the built-in controls.
This feasibility calculation cannot replace `testence inspect`, plan
review or the comparison of individual assertion outcomes.

## Replay

From NextDish `tests_e2e/testence` with local ignored journals.
Use the runtime from the Testence worktree. Five NextDish receipts
under `docs/testcases/runs/2026-12-20-testence-ru{121,124,125,127,130}.yaml`
record targets, environments and commands.

```powershell
$tv="D:/Projects/testence-s873/.venv/Scripts/python.exe"
$file="D:/Projects/testence-s873/docs/audits/2026-12-20/expiry-window/estimate.py"
uv run --no-project --python $tv python $file runs/nd058-134 runs/nd058-154 runs/nd058-164 runs/nd058-173
uv run --no-project --python $tv python $file runs/nd058-192
```

## Acceptance for a live trial

1. Keep one pytest worker. Release the report browser only if the
   original active owner session and links can be rechecked after the wait.
   Prove the other owner's denial before expiry. Keep the report resources
   isolated until the three post-expiry denials and a fresh history read.
2. Keep the test identity and every assertion with its original attempt.
   Avoid nested pytest execution or recording unrelated work as sleep.
   If a guest test overruns or fails, still recheck expiry. Exercise a
   forced interruption and confirm cleanup and an incomplete verdict.
3. Alternate at least three sequential and scheduled trials with matching
   coverage and no extra workers. Report the new wall time, remaining idle
   time and scheduling overhead. Reject loss of an observation, a new
   cross-case association or a changed verdict, regardless of speed.
