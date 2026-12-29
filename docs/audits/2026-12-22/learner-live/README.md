# Live learner checks on the isolated RU stand

[S8-207–209](access.md) covers the next five scenarios through nd058-355,
a missed access window, a lost final observation, the separate live stale
grade defect and two four-case batches.

[S8-204–206](returns.md) continues with the coach, the two broken return
paths and the cost of checking three recordings. The results below describe
the previous run through nd058-280.

22 December 2026. Windows, Python 3.13.11, Chromium headless, Playwright
1.62.0, Testence 0.1.0 at c24f2d3. NextDish application 04f436f9, frontend
tree da400a5d, tests under tests_e2e/testence at 873fd346 on
`codex/nextdish-testence-local`. Only synthetic accounts and a loopback
RU stand. See LEARNER.md in that checkout for the scenarios, proof IDs
and individual commands. No CI changes. No production data. The previous
launch nd058-257 had stopped before execution. Docker recovered separately.
The 258 launch used the built frontend. Heavy series ran sequentially.

## S8-200 · Stable seed comparisons without masking the wrong target

Live runs 258–260 confirmed the CORE-285 audience issue, but
`stand.compare --expectations` flagged jump.target and deep.target.
The seed supplies different IDs on each run. Comparing expected numbers
across runs therefore blocked control attribution. Now the URL's complete
version and chunk lists and the cited element's ID are checked separately
against that run's seed. Evidence retains three distinct booleans. Nine
controls include repeated parameters and moving an otherwise correct
citation to another seed. The comparison tool was unchanged.

The repeated runs 261/263 matched all 68 obligations. The sole extra
failure in 262 was deep.target. In the actual employee session the
restricted publication appeared in search, direct navigation and recent
history. A fresh API read and SQL snapshot agreed. The last two document
reads in the 263 browser network summary returned 404 for the draft and
200 for the restricted document. The actual employee had neither a primary
nor a secondary director position. See the [synthetic prediction](../../2026-12-21/learner-cycle/knowledge.md).
Next try this identity rule on a per-attempt table and array-valued filters.
Reject copies with missing, reordered or duplicate elements. Never remove
a dynamic expected field without a same-run check of the underlying value.

## S8-201 · One action per login and complete controls on a red case

The CORE-284 wrong-comment control in 272 stopped at assertion 47/74.
The following run 273 had seven observations and an inconclusive verdict
after an auxiliary login returned HTTP 429. Its breadcrumb wait used
30 seconds. Keep both runs out of any timing comparison. The existing
read-only login gate waited 229286 ms and checked the window again.
No counters were changed. The new shared auxiliary login observes the
single main-frame POST and reports a terminal rejection without its
response body. The visible breadcrumb remains mandatory after success.
An offline Playwright 429 with exactly one POST took 1709 ms in this
sample. A first mock used the wrong encoding and could not find the
button. The corrected synthetic HTML declares UTF-8.

Both practice attempts now report through a soft assertion group.
Interactions and authentication still fail on errors. The 274/276 pair
matched all 74 observations including the original missing history.
Control 275 added only reason. The previously truncated control now
checks the 27 remaining obligations too. Verify 400/403, unrelated
background responses and page errors before generalizing the helper.

## S8-202 · Observe the deadline and the next action together

CORE-286 uses a real owner context for revoking the prepared credential
and processing a synthetic program completion event. The employee opens
the profile in three states. The two facts belong to the same renewal
card. Their IDs and verdicts are separate. A single read checks a visible
matching appointment and the associated deadline and action. The service
returned an unchanged revoked qualification after awarding the badge.
All 37 UI bindings passed in 269 and 271. Six custom checks failed across
the three states. Control 270 added only earned.status. Never infer a
green case from UI binding counts.

[guidance.py](guidance.py) runs 11 guidance controls then compares calling
the same observer twice for separate fields with returning both fields
together. Ten sequential ABBA blocks, ten observations per block entry.
The initial blank page had no matching origin. The final probe uses a
local intercepted page with the stand origin and no network traffic.
Median per pair was 2.162 vs 1.075 ms with the card present and 2.172
vs 1.076 ms when absent. In a split-state control the first card had only
the deadline and the replacement had only the action. Separate samples
could report both true. The joint read rejected both states. This isolates
duplicate work on a synthetic card. The observed saving is about 1.1 ms
per pair. No whole-test speedup is inferred. Keep unrelated actions,
fresh API and DB reads outside any grouping.

## S8-203 · Compare a small batch with separate runs

[run.ps1](run.ps1) validates and prepares each plan before replaying
the selected pytest nodes on the same isolated stand. No parallel tests,
automatic retries or skipping red cases. Each run uses a new ID and
temporary directory. The scope was three employee scenarios.

