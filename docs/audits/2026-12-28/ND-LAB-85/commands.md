# ND-LAB-85 · Команды

PowerShell в рабочей копии с `f8b2c3a` и файлами этого аудита.
Понадобится новый каталог `outputs/nd-lab85`. [Драйвер](series85.py)
читает обе версии из git. В каждой команде отдельный процесс,
`TESTENCE_DEBUG_PORT=0` и общая блокировка. Выбран тот же
Chromium Headless Shell, что для положительной матрицы ND-LAB-83.

```powershell
$ErrorActionPreference='Stop'
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-28/ND-LAB-85'
$z="$PWD/outputs/nd-lab85"
New-Item -ItemType Directory -Path "$z/tmp" | Out-Null
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
function Invoke-SerialLab([scriptblock]$body) {
    $path='D:/Projects/testence-s873/outputs/s8155-20261221/serial-lab.lock'
    $until=(Get-Date).AddMinutes(100)
    while($true){
        try {
            $lock=[IO.File]::Open($path,'OpenOrCreate','ReadWrite','None')
            break
        } catch [IO.IOException] {
            if ((Get-Date) -ge $until) {throw}
            Start-Sleep -Seconds 4
        }
    }
    try { & $body } finally { $lock.Dispose(); $env:NO_PROXY=$original }
}
$original=$env:NO_PROXY
Invoke-SerialLab {
$files=@('src/testence/engine/playwright_cdp.py','src/testence/engine/protocol.py','src/testence/persistence.py','src/testence/oracle.py','src/testence/dsl/steps.py','tests/test_response_identity.py','tests/test_persistence.py','tests/test_network_completeness.py')
uv run --no-sync ruff format @files
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync ruff check --fix @files
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
uv run --no-sync mypy src scripts
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
uv run --no-sync pytest -q tests/test_response_identity.py tests/test_network_completeness.py tests/test_expected_state.py tests/test_persistence.py tests/test_speed.py tests/test_assertion_source.py tests/test_expect_request_and_auth_export.py -p no:cacheprovider --basetemp="$z/tmp/focused" --tb=short *> "$z/focused.log"
$r=$LASTEXITCODE
Get-Content "$z/focused.log" -Tail 14
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync pytest -q tests/test_response_identity.py tests/test_network_completeness.py tests/test_expected_state.py tests/test_persistence.py::test_wait_only_for_the_original_pending_write tests/test_speed.py -p no:cacheprovider --basetemp="$z/tmp/last" --tb=short *> "$z/last.log"
$r=$LASTEXITCODE
Get-Content "$z/last.log" -Tail 14
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync ruff format $d
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync ruff check --fix $d
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/series85.py" "$z/pairs" prepare *> "$z/prepare.log"
$r=$LASTEXITCODE
Get-Content "$z/prepare.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/series85.py" "$z/pairs" valid *> "$z/valid.log"
$r=$LASTEXITCODE
Get-Content "$z/valid.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/series85.py" "$z/pairs" all *> "$z/all.log"
$r=$LASTEXITCODE
Get-Content "$z/all.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/series85.py" "$z/pairs" review *> "$z/review.log"
$r=$LASTEXITCODE
Get-Content "$z/review.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/defects85.py" "$z/pairs" *> "$z/copies.log"
$r=$LASTEXITCODE
Get-Content "$z/copies.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/waits85.py" "$z/pairs" *> "$z/waits.log"
$r=$LASTEXITCODE
Get-Content "$z/waits.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
if(Test-Path "$z/full"){throw 'used basetemp'}
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/full" --tb=short -rs --durations=12 *> "$z/full.log"
$r=$LASTEXITCODE
Get-Content "$z/full.log" -Tail 18
if($r){exit $r}
uv run --no-sync pytest examples -q --testence-headless -p no:cacheprovider --basetemp="$z/examples" --tb=short -rs *> "$z/examples.log"
Get-Content "$z/examples.log" -Tail 6
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
$dirs='src','tests','bench','scripts','examples',$d
uv run --no-sync ruff format --check @dirs
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync ruff check @dirs
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync mypy src scripts
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync pytest -q tests/test_documentation.py -p no:cacheprovider --basetemp="$z/tmp/post-docs" --tb=short *> "$z/post-docs.log"
$r=$LASTEXITCODE
Get-Content "$z/post-docs.log" -Tail 4
if($r){exit $r}
}
```

До изменения на `972bc25` выполнен исходный прогон и затем два файла с новыми проверками. На первом этапе в `test_network_completeness.py` ещё не было последних двух функций (пять случаев), до форматирования Ruff. Для ранних промежуточных прогонов использовались следующие команды с той же функцией.

```powershell
Invoke-SerialLab {
uv run --no-sync pytest -q tests/test_persistence.py -p no:cacheprovider --basetemp="$z/tmp/before" --tb=short *> "$z/before.log"
$r=$LASTEXITCODE
Get-Content "$z/before.log" -Tail 14
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync pytest -q tests/test_response_identity.py tests/test_network_completeness.py -p no:cacheprovider --basetemp="$z/tmp/red" --tb=short *> "$z/red.log"
$r=$LASTEXITCODE
Get-Content "$z/red.log" -Tail 14
if($r -ne 1){throw "expected red tests"}
}
Invoke-SerialLab {
uv run --no-sync pytest -q tests/test_response_identity.py tests/test_network_completeness.py tests/test_expected_state.py tests/test_persistence.py::test_wait_only_for_the_original_pending_write tests/test_speed.py -p no:cacheprovider --basetemp="$z/tmp/green" --tb=short *> "$z/green.log"
$r=$LASTEXITCODE
Get-Content "$z/green.log" -Tail 14
if($r){exit $r}
}
```
