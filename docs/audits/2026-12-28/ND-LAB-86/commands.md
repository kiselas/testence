# ND-LAB-86 · Команды

PowerShell в рабочей копии с `7722bc3` и файлами этого аудита.
Использовать новый каталог `outputs/nd-lab86`. Код движка и стенда
взят из `f8b2c3a`. Прототип в `pulse/check` изменяется только
внутри локальной копии, созданной из git. Три отдельных прогона
`driver` используют наблюдатель на уровне Node в процессах воркеров.

```powershell
$ErrorActionPreference='Stop'
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-28/ND-LAB-86'
$z="$PWD/outputs/nd-lab86"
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
uv run --no-sync python -B "$d/series86.py" "$z/pilot" pilot *> "$z/pilot.log"
$r=$LASTEXITCODE
Get-Content "$z/pilot.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/review86.py" "$z/pilot" 1 *> "$z/checkpilot.log"
$r=$LASTEXITCODE
Get-Content "$z/checkpilot.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/series86.py" "$z/series" series *> "$z/series.log"
$r=$LASTEXITCODE
Get-Content "$z/series.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/review86.py" "$z/series" 6 *> "$z/review-series.log"
$r=$LASTEXITCODE
Get-Content "$z/review-series.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/driver86.py" "$z/driver" 3 "$z/series/base" *> "$z/driver.log"
$r=$LASTEXITCODE
Get-Content "$z/driver.log" -Tail 16
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/pulse86.py" "$z/pulse" 6 *> "$z/pulse.log"
$r=$LASTEXITCODE
Get-Content "$z/pulse.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/pulse86.py" "$z/pulse" 6 review *> "$z/analyze.log"
$r=$LASTEXITCODE
Get-Content "$z/analyze.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/contexts86.py" "$z" *> "$z/contexts.log"
$r=$LASTEXITCODE
Get-Content "$z/contexts.log" -Tail 10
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
