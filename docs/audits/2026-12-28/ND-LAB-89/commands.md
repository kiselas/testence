# ND-LAB-89 · Команды

PowerShell с `a239363` и этим аудитом, новый каталог `outputs/nd-lab89`.
Для обоих архивов на диске используется `a8a4b0f`. Разница `a239363`
только в тестовой заготовке сравнения. Ниже пилот приведён с итоговым
фильтром таймеров. Его первоначальный результат исключён из оценок.

```powershell
$ErrorActionPreference='Stop'
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-28/ND-LAB-89'
$z="$PWD/outputs/nd-lab89"
New-Item -ItemType Directory -Path "$z/tmp" | Out-Null
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
function Invoke-SerialLab([scriptblock]$body) {
    $path='D:/Projects/testence-s893/outputs/s8155-20261221/serial-lab.lock'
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
uv run --no-sync ruff format $d
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync ruff check --fix $d
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/series89.py" "$z/pairs" prepare *> "$z/prepare.log"
$r=$LASTEXITCODE
Get-Content "$z/prepare.log" -Tail 14
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/series89.py" "$z/pairs" pilot save 1 overhead *> "$z/pilot.log"
$r=$LASTEXITCODE
Get-Content "$z/pilot.log" -Tail 14
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/review89.py" "$z/pairs" pilot save 1 overhead *> "$z/check-pilot.log"
$r=$LASTEXITCODE
Get-Content "$z/check-pilot.log" -Tail 14
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/series89.py" "$z/pairs" trace save 4 overhead *> "$z/trace.log"
$r=$LASTEXITCODE
Get-Content "$z/trace.log" -Tail 14
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/review89.py" "$z/pairs" trace save 4 overhead *> "$z/check-trace.log"
$r=$LASTEXITCODE
Get-Content "$z/check-trace.log" -Tail 14
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/series89.py" "$z/pairs" late late 2 driver *> "$z/late.log"
$r=$LASTEXITCODE
Get-Content "$z/late.log" -Tail 14
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/review89.py" "$z/pairs" late late 2 driver *> "$z/check-late.log"
$r=$LASTEXITCODE
Get-Content "$z/check-late.log" -Tail 14
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/series89.py" "$z/pairs" early early 2 driver *> "$z/early.log"
$r=$LASTEXITCODE
Get-Content "$z/early.log" -Tail 14
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/review89.py" "$z/pairs" early early 2 driver *> "$z/check-early.log"
$r=$LASTEXITCODE
Get-Content "$z/check-early.log" -Tail 14
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/series89.py" "$z/pairs" load save 2 renderer *> "$z/load.log"
$r=$LASTEXITCODE
Get-Content "$z/load.log" -Tail 14
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/review89.py" "$z/pairs" load save 2 renderer *> "$z/check-load.log"
$r=$LASTEXITCODE
Get-Content "$z/check-load.log" -Tail 14
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/series89.py" "$z/pairs" fault fault 1 clock *> "$z/fault.log"
$r=$LASTEXITCODE
Get-Content "$z/fault.log" -Tail 14
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/fault89.py" "$z/pairs" *> "$z/check-fault.log"
$r=$LASTEXITCODE
Get-Content "$z/check-fault.log" -Tail 14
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
uv run --no-sync python -B "$d/candidate89.py" "$z/second" *> "$z/second.log"
$r=$LASTEXITCODE
Get-Content "$z/second.log" -Tail 14
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/series89.py" "$z/second" candidate late 4 clock *> "$z/candidate.log"
$r=$LASTEXITCODE
Get-Content "$z/candidate.log" -Tail 14
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/review89.py" "$z/second" candidate late 4 clock *> "$z/check-candidate.log"
$r=$LASTEXITCODE
Get-Content "$z/check-candidate.log" -Tail 14
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/series89.py" "$z/second" confirm late 2 driver *> "$z/confirm.log"
$r=$LASTEXITCODE
Get-Content "$z/confirm.log" -Tail 14
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/review89.py" "$z/second" confirm late 2 driver *> "$z/check-confirm.log"
$r=$LASTEXITCODE
Get-Content "$z/check-confirm.log" -Tail 14
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/series89.py" "$z/second" tasks late 2 renderer *> "$z/tasks.log"
$r=$LASTEXITCODE
Get-Content "$z/tasks.log" -Tail 14
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/review89.py" "$z/second" tasks late 2 renderer *> "$z/check-tasks.log"
$r=$LASTEXITCODE
Get-Content "$z/check-tasks.log" -Tail 14
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/series89.py" "$z/second" regular save 2 clock *> "$z/regular.log"
$r=$LASTEXITCODE
Get-Content "$z/regular.log" -Tail 14
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/review89.py" "$z/second" regular save 2 clock *> "$z/check-regular.log"
$r=$LASTEXITCODE
Get-Content "$z/check-regular.log" -Tail 14
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/series89.py" "$z/second" fault fault 1 clock *> "$z/fault2.log"
$r=$LASTEXITCODE
Get-Content "$z/fault2.log" -Tail 14
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/fault89.py" "$z/second" *> "$z/check-fault2.log"
$r=$LASTEXITCODE
Get-Content "$z/check-fault2.log" -Tail 14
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
uv run --no-sync python -B "$d/reconcile89.py" "$z" *> "$z/reconcile.log"
$r=$LASTEXITCODE
Get-Content "$z/reconcile.log" -Tail 26
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/owners89.py" "$z" *> "$z/owners-final.log"
$r=$LASTEXITCODE
Get-Content "$z/owners-final.log" -Tail 14
if($r){exit $r}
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
Invoke-SerialLab {
$dirs='src','tests','bench','scripts','examples',$d,'docs/audits/2026-12-28/ND-LAB-88'
uv run --no-sync ruff format --check @dirs
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync ruff check @dirs
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync mypy src scripts
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync pytest -q tests/test_documentation.py -p no:cacheprovider --basetemp="$z/tmp/both-docs" --tb=short *> "$z/both-docs.log"
$r=$LASTEXITCODE
Get-Content "$z/both-docs.log" -Tail 4
if($r){exit $r}
}
```
