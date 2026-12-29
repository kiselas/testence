# Testence 0.2.0 release verification

[PR #108](https://github.com/kiselas/testence/pull/108) produced the source
for [v0.2.0](https://github.com/kiselas/testence/tree/v0.2.0).
The release tag identifies `20bf10c324e4a294ab1b26e906d04426fb53b329`.
Its tree matches [PR head `9d84406`](https://github.com/kiselas/testence/actions/runs/52494141929).
The [decision](../../manifest-v0.2.0.json) is a separate commit. Its
receipts refer to the archives produced by the tagged source.

## Scope

The owner authorized publishing the [stable core](../../../SUPPORT.md)
before the hosted build. The decision binds that instruction to the verified
archives. There was no separate post-build human review. Full R1 still
requires R13, R14, R17, R23, G4 and G7. Allure and TestOps remain experimental.
We make no claim of faster full runs or measured production adoption.

Use `playwright==1.62.0` and run `python -m playwright install chromium`.
The minimum changed in this version. See the [migration guide](../../../docs/en/upgrading.md).
On Playwright 1.66.1, the Windows installation smoke passed, but the
engine did not obtain a driver PID. On 1.62.0 the same check found it.
A deadline may fail to interrupt a blocked browser call on 1.66.1.
The [scheduled check](https://github.com/kiselas/testence/actions/runs/52315346516)
showed the related failure on the previous release line. The next proving
command on a newer binding is `python -m pytest -q tests/test_engine_close_deadline.py tests/test_test_deadline.py`
under an external process timeout.

## Evidence

- [ND-LAB-91](../../../docs/audits/2026-12-29/ND-LAB-91/README.md)
  records earlier local regression and timing data. [ND-LAB-92](../../../docs/audits/2026-12-29/ND-LAB-92/README.md)
  records the first two hosted failures and synthetic reproductions.
  The final PR run passed all 17 jobs. The macOS 3.12 job had to be
  requeued because no runner acquired it.
- [Candidate CI](https://github.com/kiselas/testence/actions/runs/52506553893)
  passed all 17 jobs. GitHub did not allocate a macOS runner for
  the first visual job or the first two Python 3.12 jobs. Both checks
  passed when runners became available.
  Both builds agreed byte for byte. The installed wheel checks on all
  three platforms refer to the same wheel. The sdist rebuild passed.
  GitHub attestations verified both distribution hashes against the
  source revision and workflow.
- On Windows, Python 3.13.11, pytest 9.2.0, Playwright 1.66.1 and Chromium
  161.0.8219.4, the isolated hosted wheel smoke passed, including the
  negative control. It verified 204 package files and 29 schemas.
- pip-audit 2.10.1 reported no known vulnerabilities in 15 applicable
  Windows runtime pins, three additional Python 3.10 pins and the
  13 dependencies of the installed Linux wheel. The pins came from
  `uv export --locked --no-dev --no-hashes --no-emit-project --no-header --no-annotate`.
  Gitleaks reported one generic API key in
  `tests/test_inspection_projection.py`. It is a synthetic malformed
  duration on an `api.request` record.
- Local logs are under ignored `outputs/release-020-20261229/`.
  See `main-leaks.json`, `runtime-audit.json`, `extra-audit.json`, `hosted-audit.json` and the
  candidate SHA directory for `local-installed.json`, `run.json`, `jobs.json`,
  `validate.json` and `publishing-prepared.json`.

## Recheck the publishing inputs

Use a fresh checkout containing the decision and the original tag.

```bash
sha=20bf10c324e4a294ab1b26e906d04426fb53b329
tag=v0.2.0
run=52506553893
gh run download "$run" -n "testence-$sha-candidate-distributions" -D dist
gh run download "$run" -n "testence-$sha-release-evidence" -D bundle
mkdir -p "bundle/release/evidence/$tag" bundle/bench
cp "release/evidence/$tag/"*.json "bundle/release/evidence/$tag/"
git archive "$sha" corpus tests bench/corpus | tar -xf - -C bundle
for file in dist/*.whl dist/*.tar.gz; do
  gh attestation verify "$file" --repo kiselas/testence --source-digest "$sha" --signer-workflow kiselas/testence/.github/workflows/ci.yml --format json
done
uv run --locked testence release validate "release/manifest-$tag.json" --root bundle --json
uv run --locked python scripts/verify_publish_inputs.py --dist-dir dist --build-receipt dist/reproducible-build.json --manifest "release/manifest-$tag.json" --evidence-root bundle --candidate-sha "$sha" --tag "$tag" --output publishing-prepared.json
```

After publication, compare both public files with the manifest, install
`testence==0.2.0` into a clean environment from PyPI, then run
`python -I scripts/installed_wheel_smoke.py --distribution dist/testence-0.2.0-py3-none-any.whl --output public-smoke.json`
with the matching Chromium installed. Preserve the tag if rollback is needed.
