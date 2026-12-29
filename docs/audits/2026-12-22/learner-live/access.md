# NextDish · access checks and complete results after a failure

22 December 2026. Windows, Chromium headless, Python 3.13.11, Playwright
1.62.0, Testence c716dba8 with [run.ps1](run.ps1). Isolated RU application
04f436f9, frontend tree da400a5d. NextDish tests 2e714942 on
codex/nextdish-testence-local, starting at 6b6a5c3b. Only local synthetic
accounts. The changes are in the NextDish harness and this audit. No CI,
application change or Testence release.

## S8-207 · Observe the whole interval and classify rejected logins

In CORE-249 a forbidden link can appear and disappear during one JavaScript
turn. The learner observer missed 6 of 12 synthetic cases before the change
(href, aria, title, data, content, screen). By callback time a mutable node
could already hold its original value. The new learner_access.py examines
old attribute and character data, removed text and outstanding records at
read time. The same probe now matches all 12 expectations in each of two
views, including clean controls. CORE-244 retains its direct link and page
queries as well. This tests DOM exposure within the observed document.
It cannot prove that a particular intermediate state was painted.

The sixth sign-in of a shared account in the five-minute window returned
HTTP 429 in nd058-328. The old s6 dashboard wait took 10,018.1 ms. Zero
assertions, inconclusive. The harness now listens during the one real
button press for a POST from the main frame to the same origin and exact
login endpoint. A rejection reports the status only. Success still needs
the dashboard and session checks. The synthetic Chromium form submitted
once per case (200, 429, 403, 500 in 90.9, 64.7, 70.8, 64.2 ms). These
are separate local measurements, with no paired live speed estimate.
17 harness checks exercise response selection and downstream obligations.
Before 351 the stand waited 282,919 ms for its login budget to recover.
No counter reset, retry or change to the rate limit.

Next measure observer overhead on a changing large list, include legitimate
reference text, role changes and navigation across documents. Require zero
misses and false alarms on the labelled cases. A status may explain a
blocked prerequisite. It must never satisfy a visible-result binding.

## S8-208 · Finalize observations before leaving a soft group

A missing mark in CORE-282 stopped nd058-333 at 51/82. The first grouping
reached 81/82 in 340. A collector wrapping the soft group skipped code
after yield when the group raised its final error. Putting the collector
inside the group lets it verify the five browser submissions before that
error. Now 346 reports all 82, including writes and the failed reload.list.
In CORE-248 the extra card in 330 stopped at 18/29. Its own check step
and a soft group preserve all 29 in 343. Keep dependent actions blocked
when their prerequisites fail. Test a diagnostic for a missing final
binding on group exit with nested collectors, a failed collector and an
unrelated action error. Preserve each error and the original cause.

In CORE-283 an earlier panel was already present in 335 at 53/87.
The player could close its navigation on completing the previous load.
Wait for the visible 0/1 attempt budget before opening the menu once.

| CORE | Ordinary, control, recovery | pytest seconds | Checks | UI | Only failed suffix in control |
| --- | --- | --- | ---: | ---: | --- |
| 283 | 336–338 | 9.07 / 19.70 / 9.50 | 87 | 55 | checked |
| 248 | 342–344 | 4.38 / 4.42 / 4.50 | 29 | 18 | cards |
| 282 | 345–347 | 6.06 / 16.82 / 5.89 | 82 | 56 | reload.list |
| 249 | 348–350 | 3.02 / 3.86 / 3.45 | 15 | 8 | denied |
| 244 | 351–353 | 3.21 / 4.10 / 3.07 | 13 | 8 | denied |

IDs use training-learner.ru.core-N except training-admin.ru.core-244.
Each column of the three runs reached 226/226 checks including 145 UI.
Each sequence gave verified, violated, verified and exit codes 0, 1, 0.
The final series did not replace the earlier failed or inconclusive evidence.

**Independent live defect.** In one document save the first answer, fail a
different assignment, return through the program and continue the first.
After 10 s the previous failed grade and 0% remained. The expected question
was missing. The correct URL, active attempt payload with the saved answer
and unchanged database state would miss this defect on their own.
stand.probe_live_return exited 1. The final grade check includes the nested
percent sign and exact heading. This diagnostic earns no coverage or
assurance. Check attemptResult in stores/learning.js and the result branch
in AssessmentPlayer.vue. Repeat after correction with a visible question,
restored answer and no previous grade. Correctness detail under the
never policy still needs a decision.

