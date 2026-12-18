# Testence 0.1.0 release verification

[PR #104](https://github.com/kiselas/testence/pull/104) introduced the
[stable core](../../../SUPPORT.md) and [migration guide](../../../docs/en/upgrading.md).
Tag `v0.1.0` identifies `0ea0481200e64ef6e26387b329310907e015890d`, whose tree matches the
[verified PR head](https://github.com/kiselas/testence/actions/runs/50313972356).
The decision is recorded separately so the tag continues to point to the source
used to build the distributions.

## Scope of the decision

The owner authorized publication of the isolated pytest and Chromium core,
local evidence, reviewed UI checks and CI assurance. The [manifest](../../manifest-v0.1.0.json)
binds that instruction to the verified files. There was no separate post-build
human review. Allure and TestOps remain experimental. R13, R14, R17, R23,
G4 and G7 remain incomplete and required for full R1. The checks use synthetic
targets. There is no estimate of production speed, adoption or flake rate.

## Verification record

- Early PR runs exposed a difference in xdist 3.6 grouping, Windows cleanup
  on Python 3.10 and a test confusing the macOS temporary directory name
  with a sensitive value. All three were corrected. The final PR run had
  runner allocation failures, an HTTP 403 during Ubuntu dependency setup
  and a [macOS 3.10 timeout](https://github.com/kiselas/testence/actions/runs/50313972356/job/155240957523)
  after 97% progress. The exact hanging case remains unknown. The full macOS
  job passed on the same revision. All 17 final job results passed.
- Windows, Python 3.13.11, pytest 9.1.1 and Playwright 1.62.0 on `3d9e9ea` gave
  2,129 passed, four skipped and one warning in 1,832.93 s (run
  `r-20261218-141313-34784e`). Two symlink checks lacked privileges and two
  process checks were platform-specific. Five examples passed in 17.19 s.
  The intentional failure example was excluded by its default marker and
  exercised separately with the installed wheel. Only the macOS path test
  changed afterwards. On `89d7cf3`, 65 targeted checks passed in 15.87 s,
  61 WebSocket checks in 13.61 s, and Ruff and mypy passed. pip-audit 2.10.1
  found no known vulnerabilities in the 15 applicable runtime dependencies.
- [Candidate CI](https://github.com/kiselas/testence/actions/runs/50340717360)
  covered all 17 jobs including dependency floors, installed wheels and visual
  simulations. All passed on the first attempt.
  The two builds produced identical files.
  Both distribution attestations verified against the source commit and CI
  workflow. With Python 3.13.11, pytest 9.2.0 and Playwright 1.66.1
  in a separate Windows environment the candidate wheel passed
  onboarding, the negative control, four demo cases, agent file installation
  and verification, MCP initialization and inspection, and timing output.
  These checks do not constitute trials with real agent clients.

Local logs are retained under ignored `outputs/release-010-20261218/`,
including `final-full.log`, `final-examples.log`, `mac-final.log`, `ws.log`,
`lock-audit.json`, `main-smoke/checks.log`, `main-jobs.json`, `validate.json`
and `publishing-prepared.json`. Use a new temporary directory for each run.

```powershell
$env:TESTENCE_DEBUG_PORT='0'
uv run ruff format --check src tests bench scripts examples
uv run ruff check src tests bench scripts examples
uv run mypy src scripts
uv run pytest -q -rs --durations=20 --basetemp=.tmp-pytest-release010-final-full
uv run pytest examples -q -rs --testence-headless --basetemp=.tmp-pytest-release010-final-ex
uv run pytest -q -rs tests/test_authoring_batch.py tests/test_stable_core_release.py tests/test_documentation.py tests/test_release_manifest.py --basetemp=.tmp-pytest-private-release010-final --tb=short
$env:PYTEST_ADDOPTS='-o faulthandler_timeout=120'
uv run pytest -vv -rs tests/test_ws_gate.py tests/test_ws_match.py --durations=9 --basetemp=.tmp-pytest-release010-ws
```

## Recheck the decision

From a clean checkout containing the decision, while Actions artifacts remain
available, recreate the [publication workflow](../../../.github/workflows/publish.yml)
inputs and verify the tag, receipts and exact archive contents.

```bash
sha=0ea0481200e64ef6e26387b329310907e015890d
tag=v0.1.0
run=50340717360
gh run download "$run" -n "testence-$sha-candidate-distributions" -D dist
gh run download "$run" -n "testence-$sha-release-evidence" -D bundle
mkdir -p "bundle/release/evidence/$tag" bundle/bench
cp "release/evidence/$tag/"*.json "bundle/release/evidence/$tag/"
cp -R corpus tests bundle/
cp -R bench/corpus bundle/bench/
for file in dist/*.whl dist/*.tar.gz; do
  gh attestation verify "$file" --repo kiselas/testence --source-digest "$sha" --signer-workflow kiselas/testence/.github/workflows/ci.yml --format json
done
uv run --locked testence release validate "release/manifest-$tag.json" --root bundle --json
uv run --locked python scripts/verify_publish_inputs.py --dist-dir dist --build-receipt dist/reproducible-build.json --manifest "release/manifest-$tag.json" --evidence-root bundle --candidate-sha "$sha" --tag "$tag" --output publishing-prepared.json
```

After upload, check both PyPI files against the manifest and run
`python -m pip install testence==0.1.0` in a fresh environment. Follow
the [quick start](../../../README.md#quick-start) including the intentional
failure. Preserve the immutable version tag if rollback is needed.
