# S8-155 and S8-156 · Banquet replay, theme and interrupted cleanup

Windows 11, Python 3.13.11, pytest 9.1.1, Playwright 1.62.0, local
headless Chromium, single worker, RU, Vite development mode. Testence
`98a97e4`, NextDish app `04f436f9`, harness `b97216af` through 247,
CORE-455 and harness changes in `ce3e6456`. No application, runner,
CI or release changes. Timing covers pytest including setup and teardown.
The host load varied (86% CPU sampled before 247). Keep both switches
off by default. These pairs do not estimate a 1,000-case improvement.

## Paired results

B is booklet (CORE-453) and T is touch (CORE-454). Reads reuses one
Python interpreter per fixture, with fresh connections and transactions.
Reuse shares the two private API servers and their frontend within this
module. Both cases retain separate logins, users, venues and documents.

| nd058 | Order | Reads | Reuse | pytest s | Verified |
| --- | --- | ---: | ---: | ---: | --- |
| 239 | BT | 1 | 0 | 58.06 | 90/90 |
| 240 | BT | 0 | 0 | 65.20 | 90/90 |
| 241 | BT | 1 | 1 | 54.89 | 90/90 |
| 243 | TB | 1 | 1 | 57.70 | 90/90 |
| 244 | TB | 1 | 0 | 83.93 | 90/90 |
| 247 | BT | 1 | 1 | 64.43 | 90/90 |

The reverse read trial (240 versus 239) saved 10.95% after the
[earlier pair](../visibility-window/reader.md). Sharing servers with
the reader enabled saved 5.46% (239 to 241) and 31.25% (244 to 243).
Second fixture setup dropped from 12.93 to 2.00 s and from 22.19 to
1.35 s respectively. First fixture and teardown costs also moved.
Each completed pair had 48 UI, four API and 38 custom assertions,
identical step sequences per case (137 and 106), no comparison changes.

245 (52.71 s) lost only `banquets.ru.core-453.pdf` of 48 under
`print-missing-note`. 246 (49.22 s) lost only
`banquets.ru.core-454.adjacent` of 42 under `wrong-table-note`.
Both had exit 1. Compare each against 243. Both claims recovered in 247.

## Interruption

242 in TB order with both flags enabled lost its host session after
event 647, native.used at s125. Touch had 42 passes and booklet 42
of 48. There is no final receipt. No time, assurance or control credit.
The base listeners were gone. The isolated containers remained.
A read-only check on the exact manager marker for booklet found a
non-archived venue and one unrevoked invitation and participant.
The failure bypassed in-process exception handling. It does not show
that sharing servers caused the disconnect.

The one-off recovery used the existing application interpreter on the
isolated loopback database. The marker was
`.local/tmp/nd058-242/test_banquet_booklet0/manager`. In one transaction
verify the local database and user, UUID from the synthetic staff address,
owner ID and slug, non-superuser staff ID, exactly one manager banquet at
revision 11, one manager invitation and one participant. After read-only
inspection, the write transaction required both an unarchived venue and
an unrevoked invitation. Only these calls changed state.

```python
assert await banquet_data.close_after_failure(db, state) == {"closed": True}
await team.retire(db, key)
```

A fresh read confirmed archival and both revocations. Do not repeat
this write. For the reproducible read-only check see below. The new
standalone check also requires the training workspace to be archived
and both accounts disabled with password hashes cleared. An incomplete
or ambiguous marker set blocks proof. It cannot cover a crash before
the first marker write. Test independent ownership tracking before
enabling server reuse. No fault injection into a running user process.

## CORE-455

The user chose light working surfaces, including the list, with the
admin navigation retaining its theme. These receipts predate the
decision that Inter is required for work screens and print covers
may use another font. See [the follow-up](keyboard.md) for the new plan.
The plan digest is
`sha256:a9eaadbd050f829a1046bea3630ea7f698051ae347289c1fe20887f777a43e6c`.
Manager actions use the UI. Computed styles, guest observations and
database snapshots are custom evidence. Six menus and 16 assignments
are checked in the visible booklet and print media. Actual PDF checks
belong to 453. Only selected styles are measured. Background images,
all text pixels and full accessibility conformance are outside this run.

248 (37.58 s) captured a synthetic dialog and ARIA structure in
`$z/455.png` and `$z/455.txt`. It exposed two measurement errors.
Compare the primary loaded Inter face independently of fallback stacks.
Apply the surface lightness threshold to the page and panels. Measure
the gold button by its own text contrast. Retain all mandatory ID
bindings and 4.5:1 for ordinary text. No screenshot is kept in replay.

249 (36.81 s) and the theme case in 251 reached 51/51. Of 29 UI,
two API and 20 custom checks, 48 passed. On s134 selected, s135 preview
and s136 paper the first number is #986834 on #f5ead6 (4.04:1).
The print and preview headings use Georgia. All three observations
failed the plan in effect during these runs. The admin navigation remained unchanged.
250 (32.10 s) changed only the quantity text color inside the modal.
The new failure is s138 `banquets.ru.core-455.fields`, only amount.
The original three failures remain. This is diagnostic control evidence
on a red baseline. 251 (60.25 s) removed the control, verified 453 and
454 and reproduced 455. All 141 reached, 138 passed and all 77 UI
results bound and passed. No integrity errors. Only 135 cases collected,
no full NextDish suite replay here.

