# CORE-285 · Publication access, exact citations and recent history

21 December 2026. Windows, Python 3.13.11, Testence 0.1.0 at 066b781,
Playwright 1.62.0, headless Chromium, Node 22.22.0, PGlite 0.3.15.
NextDish target 04f436f9, frontend tree da400a5d, tests 6593d720 on
`codex/nextdish-testence-local`. Scope is tests_e2e/testence.
Plan specs/learner-knowledge.md, claim and scenario `training-learner.ru.core-285`.
Digest `sha256:cbd2b4b71fa564047858048182bdbfdd6d89c654989307a6c0ead567afeeed53`.
All 68 assertions are required, including 32 UI, nine API and 27 custom.
The live test uses test_learner_knowledge.py, learner_knowledge.py,
knowledge_evidence.py, stand/team.py, stand/team_session.py and
stand/knowledge_{samples,seed}.py. See LEARNER.md for the live commands,
testence.json for readiness and the focus control, PLAN.md for scope.

## S8-195 · Exercise the audience rule with synthetic data

[knowledge.py](knowledge.py) runs the actual seed, learner repository
statements, service methods and independent fixture reads against a disposable
database using the [local driver](README.md). The adapter handles SQLAlchemy
parameter binding, row hydration and client timestamps. Event and rate limit
dependencies are doubles. Synthetic data only. The first seed required an
explicit status cast. After correction the scope check failed despite a
valid employee, no primary or secondary director position, two general
publications, one draft and one director publication. The command rolls
back and writes the synthetic projection before the final assertion.

The first version read the second public document again before the negative
cases. S8-198 aligned the history with the browser by returning to the saved
first document and reading the final history through the service too.
The final run executed 58 repository statements across a schema of 22 tables
and 37 foreign keys. The service returned three entries, one result for
the restricted title and the restricted document. Draft search was empty
and reading it raised TrainingNotFoundError. Repeating the bookmark left
one row. Final service and DB recent IDs were 1304, 1301, 1302 instead
of 1301, 1302. Exit 1 at `knowledge scope`. The 404 and 200 in the synthetic
feed encode service outcomes. Real HTTP, authentication, migrations and
cleanup remain unverified.

## S8-196 · Distinguish a citation from its visible result

In stand/probe_knowledge.py the real Vue bundle runs with intercepted
requests and WebSockets. The default and service modes propagate errors.
The explicit controls compare exact failure sets and fail on any drift.
The projection feeds selected service responses to the client. The
transport, timing and intermediate browser history are simulated.

In the control fixture the URL, selected chunk and focus were right, yet
the heading was below the viewport after the contents click. Its top was
1796.55 px in a 720 px viewport and 329.55 px after reload in a diagnostic
run. The test samples after two animation frames without scrolling or
retrying. Profile state also disappeared after each 404. Waiting only
for an inline error initially timed out. Observing all three terminal
screens now lets the independent profile and non-disclosure assertions
report both problems.

The final five trials used one build of 2.473 s and separate sessions.
Total wall time 37.414 s. Base and recovery reported jump.target,
draft.profile and position.profile. Moving focus added deep.target.
Reversing the list added recent.safe, recent.cash and order. Losing the
star added retained. The reversed case took 13.754 s versus 3.894 s on
recovery. Two failing text checks each have a 4500 ms budget. This is
a useful performance lead even though one trial cannot isolate overhead.

## S8-197 · Wait for both titles on the same screen

[recent_wait.py](recent_wait.py) measures Playwright directly on a
synthetic two-button page. Each exact escaped title must be visible and
the sole child at the intended position. The candidate uses one main
locator with two relative has filters. A timeout is always red. Subsequent
diagnostic counts cannot turn it green. The baseline uses two separate
visible waits. Each wait has 500 ms. Sequential ABBA, three blocks for
the valid pair and one per adverse case. Median wall times in ms follow.

| Case | Separate | Together | Observed |
| --- | ---: | ---: | --- |
| Valid | 10.31 | 6.34 | Both pass |
| Reversed | 1019.84 | 515.12 | Both positions fail |
| Extra suffix | 513.94 | 511.04 | Second fails |
| Hidden | 514.67 | 509.80 | Second fails |
| Duplicate | 510.18 | 519.12 | First fails |
| Disjoint states | 216.72 | 510.29 | Separate waits miss the defect |

