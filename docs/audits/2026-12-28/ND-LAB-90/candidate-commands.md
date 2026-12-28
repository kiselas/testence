# Local candidate checks

PowerShell at the repository root, development environment already installed.
Use the same `Invoke-SerialLab` and variables as in [commands.md](commands.md)
on this machine. A previous run's output must be retained. Choose a fresh
`$z` and create its `tmp` subdirectory before reproducing runs. Use a fresh
PowerShell process for each block. The early failed tests describe the merge
work, so their inputs differ from the final source. For the final validation
use the unfiltered suite below. No workflow dispatch, tag or publication.

## Next check on AC power

```powershell
Invoke-SerialLab {
if(Test-Path "$z/tmp/full-rc2"){throw 'used basetemp'}
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/tmp/full-rc2" --tb=short -rs --durations=12 *> "$z/full-rc2.log"
$r=$LASTEXITCODE
Get-Content "$z/full-rc2.log" -Tail 30
if($r){exit $r}
}
```

## Local command history

The merge tests precede the metadata commit. Build, smoke and comparison
target `98935e7`. The test-only commit `7062640` records the stronger
rejection of the substituted variant.

```powershell
Invoke-SerialLab {
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/tmp/fast01" --tb=short tests/test_assurance_scope.py tests/test_ui_observations.py tests/test_network_completeness.py tests/test_response_deadlines.py tests/test_network_window.py tests/test_text_probes.py tests/test_source_path.py -k 'not replay_preserves and not live_text' *> "$z/fast01.log"
$r=$LASTEXITCODE;Get-Content "$z/fast01.log" -Tail 15; if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/tmp/fast02" --tb=short tests/test_release_corpus.py tests/test_assurance_scope.py tests/test_ui_observations.py tests/test_network_completeness.py tests/test_response_deadlines.py tests/test_network_window.py tests/test_text_probes.py tests/test_source_path.py -k 'not replay_preserves and not live_text' *> "$z/fast02.log"
$r=$LASTEXITCODE;Get-Content "$z/fast02.log" -Tail 15; if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/tmp/fast03" --tb=short tests/test_negative_actions.py tests/test_ui_timeline.py tests/test_assurance_inventory.py tests/test_release_corpus.py tests/test_assurance_scope.py tests/test_ui_observations.py tests/test_network_completeness.py tests/test_response_deadlines.py tests/test_network_window.py tests/test_text_probes.py tests/test_source_path.py -k 'not replay_preserves and not live_text' *> "$z/fast03.log"
$r=$LASTEXITCODE;Get-Content "$z/fast03.log" -Tail 15; if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/tmp/fast04" --tb=short tests/test_negative_actions.py tests/test_ui_timeline.py tests/test_assurance_inventory.py tests/test_release_corpus.py tests/test_assurance_scope.py tests/test_ui_observations.py tests/test_network_completeness.py tests/test_response_deadlines.py tests/test_network_window.py tests/test_text_probes.py tests/test_source_path.py -k 'not replay_preserves and not live_text' *> "$z/fast04.log"
$r=$LASTEXITCODE;Get-Content "$z/fast04.log" -Tail 15; if($r){exit $r}
}
Invoke-SerialLab {
$dirs='src','tests','bench','scripts','examples',$d
uv run --no-sync ruff format --check @dirs
uv run --no-sync ruff check @dirs
uv run --no-sync mypy src scripts *> "$z/merge-mypy.log"
$r=$LASTEXITCODE; Get-Content "$z/merge-mypy.log" -Tail 18; if($r){exit $r}
}
Invoke-SerialLab {
uv lock --check --offline
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/tmp/rc-docs1" --tb=short tests/test_documentation.py tests/test_agent_skills.py tests/test_distribution.py tests/test_publish_inputs.py tests/test_stable_core_release.py tests/test_release_corpus.py *> "$z/rc-docs1.log"
$r=$LASTEXITCODE;Get-Content "$z/rc-docs1.log" -Tail 18; if($r){exit $r}
}
Invoke-SerialLab {
$env:UV_OFFLINE='1'
uv run --no-sync python -B scripts/reproducible_build.py --dist-dir "$z/rc1/dist" --output "$z/rc1/dist/reproducible-build.json" *> "$z/rc1-build.log"
$r=$LASTEXITCODE; Get-Content "$z/rc1-build.log" -Tail 16; if($r){exit $r}
Get-Content "$z/rc1/dist/reproducible-build.json" -First 21
}
Invoke-SerialLab {
$env:UV_OFFLINE='1'
$env:NO_PROXY='127.0.0.1,localhost'
$rc="$z/rc1"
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
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/tmp/live1" --tb=short tests/test_ui_attempt_writes.py *> "$z/live1.log"
$r=$LASTEXITCODE; Get-Content "$z/live1.log" -Tail 25; if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/tmp/live2" --tb=short tests/test_ui_attempt_writes.py *> "$z/live2.log"
$r=$LASTEXITCODE; Get-Content "$z/live2.log" -Tail 25; if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/against90.py" "$z/rc1/versions" prepare 98935e7c5ffbdc9ace92f8375d7ebd61dc7e844f *> "$z/rc1-prepare.log"
$r=$LASTEXITCODE
Get-Content "$z/rc1-prepare.log" -Tail 14
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/against90.py" "$z/rc1/versions" release 3 *> "$z/rc1-release.log"
$r=$LASTEXITCODE
Get-Content "$z/rc1-release.log" -Tail 14
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/compare90.py" "$z/rc1/versions" release 3
}
Invoke-SerialLab {
uv run --no-sync pytest examples -q --testence-headless -p no:cacheprovider --basetemp="$z/tmp/rc-examples" --tb=short -rs *> "$z/rc-examples.log"
$r=$LASTEXITCODE;Get-Content "$z/rc-examples.log" -Tail 10; if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/tmp/more1" --tb=short tests/test_readiness.py tests/test_ui_scenario_scopes.py tests/test_loopback.py tests/test_comparison.py tests/test_assurance.py *> "$z/more1.log"
$r=$LASTEXITCODE; Get-Content "$z/more1.log" -Tail 18; if($r){exit $r}
}
```
