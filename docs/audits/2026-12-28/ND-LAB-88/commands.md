# ND-LAB-88 · Команды

PowerShell, отдельные чистые каталоги под `outputs/nd-lab88`.
Использовать этот комплект скриптов. Для `before` взять `850ca1a`
(производственный код и стенд совпадают с `4aaaed5`), для `final`,
матрицы и полного прогона `a8a4b0f`. Для контрольного запуска
`red` на A использовать итоговые два тестовых файла B. При разработке
до исправления тестов получены промежуточные журналы, см. [разбор](README.md).
В `full` на B при разработке было 13 отказов. Для проверки истории
после этого блока выполнить чтение свежего журнала `full`. Затем
взять `a239363` с исправленной заготовкой для `comparison`, примеров,
повторного разбора и `regression`. Обе команды с ожидаемым красным
результатом выполнялись отдельно. При воспроизведении на конечной
версии для них нужны исходные срезы. Переменные окружения меняются
только в процессе проверки.

```powershell
$ErrorActionPreference='Stop'
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-28/ND-LAB-88'
$z="$PWD/outputs/nd-lab88"
New-Item -ItemType Directory -Path "$z/tmp" | Out-Null
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
function Invoke-SerialLab([scriptblock]$body) {
    $path='D:/Projects/testence-s883/outputs/s8155-20261221/serial-lab.lock'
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
uv run --no-sync python -B "$d/reveal88.py" "$z/before-nested" nested before *> "$z/before-nested.log"
$r=$LASTEXITCODE
Get-Content "$z/before-nested.log" -Tail 14
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/reveal88.py" "$z/before-good" good before *> "$z/before-good.log"
$r=$LASTEXITCODE
Get-Content "$z/before-good.log" -Tail 14
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/reveal88.py" "$z/before-inert" inert before *> "$z/before-inert.log"
$r=$LASTEXITCODE
Get-Content "$z/before-inert.log" -Tail 14
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync pytest -q tests/test_persistence.py tests/test_ui_together.py -k "is_a_strict_leaf" -p no:cacheprovider --basetemp="$z/tmp/red" --tb=short *> "$z/red.log"
$r=$LASTEXITCODE
Get-Content "$z/red.log" -Tail 14
if($r -ne 1){throw "expected red tests"}
}
Invoke-SerialLab {
uv run --no-sync ruff format tests/test_persistence.py tests/test_ui_together.py src/testence/assurance.py src/testence/ui_policy.py $d
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync ruff check --fix tests/test_persistence.py tests/test_ui_together.py src/testence/assurance.py src/testence/ui_policy.py $d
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

}
Invoke-SerialLab {
uv run --no-sync pytest -q tests/test_persistence.py tests/test_ui_together.py -k "is_a_strict_leaf" -p no:cacheprovider --basetemp="$z/tmp/proven" --tb=short *> "$z/proven.log"
$r=$LASTEXITCODE
Get-Content "$z/proven.log" -Tail 14
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/reveal88.py" "$z/final-nested" nested after *> "$z/final-nested.log"
$r=$LASTEXITCODE
Get-Content "$z/final-nested.log" -Tail 14
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/reveal88.py" "$z/final-good" good after *> "$z/final-good.log"
$r=$LASTEXITCODE
Get-Content "$z/final-good.log" -Tail 14
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/reveal88.py" "$z/final-inert" inert after *> "$z/final-inert.log"
$r=$LASTEXITCODE
Get-Content "$z/final-inert.log" -Tail 14
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/matrix88.py" "$z/pairs" prepare *> "$z/prepare.log"
$r=$LASTEXITCODE
Get-Content "$z/prepare.log" -Tail 14
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/matrix88.py" "$z/pairs" valid *> "$z/valid.log"
$r=$LASTEXITCODE
Get-Content "$z/valid.log" -Tail 14
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/matrix88.py" "$z/pairs" all *> "$z/all.log"
$r=$LASTEXITCODE
Get-Content "$z/all.log" -Tail 14
if($r){exit $r}
}
Invoke-SerialLab {
if(Test-Path "$z/full"){throw 'used basetemp'}
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/full" --tb=short -rs --durations=12 *> "$z/full.log"
$r=$LASTEXITCODE
Get-Content "$z/full.log" -Tail 18
if($r){exit $r}
}
Invoke-SerialLab {
@"
from testence.comparison import compare_runs, ComparisonError
from testence.metrics import load_run
from pathlib import Path
import sys
root=Path(sys.argv[1])/"full/test_same_red_variants_are_com0"
for e in load_run(root/"before"):
    if e["kind"]=="test.end": print(e["test"], e.get("assurance"), e.get("assurance_reasons"))
try:
    compare_runs(root/"before",root/"after")
except ComparisonError as error:
    print(error)
else: raise AssertionError
"@ | .venv/Scripts/python.exe -B - "$z"
}
Invoke-SerialLab {
uv run --no-sync ruff format tests/test_comparison.py
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync ruff check --fix tests/test_comparison.py
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
uv run --no-sync pytest -q tests/test_comparison.py -p no:cacheprovider --basetemp="$z/tmp/comparison" --tb=short *> "$z/comparison.log"
$r=$LASTEXITCODE
Get-Content "$z/comparison.log" -Tail 14
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync pytest examples -q --testence-headless -p no:cacheprovider --basetemp="$z/examples" --tb=short -rs *> "$z/examples.log"
Get-Content "$z/examples.log" -Tail 6
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
uv run --no-sync ruff format $d
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync ruff check --fix $d
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/replay88.py" "$z/pairs" *> "$z/replay.log"
$r=$LASTEXITCODE
Get-Content "$z/replay.log" -Tail 14
if($r){exit $r}
}
Invoke-SerialLab {
if(Test-Path "$z/regression"){throw 'used basetemp'}
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/regression" --tb=short -rs --durations=12 *> "$z/regression.log"
$r=$LASTEXITCODE
Get-Content "$z/regression.log" -Tail 18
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
