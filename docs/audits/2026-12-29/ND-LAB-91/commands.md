# PowerShell commands for ND-LAB-91

Use the [PowerShell setup from ND-LAB-90](../../2026-12-28/ND-LAB-90/commands.md)
with a fresh output directory for each reproduction and the same development
environment. The original logs are under `outputs/nd-lab90`, outside Git.
All runs use the exclusive host lock and `TESTENCE_DEBUG_PORT=0`. Each
block uses a fresh process. Stop on a nonzero result and retain its log.
For earlier failing runs use the indicated revision.

## Integrated baseline at e67d537

```powershell
$env:UV_OFFLINE='1'
Invoke-SerialLab {
$env:TESTENCE_DEBUG_PORT='0'
$env:UV_OFFLINE='1'
uv run --no-sync pytest --collect-only -p no:cacheprovider -q *> "$z/collection-e67d537.log"
$r=$LASTEXITCODE; Get-Content "$z/collection-e67d537.log" -Tail 4; if($r){exit $r}
}
Invoke-SerialLab {
if(Test-Path "$z/tmp/full-rc2"){throw 'used basetemp'}
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/tmp/full-rc2" --tb=short -rs --durations=12 *> "$z/full-rc2.log"
$r=$LASTEXITCODE
Get-Content "$z/full-rc2.log" -Tail 30
if($r){exit $r}
}
```

## Diagnosis and regression

The first focused run preceded the grant rename and the check on overlapping
writes. The row run includes the grant change. The final focused run includes
both. This list reproduces the 38 selected modules on the corrected source.

```powershell
$env:UV_OFFLINE='1'
@'
tests/test_attempt_artifacts.py
tests/test_attempt_timing.py
tests/test_browser_reuse.py
tests/test_collection_persistence.py
tests/test_collection_text.py
tests/test_collection_transition.py
tests/test_compare_proof_guard.py
tests/test_delete_oracle.py
tests/test_documentation.py
tests/test_engine_timing_gaps.py
tests/test_expected_state.py
tests/test_fingerprint_masking.py
tests/test_issued_row.py
tests/test_negative_ui.py
tests/test_network_taps.py
tests/test_outcome_bindings.py
tests/test_outcome_budget.py
tests/test_outcome_flags.py
tests/test_outcome_snapshot.py
tests/test_owned_ledger.py
tests/test_pack_settle.py
tests/test_persistence.py
tests/test_release_corpus.py
tests/test_report_warnings.py
tests/test_run_aliases.py
tests/test_target_description.py
tests/test_timer_signatures.py
tests/test_timing_groups.py
tests/test_timing_owners.py
tests/test_timing_upload.py
tests/test_timing_workload.py
tests/test_ui_action_windows.py
tests/test_ui_attempt_writes.py
tests/test_ui_transitions.py
tests/test_ui_upload.py
tests/test_ui_values.py
tests/test_variant_collection.py
tests/test_workload_projection.py
'@ | Set-Content -Encoding ascii "$z/focus.txt"
Invoke-SerialLab {
$scope = @(Get-Content "$z/focus.txt")
if(Test-Path "$z/tmp/rc3-focus"){throw 'used basetemp'}
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/tmp/rc3-focus" --tb=short -rfEs --durations=12 --junitxml="$z/rc3-focus.xml" @scope *> "$z/rc3-focus.log"
$r=$LASTEXITCODE
Get-Content "$z/rc3-focus.log" -Tail 12
if($r){exit $r}
}
Invoke-SerialLab {
if(Test-Path "$z/tmp/rc3-row"){throw 'used basetemp'}
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/tmp/rc3-row" --tb=short -rfEs --durations=12 --junitxml="$z/rc3-row.xml" tests/test_collection_persistence.py tests/test_issued_row.py *> "$z/rc3-row.log"
$r=$LASTEXITCODE
Get-Content "$z/rc3-row.log" -Tail 12
if($r){exit $r}
}
Invoke-SerialLab {
uv lock --check --offline
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync ruff format --check src tests bench scripts examples
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync ruff check src tests bench scripts examples
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync mypy src scripts *> "$z/rc3-mypy.log"
$r=$LASTEXITCODE; Get-Content "$z/rc3-mypy.log" -Tail 12; if($r){exit $r}
if(Test-Path "$z/tmp/rc3-late"){throw 'used basetemp'}
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/tmp/rc3-late" --tb=short -rfEs --durations=12 --junitxml="$z/rc3-late.xml" tests/test_persistence.py tests/test_ui_interrupted_writes.py tests/test_ui_attempt_writes.py tests/test_ui_transitions.py tests/test_release_corpus.py *> "$z/rc3-late.log"
$r=$LASTEXITCODE
Get-Content "$z/rc3-late.log" -Tail 12
if($r){exit $r}
}
```

## Full check at 1e4e6aa

```powershell
$env:UV_OFFLINE='1'
Invoke-SerialLab {
$env:TESTENCE_DEBUG_PORT='0'
$env:UV_OFFLINE='1'
uv run --no-sync pytest --collect-only -p no:cacheprovider -q *> "$z/collection-rc3.log"
$r=$LASTEXITCODE; Get-Content "$z/collection-rc3.log" -Tail 4; if($r){exit $r}
if(Test-Path "$z/tmp/full-rc3"){throw 'used basetemp'}
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/tmp/full-rc3" --tb=short -rfEs --durations=12 --junitxml="$z/full-rc3.xml" *> "$z/full-rc3.log"
$r=$LASTEXITCODE
Get-Content "$z/full-rc3.log" -Tail 12
if($r){exit $r}
}
```

