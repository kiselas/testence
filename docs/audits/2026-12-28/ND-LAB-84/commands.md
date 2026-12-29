# ND-LAB-84 · Команды

PowerShell в рабочей копии с `25ebfaa` и файлами этого аудита.
Понадобится новый каталог `outputs/nd-lab84`. Обе копии исходников
создаются из одного и того же коммита `34647ab`. Первая серия
предварительных проверок допускает обнаружение расхождения
в обычном Chromium, но требует одинаковых результатов A и B.
Для положительных испытаний Chromium Headless Shell выбран явно.

```powershell
$ErrorActionPreference='Stop'
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-28/ND-LAB-84'
$z="$PWD/outputs/nd-lab84"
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
uv run --no-sync python -B "$d/probe84.py" "$z/series" prepare *> "$z/series-prepare.log"
$r=$LASTEXITCODE
Get-Content "$z/series-prepare.log" -Tail 3
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/probe84.py" "$z/series" probe *> "$z/series-probe.log"
$r=$LASTEXITCODE
Get-Content "$z/series-probe.log" -Tail 3
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/probe84.py" "$z/series" chromium *> "$z/series-chromium.log"
$r=$LASTEXITCODE
Get-Content "$z/series-chromium.log" -Tail 3
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/review84.py" "$z/series" probe chromium *> "$z/series-review-static.log"
$r=$LASTEXITCODE
Get-Content "$z/series-review-static.log" -Tail 24
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/probe84.py" "$z/series" valid *> "$z/series-valid.log"
$r=$LASTEXITCODE
Get-Content "$z/series-valid.log" -Tail 3
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/probe84.py" "$z/series" all *> "$z/series-all.log"
$r=$LASTEXITCODE
Get-Content "$z/series-all.log" -Tail 3
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/review84.py" "$z/series" valid all *> "$z/series-review-full.log"
$r=$LASTEXITCODE
Get-Content "$z/series-review-full.log" -Tail 24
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
