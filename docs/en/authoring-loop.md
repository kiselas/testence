# Short authoring iterations

See [UI quality](ui-quality.md) for shared discovery with `plan batch`,
case isolation and CI enforcement with `--ui-plan`.

Start in the repository containing the application's `testence.json` and tests.
This framework repository contains synthetic examples and benchmark corpora. It does
not bundle private application pilots. Older consumer projects may still carry the
Exhibit or `stf_autotests` names; their settings, auth and seed adapters belong to that
consumer project. Use `testence` for the current package/import/CLI.

## Map the page once

```bash
testence explore /host-templates --project . --profile dev2 --json
```

Use a profile that actually exists in `testence.json`. The command uses configured
authentication and returns a redacted ARIA tree, candidate Targets with match counts,
and visible `data-key` rows. It performs no clicks and produces discovery data, not
verified test assurance. It closes its engine on exit. For menus and dialogs that must
remain open across observations, use the persistent MCP `testence_snapshot`,
`testence_click` and `testence_fill` session. A uniqueness count applies to the observed
page; it is not a guarantee about a later state.

## Start with kit hints or draft actions from a full map

```bash
testence explore /routers --components-only --json
```

For Koobiq, MUI Autocomplete, Ant Design Table, Vue dialogs, Angular Material
Select, react-select, React Flow and other [kits](kits.md), this keeps the
ARIA tree and component hints and skips ordinary locator counts and row reads.
The response has `components_only: true`, an empty `elements` array and no `rows`.
Review positional hints, ID-only inputs and duplicates. For duplicates,
`hint_occurrences` counts identical hints in the response. Check the actual
match count on the page separately. Recognition is bounded.
An empty list does not prove that the page has no controls. Use the full map
when choosing a scope or working with native fields, including Vue and Angular forms.

```bash
testence explore /widgets --json > widgets.json
testence plan skeleton cases/widgets.md --snapshot widgets.json --plan specs/widgets.json --tests tests_e2e --json
```

Use one full, redacted map for the relevant screen and review each
`cases[].suggested_actions` entry. A single exact role/name pair with one match
can fill in a button for `Click "Save".` or a textbox for `Type "W-1" into the Name field.`
The input value comes from the case. The generator ignores Python snippets in the map.
It preserves edited files. A suggested action may belong to a kept file.
`cases[].assertions_to_review` lists each original expectation with its claim and assertion IDs.
Unsupported or ambiguous addresses and **all** assertion targets remain TODOs.
For a disabled button, check the disabled state. Visibility alone is insufficient.
Prove persistence with a fresh independent read. Validate and prepare the plan,
then exercise the reviewed test against healthy, defective and restored states.

## Scope controls, then run exactly one case

```python
from testence.engine import Target

IMPORT = Target("role", "dialog", name="Import")
CLOSE = Target("role", "button", name="Close", within=IMPORT)
NAME = Target("role", "textbox", name="Name", within=IMPORT)

def test_import_name(ex):
    # Navigate/open/select using the application's actions first.
    ex.expect_value(NAME, "suggested-name")  # wait for the app's known suggestion
    suggested = ex.input_value(NAME)        # one strict read, may return an empty string
    ex.fill(NAME, "chosen-name")
    ex.expect_value(NAME, "chosen-name")
    ex.click(CLOSE)
```

`within` is a Target and may itself be scoped. It preserves strict matching. Use a
stable row ID/container to distinguish a table entry from a toast. `nth=0` remains
an explicit choice; the framework never selects the first duplicate automatically.
Failure diagnostics list the first three match texts with their indices.

```bash
testence status --project . --json
testence debug tests/test_import.py::test_import_name --project . --json
```

The debug command collects in a separate process and refuses more than one case by default. It checks selected node IDs and test-file hashes again before execution; collection still imports tests and conftest. It returns bounded failure ARIA/triage, evidence paths and phase timings. `--timeout` applies separately to collection and replay. MCP exposes the same loop as `testence_status` and `testence_debug`.

Be careful when a debug file imports helpers. `from test_x import *` imports test
functions too, so pytest may collect the whole suite again. Keep helpers in a module
whose name does not start with `test_`. Read the failed case's `pack/aria.txt` and
`TRIAGE.md` before rerunning; do not run the whole suite to debug one target.

For repeated edits, the existing opt-in warm loop retains the engine while renewing
pytest sessions, fixtures, run IDs and evidence:

```bash
testence watch --warm -w tests -- python -m pytest tests/test_import.py::test_import_name -q
```

