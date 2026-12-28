# ND-LAB-78 · Воспроизведение

В рабочей копии с кодом движка cb6736c и этими файлами аудита. Нужен свежий каталог данных, доступный loopback и установленный Chromium Headless Shell. Отдельная блокировка для каждого блока. Повторный разбор использует уже собранные файлы и не отправляет новых заказов.

```powershell
$ErrorActionPreference='Stop'
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-28/ND-LAB-78'
$z="$PWD/outputs/nd-lab78"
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
    try { & $body } finally { $lock.Dispose() }
}
$original=$env:NO_PROXY
Invoke-SerialLab {
foreach($side in 'base','candidate'){
    $rev=@{base='e4a13b3';candidate='cb6736c'}[$side]
    git archive --format=zip --output="$z/$side.zip" $rev src
    if($LASTEXITCODE){exit $LASTEXITCODE}
    uv run --no-sync python -m zipfile -e "$z/$side.zip" "$z/$side"
    if($LASTEXITCODE){exit $LASTEXITCODE}
}
New-Item -ItemType Directory -Path "$z/pilot" | Out-Null
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/orders78.py" "$z/pilot" p0-candidate candidate large probe *> "$z/pilot/p0-candidate.log"
$r=$LASTEXITCODE
Get-Content "$z/pilot/p0-candidate.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/sweep.py" "$z" probe large *> "$z/probe-large.log"
$r=$LASTEXITCODE
Get-Content "$z/probe-large.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/sweep.py" "$z" probe small *> "$z/probe-small.log"
$r=$LASTEXITCODE
Get-Content "$z/probe-small.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/sweep.py" "$z" stock small *> "$z/stock-small.log"
$r=$LASTEXITCODE
Get-Content "$z/stock-small.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/sweep.py" "$z" stock large *> "$z/stock-large.log"
$r=$LASTEXITCODE
Get-Content "$z/stock-large.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
New-Item -ItemType Directory -Path "$z/negative" | Out-Null
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/hidden78.py" "$z/negative" run *> "$z/negative/hidden.log"
$r=$LASTEXITCODE
Get-Content "$z/negative/hidden.log" -Tail 6
if($r -ne 1){throw 'Expected hidden confirmation failure'}
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/hidden78.py" "$z/negative" verify *> "$z/check-hidden.log"
$r=$LASTEXITCODE
Get-Content "$z/check-hidden.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
foreach($mode in 'clean-click','clean-api'){
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/../ND-LAB-77/defects77.py" "$z/negative" $mode *> "$z/check-$mode.log"
$r=$LASTEXITCODE
Get-Content "$z/check-$mode.log" -Tail 10
if($r){exit $r}
}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/report78.py" "$z" probe-small probe-large stock-small stock-large *> "$z/report78.log"
$r=$LASTEXITCODE
Get-Content "$z/report78.log" -Tail 10
if($r){exit $r}
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/tails78.py" "$z" *> "$z/tails78.log"
$r=$LASTEXITCODE
Get-Content "$z/tails78.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY=$original
uv run --no-sync pytest -q tests/test_fingerprint_reuse.py tests/test_text_wait_budget.py tests/test_playwright_wait.py -p no:cacheprovider --basetemp="$z/tmp/fresh" --tb=short *> "$z/fresh.log"
$r=$LASTEXITCODE
Get-Content "$z/fresh.log" -Tail 12
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/hidden78.py" "$z/negative" verify *> "$z/strict-hidden.log"
$r=$LASTEXITCODE
Get-Content "$z/strict-hidden.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/report78.py" "$z" probe-small probe-large stock-small stock-large *> "$z/report78.log"
$r=$LASTEXITCODE
Get-Content "$z/report78.log" -Tail 10
if($r){exit $r}
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/tails78.py" "$z" *> "$z/tails78.log"
$r=$LASTEXITCODE
Get-Content "$z/tails78.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY=$original
$dirs='src','tests','bench','scripts','examples',$d
uv run --no-sync ruff format --check @dirs
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync ruff check @dirs
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync mypy src scripts
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync pytest -q tests/test_documentation.py -p no:cacheprovider --basetemp="$z/tmp/final-docs" --tb=short *> "$z/final-docs.log"
$r=$LASTEXITCODE
Get-Content "$z/final-docs.log" -Tail 4
if($r){exit $r}
}
```
