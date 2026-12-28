# Reporting: exporters over the ledger

Testence produces one artifact of record per run — `runs/<run-id>/run.jsonl`
([schema `testence/2`](evidence-schema.md)). Everything a human or a platform reads is
rendered *from* it: the [HTML report](adr/0005-html-report.md), `metrics.json`, and
the reporting formats described here.

No reporting library is imported anywhere in the framework, and no test calls a
reporting API. Capture is ambient — steps carry the intent sentences the DSL already
records — so a call site cannot forget to report, and there is no second version of
what happened. The reasoning, the alternatives and the tripwires are in
[ADR-0013](adr/0013-reporting-as-export.md).

## Inspection with timing

Use `testence inspect runs/after --timing` to see the outcome, assurance,
evidence pack locations and time breakdown together. The command validates
the ledgers once and uses the same attempts for both reports. It reads
the files again on the next invocation.

Add `--json` for one document. The inspection fields stay at the top
level, including the three highest ranked entries per limited profile
list. The `timing` field contains the usual `testence timing runs/after
--json` report with its default limit of 15. Use `timing` separately
for custom limits, anonymous aggregates or a comparison. The inspection
comparison options are mutually exclusive with `--timing`.

## Comparing variants and assertions together

Run `testence inspect runs/after --compare-all runs/before --json` when
both runs have bound checks. Each ledger file is read once per side.
The `variants` and `assertions` objects match the two individual reports
below. Assertion identifiers are included. Expected and actual values
stay out of the report.

- Exit 0 means no reported changes, even if both runs contain the same failures.
- Exit 1 means `changed=true`. Inspect both sections. A passing addition,
  an improved status or a changed assertion within a still failing test
  all warrant review.
- Exit 2 means at least one comparison was refused. There is no partial
  output. For example, repeated executions of a variant in xdist
  `--dist=each` can be compared by worker with `--compare-variants`
  but remain ambiguous for bound assertions.

The three flags are mutually exclusive. None establishes a passing run
or equivalent performance workload.

## Checking for missing pytest variants

Run `testence inspect runs/after --compare-variants runs/before --json`.
This also works for tests without a plan. The baseline is **before**.
Read `current_outcomes` even when `preserved` is true. Unchanged failures
and skips still count as preserved.

- Exit 0 means every earlier identity kept its execution status and all
  additions passed. Exit 1 requests review for any removal, status change
  (including a fix), or new non-pass.
- Exit 2 means the comparison was refused. Use complete single-attempt
  pytest runs in the same configured project, with current evidence,
  no injected control,
  no deselections, collection skips or unresolved test plan entries,
  and matching collections across workers. An incomplete
  run cannot establish which variants were removed.
- Identity includes the case, variant and full recorded node ID. Load
  balancing can move an item. With `--dist=each` the worker is part of
  identity and both runs must use that mode.

Look up each `event_id` at `test.end` in the indicated run. For example,
`gw3:37` is sequence 37 in `run-gw3.jsonl`. A `variant_id_changed` row
explains one removal and one addition already counted in the totals.
Only a unique unmasked node ID within that case and scope can link them.
Ambiguous names leave separate rows. The comparison uses recorded
identities and cannot distinguish values hidden behind identical evidence.

This diagnostic does not establish assurance or equivalent workload.
Use `--compare` or `--compare-all` to check bound assertions. In a
[24-test example](../audits/2026-12-23/collection-guard/variant-comparison.md)
two assertion outcomes changed while all test statuses stayed the same.

## Comparing assertions

Run `testence inspect runs/after --compare runs/before --json` when two runs
have the same failure count. The baseline is **before**. Follow the
`first_failure` event IDs within each ledger to see which bound assertion
failed first. An earlier failure can prevent later checks from running.

Even when test statuses agree, review these reasons in `--compare`
or the `assertions` section of `--compare-all`.

* `ui_actions_changed` flags a change to the sequence or recorded
  properties of click, click_with, fill and select operations in a variant.
* `ui_check_changed` flags a change to the assertion method, engine
  or relationship between browser contexts.
* `ui_action_position_changed` flags a check moving relative to actions.
  For instance, the test might now check the result before clicking.