This does not preserve arbitrary fixture state or bypass authentication. For an
explicit attached browser profile see [fast authoring](../../README.md#fast-agent-authoring).

### The warm loop for one case, measured

What a warm iteration keeps: the Python interpreter, pytest and Testence imports, and
the browser and its driver (`TESTENCE_WARM_ENGINE=1`; the engine is closed once, by
`close_warm_engine`, when the loop stops). What it renews: the pytest session, every
fixture, the run ID and evidence, and the browser context: each test starts from
`reset_session()` with no cookies or storage. Project modules under the watched roots
are evicted before each rerun, so a saved edit is what runs. A form login therefore runs
again on every iteration, as it does in a fresh process; it is part of the test. Where a
login is too slow to repeat, a saved session (`auth: storage-state`, see
[Authentication](auth.md)) starts each new context signed in.

Every run prints its exit code and wall-clock time:

```text
[watch] run 2 exit 0 in 2.2s
```

Measured on the bundled examples (a scratch copy of `examples/` with its synthetic app),
Windows 11, Python 3.12.4, `TESTENCE_BROWSER_CHANNEL=msedge`, headless, on a host that
was running other browser suites at the same time. Cold is a fresh
`python -m pytest … --testence-headless` process, timed from start to exit. Warm is
`testence watch --warm -w examples -- pytest … --testence-headless`, with the test module
edited (one `intent` string changed) between runs; the changed intent appears in the
next run's `run.jsonl`, and no warm run launched a browser.

| Scope | Cold, fresh process | Warm run 1 | Warm run 2 | Warm run 3 |
|---|---|---|---|---|
| `examples/test_login_flow.py::test_login_form_grants_access` | 6.0 s, 7.1 s, 7.2 s | 7.9 s | 2.2 s | 1.8 s |
| `examples` (5 passed, 1 skipped) | 28.8 s to 172.6 s over six runs | 26.1 s | 9.1 s | 6.2 s |

The first warm run pays the same start-up as a cold one; from the second run on, an
iteration of the whole examples directory stays under 10 s while a cold run of it takes
at least 25 s on this host. Cold timings varied widely under the concurrent load (one
cold run also failed on a 10 s `goto` timeout of a local `file://` page), which is the
other reason to keep the browser: a warm iteration does not repeat the launch that the
load slows down. Accept the result with a fresh process all the same, as above.
Finish acceptance with a fresh process and clean seed. Parallel runs require a
worker-specific data namespace and independently verified cleanup; they are not
automatically safe for every application.

## Windows and application-specific work

Prefer PowerShell or Python entry points. In Git Bash export `MSYS_NO_PATHCONV=1`
before passing routes beginning with `/`. Set `PYTHONUTF8=1` when printing Unicode,
and `TESTENCE_BROWSER_CHANNEL=msedge` on hosts where Edge is the working browser.
`explore` JSON uses ASCII escapes and decodes back to the original Unicode.

Open a row menu before calling `ex.download` on its download item. Wait for a specific
row after debounced search, and for the application's known field suggestion before
overwriting it. A generic "stable field" delay cannot prove that another update is
not scheduled. The framework does not retry fill or click to hide a race.

Response adapters are defect injection. `ex.rewrite_response("*/api/import", transform, method="POST")` lets the browser send its original request and transforms JSON at the CDP response stage. Synthetic fetch/XHR controls prove exact multipart file bytes, one server receipt, preserved status and compatibility with authorization headers. Adapted traffic is marked mocked and cannot prove persistence or deployed-product compatibility. `ex.route` remains static.

This adapter is Chromium/CDP only, buffers JSON up to 2 MiB (the body is fetched before this bound is checked), and rejects overlapping rules, non-JSON, HEAD, redirects, 204 and 304. A transform failure aborts delivery and fails the recorded step; it never resends the request. Context reset removes adapters. Service workers, out-of-process frames and streaming responses have no acceptance proof in this cycle.

## Observe outcomes instead of guessing

```python
with ex.expect_outcome(
    {"rejected": TOO_LARGE_TOAST, "report": IMPORT_REPORT},
    expected="rejected", timeout_ms=3000,
) as outcome:
    ex.click(IMPORT_BUTTON)
```

All declared results must be absent before the action. The action executes
once and observation waits until one appears. Conflicting results fail.
A deadline means no result was observed in time. Keep the product assertions
and independent server reads. Choose the timeout from the product contract.

Playwright checks multiple semantic alternatives together, including semantic
`within` chains. You can mix in simple CSS targets directly in the same page
or frame, such as `#saved`, `.panel .error` or `[data-state="failed"]`.
If any alternative uses a position, CSS in a `within` chain, an unquoted
attribute value, a pseudo-class or an explicit selector engine, the entire
set uses separate strict reads. A changing screen can then hide a conflict
between reads. Even one combined query observes only the instant it runs.

Before assuming names are case-insensitive, probe `Twin` and `twin` with the authoritative API and cleanup both. For a 10 MiB boundary, use exact byte sizes (10 * 1024 * 1024), including boundary and boundary + 1, and wait for the declared response/toast.

## Declare isolated parallel replay

A consumer profile can declare `extra.parallel` with `enabled: true`, `accounts: "isolated"` or `"non-revoking"`, and `cleanup: "asserted-absence"`. Every selected case must have `@pytest.mark.testence_parallel` and request the existing `testence_namespace` fixture. Use its marker in created data and assert authoritative absence after cleanup. These declarations are gates, not independent safety proof.

```bash
testence debug tests/test_import.py --project . --workers 4 --allow-multiple --json
```

If any selected case has an `xdist_group` marker, set `--dist loadgroup` in
the project's pytest `addopts`. Merge it with the existing options. For example,
in `pytest.ini`:

```ini
[pytest]
addopts = --dist loadgroup
```

`testence debug` and MCP `testence_debug` check the effective distribution
mode, including overrides in `PYTEST_ADDOPTS`. With multiple workers, an
ignored group stops debug before test bodies run (exit 2). Request multiple
workers explicitly. If project options already enable xdist, use `-n0` in
`PYTEST_ADDOPTS` for serial debug. Ordinary pytest warns about ignored groups
when Testence records the run. It does not enforce the debug policy.

Debug checks each worker's selection against preflight before scheduling.
JSON shows `dist`, `distributed` and `xdist_groups`. For grouped tests,
`group_assignments` lists the unsuffixed pytest ID, the group names and the
workers observed in the ledger. An empty worker list means no matching start
was recorded. `group_key` is the scheduler key. xdist 3.6 uses the closest
marker. Since 3.7 xdist combines sorted group names with underscores.
All declared groups are checked for changes before execution.

The phase report separates pytest setup/call/teardown, nested browser/auth/recording/close phases, and engine wait operations. Startup subphases are also nested; never add these totals. Summed worker time is not parallel wall time. 36 navigations at 2.4 seconds are 86.4 seconds, or 25.1% of a 344-second serial run. No universal four-worker speedup is promised.

Seed/create/delete semantics and downloaded-file server validation require the
application's API contract. Keep these adapters in the consumer project and verify
cleanup with its authoritative absence predicate; a successful DELETE status alone
does not establish absence.

## Reuse only the owned browser process

For several independent cases in one pytest session, `--testence-browser-reuse`
(or boolean `extra.browser_reuse`) keeps one browser/driver per worker and gives each
case a new context, authentication and page. Cookies, local/session storage, headers,
routes and evidence buffers are isolated; each case still navigates normally. Trace
and video policies remain per case. The final worker shutdown is included in run wall
time. This avoids repeated process launch/close, not reloads within a case.

```bash
testence debug tests/test_import.py --allow-multiple --reuse-browser --json
python -m pytest tests/test_import.py --testence-browser-reuse --testence-headless
```

MCP `testence_debug` accepts boolean `browser_reuse`. This mode rejects attached,
persistent-profile and warm sessions. Default replay retains a fresh browser per test.
Browser-wide settings/crashes need that default process isolation; a new context does
not provide a new OS process. Reuse offers little benefit for a single case. Keep
worker data namespace and cleanup assertions when adding `--workers 4`.

Shutdown reports `context.close`, `browser.process_close` and `driver.stop`, nested
inside the owning close phase. Worker-level `browser.worker_start/close` are separate
from per-case `context.fresh/release`. Failed authentication also reports duration and
`ok=false`. Internal close errors remain visible even under best-effort cleanup.

Measure a synthetic comparison with `python bench/browser_lifecycle_latency.py
--cases 8 --workers 4 --check` in the framework repository. `--check` verifies identical
context/namespace assertions and exact launch/close counts; timings are a host-specific
diagnostic, not an automatic acceptance budget or a private-pilot measurement.

## When each new context repeats a large frontend load

Time the navigation and the first meaningful result **together**. A short
navigation can still leave hundreds of development modules to load before
the page is usable. Check script counts and transferred bytes in a local
trace alongside the time to the expected heading. Keep any host or resource
names out of shared summaries.

When testing a pinned frontend revision, compare the development server
with a fresh local build served through the same API proxy. Keep the
origin, regional settings, backend, worker count, browser contexts,
authentication and checks fixed. Verify which assets actually loaded.
Run both orders, separate login gates from pytest time and charge the
build once per revision. For example, a 6 s build paid for by a 0.4 s
saving per case breaks even after 15 cases. Rebuild whenever the tested
code or build settings change. Keep the development server for live edits
and for cases that exercise its behavior.

Check the same variants, action order, UI bindings, independent reads
and known failures. Investigate every changed expectation separately.
A faster run that loses a required check is a coverage gap.
The [NextDish measurements](../audits/2026-12-21/visibility-window/heading.md)
show how to distinguish resource loading, layout and role confirmation.

## When the independent read starts a new process

Time the interpreter startup and imports separately from the query.
If the same test needs several reads, measure a helper dedicated to
that one fixture. Keep each query independent. Open a new connection
and transaction, check the owner and entity, read the current value,
and close the connection before replying. Keep writes and cleanup
separate. Require a matching request number and operation, fail on
stale or malformed replies, and stop the process at teardown.

Test freshness by changing the fixture from a second process between
reads. Expect the new seed and compare with a separate read. Charge
helper startup and shutdown to the trial. A speedup for six queries
may be smaller across the [whole cycle](../audits/2026-12-21/visibility-window/cycle.md).
Keep the UI action, visible outcome and independent read bound as before.
