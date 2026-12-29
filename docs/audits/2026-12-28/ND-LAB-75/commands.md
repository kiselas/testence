# ND-LAB-75 · Команды воспроизведения

Из корня рабочей копии с `src` и тестами `d2cff28` и файлами аудита.
PowerShell 7, синхронизированное окружение, в переменных окружения
нет ALLURE_TESTPLAN_PATH. [Разбор результатов](README.md) отделяет
пробные изменения от итоговых. Для отдельного повтора нужен новый
каталог в outputs. Код pytest 1 в блоках original и originalB
ожидается только на архивных версиях, сверить имена ошибок по
журналам. Инструменты с pytest запускаются только на локальной машине.
Серия первого варианта до правки окна 101 мс проходила полную регрессию
теми же командами, с full и examples вместо fullB и examplesB.

```powershell
$ErrorActionPreference='Stop'
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-28/ND-LAB-75'
$z="$PWD/outputs/nd-lab75"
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
@"
import subprocess,zipfile
from pathlib import Path
z=Path(r'$z')
for name,rev in [('base','afe9330'),('candidate','1cb3d14')]:
    target=z/(name+'.zip')
    subprocess.run(['git','archive','--format=zip','--output='+str(target),rev,'src'],check=True)
    with zipfile.ZipFile(target) as archive:
        assert archive.comment.startswith(rev.encode())
        archive.extractall(z/name)
engine=z/'candidate/src/testence/engine/playwright_cdp.py'
source=engine.read_text(encoding="utf-8")
hint='''                    # Only a scheduling hint. A prior check or action changes
                    # the last wait, and clearing the ledger restores defaults.
'''
budget='                    remaining = self._remaining_read_budget(deadline, budget, "rendered text")\n'
assert source.count(hint)==source.count(budget)==1
engine.write_bytes(source.replace(budget,'').replace(hint,budget).encode('utf-8'))
"@|uv run --no-sync python -B -
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/run.py" "$z" base initial 32 repeat *> "$z/initial.log"
$r=$LASTEXITCODE
Get-Content "$z/initial.log" -Tail 8
if($r){Get-Content "$z/initial/pytest.log" -Tail 22;exit $r}
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/run.py" "$z" candidate window 32 repeat *> "$z/window.log"
$r=$LASTEXITCODE
Get-Content "$z/window.log" -Tail 8
if($r){Get-Content "$z/window/pytest.log" -Tail 22;exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/phases.py" "$z" initial window *> "$z/phases.log"
$r=$LASTEXITCODE
Get-Content "$z/phases.log" -Tail 23
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/pairs.py" "$z/stock" stock 6 *> "$z/stock.log"
$r=$LASTEXITCODE
Get-Content "$z/stock.log" -Tail 18
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/pairs.py" "$z/large" large 4 *> "$z/large.log"
$r=$LASTEXITCODE
Get-Content "$z/large.log" -Tail 18
if($r){exit $r}
}
Invoke-SerialLab {
@"
import subprocess,zipfile
from pathlib import Path
z=Path(r'$z')/'exact'
z.mkdir()
for name,rev in [('base','afe9330'),('candidate','1cb3d14')]:
    target=z/(name+'.zip')
    subprocess.run(['git','archive','--format=zip','--output='+str(target),rev,'src'],check=True)
    with zipfile.ZipFile(target) as archive:
        assert archive.comment.startswith(rev.encode())
        archive.extractall(z/name)
"@|uv run --no-sync python -B -
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/pairs.py" "$z/exact/probe" probe 2 *> "$z/exact/probe.log"
$r=$LASTEXITCODE
Get-Content "$z/exact/probe.log" -Tail 18
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/phases.py" "$z/exact/probe" p0-base p1-base p0-candidate p1-candidate *> "$z/exact/phases.log"
$r=$LASTEXITCODE
Get-Content "$z/exact/phases.log" -Tail 34
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/pairs.py" "$z/exact/stock" stock 4 *> "$z/exact/stock.log"
$r=$LASTEXITCODE
Get-Content "$z/exact/stock.log" -Tail 18
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/verify.py" "$z" *> "$z/verify.log"
$r=$LASTEXITCODE
Get-Content "$z/verify.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY=$original
$saved=$env:PYTHONPATH
try {
    $env:PYTHONPATH="$z/exact/base/src"
    uv run --no-sync pytest -q tests/test_text_wait_budget.py -k "first_text_window or first_native_testid" -p no:cacheprovider --basetemp="$z/tmp/original" --tb=short *> "$z/original.log"
$r=$LASTEXITCODE
Get-Content "$z/original.log" -Tail 10
if($r -ne 1){throw "unexpected status $r"}
} finally {$env:PYTHONPATH=$saved}
}
Invoke-SerialLab {
$saved=$env:PYTHONPATH
try {
    $env:PYTHONPATH="$z/exact/candidate/src"
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/delays.py" "$z/bound" *> "$z/bound.log"
$r=$LASTEXITCODE
Get-Content "$z/bound.log" -Tail 25
if($r){exit $r}
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/pulse.py" "$z/pulse" *> "$z/pulse.log"
$r=$LASTEXITCODE
Get-Content "$z/pulse.log" -Tail 25
if($r){exit $r}
} finally {$env:PYTHONPATH=$saved}
}
Invoke-SerialLab {
$saved=$env:PYTHONPATH
try {
    $env:PYTHONPATH="$z/exact/candidate/src"
    uv run --no-sync pytest -q tests/test_text_wait_budget.py -k "first_text_polls" -p no:cacheprovider --basetemp="$z/tmp/originalB" --tb=short *> "$z/originalB.log"
$r=$LASTEXITCODE
Get-Content "$z/originalB.log" -Tail 10
if($r -ne 1){throw "unexpected status $r"}
} finally {$env:PYTHONPATH=$saved}
}
Invoke-SerialLab {
@"
from pathlib import Path
import zipfile
z=Path(r'$z')
with zipfile.ZipFile(z/'exact/candidate.zip') as archive:
    assert archive.comment.startswith(b'1cb3d14')
    archive.extractall(z/'second')
file=z/'second/src/testence/engine/playwright_cdp.py'
body=file.read_bytes()
assert body.count(b'(99, 101, 100, 250)')==1
file.write_bytes(body.replace(b'(99, 101, 100, 250)',b'(99, 99, 102, 250)'))
"@|uv run --no-sync python -B -
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
$saved=$env:PYTHONPATH
try {
    $env:PYTHONPATH="$z/second/src"
    uv run --no-sync python -B -c "from testence.engine import playwright_cdp;print(playwright_cdp.__file__);assert (99,99,102,250) in playwright_cdp.PlaywrightCdpEngine._wait_for_visibility.__code__.co_consts"
    if($LASTEXITCODE){exit $LASTEXITCODE}
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/pulse.py" "$z/second-pulse" *> "$z/second-pulse.log"
$r=$LASTEXITCODE
Get-Content "$z/second-pulse.log" -Tail 25
if($r){exit $r}
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/delays.py" "$z/second-bound" *> "$z/second-bound.log"
$r=$LASTEXITCODE
Get-Content "$z/second-bound.log" -Tail 25
if($r){exit $r}
} finally {$env:PYTHONPATH=$saved}
}
Invoke-SerialLab {
@"
import statistics,json,sys
from pathlib import Path
z=Path(sys.argv[1])
for folder in ("pulse","second-pulse"):
    rows = list(map(json.loads,(z/folder/"samples.jsonl").read_bytes().splitlines()))
    assert len(rows)==116
    for size in (3,1000):
        for case in ("65","145","stable","negative"):
            for arm in (0,1):
                def label(row):
                    a,_,kind=row["case"].split("-")
                    return a if kind=="short" else "stable" if kind=="stable" else "negative"
                group=[r for r in rows if r["arm"]==arm and r["size"]==size and label(r)==case]
                assert len(group)=={"stable":1,"negative":4}.get(case,12)
                assert all(bool(r["hits"])==r["ok"] for r in group)
                n=[len(r["samples"]) for r in group]
                ms=[r["elapsed"] for r in group]
                print(folder,size,case,arm,sum(r["ok"] for r in group),statistics.median(n),round(statistics.median(ms),2),max(n))
"@|uv run --no-sync python -B - "$z" *> "$z/pulse-totals.log"
$r=$LASTEXITCODE
Get-Content "$z/pulse-totals.log"
if($r){exit $r}
}
Invoke-SerialLab {
@"
import subprocess,zipfile
from pathlib import Path
z=Path(r'$z')/'final'
z.mkdir()
for name,rev in [('base','afe9330'),('candidate','d2cff28')]:
    target=z/(name+'.zip')
    subprocess.run(['git','archive','--format=zip','--output='+str(target),rev,'src'],check=True)
    with zipfile.ZipFile(target) as archive:
        assert archive.comment.startswith(rev.encode())
        archive.extractall(z/name)
"@|uv run --no-sync python -B -
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/pairs.py" "$z/final/stock" stock 4 *> "$z/final/stock.log"
$r=$LASTEXITCODE
Get-Content "$z/final/stock.log" -Tail 18
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/pairs.py" "$z/final/large" large 4 *> "$z/final/large.log"
$r=$LASTEXITCODE
Get-Content "$z/final/large.log" -Tail 18
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/pairs.py" "$z/final/probe" probe 2 *> "$z/final/probe.log"
$r=$LASTEXITCODE
Get-Content "$z/final/probe.log" -Tail 18
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/phases.py" "$z/final/probe" p0-base p1-base p0-candidate p1-candidate *> "$z/final/phases.log"
$r=$LASTEXITCODE
Get-Content "$z/final/phases.log" -Tail 34
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/verify.py" "$z/final" *> "$z/final/verify.log"
$r=$LASTEXITCODE
Get-Content "$z/final/verify.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
@"
import json, sys
from pathlib import Path
from statistics import median
sys.path.insert(0,str(Path(r'$d').parent/'ND-LAB-71'))
from wall import partition
for mode in ('stock','large'):
    root=Path(r'$z')/'final'/mode
    data={name:partition(root/name) for name in json.loads((root/'times.json').read_bytes())['times']}
    assert len(data)==8
    for i in range(4):
        a,b=[data[f'p{i}-{rev}'] for rev in ('base','candidate')]
        print(mode,i,a['count'],b['count'],{k:round(b['parts'][k]-v,1) for k,v in a['parts'].items()})
    print(mode, 'median', {k:round(median(data[f'p{i}-candidate']['parts'][k]-data[f'p{i}-base']['parts'][k] for i in range(4)),1) for k in a['parts']})
    (root/'wall.json').write_text(json.dumps(data))
"@ | uv run --no-sync python -B - *> "$z/final/wall.log"
$r=$LASTEXITCODE
Get-Content "$z/final/wall.log"|Select-String 'median'
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/within.py" "$z/within" *> "$z/within.log"
$r=$LASTEXITCODE
Get-Content "$z/within.log" -Tail 16
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY=$original
uv run --no-sync pytest -q tests/test_text_wait_budget.py tests/test_playwright_wait.py  -p no:cacheprovider --basetemp="$z/tmp/targetB" --tb=short *> "$z/targetB.log"
$r=$LASTEXITCODE
Get-Content "$z/targetB.log" -Tail 10
if($r -ne 0){throw "unexpected status $r"}
}
Invoke-SerialLab {
if(Test-Path "$z/fullB"){throw 'used basetemp'}
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/fullB" --tb=short -rs --durations=12 *> "$z/fullB.log"
$r=$LASTEXITCODE
Get-Content "$z/fullB.log" -Tail 18
if($r){exit $r}
uv run --no-sync pytest examples -q --testence-headless -p no:cacheprovider --basetemp="$z/examplesB" --tb=short -rs *> "$z/examplesB.log"
Get-Content "$z/examplesB.log" -Tail 6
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