Review the changes against the [approved UI plan](ui-quality.md).
A comparison cannot reveal an action omitted in both runs. These signals
do not establish the typed text, selected value or click_with modifiers.
Dynamic targets can cause differences.

For a changed variant, `failed_steps` gives the first and last failed
`step.end` event IDs per attempt, when available. They may point to a
failed browser launch before a cleanup assertion, or a later failed
action that prevented cleanup. Inspect each ID in its own ledger. These
are chronological hints only. Labels, errors and targets stay out of
the report. Step IDs alone never trigger a change.

The summary counts required observations, including failed ones. Within a
shared case and variant, `lost_required` and `restored_required` refer to
the same claim and assertion required on both sides. A check missing in
both contributes to neither change count. The report lists additions and
removals of whole variants separately from declaration, requirement, oracle,
digest and outcome changes. `expected_changed` compares recorded, sanitized
JSON expectations for checks reached in both runs. Seeds can change them.
Neither expected nor actual values appear in the report. Zero counts are omitted.

Use ordinary, complete runs of one project with one attempt per variant
and bound assertions. Each variant must be a verified pass or a violated
failure. Damaged ledgers, controls, deselections, ambiguous or incomplete
attempts return exit code 2. Exit code 0 means the comparison ran, even
when checks disappeared. Keep the approved UI plan and assurance gate.

## Stability across runs

`testence metrics runs/r-a runs/r-b -o metrics.json` adds a `stability`
section with schema `testence/stability/1`. Start with `stability.ordinary`.
If one of ten comparable cases changed its first-attempt outcome, the result
is `{"compared": 10, "different": 1, "rate": 0.1}`. With no comparable pairs
the rate is `null`. Zero means the observations agreed. Two identical failures
also give zero. Check execution and assurance separately.

### Declaring conditions

For new runs, configure the start and end reads of a target that exposes
its build, fixture version and explicit experiment kind.

```json
{
  "target_info": {
    "path": "/api/info",
    "fields": {
      "build": "/revision",
      "dataset": "/fixtures/version",
      "stability_kind": "/experiment/kind"
    }
  }
}
```

For saved runs, supply a `series.json` keyed by exact ledger run IDs.
Use `ordinary` for normal runs, `defect` for a named negative control and
`restored` for a restored target. Use public version identifiers. Keep
environment values, raw datasets and private addresses out of the manifest.

```json
{
  "schema": "testence/series/1",
  "runs": {
    "r-a": {"kind": "ordinary", "build": "rev-a", "dataset": "seed-4", "page_reuse": "test"},
    "r-b": {"kind": "ordinary", "build": "rev-a", "dataset": "seed-4", "page_reuse": "test"},
    "r-c": {"kind": "defect", "control": "drop-save", "build": "rev-a", "dataset": "seed-4", "page_reuse": "test"}
  }
}
```

```bash
testence metrics runs/r-a runs/r-b runs/r-c --series-manifest series.json -o metrics.json
```

The manifest fills missing labels. When the ledger has `target.info`,
both reads must agree. Changed builds, unreadable endpoints, conflicting
labels and incomplete runs stay visible outside the calculation. A recorded
`run.start.control` always denotes a defect. For older runs supply the actual
`page_reuse` mode (`test` or `module`) if missing. A manifest cannot replace
missing project, case or variant IDs or test, plan and policy digests.

### Reading the report

- `series` separates environments, worker counts, profiles, browser channels,
  isolation settings, builds, dataset versions and controls. Each case variant
  needs two completed observations with the same revisions. The ordinary
  rate pools numerators and denominators across ordinary series. The same
  case in two revisions can contribute twice.
- `changes` lists differing first outcomes by case and run ID.
  `single_observations` counts singletons. Diagnosing a cause requires
  a separate review of the evidence.
- `runs` separates final `execution` from `first_attempts`, retries, recovery,
  infrastructure errors, missing cases relative to the series and exclusion
  reasons. A run can contribute to multiple `excluded_runs` reasons.
- Use one source per invocation. `duplicate_run_ids` counts repeated inputs.
  Conflicting copies are excluded. Duplicate manifest keys or unknown run
  IDs yield exit code 2.
- Legacy `interaction_flake_rate` and `flaky_tests` still count status changes
  at the same test code hash and passes after retries across conditions.
  Use `stability` for comparisons within a build.