## S8-209 · Four scenarios in one process

The first ordinary runs for reader, history, resume and assessment took
22.72 s of pytest time in total. With browser reuse, 354 took 20.66 s
(9.1% less) and 355 took 18.95 s in reverse order (16.6% less).
Both matched 211 results including 137 UI. Each rejected all 563 altered
records in the comparison probe (145.23 and 187.99 ms). CORE-249 ran
separately because it shares a login budget. These two observations exclude
stand startup, preparation and quota waits. Next alternate fresh isolated
and batched runs over at least five pairs, recording wall time including
login waits, case order and context isolation. Keep all bindings, reject
all mutations and compare failing cases as well. No large-suite projection.

## Reproduction and handoff

From tests_e2e/testence use the local paths below. The exact ordered
replays, control names, assertion IDs and stand.review_cycle commands are
in LEARNER.md at 2e714942 under “Проверка прав и обучения 22 декабря”.
Use fresh IDs throughout. Start the stand once in its own shell. Run
each replay sequentially in a fresh process. For the live probe load
stand/local.ps1 and stand/credentials.ps1 as shown in LEARNER.md.

```powershell
$fw='D:/Projects/testence-s873'
$tv="$fw/.venv/Scripts/python.exe"
$app='D:/Projects/ai_rest_gid/.venv/Scripts/python.exe'
$audit="$fw/docs/audits/2026-12-22/learner-live"
$env:TESTENCE_DEBUG_PORT='0'
pwsh -NoProfile -File ./stand/start.ps1 -AppPython $app -BuiltFrontend
uv run --no-project --python $tv python -m stand.probe_denied
uv run --no-project --python $tv python -m stand.probe_learner
uv run --no-project --python $tv python -m stand.probe_history
uv run --no-project --python $tv python -m stand.probe_assessment
uv run --no-project --python $tv python -m stand.probe_assessment --active
uv run --no-project --python $tv python -m stand.probe_live_return
```

The three ordinary Vue probes passed in 12.274, 27.332 and 34.600 s.
The additional active transition failed at timeout.first in Vue and
reproduced on the live server. Review the saved runs from the same directory.

```powershell
$env:PYTHONPATH="$pwd"
foreach($i in 354,355){
  uv run --no-project --python $tv python "$audit/batch.py" $i 351 342 345 336
  uv run --no-project --python $tv python -m stand.review_ui "runs/nd058-$i" specs/academy-reader.md specs/learner-history.md specs/learner-resume.md specs/learner-assessment.md
}
```

Local evidence in NextDish runs/nd058-N/run.jsonl, .local/nd058-N-inspect.json
and .local/nd058-N-replay.log. Testence outputs/s8155-20261221 contains
cycle-N.json, batch-N.log, ui-N.log, probe207-*.log, active207-nested.log,
harness-207b.log and collect207b.log. Last Testence replay nd058-355.
All 28 synthetic learner workspaces retired and both roles deactivated.
A creation-time filter missed eight backdated history fixtures. Check by
fixture identity. All three stand containers stopped.

Final local harness checks (excluding the separate kitchen check) passed
1,447 in 10.17 s. Collection found 153 browser tests in 5.86 s. The full
153 were not replayed. Ruff format and lint passed for the 12 changed
Python files. Run the following in a fresh shell with the above paths
and the stand environment loaded for collection.

```powershell
$files=@('learner_assessment.py','test_learner_assessment.py','test_learner_resume.py','test_learner_history.py','learner_history.py')
$files+=@('owner.py','learner_actor.py')
$files+=@('learner_access.py','test_academy_reader.py','stand/probe_denied.py','stand/check_login_response.py')
$files+='stand/probe_live_return.py'
& "$fw/.venv/Scripts/ruff.exe" format --check @files
& "$fw/.venv/Scripts/ruff.exe" check --no-fix @files --output-format=concise
uv run --no-project --python $tv python registry.py
$checks=@(Get-ChildItem -LiteralPath stand -Filter 'check_*.py' -File -Exclude 'check_kitchen.py'|Sort-Object Name|ForEach-Object {"stand/"+$_.Name})
uv run --no-project --python $tv python -m pytest --noconftest -p no:testence -p no:cacheprovider @checks -q --basetemp=.local/tmp/nd058-harness-207b --tb=short
uv run --no-project --python $tv python -m pytest --collect-only -p no:cacheprovider -q --basetemp=.local/tmp/nd058-collect-207b
```
