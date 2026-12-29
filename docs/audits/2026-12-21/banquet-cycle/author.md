# S8-161 · Visible conflict errors and the cost of checking two viewports

On 2026-12-21, Windows 11, Python 3.13.11, Node 22.22.0, Playwright
1.62.0, local headless Chromium, single worker. NextDish app
`04f436f9`, local tests `codex/nextdish-testence-local` at `9c00f2a8`,
Testence `dd0790b`. Runs were sequential with changing host load.
The probe lives in NextDish `tests_e2e/testence/stand/probe_conflict.py`
and `stand/probe_editor.mjs`. Its in-memory entry mounts the real
BanquetEditor with Vue, Pinia, router and CSS. HTTP and WebSocket responses
are synthetic. It produces no Testence ledger or backend assurance.

## What was missed

On both 1280×844 and 390×844, the title and terms forms retained their
input through a simulated 409, disabled submission until review, then
sent a new command. Each trial starts a fresh browser, context, fixture
and revision history. Four CSS changes per form preserve the alert text.
Each row covers two forms at two widths.

| Control | Text matches | Playwright is_visible | Sampled as visible |
| --- | ---: | ---: | ---: |
| Normal before each group | 4 | unmeasured | 4 |
| Normal after each group | unmeasured | unmeasured | 4 |
| clip-path inset 100% | 4 | 4 | 0 |
| opacity 0 | 4 | 4 | 0 |
| visibility hidden | 4 | 0 | 0 |
| display none | 4 | 0 | 0 |

The normal positive check uses the exact text before the group. After
restoration the handle checks visibility, form identity and review data.
The 8 normal visibility results comprise four before and four after.
The 16 negative text checks ran independently of the visibility probe.
Playwright's locator visibility alone would miss eight. Keep ordinary
locator semantics intact. Offer an explicit check for a visible message
in the original active form. Capture scope, nonempty line boxes,
opacity, viewport and dialog containment and three hit targets per line
in one read. Sampled points can miss partial coverage. Include
pointer-transparent overlays and contrast as separate future controls.
Reject missing, stale or duplicated dialog instances. Log boolean
results and source assertion IDs, never the entered data.

## Reusing immutable assets in one authoring invocation

[author.py](author.py) builds once per width (A) or once per pair (B).
It compares every generated script and stylesheet byte for byte as
strings. The reference stays in memory only. Browser trials are identical,
with CSS controls and the optional extra Playwright comparison off.
Times in seconds include browser launches and closes, excluding the
outer Python process. Each row is a complete pair of widths.

| Invocation | Order | Vite | Total |
| --- | --- | ---: | ---: |
| 1 | A | 3.086 | 8.845 |
| 1 | B | 2.136 | 9.198 |
| 1 | B | 1.459 | 4.967 |
| 1 | A | 2.612 | 7.447 |
| 2 | A | 2.438 | 5.758 |
| 2 | B | 1.070 | 4.767 |
| 2 | B | 1.265 | 4.372 |
| 2 | A | 2.357 | 5.463 |

27.513 s versus 23.304 s across four pairs, 15.30% less aggregate time.
The first pair regressed by 3.99%. The next three improved by 33.30%,
17.21% and 19.97%. Restrict reuse to immutable assets within one probe.
Repeat with a changed component between invocations and require the new
output on the next build. Do not extrapolate to suite throughput.

## Replay and outstanding checks

Run in NextDish `tests_e2e/testence` with frontend dependencies installed.
Keep the test interpreter distinct from the app interpreter. The audit
folder is relative to the Testence worktree. The two timed invocations
used the same command in separate processes.

```powershell
$tv = 'D:/Projects/testence-s873/.venv/Scripts/python.exe'
$app = 'D:/Projects/ai_rest_gid/.venv/Scripts/python.exe'
$audit = 'D:/Projects/testence-s873/docs/audits/2026-12-21/banquet-cycle'
$env:TESTENCE_DEBUG_PORT='0'
uv run --no-project --python $tv python -m stand.probe_conflict
uv run --no-project --python $tv python -c "import runpy;runpy.run_path('$audit/author.py',run_name='__main__')"
uv run --no-project --python $tv python registry.py
uv run --no-project --python $tv python -m pytest --noconftest -p no:testence -p no:cacheprovider stand/check_banquet_conflict.py -q --tb=short
```

Local evidence in Testence `outputs/s8155-20261221/` includes
`author161.log`, `author161b.log`, `probe456c.log` (1.38 s build,
3.75 s for browsers and extra comparisons), `collect161.log` (137 tests,
10.67 s), `harness-161.log` (882 passed, 13.78 s, including 16 new
command checks), and `conflict161-{validate,prepare}.json`. For the two
pytest commands below use the stand's local environment and credentials
as in [run.ps1](run.ps1). Use unused temp directories when replaying.

```powershell
$checks = @(Get-ChildItem -LiteralPath stand -Filter 'check_*.py' -File -Exclude 'check_kitchen.py' | Sort-Object Name | ForEach-Object {"stand/"+$_.Name})
uv run --no-project --python $tv python -m pytest --noconftest -p no:testence -p no:cacheprovider @checks -q --basetemp=.local/tmp/nd058-harness-161 --tb=short
uv run --no-project --python $tv python -m pytest --collect-only -p no:cacheprovider -q --basetemp=.local/tmp/nd058-collect-161
uv run --no-project --python $tv testence plan validate specs/banquet-conflict.md --json
uv run --no-project --python $tv testence plan prepare specs/banquet-conflict.md --json
```

The plan `banquets.ru.core-456` validated with digest
`sha256:f473eeaa9e833be82d3a5f9aac1421053c04426f9bfd6bb87d07fd3e47f15f8a`.
The last live run was `nd058-256` for other claims. At 257 Docker could
not mount a writable layer, see NextDish `.local/nd058-257-start.log`.
Preparation failed the login HTTP check. No CORE-456 ledger exists.
After isolated services recover, the next proving commands are below.
Require all 36 assertions including 25 UI bindings, exact 409s on the
original commands, separate DB reads at revisions 2, 4 and 5, and a
single new failure on `terms.visible` under the control. Check residue
for each invocation even on failure. Start a fresh run after the control.

```powershell
& "$audit/run.ps1" -RunnerPython $tv -RunId nd058-258 -Cases conflict -Reuse 0 -Reads 1
uv run --no-project --python $tv python -m stand.review_ui runs/nd058-258 specs/banquet-conflict.md
uv run --no-project --python $app python -m stand.banquet_residue nd058-258 conflict
& "$audit/run.ps1" -RunnerPython $tv -RunId nd058-259 -Cases conflict -Reuse 0 -Reads 1 -Control clipped-terms-conflict
uv run --no-project --python $app python -m stand.banquet_residue nd058-259 conflict
uv run --no-project --python $tv python stand/compare.py runs/nd058-258 runs/nd058-259 --control-delta clipped-terms-conflict
& "$audit/run.ps1" -RunnerPython $tv -RunId nd058-260 -Cases conflict -Reuse 0 -Reads 1
uv run --no-project --python $app python -m stand.banquet_residue nd058-260 conflict
```