| Run | Cases in order | pytest s | Failed assertions |
| --- | --- | ---: | ---: |
| 276 | practice | 11.62 | 1 |
| 277 | competency | 6.33 | 6 |
| 278 | knowledge | 27.45 | 17 |
| 279 | practice, knowledge, competency | 43.52 | 24 |
| 280 | competency, knowledge, practice | 43.10 | 24 |

Against the 45.40 s sum, pytest saved 4.14% and 5.07%. Both batches
ran after the individual trials. No correction for warming or host load.
The comparison excludes CLI preparation, inspection and rate-limit waits.
With only two orders and three red cases this does not establish a suite
speedup. Next use alternating blocks including clean cases and separate
the setup, assertion timeout, reporting and teardown costs. Do not combine
processes across isolation requirements or budget windows.

[batch.py](batch.py) requires disjoint single-case receipts, consistent
run IDs and integrity, exact plan, policy, source, outcome and expected
values, and every required observation. For each batch it confirmed
206 observations across three violated cases. 105/105 UI checks were
bound, 103 passed. In copies only, all 206 single omissions, 105 UI
substitutions, 206 expectation edits and three case deletions were caught
in 113.64 and 119.22 ms. Those are comparison times. Actual app actions
were unchanged. This local diagnostic does not grant assurance.

Plan digests for `training-learner.ru.core-<number>` in specs/learner-*.md

| Case | Plan | SHA-256 |
| --- | --- | --- |
| 284 | practice | 038129fc753ad176a871d1d2040673c293f8587af37ce0dd4be1483e47d27886 |
| 285 | knowledge | cbd2b4b71fa564047858048182bdbfdd6d89c654989307a6c0ead567afeeed53 |
| 286 | competency | 8f7c5fa43f77bd523c8ae22a9a14940598537dc3576306dc3de2c388732ac7be |

### Reproduction and handoff

From the isolated NextDish suite with credentials loaded by the script.
Use fresh IDs for new runs. The commands below show the actual selections.
The 276 reference was the final recovery in the practice controls.
The script currently returns 1 for red replays. Inspect each before
continuing. The 429 wait precedes the practice control series.

```powershell
$fw='D:/Projects/testence-s873'
$tv="$fw/.venv/Scripts/python.exe"
$app='D:/Projects/ai_rest_gid/.venv/Scripts/python.exe'
$audit="$fw/docs/audits/2026-12-22/learner-live"
$env:TESTENCE_DEBUG_PORT='0'
$env:PYTHONUTF8='1'
pwsh -NoProfile -File ./stand/start.ps1 -AppPython $app -BuiltFrontend
uv run --no-project --python $app python -m stand.login_window
& "$audit/run.ps1" -RunnerPython $tv -RunId nd058-274 -Cases practice
& "$audit/run.ps1" -RunnerPython $tv -RunId nd058-275 -Cases practice -Control practice-wrong-review
& "$audit/run.ps1" -RunnerPython $tv -RunId nd058-276 -Cases practice
& "$audit/run.ps1" -RunnerPython $tv -RunId nd058-277 -Cases competency
& "$audit/run.ps1" -RunnerPython $tv -RunId nd058-278 -Cases knowledge
& "$audit/run.ps1" -RunnerPython $tv -RunId nd058-279 -Cases practice,knowledge,competency
& "$audit/run.ps1" -RunnerPython $tv -RunId nd058-280 -Cases competency,knowledge,practice
$env:PYTHONPATH="$pwd"
uv run --no-project --python $tv python "$audit/batch.py" 279 276 278 277
uv run --no-project --python $tv python "$audit/batch.py" 280 276 278 277
uv run --no-project --python $tv python -m stand.review_ui runs/nd058-280 specs/learner-practice.md specs/learner-knowledge.md specs/learner-competency.md
uv run --no-project --python $tv python -m stand.probe_competency
uv run --no-project --python $tv python "$audit/guidance.py"
```

Local receipts are runs/nd058-<id>/run.jsonl, .local/nd058-<id>-inspect.json
and .local/nd058-<id>-replay.log in the isolated checkout. Diagnostic
files under Testence outputs/s8155-20261221 include cmp-261-262.json,
cmp-269-270.json, cmp-274-275.json, ui-280.log, batch-279.log,
batch-280.log, probe-286-201.log and guidance-202.log. NextDish harness
1321 passed in 9.74 s, 152 tests collected in 7.09 s. Cleanup confirmed
27 archived workspaces, deactivated owners and 43 inactive staff accounts.
The stand stopped after 280, all three containers exited cleanly and all
nine ports were free. Next recheck CORE-285 after the access correction
using a fresh ID with `-Cases knowledge`, then repeat the focus control.
New P0 work starts at CORE-289. INTL and a full 152-case run remain open.
No changes to Testence runtime or CI.