For disjoint states the first title is correct until a single update
160 ms later replaces it and supplies the correct second title. The pair
never exists. A shared wait detects this. The real scenario already has
a full-list check too. Keep it. The 49.5% saving on reversed titles is
local to this microbenchmark. The duplicate case regressed by 8.94 ms.

Candidate for the implementation branch. Introduce explicit groups for
read-only siblings under a unique scope with a shared deadline. Preserve
each reviewed assertion ID, action boundary, exact match, failure timing
and independent business reads. Require visible, unique matches in one
observation. Never group across navigation, user actions, frames or
independent eventual outcomes. Capture diagnostic state at failure because
later reads can drift. Reject automatic grouping. Before integration,
run at least ten paired blocks on stable and changing real screens,
including transient overlap, slow second row, duplicate and detached
parents, and reversed ordering. Require no lost failures or false greens,
at least 30% savings on double failures and no more than 5% regression
on successful group p95. This prototype emits no assurance receipts.

## S8-198 and S8-199 · Replay the history and challenge each action

[knowledge_actions.py](knowledge_actions.py) compares base and recovery
receipts from the controls only. It checks every UI binding and the actual
action windows on each. All 32 UI bindings matched. Removing each of 19
fills or clicks, or substituting a verification in the operation metadata,
was rejected 38/38 on each copy in 24.68 and 25.45 ms. The two repeated
history clicks and all four searches matter. This does not certify the
custom checks, reload or API evidence.

The final strict projection failed at initial, catalog, jump.target,
draft.profile, position.response, position.empty, position.cards,
position.denied, position.hidden, position.profile, final.two and
final.order. S8-199 repeated this after extracting the synthetic recent
response helper for lint. The final controls are in stand/check_knowledge.py.
1276 harness checks passed in 8.38 s. Pytest collected 151 in 4.23 s.
Plan preparation took 22.528 s, exit 3, six of 26 project checks ready.
Only login blocked this scenario. Team fixture readiness passed.
The last launch attempt nd058-257 stopped before replay. No new live ID.
Repeat the RU procedure in LEARNER.md once the isolated stand returns,
then compare knowledge-wrong-focus and a new recovery. Keep INTL open.

## Reproduction

Run sequentially from the NextDish suite with local setup from its README
and the disposable PGlite driver already installed under $z/pg179.
Keep all output in ignored local paths. The two strict commands below
currently exit 1. The raw synthetic responses stay local.

```powershell
$fw='D:/Projects/testence-s873'
$z="$fw/outputs/s8155-20261221"
$tv="$fw/.venv/Scripts/python.exe"
$app='D:/Projects/ai_rest_gid/.venv/Scripts/python.exe'
$a="$fw/docs/audits/2026-12-21"
$env:TESTENCE_DEBUG_PORT='0'
$env:PYTHONUTF8='1'
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$env:PYTHONPATH=(Resolve-Path ../..).Path+";$pwd"
uv run --no-project --python $app python "$a/learner-cycle/knowledge.py" "$z/pg179" "$z/knowledge-198.json" *> "$z/knowledge-198.log"
Remove-Item Env:PYTHONPATH
uv run --no-project --python $tv python -m stand.probe_knowledge --projection "$z/knowledge-198.json" *> "$z/probe-285-199.log"
uv run --no-project --python $tv python -m stand.probe_knowledge --controls *> "$z/probe-285-198-ctrl.log"
$env:PYTHONPATH="$a/banquet-cycle;$pwd"
uv run --no-project --python $tv python "$a/learner-cycle/knowledge_actions.py" *> "$z/knowledge-actions-198.log"
Remove-Item Env:PYTHONPATH
uv run --no-project --python $tv testence plan validate specs/learner-knowledge.md --json
uv run --no-project --python $tv testence plan prepare specs/learner-knowledge.md --http-workers 2 --json > "$z/knowledge-198-prepare.json"
Set-Location $fw
uv run --no-sync python docs/audits/2026-12-21/learner-cycle/recent_wait.py *> "$z/recent-197.log"
```

See LEARNER.md for registry, collection and harness commands. Local receipts
include harness-199.log and collect199.log. The full framework runtime is
unchanged. Only isolated audit scripts and documentation changed here.
