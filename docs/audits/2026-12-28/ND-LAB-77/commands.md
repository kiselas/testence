# ND-LAB-77 · Команды воспроизведения

Из корня этой рабочей копии с проверенной реализацией и файлами аудита.
PowerShell 7, окружение uv с Chromium Headless Shell, без ALLURE_TESTPLAN_PATH.
Нужен новый каталог вывода. Архив A получен из Git, в копию B вносятся
изменения только в двух исходных файлах. Оба используют один bench.
В блоке duplicate ожидается ненулевой выход синтетического теста, затем
причину и журнал проверяет отдельный процесс.

```powershell
$ErrorActionPreference='Stop'
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-28/ND-LAB-77'
$z="$PWD/outputs/nd-lab77"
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
git archive --format=zip --output="$z/source.zip" e4a13b3 src
if($LASTEXITCODE){exit $LASTEXITCODE}
.venv/Scripts/python.exe -B -c "import zipfile; f=zipfile.ZipFile(r'$z/source.zip'); assert f.comment.startswith(b'e4a13b3'); f.extractall(r'$z/e4a13b3')"
if($LASTEXITCODE){exit $LASTEXITCODE}
New-Item -ItemType Directory -Path "$z/controls"|Out-Null
}
Invoke-SerialLab {
foreach($mode in 'node','browser'){
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/orders77.py" "$z/controls" $mode small $mode *> "$z/controls/$mode.log"
$r=$LASTEXITCODE
Get-Content "$z/controls/$mode.log" -Tail 10
if($r){exit $r}
}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/series77.py" "$z/probe" probe 2 *> "$z/probe.log"
$r=$LASTEXITCODE
Get-Content "$z/probe.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/series77.py" "$z/stock" stock 2 *> "$z/stock.log"
$r=$LASTEXITCODE
Get-Content "$z/stock.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/trace77.py" "$z" controls probe stock *> "$z/trace.log"
$r=$LASTEXITCODE
Get-Content "$z/trace.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/pairs77.py" "$z/probe-large" probe large 2 *> "$z/probe-large.log"
$r=$LASTEXITCODE
Get-Content "$z/probe-large.log" -Tail 10
if($r){exit $r}
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/pairs77.py" "$z/probe-small" probe small 2 *> "$z/probe-small.log"
$r=$LASTEXITCODE
Get-Content "$z/probe-small.log" -Tail 10
if($r){exit $r}
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/pairs77.py" "$z/stock-large" stock large 4 *> "$z/stock-large.log"
$r=$LASTEXITCODE
Get-Content "$z/stock-large.log" -Tail 10
if($r){exit $r}
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/pairs77.py" "$z/stock-small" stock small 4 *> "$z/stock-small.log"
$r=$LASTEXITCODE
Get-Content "$z/stock-small.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
.venv/Scripts/python.exe -B -c "import zipfile; f=zipfile.ZipFile(r'$z/source.zip'); assert f.comment.startswith(b'e4a13b3'); f.extractall(r'$z/candidate')"
if($LASTEXITCODE){exit $LASTEXITCODE}
foreach($file in 'playwright_wait.py','playwright_cdp.py'){
Copy-Item -LiteralPath "src/testence/engine/$file" -Destination "$z/candidate/src/testence/engine/$file"
}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/pairs77.py" "$z/probe-large-ab" probe large 2 panel *> "$z/probe-large-ab.log"
$r=$LASTEXITCODE
Get-Content "$z/probe-large-ab.log" -Tail 10
if($r){exit $r}
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/pairs77.py" "$z/probe-small-ab" probe small 2 panel *> "$z/probe-small-ab.log"
$r=$LASTEXITCODE
Get-Content "$z/probe-small-ab.log" -Tail 10
if($r){exit $r}
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/pairs77.py" "$z/stock-large-ab" stock large 4 panel *> "$z/stock-large-ab.log"
$r=$LASTEXITCODE
Get-Content "$z/stock-large-ab.log" -Tail 10
if($r){exit $r}
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/pairs77.py" "$z/stock-small-ab" stock small 4 panel *> "$z/stock-small-ab.log"
$r=$LASTEXITCODE
Get-Content "$z/stock-small-ab.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
foreach($file in 'playwright_wait.py','playwright_cdp.py'){
if ((Get-FileHash "src/testence/engine/$file").Hash -ne (Get-FileHash "$z/candidate/src/testence/engine/$file").Hash) {throw "candidate mismatch"}
}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/verify77.py" "$z" probe-large probe-small stock-large stock-small probe-large-ab probe-small-ab stock-large-ab stock-small-ab *> "$z/all.log"
$r=$LASTEXITCODE
Get-Content "$z/all.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
.venv/Scripts/python.exe -B "$d/elapsed77.py" "$z" *> "$z/elapsed.log"
$r=$LASTEXITCODE
Get-Content "$z/elapsed.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
.venv/Scripts/python.exe -B "$d/response77.py" "$z" *> "$z/response.log"
$r=$LASTEXITCODE
Get-Content "$z/response.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
New-Item -ItemType Directory -Path "$z/negative"|Out-Null
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/scope77.py" "$z/negative" duplicate panel duplicate large candidate *> "$z/negative/duplicate.log"
$r=$LASTEXITCODE
Get-Content "$z/negative/duplicate.log" -Tail 6
if($r -ne 1){throw "expected strict failure"}
foreach($mode in 'clean-click','clean-api','duplicate'){
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/defects77.py" "$z/negative" $mode *> "$z/check-$mode.log"
$r=$LASTEXITCODE
Get-Content "$z/check-$mode.log" -Tail 10
if($r){exit $r}
}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/within77.py" "$z/alternating" *> "$z/alternating.log"
$r=$LASTEXITCODE
Get-Content "$z/alternating.log" -Tail 10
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
uv run --no-sync pytest -q tests/test_documentation.py -p no:cacheprovider --basetemp="$z/tmp/final-docs" --tb=short *> "$z/final-docs.log"
$r=$LASTEXITCODE
Get-Content "$z/final-docs.log" -Tail 4
if($r){exit $r}
}
```
