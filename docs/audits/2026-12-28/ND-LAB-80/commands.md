# ND-LAB-80 · Команды проверки

Из рабочей копии с кодом `85c9c56` и файлами этого аудита, в новом
каталоге выводов. Нужен также архив ND-LAB-53, описанный в
[исходной проверке](baseline.md). Команды последовательно запускаются
в PowerShell. Каждый блок получает блокировку на время работы.
После блока восстанавливаются переменные окружения.

```powershell
$ErrorActionPreference='Stop'
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-28/ND-LAB-80'
$z="$PWD/outputs/nd-lab80"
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
    try { & $body } finally { $lock.Dispose(); $env:PYTHONPATH=$originalPath; $env:NO_PROXY=$original }
}
$original=$env:NO_PROXY
$originalPath=$env:PYTHONPATH
Invoke-SerialLab {
uv run --no-sync ruff format src/testence/assurance.py src/testence/persistence.py src/testence/ui_policy.py tests/test_persistence.py tests/test_ui_action_windows.py
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync ruff check --fix src/testence/assurance.py src/testence/persistence.py src/testence/ui_policy.py tests/test_persistence.py tests/test_ui_action_windows.py
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync mypy src scripts
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
uv run --no-sync pytest -q tests/test_persistence.py::test_save_requires_one_strict_leaf_click -p no:cacheprovider --basetemp="$z/tmp/green" --tb=short *> "$z/green.log"
$r=$LASTEXITCODE
Get-Content "$z/green.log" -Tail 22
if($r -ne 0){throw "Unexpected pytest result $r"}
}
Invoke-SerialLab {
$env:PYTHONPATH="$PWD/src"
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/faults80.py" "$PWD/outputs/nd-lab53/pairs" fixed p0-new p1-new p2-new p3-new p4-new p5-new *> "$z/fixed.log"
$r=$LASTEXITCODE
Get-Content "$z/fixed.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync pytest -q tests/test_persistence.py tests/test_ui_action_windows.py tests/test_ui_policy.py tests/test_ui_upload.py tests/test_capabilities.py -p no:cacheprovider --basetemp="$z/tmp/focused" --tb=short *> "$z/focused.log"
$r=$LASTEXITCODE
Get-Content "$z/focused.log" -Tail 22
if($r -ne 0){throw "Unexpected pytest result $r"}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/series80.py" "$z/pairs" capture 85c9c56 *> "$z/capture.log"
$r=$LASTEXITCODE
Get-Content "$z/capture.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/series80.py" "$z/pairs" review *> "$z/review.log"
$r=$LASTEXITCODE
Get-Content "$z/review.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
$env:PYTHONPATH="$PWD/src"
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/faults80.py" "$z/pairs" fixed p0-new p1-new p2-new p3-new p4-new p5-new *> "$z/live.log"
$r=$LASTEXITCODE
Get-Content "$z/live.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B bench/persistence_proof.py --channel chromium --group valid --out "$z/valid" *> "$z/valid.log"
$r=$LASTEXITCODE
Get-Content "$z/valid.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
foreach($side in 'base','new'){
    $env:PYTHONPATH="$z/pairs/$side/src"
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/workload80.py" "$z" $side *> "$z/workload-$side.log"
$r=$LASTEXITCODE
Get-Content "$z/workload-$side.log" -Tail 10
if($r){exit $r}
}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/cost80.py" "$z/pairs" *> "$z/cost.log"
$r=$LASTEXITCODE
Get-Content "$z/cost.log" -Tail 10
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
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/tails80.py" "$z/pairs" *> "$z/tails.log"
$r=$LASTEXITCODE
Get-Content "$z/tails.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
foreach($side in 'base','new'){
    $env:PYTHONPATH="$z/pairs/$side/src"
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/verdict80.py" "$z/pairs" $side *> "$z/verdict-$side.log"
$r=$LASTEXITCODE
Get-Content "$z/verdict-$side.log" -Tail 10
if($r){exit $r}
}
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

Исходное воспроизведение на `7fc2adb` только с новым тестом в `tests/test_persistence.py` использовало ту же функцию и новый basetemp.

```powershell
Invoke-SerialLab {
uv run --no-sync pytest -q tests/test_persistence.py::test_save_requires_one_strict_leaf_click -p no:cacheprovider --basetemp="$z/tmp/red" --tb=short *> "$z/red.log"
$r=$LASTEXITCODE
Get-Content "$z/red.log" -Tail 22
if($r -ne 1){throw "Unexpected pytest result $r"}
}
```
