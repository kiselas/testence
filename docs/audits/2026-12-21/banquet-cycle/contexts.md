# S8-162 · Keyboard evidence and isolated contexts

21 December 2026. NextDish `codex/nextdish-testence-local` at
`b5b2a2d6`, app `04f436f9`, Testence `8101ff3`. Same Windows, Python,
Chromium and Playwright setup as [S8-161](author.md), 1280×720. The
synthetic probe runs the real editor through Playwright with an initial
document delivered by a simulated socket. No authentication or database.

## What to verify

[contexts.py](contexts.py) uses NextDish `stand/probe_tabs.py` and
`banquet_tabs.py`. Each batch opens six fresh contexts per role in order.
Each row ran twice per batch, once for the staff view and once for the
organizer view. The observed deviations matched this table in every batch.

| Input | Expected deviation from normal navigation |
| --- | --- |
| Clean | None |
| Inactive tab set to tabindex 0 before final Tab | menu_order, focus lands on the plan tab |
| Plan controls the menu panel | right and serving_order |
| Redirect ArrowRight through another tab with an untrusted event | Only right.recipient, panel still correct |
| Move focus on arrow and require Enter | None |
| Fresh clean context | None |

Use keyboard dispatch without forcing focus after the initial click.
Observe trusted keydown, receiver and active element before the app acts.
Check focus, selected tab, tab order, panel ownership and actual content
afterwards. Test both Tab and Shift+Tab. Keep separate outcomes for both
roles and both directions, including a failure with a correct final screen.
The recipient fault changes trust and target together. Test each dimension
separately before proposing a generic API.

## Sequential ABBA

One Playwright driver and one in-memory build outside the timer. A launches
Chromium per trial. B launches once per batch. Every trial creates and
closes its own context. Timings include launches and shutdowns. Each trial
checks for empty cookies and absence of the synthetic localStorage and
sessionStorage markers, then sets them. The outer loop requires zero open
contexts before and after each trial. All 48 trials met these conditions.

| Order | Launches | Contexts | Seconds |
| --- | ---: | ---: | ---: |
| A | 12 | 12 | 10.324 |
| B | 1 | 12 | 6.662 |
| B | 1 | 12 | 6.263 |
| A | 12 | 12 | 8.687 |

B saved 35.47% and 27.90% in the opposite orders. In aggregate, 19.011 s
fell to 12.925 s (32.01%). No estimate for a full suite follows from this.
Use shared browsers for the synthetic editor only. Keep live organizer
contexts in their own browsers. Before any change there, test actual
invitation boundaries, route and socket disposal, permissions, service
workers, listener isolation, crash recovery and cleanup. Compare full
elapsed time on both orders and reject any new cross-session state.

## Commands and evidence

From NextDish `tests_e2e/testence` with `$tv`, `$app`, `$audit` and
the local environment from [the previous receipt](author.md), run

```powershell
uv run --no-project --python $tv testence plan validate specs/banquet-tabs.md --json
uv run --no-project --python $tv python -m stand.probe_tabs
uv run --no-project --python $tv python -c "import runpy;runpy.run_path('$audit/contexts.py',run_name='__main__')"
uv run --no-project --python $tv python -m stand.probe_conflict
uv run --no-project --python $tv python registry.py
uv run --no-project --python $tv python -m pytest --collect-only -p no:cacheprovider -q --basetemp=.local/tmp/nd058-collect-162
uv run --no-project --python $tv python -m pytest --noconftest -p no:testence -p no:cacheprovider @checks -q --basetemp=.local/tmp/nd058-harness-162 --tb=short
```

Local receipts in Testence `outputs/s8155-20261221/` are
`tabs162-validate.json` (valid plan `banquets.ru.core-457`, digest
`sha256:0ad705ce3f85ccac154ebbb8b22fc914d6192a17837e6a65afd83d6b33bd7e24`),
`probe457b.log` (9.42 s with build), `contexts162.log`, `probe456d.log`
(1.57 s build, 4.18 s for browsers), `collect162.log` (138 collected
in 13.45 s), `harness-162.log` (882 passed in 16.41 s). Use fresh
temporary directories for repeats.

Docker remained unavailable after the mount failure in 257. Last live
run 256 covered other claims. No live evidence yet for CORE-457. After
CORE-456 and service recovery run the following with fresh IDs. Inspect
all 27 results including 7 UI bindings. Only `guest.menu_order` should
change under the control. Check residue separately on all three runs.

```powershell
& "$audit/run.ps1" -RunnerPython $tv -RunId nd058-261 -Cases tabs -Reuse 0 -Reads 1
uv run --no-project --python $tv python -m stand.review_ui runs/nd058-261 specs/banquet-tabs.md
uv run --no-project --python $app python -m stand.banquet_residue nd058-261 tabs
& "$audit/run.ps1" -RunnerPython $tv -RunId nd058-262 -Cases tabs -Reuse 0 -Reads 1 -Control extra-guest-tab-stop
uv run --no-project --python $app python -m stand.banquet_residue nd058-262 tabs
uv run --no-project --python $tv python stand/compare.py runs/nd058-261 runs/nd058-262 --control-delta extra-guest-tab-stop
& "$audit/run.ps1" -RunnerPython $tv -RunId nd058-263 -Cases tabs -Reuse 0 -Reads 1
uv run --no-project --python $app python -m stand.banquet_residue nd058-263 tabs
```