## Commands and receipts

PowerShell from the isolated NextDish suite. Base stand started from the
app root via `pwsh -NoProfile -File tests_e2e/testence/stand/start.ps1 -AppPython D:/Projects/ai_rest_gid/.venv/Scripts/python.exe`.
Use new IDs for future runs. Historical invocation arguments follow.
The [script](run.ps1) validates and prepares every plan, checks private
ports and uses a fresh basetemp. All raw receipts stay ignored in
`runs/nd058-N/run.jsonl`, `.local/nd058-N-*-validate.json`,
`.local/nd058-N-*-prepare.json`, `.local/nd058-N-replay.log` and
`.local/nd058-N-inspect.json`.

```powershell
$root='D:/Projects/testence-s873'
$tv="$root/.venv/Scripts/python.exe"
$z="$root/outputs/s8155-20261221"
$s='D:/Projects/ai_rest_gid_nd058/tests_e2e/testence'
Set-Location $s
$r="$root/docs/audits/2026-12-21/banquet-cycle/run.ps1"
& $r -RunnerPython $tv -RunId nd058-239 -Cases booklet,touch -Reuse 0 -Reads 1
& $r -RunnerPython $tv -RunId nd058-240 -Cases booklet,touch -Reuse 0 -Reads 0
& $r -RunnerPython $tv -RunId nd058-241 -Cases booklet,touch -Reuse 1 -Reads 1
& $r -RunnerPython $tv -RunId nd058-242 -Cases touch,booklet -Reuse 1 -Reads 1
# After containment and private stand restart
& $r -RunnerPython $tv -RunId nd058-243 -Cases touch,booklet -Reuse 1 -Reads 1
& $r -RunnerPython $tv -RunId nd058-244 -Cases touch,booklet -Reuse 0 -Reads 1
& $r -RunnerPython $tv -RunId nd058-245 -Cases booklet -Reuse 1 -Reads 1 -Control print-missing-note
& $r -RunnerPython $tv -RunId nd058-246 -Cases touch -Reuse 1 -Reads 1 -Control wrong-table-note
& $r -RunnerPython $tv -RunId nd058-247 -Cases booklet,touch -Reuse 1 -Reads 1
& $r -RunnerPython $tv -RunId nd058-248 -Cases theme -Reuse 0 -Reads 1
& $r -RunnerPython $tv -RunId nd058-249 -Cases theme -Reuse 0 -Reads 1
& $r -RunnerPython $tv -RunId nd058-250 -Cases theme -Reuse 0 -Reads 1 -Control unreadable-serving-amount
& $r -RunnerPython $tv -RunId nd058-251 -Cases theme,booklet,touch -Reuse 1 -Reads 1
uv run --no-project --python $tv python stand/compare.py runs/nd058-243 runs/nd058-245 --control-delta print-missing-note > "$z/245-delta.json"
uv run --no-project --python $tv python stand/compare.py runs/nd058-243 runs/nd058-246 --control-delta wrong-table-note > "$z/246-delta.json"
uv run --no-project --python $tv python stand/compare.py runs/nd058-249 runs/nd058-250 --control-delta unreadable-serving-amount > "$z/250-delta.json"
uv run --no-project --python $tv python -m stand.review_ui runs/nd058-251 specs/banquet-theme.md specs/banquet-booklet.md specs/banquet-touch.md > "$z/251-ui.json"
uv run --no-project --python $tv python stand/probe_theme.py
uv run --no-project --python $tv python registry.py
$checks=@(Get-ChildItem -LiteralPath stand -Filter 'check_*.py' -File -Exclude 'check_kitchen.py'|Sort-Object Name|ForEach-Object {"stand/"+$_.Name})
uv run --no-project --python $tv python -m pytest --noconftest -p no:testence -p no:cacheprovider @checks -q --basetemp=.local/tmp/nd058-harness-155b --tb=short *> "$z/harness-155b.log"
$app='D:/Projects/ai_rest_gid/.venv/Scripts/python.exe'
foreach($n in 239..251){
 [string[]]$cases = switch($n){245 {'booklet'} 246 {'touch'} 248 {'theme'} 249 {'theme'} 250 {'theme'} 251 {'theme';'booklet';'touch'} default {'booklet';'touch'}}
 uv run --no-project --python $app python -m stand.banquet_residue "nd058-$n" @cases
 if($LASTEXITCODE){throw "fixture $n"}
}
Set-Location $root
uv run --no-sync python docs/audits/2026-12-21/banquet-cycle/review.py 'D:/Projects/ai_rest_gid_nd058/tests_e2e/testence'
uv run --no-sync python docs/audits/2026-12-21/banquet-cycle/theme.py 'D:/Projects/ai_rest_gid_nd058/tests_e2e/testence'
```

The UI review needs all three plans and returns 1 for the three custom
failures. The final harness passed 866 checks in 8.64 s, including 33
new controls. The Chromium probe passed 12 synthetic cases. The read-only
audit found all 22 fixtures closed after containment. Stand shutdown at
17:56 local time left all nine ports free, all three containers exited 0.
Next proof after a product change is an isolated theme run with a fresh
ID followed by the same controlled delta, cleanup check and joint replay.
