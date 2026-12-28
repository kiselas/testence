# Running Testence in CI

A GitHub Actions workflow for a project made by `testence init`. It installs Testence and
Chromium, runs the tests without any model, exports JUnit for the CI test view and keeps
the evidence (`runs/`) as an artifact, also when a test failed. The repository's own CI
runs this file's steps as written against a fresh `testence init` project.

The file: [`docs/examples/github-actions.yml`](../examples/github-actions.yml).

```yaml
# Copy to .github/workflows/e2e.yml in your project; `testence init` writes the rest.
name: e2e

on:
  push:
  pull_request:

permissions:
  contents: read

jobs:
  e2e:
    runs-on: ubuntu-latest
    timeout-minutes: 30
    env:
      # Only for an app behind a login; unset secrets are empty and ignored by auth: none.
      TESTENCE_USER: ${{ secrets.TESTENCE_USER }}
      TESTENCE_PASSWORD: ${{ secrets.TESTENCE_PASSWORD }}
    steps:
      - uses: actions/checkout@v7
      - uses: actions/setup-python@v7
        with:
          python-version: "3.12"
      - name: Install Testence and Chromium
        run: |
          python -m pip install testence
          python -m playwright install --with-deps chromium
      - name: Run the tests
        # Strict mode (opt-in, one more run per declared control): replace this command
        # with `testence prove --project . --run-id "ci-${{ github.run_id }}"`.
        run: testence run --project . --run-id "ci-${{ github.run_id }}"
      - name: Export JUnit for the CI test view
        if: always()
        run: testence export "runs/ci-${{ github.run_id }}" --to junit -o test-results
      - name: Summarize what the run proved
        if: always()
        run: testence ci summary "runs/ci-${{ github.run_id }}" >> "$GITHUB_STEP_SUMMARY"
      - name: Keep the evidence
        if: always()
        uses: actions/upload-artifact@v7
        with:
          name: testence-evidence
          path: |
            runs/
            test-results/
```

- An app behind a login reads `TESTENCE_USER` and `TESTENCE_PASSWORD` from the
  repository's secrets; `auth: none` ignores them ([auth](auth.md)).
- `testence run` fails the job when a test fails; the export and the artifact still run
  (`if: always()`), so the failure pack of every failed attempt is in `runs/`.
- `testence ci summary` writes what the run proved into the job summary: required
  claims backed by verified assertions, tests whose proof is not verified, flaky tests,
  and the pass count last, labelled as no argument. It reads the run only and always
  exits 0 for a readable run, so it never decides the job.
