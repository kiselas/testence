# ND-LAB-79 · Проверки

Для положительных прогонов нужен исходный код d2b9e2c и эти файлы
аудита. Для исторических сравнений нужны каталоги outputs/nd-lab77
и outputs/nd-lab78 из команд соответствующих аудитов.
Выполнять в этой рабочей копии с новым каталогом данных, PowerShell,
установленными зависимостями и Chromium Headless Shell.

Исходный отказ на 1e0da6b с тремя новыми тестами до добавления scale(0)
и промежуточные проверки перечислены отдельно. Эти команды не входят
в повтор положительного запуска. Для них также использовалась функция
Invoke-SerialLab ниже.

```powershell
Invoke-SerialLab {
uv run --no-sync pytest -q tests/test_failure_diagnostics.py -k "transparent_confirmation or preview_preserves or preview_checks" -p no:cacheprovider --basetemp="$z/tmp/red" --tb=short *> "$z/red.log"
$r=$LASTEXITCODE
Get-Content "$z/red.log" -Tail 22
if($r -ne 1){throw "Unexpected pytest result $r"}
}
Invoke-SerialLab {
uv run --no-sync pytest -q tests/test_failure_diagnostics.py tests/test_diagnostic_sources.py tests/test_authoring_friction.py -p no:cacheprovider --basetemp="$z/tmp/green" --tb=short *> "$z/green.log"
$r=$LASTEXITCODE
Get-Content "$z/green.log" -Tail 22
if($r -ne 0){throw "Unexpected pytest result $r"}
}
Invoke-SerialLab {
uv run --no-sync pytest -q tests/test_failure_diagnostics.py::test_preview_preserves_hidden_positions_and_reads_replacements_afresh -p no:cacheprovider --basetemp="$z/tmp/geom" --tb=short *> "$z/geom.log"
$r=$LASTEXITCODE
Get-Content "$z/geom.log" -Tail 22
if($r -ne 1){throw "Unexpected pytest result $r"}
}
```

```powershell
$ErrorActionPreference='Stop'
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-28/ND-LAB-79'
$z="$PWD/outputs/nd-lab79"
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
uv run --no-sync ruff format src/testence/engine/outcome_snapshot.py src/testence/engine/playwright_cdp.py tests/test_failure_diagnostics.py
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync ruff check src/testence/engine/outcome_snapshot.py src/testence/engine/playwright_cdp.py tests/test_failure_diagnostics.py
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
uv run --no-sync pytest -q tests/test_failure_diagnostics.py tests/test_diagnostic_sources.py tests/test_authoring_friction.py -p no:cacheprovider --basetemp="$z/tmp/focused" --tb=short *> "$z/focused.log"
$r=$LASTEXITCODE
Get-Content "$z/focused.log" -Tail 22
if($r -ne 0){throw "Unexpected pytest result $r"}
}
Invoke-SerialLab {
uv run --no-sync ruff format "$d"
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync ruff check "$d" --fix
if($LASTEXITCODE){exit $LASTEXITCODE}
foreach($side in 'base','candidate'){
    $rev=@{base='1e0da6b';candidate='d2b9e2c'}[$side]
    git archive --format=zip --output="$z/$side.zip" $rev src
    if($LASTEXITCODE){exit $LASTEXITCODE}
    uv run --no-sync python -m zipfile -e "$z/$side.zip" "$z/$side"
    if($LASTEXITCODE){exit $LASTEXITCODE}
}
New-Item -ItemType Directory -Path "$z/pilot" | Out-Null
}
Invoke-SerialLab {
New-Item -ItemType Directory -Path "$z/negative" | Out-Null
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/../ND-LAB-78/hidden78.py" "$z/negative" run *> "$z/negative/hidden.log"
$r=$LASTEXITCODE
Get-Content "$z/negative/hidden.log" -Tail 6
if($r -ne 1){throw 'Expected hidden confirmation failure'}
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/../ND-LAB-78/hidden78.py" "$z/negative" verify *> "$z/check-hidden.log"
$r=$LASTEXITCODE
Get-Content "$z/check-hidden.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/verify79.py" "$z/negative" *> "$z/check-hint.log"
$r=$LASTEXITCODE
Get-Content "$z/check-hint.log" -Tail 10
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
uv run --no-sync python -B "$d/../ND-LAB-78/orders78.py" "$z/pilot" p0-candidate candidate large probe *> "$z/pilot/p0-candidate.log"
$r=$LASTEXITCODE
Get-Content "$z/pilot/p0-candidate.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/../ND-LAB-78/sweep.py" "$z" stock small *> "$z/stock-small.log"
$r=$LASTEXITCODE
Get-Content "$z/stock-small.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/../ND-LAB-78/sweep.py" "$z" stock large *> "$z/stock-large.log"
$r=$LASTEXITCODE
Get-Content "$z/stock-large.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/../ND-LAB-78/report78.py" "$z" stock-small stock-large *> "$z/report.log"
$r=$LASTEXITCODE
Get-Content "$z/report.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY=$original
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
uv run --no-sync python -B "$d/verify79.py" "$PWD/outputs/nd-lab78/negative" *> "$z/prior-hint.log"
$r=$LASTEXITCODE
Get-Content "$z/prior-hint.log" -Tail 4
if($r -ne 1 -or !(Select-String -Quiet -Pattern 'AssertionError' -Path "$z/prior-hint.log")){throw 'Expected conflicting hint on the archived run'}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/click79.py" "$z" pilot *> "$z/pilot-clicks.log"
$r=$LASTEXITCODE
Get-Content "$z/pilot-clicks.log" -Tail 10
if($r){exit $r}
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/click79.py" "$z" archive "$PWD/outputs/nd-lab78" *> "$z/archive-clicks.log"
$r=$LASTEXITCODE
Get-Content "$z/archive-clicks.log" -Tail 10
if($r){exit $r}
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/click79.py" "$z" stock *> "$z/stock-clicks.log"
$r=$LASTEXITCODE
Get-Content "$z/stock-clicks.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/position79.py" "$z" "$PWD/outputs/nd-lab78" "$PWD/outputs/nd-lab77" *> "$z/position.log"
$r=$LASTEXITCODE
Get-Content "$z/position.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/frames79.py" "$PWD/outputs/nd-lab77" "$z" *> "$z/frames.log"
$r=$LASTEXITCODE
Get-Content "$z/frames.log" -Tail 10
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
