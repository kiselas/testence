# ND-LAB-87 · Команды

PowerShell в рабочей копии с `4aaaed5` и файлами этого аудита.
Использовать новый каталог `outputs/nd-lab87`. Прототип в `pairs/check`
изменяется только внутри локальной копии, созданной из git.
При проверке исходной оценки журналов нужен именно `4aaaed5`.

```powershell
$ErrorActionPreference='Stop'
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-28/ND-LAB-87'
$z="$PWD/outputs/nd-lab87"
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
uv run --no-sync ruff format $d
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync ruff check --fix $d
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/series87.py" "$z/pairs" prepare *> "$z/prepare.log"
$r=$LASTEXITCODE
Get-Content "$z/prepare.log" -Tail 12
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/series87.py" "$z/pairs" pilot early 1 *> "$z/pilot.log"
$r=$LASTEXITCODE
Get-Content "$z/pilot.log" -Tail 12
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/series87.py" "$z/pairs" late late 6 *> "$z/late.log"
$r=$LASTEXITCODE
Get-Content "$z/late.log" -Tail 12
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/series87.py" "$z/pairs" long long 3 *> "$z/long.log"
$r=$LASTEXITCODE
Get-Content "$z/long.log" -Tail 12
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/review87.py" "$z/pairs" long long 3 *> "$z/check-long.log"
$r=$LASTEXITCODE
Get-Content "$z/check-long.log" -Tail 12
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/verify87.py" "$z/pairs" damage *> "$z/verify-damage.log"
$r=$LASTEXITCODE
Get-Content "$z/verify-damage.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/series87.py" "$z/pairs" fault fault 1 *> "$z/fault.log"
$r=$LASTEXITCODE
Get-Content "$z/fault.log" -Tail 12
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/extras87.py" "$z/pairs" api api 1 *> "$z/api.log"
$r=$LASTEXITCODE
Get-Content "$z/api.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/extras87.py" "$z/pairs" brief brief 2 *> "$z/brief.log"
$r=$LASTEXITCODE
Get-Content "$z/brief.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/extras87.py" "$z/pairs" cost late 2 *> "$z/cost.log"
$r=$LASTEXITCODE
Get-Content "$z/cost.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/extras87.py" "$z/pairs" load long 1 *> "$z/load.log"
$r=$LASTEXITCODE
Get-Content "$z/load.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/series87.py" "$z/pairs" early early 3 *> "$z/early.log"
$r=$LASTEXITCODE
Get-Content "$z/early.log" -Tail 12
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/review87.py" "$z/pairs" pilot early 1 *> "$z/check-pilot.log"
$r=$LASTEXITCODE
Get-Content "$z/check-pilot.log" -Tail 12
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/review87.py" "$z/pairs" late late 6 *> "$z/check-late.log"
$r=$LASTEXITCODE
Get-Content "$z/check-late.log" -Tail 12
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/review87.py" "$z/pairs" early early 3 *> "$z/check-early.log"
$r=$LASTEXITCODE
Get-Content "$z/check-early.log" -Tail 12
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/review87.py" "$z/pairs" fault fault 1 *> "$z/check-fault.log"
$r=$LASTEXITCODE
Get-Content "$z/check-fault.log" -Tail 12
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/verify87.py" "$z/pairs" api *> "$z/verify-api.log"
$r=$LASTEXITCODE
Get-Content "$z/verify-api.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/review87.py" "$z/pairs" brief brief 2 *> "$z/check-brief.log"
$r=$LASTEXITCODE
Get-Content "$z/check-brief.log" -Tail 12
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/review87.py" "$z/pairs" cost late 2 *> "$z/check-cost.log"
$r=$LASTEXITCODE
Get-Content "$z/check-cost.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/review87.py" "$z/pairs" load long 1 *> "$z/check-load.log"
$r=$LASTEXITCODE
Get-Content "$z/check-load.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/verify87.py" "$z/pairs" cost *> "$z/verify-cost.log"
$r=$LASTEXITCODE
Get-Content "$z/verify-cost.log" -Tail 10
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
```