- For Allure TestOps, stream results with `--testence-allure-results`
  ([reporting](reporting.md#uploading-results-to-allure-testops)); for other systems,
  export `--to ctrf`.
- GitLab CI and other runners need the same four commands: `pip install testence`,
  `python -m playwright install --with-deps chromium`, `testence run`, `testence export`.

## GitLab CI

The same steps for GitLab: [`docs/examples/gitlab-ci.yml`](../examples/gitlab-ci.yml).

```yaml
# Copy to .gitlab-ci.yml in your project; `testence init` writes the rest.
# The jobs share one target, so `resource_group` keeps two pipelines from running
# against it at the same time; set TESTENCE_PROFILE per environment.

stages: [check, test]

variables:
  PIP_CACHE_DIR: "$CI_PROJECT_DIR/.cache/pip"
  PLAYWRIGHT_BROWSERS_PATH: "$CI_PROJECT_DIR/.cache/ms-playwright"
  TESTENCE_RUN_ID: "ci-$CI_PIPELINE_ID-$CI_JOB_ID"

default:
  image: python:3.12-slim
  cache:
    key: testence-deps
    paths: [.cache/pip, .cache/ms-playwright]
  before_script:
    - python -m pip install testence
    - python -m playwright install --with-deps chromium

# Tests collect: imports, fixtures, markers. No target needed.
collect:
  stage: check
  before_script:
    - python -m pip install testence
  script:
    - python -m pytest --collect-only -q
  rules:
    - if: $CI_PIPELINE_SOURCE == "merge_request_event"

e2e:
  stage: test
  resource_group: target-$TESTENCE_PROFILE
  timeout: 2h
  script:
    # TESTENCE_USER / TESTENCE_PASSWORD (or your profile's variables) come from masked
    # CI/CD variables. A deadline per test keeps one hang from stopping the job.
    - testence doctor --target
    - testence run --project . --run-id "$TESTENCE_RUN_ID" -- -q -n 4 --testence-test-timeout 600 || status=$?
    - testence export "runs/$TESTENCE_RUN_ID" --to junit -o junit || true
    - testence report "runs/$TESTENCE_RUN_ID" || true
    - testence ci summary "runs/$TESTENCE_RUN_ID" > summary.md || true
    - testence timing "runs/$TESTENCE_RUN_ID" || true
    - exit ${status:-0}
  artifacts:
    when: always
    expire_in: 14 days
    paths: [runs/, junit/, summary.md]
    reports:
      junit: junit/junit.xml
  rules:
    - if: $CI_PIPELINE_SOURCE == "merge_request_event"
    - if: $CI_PIPELINE_SOURCE == "schedule"
    - if: $CI_PIPELINE_SOURCE == "web"
```

- `resource_group: target-$TESTENCE_PROFILE` lets one pipeline at a time use a shared
  target; a job that would start a second waits.
- Credentials come from masked CI/CD variables, named as the profile's `user_var` and
  `password_var` (or `TESTENCE_USER` and `TESTENCE_PASSWORD`).
- `--testence-test-timeout` fails a test that hangs and lets the job go on; nothing is
  retried. `testence timing` prints where the job's time went.
- The JUnit report appears in the merge request's test view; `runs/` with every
  failure pack and `report.html` stays as an artifact.
- For Allure TestOps, add `--testence-allure-results "runs/$TESTENCE_RUN_ID/allure-results"`
  and run it under `allurectl watch` ([reporting](reporting.md#uploading-results-to-allure-testops)).

## Requiring proof that tests can fail

`ci evaluate --quality-mode assurance` (the default) requires every test to be
`verified`. A test whose expected value was copied from the product is `verified` too.
The opt-in `proven` mode also requires, for every required claim, a run with a
[negative control](configuration.md#negative-controls) in which the same test failed
an assertion bound to that claim ([ADR-0033](adr/0033-negative-proof.md)):

```bash
testence prove --project . --run-id "ci-${GITHUB_RUN_ID}"
```

`testence prove` is the whole strict mode in one command:

1. the green run, `runs/ci-<id>`; when it is not green the command stops with its exit
   code and runs nothing else, because a test that fails without a defect proves nothing;
2. one run per declared control, `runs/ci-<id>-<control>`, or only the ones named with
   `--control NAME` (repeat the option for several);
3. the evaluation, as `ci evaluate --quality-mode proven` with every control run as a
   `--negative-run`, and one receipt, `runs/ci-<id>.receipt.json` (`-o` moves it).

The exit code is the one `ci evaluate` gives: 0 when every required claim has a negative
proof, 10 when proof is missing. Tests and pytest options go after `--`, as for
`testence run`; without them the onboarding test runs. Every control run executes the
same selection as the green run. Control runs never repeat, so `TESTENCE_RERUNS` is
ignored there and `--testence-reruns` is refused. `--json` prints one document on
stdout and sends pytest's output to stderr.

The command is the short form of what a job can also spell out, for example to run the
controls in parallel jobs:

```bash
testence run --project . --run-id "ci-${GITHUB_RUN_ID}"
testence run --project . --run-id "ci-${GITHUB_RUN_ID}-drop-save" --control drop-save || true
testence ci evaluate "runs/ci-${GITHUB_RUN_ID}" --run-id "ci-${GITHUB_RUN_ID}" \
  --test-exit 0 --quality-mode proven \
  --negative-run "runs/ci-${GITHUB_RUN_ID}-drop-save" -o ci-receipt.json
```

A negative run is expected to fail, so its exit code is not the job's (`prove` knows
this). The summary step of the template reads one control run per `--negative-run`:
`testence ci summary "runs/ci-${GITHUB_RUN_ID}" --negative-run "runs/ci-${GITHUB_RUN_ID}-drop-save"`.
The receipt's
`quality.negative_proof` lists each claim with one outcome:

| outcome | meaning |
|---|---|
| `proven` | the test failed on this claim with the control active |
| `stayed_green` | the test passed with the control active: it cannot detect this defect |
| `wrong_reason` | the test failed, but on other claims |
| `inconclusive` | the test did not run, was repeated, or failed outside an assertion |
| `stale` | the test or its plan changed between the two runs |
| `no_control` | no supplied control targets the claim |

`testence ci summary RUN_DIR --negative-run DIR` adds the claims with a negative proof
to the job summary. To post the summary as a pull request comment instead, give the
job `pull-requests: write` and run
`testence ci summary RUN_DIR > summary.md && gh pr comment "$PR" --body-file summary.md --edit-last --create-if-none`.

Failures of claims a control does not target are listed as `collateral_claims`. When
more than half of the claims that failed in a control run are collateral, `testence
prove`, `ci summary` and the receipt (`quality.negative_proof.controls`, `blunt: true`) warn that the control may be too
blunt for `proven` to say much ([ADR-0033](adr/0033-negative-proof.md#tripwire)); the
warning does not change the exit code. Each control costs one more run, and some
claims have no honest control, so `proven` is a stricter level for the claims that matter most, not the default.

### Checking selection before setup

Use the reviewed inventory described below to stop an incomplete run before
pytest starts fixtures. Pass the file to pytest itself. A separate collection
process is unnecessary.

```bash
pytest -n 4 --testence-headless --testence-variant-inventory=reviewed.json
```

Use `=` when the inventory is outside the project. A separate path argument
can affect pytest's root directory discovery and change the resolution of
relative paths to plans.

The check compares the set of project, plan, case, variant and required claim
bindings after selection. Several tests can contribute to one binding. It
cannot detect the loss of one of two tests proving exactly the same binding.
Tests without a PlanSpec supply no bindings. For a deliberate subset use an
independently reviewed inventory of that subset. With a full inventory a
partial selection fails. Keep the reviewed file outside test authors' control.

An unreadable file or mismatch produces a collection error and pytest exit 4.
With xdist the controller checks the inventory once and compares each worker's
ordered bindings and plan digests before dispatch. Workers need access to the
controller's temporary directory. Missing worker data fails the check.
Collection cannot verify browser actions or an actual result. Keep the final
`ci evaluate --quality-mode proven --ui-plan plan.json --variant-inventory reviewed.json`
check with its negative runs.

### Negative proof by variant

With negative runs the summary shows both claims and variant-claim bindings.
The default `proven` gate still accepts one proof per claim. Each pair
must refer to the same test, project, plan, case and variant. A failure
can count only if the assertion ID and oracle kind agree for that claim
in both runs. Replacing a UI assertion with an API check alone produces
`stale`, even when the recorded digests match. If several checks fail,
only matching failures can contribute proof.

For UI failures, both runs must use the same engine type, operation and
recorded target including its scope. A redacted or truncated address
cannot establish a match. Text checks retain exactness and uniqueness,
while standalone text can vary with the seed. Value checks retain their
plan source flag. Tables retain their declared count and digest, simultaneous
checks retain every field in order, and screenshots retain the baseline
digest, viewport dimensions and comparison limits. If no eligible failure
remains, the evidence is `stale`.

Pass `--ui-plan` to `ci evaluate` to enforce the reviewed actions in
negative evidence too. For that plan, only a required UI check matching
its declaration and approved expectations can supply UI credit. Ordered
actions, selection mode, earlier states and browser ownership must hold
in the control itself. Failed prerequisites cannot establish later results.
A test-client write in a reviewed action window invalidates that chain.
An independent eligible failure can still count. Without a pinned plan
the comparison does not infer required actions from the green run.

Add `--require-variant-proof` to `ci evaluate` to require proof for each observed
project, plan, case, variant and required claim. The matching test must fail
a required assertion of that claim with the same assertion ID and unchanged
test and plan digests. A single failure can prove a binding with multiple
assertions. Repeated evidence counts once. Missing proof gives quality exit 10.

A deleted variant can disappear from all logs. Keep a reviewed JSON file
outside the test author's control to pin the complete set of bindings. This
example assumes one binding in the project.

```bash
testence ci evaluate runs/green --run-id green --test-exit 0 \
  --quality-mode proven --ui-plan plan.json --negative-run runs/drop-save \
  --require-variant-proof --variant-inventory reviewed.json -o ci.json
testence ci summary runs/green --negative-run runs/drop-save --variant-inventory reviewed.json
```

```json
{
  "schema": "testence/variant-inventory/1",
  "project_id": "shop",
  "bindings": [
    {"plan_id": "checkout", "case_id": "save", "variant_id": "default",
     "claim_id": "shop.persisted", "controls": ["drop-save"]}
  ]
}
```

`--variant-inventory` implies strict checking in `ci evaluate`. A missing or
unexpected binding fails quality. A malformed inventory is a usage error.
The optional nonempty `controls` list narrows the controls that may prove a
binding to any one of the listed names. Every binding still needs proof.
The full list, matching test IDs, credited `failed_assertion_ids`, controls
outside the scope (`not_applicable`) and inventory digest are in
`quality.negative_proof.variants`. The summary lists up to ten gaps and
does not gate CI. Older validators of the closed v1 receipt schema should be
updated before consuming new proven receipts.