## Exporting a run

```bash
testence export --list                          # what is registered
testence export runs/r-20260827-083736-29ae2f --to allure
testence export runs/r-20260827-083736-29ae2f --to ctrf -o build/ctrf
```

Without `-o`, output lands in `<run-dir>/<name>-results`.

Repeat `--to` to prepare multiple formats from one finished run. Add
`--html` for the same standalone report as `testence report`.

```bash
testence export runs/r-local --to allure --to ctrf --to junit --html -o build/reports
```

With multiple exporters or `--html`, `-o` sets the parent directory.
The example creates `allure-results/`, `ctrf-results/`, `junit-results/`
and `report.html` under `build/reports`. Without `-o` the parent is the
run directory. For one exporter alone, `-o` still names its exact directory.
For HTML alone use `testence report`.

The HTML summary counts each variant's final outcome once in **tests**.
**Attempts** counts the cards below, including earlier attempts marked
`RERUN`. **Reruns** counts those earlier attempts. For example, two
variants with one retry give two tests and three attempts. A dash means
the measurement or count is unavailable. A target change and an incomplete
run each have their own warning.

In Python, `testence.export.export_many(run_dir, ["allure", "junit"], out_dir, html=True)`
returns a flat list of paths. The batch reads and redacts the ledger once.
Exporters run in order with independent models. Attachments are read on
demand, so keep the input directory stable. A new request reads the ledger
again. Names must be unique ignoring case. Unknown exporters fail before
writing. A later write failure can leave partial output. Use a fresh output
directory when changing attachment policy because old files are retained.