## Distribution, examples and timing

Run from the clean candidate SHA. Compare source trees on the same host
and use the wheel from the distribution check for the installation test.

```powershell
$env:UV_OFFLINE='1'
Invoke-SerialLab {
if(Test-Path "$z/tmp/rc3-examples"){throw 'used basetemp'}
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/tmp/rc3-examples" --tb=short -rfEs --durations=12 --junitxml="$z/rc3-examples.xml" examples --testence-headless *> "$z/rc3-examples.log"
$r=$LASTEXITCODE
Get-Content "$z/rc3-examples.log" -Tail 12
if($r){exit $r}
$env:UV_OFFLINE='1'
uv run --no-sync python -B scripts/reproducible_build.py --dist-dir "$z/rc3/dist" --output "$z/rc3/dist/reproducible-build.json" *> "$z/rc3-build.log"
$r=$LASTEXITCODE; Get-Content "$z/rc3-build.log" -Tail 16; if($r){exit $r}
Get-Content "$z/rc3/dist/reproducible-build.json" -First 21
$env:UV_OFFLINE='1'
$env:NO_PROXY='127.0.0.1,localhost'
$rc="$z/rc3"
$wheel="$rc/dist/testence-0.2.0-py3-none-any.whl"
uv venv "$rc/venv" --python "$PWD/.venv/Scripts/python.exe"
if($LASTEXITCODE){exit $LASTEXITCODE}
$python="$rc/venv/Scripts/python.exe"
uv pip install --python $python "$wheel"
if($LASTEXITCODE){exit $LASTEXITCODE}
& $python -I scripts/installed_wheel_smoke.py --distribution "$wheel" --output "$rc/smoke.json" *> "$rc/smoke.log"
$r=$LASTEXITCODE;Get-Content "$rc/smoke.log" -Tail 15; if($r){exit $r}
& $python -I scripts/sdist_rebuild_smoke.py --dist-dir "$rc/dist" --output "$rc/rebuild.json" *> "$rc/rebuild.log"
$r=$LASTEXITCODE;Get-Content "$rc/rebuild.log" -Tail 10; if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/against90.py" "$z/rc3/versions" prepare $(git rev-parse HEAD) *> "$z/rc3-prepare.log"
$r=$LASTEXITCODE
Get-Content "$z/rc3-prepare.log" -Tail 14
if($r){exit $r}
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/against90.py" "$z/rc3/versions" release 6 *> "$z/rc3-release.log"
$r=$LASTEXITCODE
Get-Content "$z/rc3-release.log" -Tail 14
if($r){exit $r}
uv run --no-sync python -B "$d/compare90.py" "$z/rc3/versions" release 6 *> "$z/rc3-speed.json"
$r=$LASTEXITCODE
Get-Content "$z/rc3-speed.json" -Tail 48
if($r){exit $r}
}
```

The additional six pairs use a second output tree. Run the final
aggregation with the audit scripts available from the receipt commit.
The archived versions and their raw journals stay unchanged.

```powershell
$env:UV_OFFLINE='1'
Invoke-SerialLab {
New-Item -ItemType Directory -Path "$z/rc3b" | Out-Null
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/against90.py" "$z/rc3b/versions" prepare $(git rev-parse HEAD) *> "$z/rc3b-prepare.log"
$r=$LASTEXITCODE
Get-Content "$z/rc3b-prepare.log" -Tail 14
if($r){exit $r}
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/against90.py" "$z/rc3b/versions" release 6 *> "$z/rc3b-release.log"
$r=$LASTEXITCODE
Get-Content "$z/rc3b-release.log" -Tail 14
if($r){exit $r}
uv run --no-sync python -B "$d/compare90.py" "$z/rc3b/versions" release 6 *> "$z/rc3b-speed.json"
$r=$LASTEXITCODE
Get-Content "$z/rc3b-speed.json" -Tail 48
if($r){exit $r}
}
Invoke-SerialLab {
$lab='docs/audits/2026-12-29/ND-LAB-91'
uv run --no-sync python -B "$lab/summary91.py" "$d/compare90.py" "$z" *> "$z/combined91.log"
$r=$LASTEXITCODE
Get-Content "$z/combined91.log" -Tail 16
if($r){exit $r}
}
```

After adding the audit, 37 documentation, packaging, corpus and stable-core
checks passed in 4.26 s on the receipt tree.

```powershell
Invoke-SerialLab {
if(Test-Path "$z/tmp/rc3-audit"){throw 'used basetemp'}
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/tmp/rc3-audit" --tb=short -rfEs --durations=12 --junitxml="$z/rc3-audit.xml" tests/test_documentation.py tests/test_release_corpus.py tests/test_distribution.py tests/test_stable_core_release.py tests/test_publish_inputs.py *> "$z/rc3-audit.log"
$r=$LASTEXITCODE
Get-Content "$z/rc3-audit.log" -Tail 12
if($r){exit $r}
}
```
