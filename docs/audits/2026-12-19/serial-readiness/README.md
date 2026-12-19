# S8-77. Prepare many plans in a single process

A local 54-case RU fixture had 16 Markdown PlanSpecs. Each run started
32 separate CLI processes just to validate the plans and check readiness.
The application harness now invokes the same Testence functions in one
interpreter. It still loads each plan for validation and again for readiness,
checks every configured prerequisite for every plan and saves both reports.
Each plan reloads settings and rechecks every HTTP endpoint. The harness
uses the same process environment for all plans in the project.

## Reusable example for a local project

Run from the root of a project containing `testence.json` and `specs/*.md`.
Save the snippet as `prepare.py` and pass a fresh local output directory,
for example `uv run python prepare.py .testence/preflight/run-001`.
Use a separate process for each environment and profile. This example uses
the default profile and backend. Keep the project's registry checks and
post-run inspection. The output contains plan names and local paths.

```python
from pathlib import Path
import json
import sys

from testence.contracts import load_plan
from testence.readiness import prepare_plan

root = Path.cwd()
out = Path(sys.argv[1])
specs = sorted((root / "specs").glob("*.md"))
if not specs:
    raise SystemExit("No plans found")
out.mkdir(parents=True, exist_ok=False)
for path in specs:
    validation = load_plan(path).summary()
    report = prepare_plan(path, root)
    for phase, data in (("validate", validation), ("prepare", report)):
        with (out / f"{path.stem}-{phase}.json").open("x", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
    if report["plan"]["digest"] != validation["digest"]:
        raise SystemExit(f"Plan changed: {path.name}")
    if report["status"] != "ready":
        raise SystemExit(f"Blocked: {path.name}")
```

A successful preparation says only that the required prerequisites were
available at that point. Independently check the collected cases and each
executed plan digest against the expected inventory. Reject unprepared,
missing and duplicate cases even if pytest is green.

Smoke check on two synthetic checkout plans from `tests/test_readiness.py`:
the snippet produced four reports, rejected a second use of the same output
directory, and failed on the first plan when its required file disappeared.

## Measurement

Runner `de1e3f7f2b2bb4a49406261afa63f997719c8f9a`, app `04f436f9`,
fixture harness `5543ba73`, Windows 11 build 26300, Python 3.13.11.
Serial runs, one local RU development stand, no browser in this measurement.
Each arm includes the current fixture registry check. CLI uses the previous
two-command loop per plan. Single uses the registry process for both calls.
The stopwatch excludes fixture setup, generation of the output root,
cross-run comparisons and pytest. Baseline also uses the current registry
imports, so compare the paired commands below rather than earlier wall times.

| Pair | Order | CLI ms | Single ms | Saved ms |
|---|---|---:|---:|---:|
| 1 | CLI first | 16068 | 4369 | 11699 |
| 2 | Single first | 15602 | 4905 | 10697 |
| 3 | Single first | 16116 | 4732 | 11384 |
| 4 | CLI first | 16216 | 4314 | 11902 |

Median 16.092 s to 4.551 s (71.72% reduction in preparation).
No projection to a thousand tests. A small project with one plan will
have different overhead. All 32 JSON reports matched across all eight arms
after removing phase timings and per-check durations. This includes 192
check results and 54 scenarios per arm. The one-process arm saves process
startup and amortizes initialization within the Python runtime.

## Safety and verification

Run the following on the synthetic fixture branch from the application root
with its local stand already up. `$tv` points to the editable Testence Python.

```powershell
pwsh -NoProfile -File tests_e2e/testence/stand/bench_preflight.ps1 -RunnerPython $tv
Set-Location tests_e2e/testence
uv run --no-project --python $tv python -m pytest --noconftest -p no:testence stand/check_preflight.py -q --basetemp=.local/tmp/preflight-02
```

The timing log and receipts are local under
`.local/preflight-778672fc8b8342f3b4b099380c5c55f3/` in the fixture suite.
All six separate harness tests passed in 0.22 s. They cover a fixture
disappearing between plans, a malformed second plan, inconsistent digests,
a missing spec or mismatched assignment, receipt reuse and a passing test
executed against a different or absent plan digest.

In `nd058-028`, a synthetic old menu item reappeared on the guest page after
an owner changed availability through the UI. The independent catalog read
passed, then `performance-cache.ru.core-222.dishes` failed with four visible
titles instead of three. Cleanup restored availability via the owner's tab
and a fresh read confirmed it. The negative control took 5.52 s and Testence
reported one violation, no integrity errors. Only this negative run injected
a stale card.

The runner itself was unchanged. On the documentation branch,
`uv run --no-sync pytest -q tests/test_readiness.py tests/test_agent_skills.py --basetemp=outputs/s877-20261219/pytest-temp`
passed all 25 tests in 3.99 s. The local log is
`outputs/s877-20261219/readiness.log`.

## End-to-end replay

From the local suite, run
`./replay.ps1 -RunnerPython $tv -RunId nd058-029` (use a new ID on repetition).
Compare `runs/nd058-027/run.jsonl` at fixture `e13c4059` with
`runs/nd058-029/run.jsonl` at `5543ba73`. Both runs exited nonzero with the
same 43 verified and 11 violated scenarios and no integrity errors. The
multisets of case ID, plan digest, variant and outcome matched. All 191
assertion IDs, sources and outcomes matched too. No missing, repeated,
extra or unprepared cases. The new receipts live in
`.local/preflight/nd058-029/`.

The full wall times were 168.462 and 158.137 s (6.13% shorter on this pair).
Pytest took 149.86 and 151.21 s respectively. The 708 successful top-level
steps took 74.309 and 74.712 s, the six failing ones 60.140 and 60.147 s.
These are step durations, not pure wait time. The improvement was outside
pytest. The fixture's original failures remain open.
