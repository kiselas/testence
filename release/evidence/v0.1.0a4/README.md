# Testence 0.1.0a4 release verification

Public alpha approved for publication after checks on 2026-12-13.
[Candidate PR #100](https://github.com/kiselas/testence/pull/100) shipped the
[English](../../../docs/en/CHANGELOG.md) and [Russian](../../../docs/ru/CHANGELOG.md)
changelogs, skill pack 0.1.29 and the code measured in the
[13 December audit](../../../docs/audits/2026-12-13/README.md).
The annotated tag `v0.1.0a4` pins `b500e9e24de474cf96755aae372ce96f97a09848`.
The separate decision commit adds this handoff, [alpha-ci.json](alpha-ci.json),
[owner-go.json](owner-go.json) and the [manifest](../../manifest-v0.1.0a4.json).
The conditional approval preceded the builds. The decision binds it to their verified bytes.

## Results

- S3-09, OWNER-01. The [PR run](https://github.com/kiselas/testence/actions/runs/49121434844)
  and [main run](https://github.com/kiselas/testence/actions/runs/49123809762)
  each passed 17 jobs. Main took 19 min 54 s. The receipt lists the alpha checks.
  R13, R14, R17, R23, G4 and G7 remain incomplete for R1.
- Windows, CPython 3.13.11, uv 0.9.26, pytest 9.1.1, Playwright 1.62.0.
  Ruff and mypy passed. 1,587 tests passed, four skipped, one expected warning
  for a parameter in a test ID (1044.44 s). Five examples passed, one skipped (8.73 s).
  Local pip-audit 2.10.1 reported no known vulnerabilities in 15 applicable
  runtime lock entries. These results cover the tested environment only.
- Installed main wheel on Windows, Python 3.13.11, Playwright 1.66.0 and pytest 9.2.0.
  `r-onboarding` passed. `r-demo-failure` exited 1 as designed. All four demo
  verdicts matched, including two violations. The MCP stdio test listed 13 tools
  and read the profile through `testence_inspect`. The three client skill installs verified.
- GitHub attestations verified separately for each distribution. The candidate ZIP
  (artifact 16680700040) and evidence ZIP (16680782466) matched the service digests.
  Both contained byte-identical distributions and build receipt. Validation gave
  `go` and the pre-upload verifier passed. No unresolved failed step in this candidate.
  This decision alone does not establish PyPI availability or external pilot results.

## Reproduction

Local logs live under ignored `outputs/release-a4-20261213/` in the development
checkout, including `all.log`, `examples.log`, `lock-audit.json`, `main-smoke/checks.log`,
`main-run.json`, `main-jobs.json`, `validate.json` and `publishing-prepared.json`.
Use new temporary paths per run. Transient GitHub API timeouts during readback
required checking remote state. No failed test interaction was repeated.

```powershell
$env:TESTENCE_DEBUG_PORT='0'
$env:TEMP=(Resolve-Path .tmp/rel13).Path
$env:TMP=$env:TEMP
uv run ruff format --check src tests bench scripts examples
uv run ruff check src tests bench scripts examples
uv run mypy src scripts
uv run pytest -q --basetemp=.tmp-pytest-rel13-final
uv run pytest examples -q --testence-headless --basetemp=.tmp-pytest-rel13-ex
uv export --locked --no-dev --no-emit-project --no-hashes --format requirements-txt --output-file requirements.txt
uvx pip-audit --disable-pip --no-deps -r requirements.txt -f json -o lock-audit.json
```

In a fresh checkout containing the decision, reproduce the bundle layout of
[the publish workflow](../../../.github/workflows/publish.yml) and run the same gates.

```bash
sha=b500e9e24de474cf96755aae372ce96f97a09848
tag=v0.1.0a4
run=49123809762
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

After upload, check `python -m pip install testence==0.1.0a4` in a clean environment,
follow the [quick start](../../../README.md#quick-start) and compare the two PyPI
SHA-256 digests with the manifest. Retain the immutable version tag.
