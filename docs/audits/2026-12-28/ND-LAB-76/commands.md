# ND-LAB-76 · Повтор на локальном стенде

Из корня рабочей копии с исходниками `d00bfbc` и файлами аудита.
PowerShell 7, окружение uv с установленным Chromium Headless Shell,
без ALLURE_TESTPLAN_PATH. Нужен свежий каталог вывода. Порядок в sweep
фиксирован, распределение заказов в xdist зависит от планировщика. Все браузерные
серии идут по очереди. [Разбор](README.md) использует только синтетические данные.

```powershell
$ErrorActionPreference='Stop'
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-28/ND-LAB-76'
$z="$PWD/outputs/nd-lab76"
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
uv run --no-sync python -B "$d/sources.py" "$z"
if($LASTEXITCODE){exit $LASTEXITCODE}
New-Item -ItemType Directory -Path "$z/pilot"|Out-Null
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/orders76.py" "$z/pilot" base p0-base probe *> "$z/pilot/p0-base.log"
$r=$LASTEXITCODE
Get-Content "$z/pilot/p0-base.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
$env:TESTENCE_DEBUG_PORT='0'
.venv/Scripts/python.exe -B "$d/read76.py" "$z/pilot" *> "$z/pilot-analysis.log"
$r=$LASTEXITCODE
Get-Content "$z/pilot-analysis.log" -Tail 22
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/sweep.py" "$z/probe" probe *> "$z/probe.log"
$r=$LASTEXITCODE
Get-Content "$z/probe.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
$env:TESTENCE_DEBUG_PORT='0'
.venv/Scripts/python.exe -B "$d/read76.py" "$z/probe" *> "$z/probe-analysis.log"
$r=$LASTEXITCODE
Get-Content "$z/probe-analysis.log" -Tail 22
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/sweep.py" "$z/stock" stock *> "$z/stock.log"
$r=$LASTEXITCODE
Get-Content "$z/stock.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
$env:TESTENCE_DEBUG_PORT='0'
.venv/Scripts/python.exe -B "$d/read76.py" "$z/stock" *> "$z/stock-analysis.log"
$r=$LASTEXITCODE
Get-Content "$z/stock-analysis.log" -Tail 22
if($r){exit $r}
}
Invoke-SerialLab {
foreach($arm in 'base','sparse','merged') {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/pulse76.py" "$z" $arm *> "$z/pulse-$arm.log"
$r=$LASTEXITCODE
Get-Content "$z/pulse-$arm.log" -Tail 10
if($r){exit $r}
}
}
Invoke-SerialLab {
New-Item -ItemType Directory -Path "$z/binding"|Out-Null
foreach($arm in 'base','sparse','merged') {
foreach($kind in 'clean-click','clean-api'){
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/../ND-LAB-73/binding.py" "$z/binding/$arm-$kind" "$z/$arm/src" $kind *> "$z/binding/$arm-$kind.log"
$r=$LASTEXITCODE
Get-Content "$z/binding/$arm-$kind.log" -Tail 10
if($r){exit $r}
}
}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/dense76.py" "$z/extra" extract *> "$z/dense-extract.log"
$r=$LASTEXITCODE
Get-Content "$z/dense-extract.log" -Tail 10
if($r){exit $r}
foreach($arm in 'base','dense') {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/pulse76.py" "$z/extra" $arm *> "$z/extra/pulse-$arm.log"
$r=$LASTEXITCODE
Get-Content "$z/extra/pulse-$arm.log" -Tail 10
if($r){exit $r}
}
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/dense76.py" "$z/extra" probe *> "$z/dense-probe.log"
$r=$LASTEXITCODE
Get-Content "$z/dense-probe.log" -Tail 10
if($r){exit $r}
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/dense76.py" "$z/extra" stock *> "$z/dense-stock.log"
$r=$LASTEXITCODE
Get-Content "$z/dense-stock.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
New-Item -ItemType Directory -Path "$z/extra/binding"|Out-Null
foreach($arm in 'dense') {
foreach($kind in 'clean-click','clean-api'){
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/../ND-LAB-73/binding.py" "$z/extra/binding/$arm-$kind" "$z/extra/$arm/src" $kind *> "$z/extra/binding/$arm-$kind.log"
$r=$LASTEXITCODE
Get-Content "$z/extra/binding/$arm-$kind.log" -Tail 10
if($r){exit $r}
}
}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/verify76.py" "$z" *> "$z/verify.log"
$r=$LASTEXITCODE
Get-Content "$z/verify.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/tails76.py" "$z" *> "$z/tails.log"
$r=$LASTEXITCODE
Get-Content "$z/tails.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY=$original
uv run --no-sync pytest -q tests/test_text_wait_budget.py tests/test_playwright_wait.py  -p no:cacheprovider --basetemp="$z/tmp/target" --tb=short *> "$z/target.log"
$r=$LASTEXITCODE
Get-Content "$z/target.log" -Tail 10
if($r -ne 0){throw "unexpected status $r"}
}
Invoke-SerialLab {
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
