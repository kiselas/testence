# ND-LAB-82 · Воспроизведение

Рабочая копия на `a66269f` с файлами аудита. Нужен свежий каталог
выводов. Блоки запускаются по одному. Исправленная последовательность
сначала выполняет статическую пробу на каждом канале. При ненулевом
коде в обычном Chromium не продолжать серию на этом канале. Скрипты
с двумя страницами работают только с Chromium Headless Shell.

```powershell
$ErrorActionPreference='Stop'
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-28/ND-LAB-82'
$z="$PWD/outputs/nd-lab82"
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
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B bench/loopback_integrity.py --channel chromium *> "$z/preflight.log"
$r=$LASTEXITCODE
Get-Content "$z/preflight.log"
if($r -notin 0,2){exit $r}; $script:clean=($r -eq 0)
}
if($clean){
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/../ND-LAB-81/series81.py" "$z/pairs" capture *> "$z/capture.log"
$r=$LASTEXITCODE
Get-Content "$z/capture.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/../ND-LAB-81/report81.py" "$z/pairs" review *> "$z/report.log"
$r=$LASTEXITCODE
Get-Content "$z/report.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/../ND-LAB-81/path81.py" "$z/pairs" *> "$z/path.log"
$r=$LASTEXITCODE
Get-Content "$z/path.log" -Tail 10
if($r){exit $r}
}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B bench/loopback_integrity.py --channel chromium-headless-shell *> "$z/preflight-shell.log"
$r=$LASTEXITCODE
Get-Content "$z/preflight-shell.log"
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/orders82.py" "$z/valid" small probe *> "$z/valid.log"
$r=$LASTEXITCODE
Get-Content "$z/valid.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/series82.py" "$z" prepare *> "$z/prepare.log"
$r=$LASTEXITCODE
Get-Content "$z/prepare.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/series82.py" "$z" probe small *> "$z/probe-small.log"
$r=$LASTEXITCODE
Get-Content "$z/probe-small.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/series82.py" "$z" probe large *> "$z/probe-large.log"
$r=$LASTEXITCODE
Get-Content "$z/probe-large.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/series82.py" "$z" stock small *> "$z/stock-small.log"
$r=$LASTEXITCODE
Get-Content "$z/stock-small.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/series82.py" "$z" stock large *> "$z/stock-large.log"
$r=$LASTEXITCODE
Get-Content "$z/stock-large.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/report82.py" "$z" probe *> "$z/probe-review.log"
$r=$LASTEXITCODE
Get-Content "$z/probe-review.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/report82.py" "$z" stock *> "$z/stock-review.log"
$r=$LASTEXITCODE
Get-Content "$z/stock-review.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/faults82.py" "$z" *> "$z/faults.log"
$r=$LASTEXITCODE
Get-Content "$z/faults.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/elapsed82.py" "$z" *> "$z/elapsed.log"
$r=$LASTEXITCODE
Get-Content "$z/elapsed.log" -Tail 10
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

При исходном измерении оба статических контроля добавлены после отказа на preview. Команды для двух первых попыток приведены для протокола. В первой использовался chromium, во второй chromium-headless-shell, обе ещё без вызова record_browser_context.

```powershell
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/orders82.py" "$z/pilot" small probe *> "$z/pilot.log"
$r=$LASTEXITCODE
Get-Content "$z/pilot.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/orders82.py" "$z/shell" small probe *> "$z/shell.log"
$r=$LASTEXITCODE
Get-Content "$z/shell.log" -Tail 10
if($r){exit $r}
}
```
