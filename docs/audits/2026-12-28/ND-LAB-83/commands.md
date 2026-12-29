# ND-LAB-83 · Проверка Save

В PowerShell из этой рабочей копии. Новый каталог для результатов,
код `34647ab` и файлы этого аудита. [До правки](baseline.md).
Каждый блок запускается отдельно и возвращает блокировку. Для
обычного Chromium указан статус, наблюдавшийся на этой машине.
На чистой машине статический контроль может пройти. Такой запуск
продолжится со сверкой настоящих форм, его результат следует
проверять отдельно. Подменять канал по результатам пробы не нужно.

```powershell
$ErrorActionPreference='Stop'
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-28/ND-LAB-83'
$z="$PWD/outputs/nd-lab83"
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
$files=@('bench/session_form.py','bench/persistence_proof.py','tests/test_persistence_form.py')
uv run --no-sync ruff format @files
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync ruff check --fix @files
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync pytest -q tests/test_persistence_form.py tests/test_session_form.py tests/test_loopback_integrity.py -p no:cacheprovider --basetemp="$z/tmp/finalfast" --tb=short *> "$z/finalfast.log"
$r=$LASTEXITCODE
Get-Content "$z/finalfast.log" -Tail 18
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B bench/persistence_proof.py --out "$z/static" --channel chromium --group valid --check-integrity *> "$z/static.log"
$r=$LASTEXITCODE
Get-Content "$z/static.log" -Tail 4
if($r -ne 2){throw "Unexpected code $r"}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B bench/persistence_proof.py --out "$z/clean" --channel chromium-headless-shell --group valid --check-integrity *> "$z/clean.log"
$r=$LASTEXITCODE
Get-Content "$z/clean.log" -Tail 4
if($r -ne 0){throw "Unexpected code $r"}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B bench/persistence_proof.py --out "$z/mixed" --channel chromium-headless-shell --group all --check-integrity *> "$z/mixed.log"
$r=$LASTEXITCODE
Get-Content "$z/mixed.log" -Tail 4
if($r -ne 0){throw "Unexpected code $r"}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/reject83.py" "$z/reject-valid" valid *> "$z/reject-valid.log"
$r=$LASTEXITCODE
Get-Content "$z/reject-valid.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/reject83.py" "$z/reject-all" all *> "$z/reject-all.log"
$r=$LASTEXITCODE
Get-Content "$z/reject-all.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync pytest -q tests/test_persistence_form.py tests/test_session_form.py tests/test_loopback_integrity.py tests/test_persistence.py tests/test_session_scale_report.py -p no:cacheprovider --basetemp="$z/tmp/focused" --tb=short *> "$z/focused.log"
$r=$LASTEXITCODE
Get-Content "$z/focused.log" -Tail 6
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/series83.py" "$z/pairs" archive 34647ab *> "$z/pairs-archive.log"
$r=$LASTEXITCODE
Get-Content "$z/pairs-archive.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/series83.py" "$z/pairs" valid *> "$z/pairs-valid.log"
$r=$LASTEXITCODE
Get-Content "$z/pairs-valid.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/series83.py" "$z/pairs" all *> "$z/pairs-all.log"
$r=$LASTEXITCODE
Get-Content "$z/pairs-all.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B bench/session_scale.py --out "$z/legacy" --cases 8 --channel chromium-headless-shell --check-integrity *> "$z/legacy.log"
$r=$LASTEXITCODE
Get-Content "$z/legacy.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/review83.py" "$z/pairs" *> "$z/review.log"
$r=$LASTEXITCODE
Get-Content "$z/review.log" -Tail 10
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
uv run --no-sync pytest -q tests/test_documentation.py -p no:cacheprovider --basetemp="$z/tmp/post-docs" --tb=short *> "$z/post-docs.log"
$r=$LASTEXITCODE
Get-Content "$z/post-docs.log" -Tail 4
if($r){exit $r}
}
```

Исходные отказы тестов на `62536b4` с новым файлом тестов (до добавления проверки `-O` и случая alias). Первый запуск до исправления импорта, второй после него, ещё без реализации флага.

```powershell
Invoke-SerialLab {
uv run --no-sync pytest -q tests/test_persistence_form.py --basetemp="$z/tmp/red" -p no:cacheprovider --tb=short *> "$z/red.log"
$r=$LASTEXITCODE
Get-Content "$z/red.log" -Tail 10
if($r -eq 0){throw "Missing expected failure"}
}
Invoke-SerialLab {
uv run --no-sync pytest -q tests/test_persistence_form.py --basetemp="$z/tmp/redcases" -p no:cacheprovider --tb=short *> "$z/redcases.log"
$r=$LASTEXITCODE
Get-Content "$z/redcases.log" -Tail 10
if($r -eq 0){throw "Missing expected failure"}
}
```