Export applies the run's redaction policy again to every event and text attachment
([configuration](configuration.md#redaction-and-screenshot-masks)), so a run written
before a rule existed does not leave in clear text. The run directory itself is never
rewritten. `--attachments` chooses which pack files an export ships: `full` (default,
redacted), `minimal` (no `network.jsonl`, `aria.txt` or screenshot), `none`, or `raw`:
`full` plus the unredacted trace, video and binary attachments. A trace holds the typed
password, headers and bodies, so neither the default export nor the live Allure stream
ships it; ask for `raw` where the data may leave the machine.

| exporter | writes | carries |
|---|---|---|
| `allure` | `<n>-result.json` per attempt, fixture containers, attachments, `environment.properties`, `categories.json` | allure-pytest-compatible identities, `@allure.*` and marker metadata, suite tree, readable redacted parameters, failed/broken status with full trace, owner/risk/requirement/issue links, nested steps and redacted evidence |
| `ctrf` | `ctrf-report.json` and `attachments/` | CTRF's own fields: steps, suite path, labels (identity, Allure labels, case ids), parameters, trace, attachments, start/stop; Testence identity and assurance in `extra` |
| `junit` | `junit.xml` and `attachments/` | one suite per file, `<failure>`/`<error>`/`<skipped>` as Allure splits failed and broken, `testence.*` identity and case-id properties, step intents and `[[ATTACHMENT\|path]]` lines in `<system-out>` ([ADR-0028](adr/0028-junit-exporter.md)) |

`pytest --junitxml=…` stays the simplest choice when a job only needs pass/fail.
`--to junit` adds what that file cannot carry: the identity, case ids, steps and
evidence. Its XML is pytest's default dialect (`junit_family=xunit1`).

### Test-management case ids

Declare the case a test implements in the systems your team reports into; the ids
travel with every export:

```python
@pytest.mark.testence(tms={"testrail": "C1042", "xray": "SHOP-12"})
def test_checkout_charges_the_card_once(ex): ...
```

| System key | JUnit property | Also |
|---|---|---|
| `testrail` (`C123` or `123`, one or more) | `test_id` — `trcli`'s property case matcher; plus `testrail_result_step` per leaf step and `testrail_attachment` per evidence file | Allure label, CTRF `labels["tms.testrail"]` |
| `xray` (one Test key, `PROJ-12`) | `test_key`, and `requirements` from the PlanSpec | Allure label, CTRF `labels["tms.xray"]` |
| any other lowercase name | `tms.<system>` | Allure label, CTRF `labels["tms.<system>"]` |

Property names follow the `trcli` and Xray JUnit documentation. `test_id` means a
TestRail case in `trcli` and a numeric issue id in Xray, so declare only the systems a
report is meant for.

### Manual cases in Markdown files

A team that keeps its cases in Markdown (the formats `testence plan skeleton` reads:
a table, or `### N. title` sections) marks a test with the cases it automates and
names the files in `testence.json`:

```python
@pytest.mark.testence(tms={"cases": ["SHOP-12/3", "SHOP-12/4"]})
def test_checkout_charges_once(ex): ...
```

```json
{"cases": {"paths": ["cases/*.md", "../qa/cases/*.md"], "key": "^[A-Z][A-Z0-9]*-[0-9]+"}}
```

A case's id is `<key>/<number>`: `key` is matched at the start of the file name
(`SHOP-12-checkout.md` gives `SHOP-12`), and a file whose name does not match uses its
name without the extension. `testence cases` lists every case with its tests and
outcome:

```bash
testence cases --project .                                  # from a collection, nothing runs
testence cases --project . --run runs/r-local --markdown    # outcomes of a run, a table per file
testence cases --project . --json -- tests_e2e/checkout     # what a collection selects
```

Each file says how many of its cases are automated; a case with several tests shows
the worst outcome, one without a test `not_automated`. A `- Priority: High` line under
a case heading is read as its priority, and a `- Removed by: ...` line takes the case
out of the counts. The run's target build ([configuration](configuration.md#the-targets-build))
heads the Markdown. A marker that names a case no file has is listed and the command
exits 3: an id that points nowhere is a link gone stale. The ids travel in every
export as `tms.cases`.

### Attaching your own files

A payload the test built, a server log excerpt or a picture travels with the test's
evidence and lands in every export (Allure, CTRF, JUnit):

```python
ex.attach("request.json", json.dumps(payload))            # text or bytes
ex.attach("server.log", Path("logs/app.log"))             # or a file
ex.attach("diagram", png_bytes, media_type="image/png")
allure.attach(body, name="response", attachment_type=allure.attachment_type.JSON)
```

`allure.attach` and `allure.attach.file` are heard as well, with or without
allure-pytest. Text is redacted like all evidence, including secrets learned at run
time. A binary file cannot be redacted: it is stored as given (`redaction: none` in the
ledger) and only `--attachments raw` ships it; `minimal` ships the text, `none`
nothing. Each attachment is limited to 8 MiB.

### Reruns and flaky tests

`pytest --testence-reruns 2` (or `TESTENCE_RERUNS=2`, at most 5) repeats a failed test
up to twice. The whole test is repeated — setup, call and teardown, with fixtures whose
setup failed created again and a fresh instance for a test method — never an
interaction inside it. An expected failure (`xfail`) is not repeated, and `-x` stops at
the first final failure. Every attempt is recorded as its own attempt: a new
`attempt_id` and `proof_id`, its own steps and, when it failed, its own evidence pack;
the terminal shows a repeated attempt as `R` and counts `reruns`. A suite that already
uses pytest-rerunfailures is recorded the same way, but Testence does not depend on it.
An attempt that was repeated ends with `rerun: true`; the final attempt
carries `retries` and, when it passed after a failure, `flaky: true`.

A test's outcome is its final attempt, as pytest's exit status says. `testence inspect`
counts tests, not attempts, and lists the flaky ones; `run.end` counts `reruns` apart
from the outcomes. Allure receives one result per attempt under the same `historyId`, so
it shows the earlier attempts as retries. CTRF uses its `retries`, `flaky` and
`retryAttempts` fields. JUnit has no element for a repeated attempt; the test case
carries `testence.retries`, `testence.flaky` and one `testence.rerun` property per
earlier attempt. `testence ci evaluate --flaky fail` turns a pass after a rerun into a
quality failure; the default `warn` lists it in the receipt.

Module, class and session fixtures stay set up between attempts: the repeat is the
next test. Where the test sits next to other plugins:

- With pytest-rerunfailures also given `--reruns`, `--testence-reruns` decides and its
  options (`--reruns-delay`, `--only-rerun`) do not apply; use one of the two.
- pytest-timeout's `thread` method, the only one on Windows, ends the whole process on
  a timeout: nothing is repeated and the run has no `run.end`. Prefer a timeout on the
  check (`timeout_ms`) or `--timeout-method=signal` where it exists.
- pytest's own `--junitxml` does not know a repeated attempt and writes it as a passed
  test case; use `testence export --to junit` for a report of the attempts.

## Uploading results to Allure TestOps

Two ways to feed TestOps, both writing the standard Allure *results directory*:

- **Streaming** (recommended): `--testence-allure-results DIR` (or
  `TESTENCE_ALLURE_RESULTS`) writes each result the moment its test ends, so
  `allurectl watch` shows the launch filling in and a job killed halfway keeps the
  results it finished. Files appear atomically, attachments before the result that
  references them, and the bytes equal a post-run `testence export --to allure`.
- **Post-run**: `testence export <run> --to allure`, then `allurectl upload`.

Preserve the pytest exit code explicitly: a successful upload must not turn a failed
run green. Give the run an explicit id, so parallel jobs never pick a stale directory.
When TestOps starts the job, fetch its test plan first:

```yaml
run_tests:
  script:
    - |
      export TESTENCE_RUN_ID="r-${CI_PIPELINE_ID}-${CI_JOB_ID}"
      RUN="runs/${TESTENCE_RUN_ID}"
      export ALLURE_TESTPLAN_PATH="$PWD/testplan.json"
      if [ -n "${ALLURE_JOB_RUN_ID:-}" ]; then
        allurectl job-run plan --output-file "$ALLURE_TESTPLAN_PATH"
      else
        unset ALLURE_TESTPLAN_PATH
      fi
      set +e
      allurectl watch --results "$RUN/allure-results" -- \
        pytest tests_e2e/ -q --testence-allure-results "$RUN/allure-results"
      TEST_EXIT=$?
      set -e
      exit "$TEST_EXIT"
  artifacts:
    when: always
    paths: [runs/]
```

Check the flag names against your `allurectl` version (`allurectl watch --help`). The
post-run variant replaces the `watch` line with `pytest tests_e2e/ -q`, then
`testence export "$RUN" --to allure` and `allurectl upload "$RUN/allure-results"`.

For a retryable upload with a machine receipt, keep every identity explicit. Options
for `delivery run` precede the run directory because the remaining arguments are the
uploader command:

```bash
testence delivery run \
  --run-id "$TESTENCE_RUN_ID" --project-id "$TESTENCE_PROJECT_ID" \
  --launch-id "$ALLURE_LAUNCH_ID" --job-run-id "$ALLURE_JOB_RUN_ID" \
  --artifact-dir "$RUN/allure-results" --receipt "$RUN/delivery-receipt.json" \
  --retries 2 --timeout 60 "$RUN" -- allurectl upload "$RUN/allure-results"

testence ci evaluate "$RUN" --run-id "$TESTENCE_RUN_ID" \
  --test-exit "$TEST_EXIT" --quality-mode assurance \
  --delivery-receipt "$RUN/delivery-receipt.json" \
  --ctrf "$RUN/ctrf-results/ctrf-report.json" --junit "$RUN/junit.xml" \
  -o "$RUN/ci-receipt.json"
exit $?
```

The delivery receipt is idempotent for the run/project/launch/job-run plus the exact
artifact digest. A successful receipt is reused; timeouts and nonzero uploader exits
are retried within the stated cap. `ci evaluate` records test, quality and delivery
exits separately and returns the first failing axis, so a successful upload cannot hide
a failed or incomplete run.

### Moving an allure-pytest suite

By default (`export.allure.naming: allure-pytest`) results land on the identities
allure-pytest creates: `fullName` is `package.module[.Class]#test` without parameters,
and `testCaseId`/`historyId` use allure-pytest's formulas. Existing TestOps test cases,
their history and manual-to-automated links carry over. `@allure.feature`, `story`,
`severity`, `id`, `label`, `link`, `issue`, `testcase`, `title` and `description` are
read from the marks they create, with or without allure-pytest: where the `allure`
package is installed without it, Testence makes the decorators create those marks.
`allure.dynamic.title`, `description`, `link` and the label calls (`feature`,
`severity`, `tag`...) made while a test runs reach that attempt's result, as in
allure-pytest; `allure.dynamic.parameter` does not, the parameters are pytest's. `allure.step` and `allure.attach` are not carried over: the Allure steps
of a result are its Testence steps, and its attachments the evidence. Each call of
`testence_api` or of an actor's `api` is a step of its own, `POST /api/v1/widgets →
201`, inside the step that was open, with `request.json` and `response.json` attached:
what a failed seed sent and got back, redacted, without headers. A call that got no
answer is a failed step; an HTTP error status is an answer and leaves the step passed.
An oracle that polls shows its first read and its last, `GET /api/v1/widgets/42 → 200
(last of 18 reads)`. A test bound
to a PlanSpec case keeps its Testence identity, because that id survives a rename.
`export.allure.naming: nodeid` restores the identities Testence 0.1.0a1 exported.

```json
{"export": {"allure": {"naming": "allure-pytest", "parameters": "values"}}}
```

Describe a test for reports without a PlanSpec:

```python
@pytest.mark.testence(
    allure_id=1042,
    title="Paying with a saved card charges it once",
    severity="critical",
    labels={"feature": "Cart", "story": ["Pay by card"]},
    links=["https://docs.example.test/pay", {"url": "https://jira.example.test/PAY-7", "type": "issue"}],
)
def test_pay_with_saved_card(ex): ...
```

Two different tests with one `allure_id` get a warning: their results would share one
TestOps case. Running allure-pytest with `--alluredir` next to a Testence upload gets a
warning too: it would duplicate every result.

### What the card shows

- **Status.** An assertion or oracle disagreement is `failed`; a browser, network or
  timeout problem, an inconclusive oracle and an error in the test's own code are
  `broken`. `categories.json` groups them the same way.
- **Trace.** The full pytest failure, bounded and redacted, not only its first line.
- **Name and description.** An explicit title (`@allure.title` or the marker), then the
  PlanSpec scenario title, then the pytest name. An explicit description, then the
  PlanSpec claims with their statements, then the docstring.
- **Tree.** `parentSuite`/`suite`/`subSuite`, `package`, `testClass`, `testMethod` and
  `titlePath`, as allure-pytest writes them.
- **Tags.** User markers without arguments, as allure-pytest does; `parametrize`,
  `usefixtures`, `skip`, `xfail` and Testence's own marks are not tags.
- **Parameters.** Readable, redacted values; a parameter named like a secret is
  `masked`. `export.allure.parameters: digest` restores digest-only values. pytest puts
  parameter values into test ids, which every report shows: Testence warns when a
  secret-named parameter's value is in an id, so give that `parametrize` an `ids=`.
- **Attachments.** The redacted evidence pack of a failure, the screenshot also on the
  failed step, and with `evidence.screenshots: always` the passing page.
- **Fixtures, retries and plan metadata.** Setup and teardown become container
  entries; every retry is a separate result in one history; PlanSpec owner, risk,
  requirements and issues become labels and `tms`/`issue` links.

### Selecting tests from a TestOps plan

`ALLURE_TESTPLAN_PATH` (format `1.0`) is applied at collection. An entry selects by
`id` (every variant carrying that `allure_id`, so rerunning a parametrized case runs all
its variants) or by `selector`: an allure-pytest `fullName` (every variant), an exact
pytest nodeid (one variant) or `testence://<project>/<case>/<variant>`. Overlapping and
repeated entries select a test once; unknown fields are ignored with a warning.

An entry that matches no collected test (a case renamed or deleted since the plan was
built) is reported and the rest of the plan runs: a pytest warning, a
`testplan.unresolved` ledger event, `testence.testplan_unresolved` in
`environment.properties`, the CTRF summary and the CI receipt. Pipelines that must fail
instead pass `--testence-testplan-unresolved=fail` (or
`TESTENCE_TESTPLAN_UNRESOLVED=fail`), and `testence ci evaluate
--testplan-unresolved fail` turns reported entries into a quality failure. A plan in
which nothing resolves always fails before execution. An intentionally empty plan
requires `--testence-empty-testplan=noop`.

allure-pytest, while it is still loaded, applies the same plan itself and knows only
`id` and its own `fullName`: an entry selected by nodeid or `testence://` selects
nothing there, and a malformed plan file stops it with an internal error. Disable it for
such runs with `-p no:allure_pytest`; the decorators keep working (above).

The T15 consumer check uses pinned Allure Report 3.14.3:

```bash
testence export <run-dir> --to allure -o allure-results
npx --yes allure@3.14.3 awesome allure-results -o allure-report --single-file
```

## Writing your own exporter

An exporter is a module with two symbols:

```text
name: str
export(run: LoadedRun, out_dir: Path) -> list[Path]
```

It receives the parsed, merged ledger — never raw files — and returns the paths it
wrote (callers archive exactly those). `src/testence/export/ctrf.py` is the worked
example: about forty lines of logic, stdlib only.

```python
# acme_testops/exporter.py
import json
from pathlib import Path

name = "testops"


def export(run, out_dir: Path) -> list[Path]:
    target = out_dir / "testops.json"
    target.write_text(
        json.dumps(
            {
                "run": run.run_id,
                "environment": run.fingerprint,
                "cases": [
                    {
                        "id": test.nodeid,
                        "ok": not test.failed,
                        "ms": test.duration_ms,
                        "tags": list(test.markers),
                    }
                    for test in run.tests
                ]
            }
        ),
        encoding="utf-8",
    )
    return [target]
```

Register it from your own distribution — no PR to Testence, and your dependencies stay
yours:

```toml
[project.entry-points."testence.exporters"]
testops = "acme_testops.exporter"
```

`testence export --list` will show it as an entry point, and `--to testops` will use
it. Built-in names win on conflict, so an installed package cannot silently redefine
what `--to allure` means in a pipeline that has been green for a year.

### What the model gives you

`LoadedRun` (see `src/testence/export/_model.py`) is the whole API surface:

| | |
|---|---|
| `run_id`, `testence_version`, `fingerprint` | run identity and the target environment |
| `start`, `stop`, `duration_ms` | timezone-aware datetimes; `epoch_ms()` converts |
| `tests` | list of `Test` |
| `pack_path(test, filename)` | absolute path of one evidence-pack file, or `None` |
| `events` | the raw ledger, as an escape hatch |
| `Test` | identity/parameters, owner/risk/requirements/issues, source/plan/claims, status/assurance, fixtures, steps, oracles and pack |
| `FixturePhase` | setup/teardown name, status, duration, error and `start`/`stop` |
| `Step` | `intent`, `target`, `status`, `duration_ms`, `error`, `start`/`stop`, `substeps`, `http` (the recorded call of an `api.request` step, else `None`) |

Two rules worth knowing before you format anything:

- **Steps nest.** A composite action contains its primitives and its duration already
  includes theirs, so summing every step double-counts. Walk leaves
  (`not step.substeps`) for per-interaction latency.
- **Fields are optional.** The schema grows by appending, never retroactively; a
  ledger written before a field existed must still export, with less detail rather
  than a crash. Reaching into `run.events` usually means the *ledger* is missing
  something — extend the schema (append a field, update
  [evidence-schema.md](evidence-schema.md)) instead of instrumenting test code.

### Tests you inherit

`tests/test_export.py` parametrises its contract suite over every **registered**
exporter, so installing yours into the test environment gets you: files-land-where-you-
said, determinism (same ledger in → byte-identical files out), and legacy-ledger
tolerance. Add a golden of your own the same way the built-ins have one — a static
ledger under `tests/fixtures/golden-run/` exported and compared byte-for-byte:

```bash
pytest tests/test_export.py -k golden                     # verify
TESTENCE_UPDATE_GOLDENS=1 pytest tests/test_export.py -k golden   # regenerate, then read the diff
```

The fixture ledger has fixed timestamps deliberately: one produced by `EvidenceWriter`
is stamped with the current time, which proves determinism inside a run but not across
commits. When an upstream format drifts, that diff is the review.

## Sensitive parameter IDs

Use non-sensitive explicit IDs for credential parameters, for example
`pytest.mark.parametrize("password", [synthetic_password], ids=["valid-login"])`.
Testence warns when a sensitive value appears in the generated test ID, including
pytest's escaped Unicode representation. That warning names the test without its
parameter suffix, so the warning does not repeat the value. Pytest node IDs and Allure
identities are unchanged; ordinary pytest output and other reporters can still show
the original ID. Safe explicit IDs prevent that exposure at its source.
