# S8-413. Несколько форматов за одно чтение журнала

27 декабря 2026 года. Testence `codex/outcome-scopes` от
`a888ec52632d37caa337eef558f78fbce6bf4724`, Windows 11, PowerShell 7,
CPython 3.13.11, reference. Синтетические архивы [S8-412](ledger-redaction.md).
NextDish `135437be8b459b826ef19cc776fbc177b5686580`, Testence `72b8e5f`,
Playwright 1.62.0, один воркер Chromium Headless Shell. Новый браузерный
прогон, фоновый pytest, построение файлов отчётов, CI/CD и релиз не выполнялись.

## Изменение

[Команда](../../../../src/testence/cli.py) принимает несколько `--to` и
дополнительный `--html`. [Справка](../../../ru/reporting.md) описывает
выходные каталоги. Один формат без HTML сохраняет прежнюю семантику `-o`.
Пример для завершённого прогона с четырьмя результатами

```text
testence export runs/r-local --to allure --to ctrf --to junit --html -o build/reports
```

[export_many](../../../../src/testence/export/__init__.py) проверяет
назначения и находит все модули до записи. Загрузка журнала включает
сверку целостности и попыток. Политика применяется заново при каждом
запросе. [HTML](../../../../src/testence/report/html.py) получает
очищенные события в той же точке, что и отдельная команда report.
Затем повторно сверяем очищенные события один раз на все интеграции.
Каждый формат получает собственные списки, словари и
[модель](../../../../src/testence/export/_model.py). Последний может
забрать исходную сверенную коллекцию. Общего кэша между вызовами нет.

Это изоляция данных в памяти. Сторонние модули по-прежнему исполняются
в текущем процессе. Вложения читаются с диска при обращении. Не менять
файлы прогона во время выгрузки. У уже записанных файлов нет отката.
Для смены политики вложений нужен чистый каталог, чтобы ранее выгруженные
вложения не оказались в новом комплекте.

## Данные и выбор способа копирования

Один архив NextDish `s8295-chad-pairedcss` содержит 7 149 событий и
24 кейса. Остались исходные нарушения CORE-455 s131, CORE-463 s45,
CORE-458 s82 и CORE-464 s142. Взята полная диагностика четырёх воркеров
`r-20261225-202752-a55b62` из scale306/0-full с 27 043 событиями и
1 000 кейсами. Для обеих групп итоговый статус failed сохранён.

В первом чтении архива с 1 000 кейсов стандартный deepcopy занял
2 046,16 мс. Перенос только списков и словарей JSON занял 569,94 мс.
На NextDish соответственно 358,89 и 148,30 мс. Хеши совпали.
Первая версия пакета копировала данные перед сверкой каждого формата.
На большом архиве пиковый рабочий набор достиг 182,06 МиБ против
156,96 МиБ у отдельных подготовок. Поставили копирование после общей
повторной сверки. Это убирает одновременное хранение двух наборов
верхних словарей у каждой интеграции.

## Замеры

Каждая строка ниже получена в отдельном процессе. Внутри процесса
последовательно подготовлены данные для HTML и трёх интеграций.
Время включает чтение, маскирование, копирование при необходимости,
сверку и построение моделей. Пик рабочего набора Windows относится ко
всему процессу, включая расчёт контрольных сумм. Числа не учитывают
работу CLI, генерацию итоговых файлов, обращение к вложениям или запуск
браузера. Измерены этапы подготовки на сохранённых данных. Обработка
путей, аргументов и запись файлов требуют отдельной проверки.

| Группа | Вариант | Подготовка, мс | Пик, МиБ |
| --- | --- | ---: | ---: |
| NextDish, первый обход | отдельно | 6 084,34 | 62,54 |
| NextDish, первый обход | копировать до сверки | 2 869,03 | 65,52 |
| 1 000, первый обход | отдельно | 23 367,86 | 156,96 |
| 1 000, первый обход | копировать до сверки | 7 603,78 | 182,06 |
| NextDish, второй обход | отдельно | 4 288,13 | 62,77 |
| NextDish, второй обход | копировать после сверки | 1 414,28 | 61,34 |
| 1 000, второй обход | отдельно | 15 216,36 | 157,20 |
| 1 000, второй обход | копировать после сверки | 5 373,04 | 161,16 |

Во второй паре подготовка данных для 1 000 кейсов заняла на 64,7% меньше
времени, при увеличении пика на 3,96 МиБ. На NextDish время снизилось на
67,0%. Нагрузка менялась между обходами. По одному наблюдению на вариант
нельзя прогнозировать длительность рабочего прогона или полного экспорта.

SHA-256 совпали для HTML-входа и событий каждой модели, а также отдельно
для представлений всех объектов Test между одинаковыми прогонами.

| Архив | События | Модели тестов |
| --- | --- | --- |
| NextDish | `9a92ecbff14df159762814d3dc49574fac8e781fdc09c4b6c0d40d3c12eef55a` | `95eeea321ca9a0249509c7485c1788a6744b1cc82777fc6a3c7074d79e635aef` |
| 1 000 | `2470b3150213ebe922437085834bf09a029fd2c96b48498bde94ff61b3855597` | `3bd7b0232501663c4cb086b7cd68c74f9ce0c003785beabc24470afaaa42f23b` |

## Воспроизведение чтения

Ruff прошёл по 507 файлам, mypy по 154 и дополнительно по пяти изменённым
файлам Python. В [новом файле](../../../../tests/test_export_many.py) по AST
29 сценариев. Запрошенное независимое ревью прервалось без результата.
Ниже предварительный анализ копий и оба порядка обработки. Первая серия
воспроизводит предыдущую схему через LoadedRun.from_events.

```powershell
$ErrorActionPreference='Stop'
$fw='D:/Projects/testence-s873'
$z="$fw/outputs/s8155-20261221"
$tv="$fw/.venv/Scripts/python.exe"
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-23/collection-guard'
$nd="D:/Projects/ai_rest_gid_nd058"
$suite="$nd/tests_e2e/testence"
$p='docs/audits/2026-12-23/playwright-diagnostics'
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import time,copy,hashlib
sys.path.insert(0,str(Path("src").resolve()))
from testence.metrics import load_run
from testence.evidence.sanitize import recorded_policy,redact_events
from testence.export import LoadedRun
def digest(rows):
    h=hashlib.sha256()
    for row in rows:
        h.update(json.dumps(row,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()+b'\n')
    return h.hexdigest()
def measure(label,f,*a):
    t=time.perf_counter_ns()
    result=f(*a)
    ns[label]+=time.perf_counter_ns()-t
    return result
folders=[suite/'runs'/'s8295-chad-pairedcss',next((z/'scale306'/'0-full'/'runs').iterdir())]
def clone(value):
    if type(value) is dict:
        return {key:clone(child) for key,child in value.items()}
    if type(value) is list:
        return [clone(child) for child in value]
    return value
for folder in folders:
    ns=collections.Counter()
    events=measure("load",load_run,folder)
    clean=measure("redact",redact_events,events)
    del events
    expected=digest(clean)
    for f in (copy.deepcopy,clone):
        replica=measure(f.__name__,f,clean)
        assert digest(replica)==expected
        del replica
    model=measure("project",LoadedRun.from_events,clean,folder)
    print(folder.name,len(clean),len(model.tests),expected,{k:round(v/1e6,2) for k,v in ns.items()},flush=True)
    del model,clean
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
foreach($job in @('0 separate','0 batch','1 batch','1 separate')){
    $which,$mode=$job.Split(' ')
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import time,copy,hashlib
sys.path.insert(0,str(Path("src").resolve()))
from testence.metrics import load_run
from testence.evidence.sanitize import recorded_policy,redact_events
from testence.export import LoadedRun
def digest(rows):
    h=hashlib.sha256()
    for row in rows:
        h.update(json.dumps(row,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()+b'\n')
    return h.hexdigest()
def measure(label,f,*a):
    t=time.perf_counter_ns()
    result=f(*a)
    ns[label]+=time.perf_counter_ns()-t
    return result
folders=[suite/'runs'/'s8295-chad-pairedcss',next((z/'scale306'/'0-full'/'runs').iterdir())]
import ctypes as c
from testence.export import _copy_json
class Memory(c.Structure):
    _fields_=[("cb",c.c_uint32),("faults",c.c_uint32),("peak",c.c_size_t),("more",c.c_size_t*7)]
def peak():
    mem=Memory()
    mem.cb=c.sizeof(mem)
    proc=c.c_void_p(-1)
    if not c.windll.psapi.GetProcessMemoryInfo(proc,c.byref(mem),mem.cb):
        raise c.WinError()
    return round(mem.peak/2**20,2)
ns=collections.Counter()
folder=folders[int(sys.argv[4])]
batch=sys.argv[5]=="batch"
results=[]
for i in range(4):
    if i==0 or not batch:
        events=measure("load",load_run,folder)
        policy=recorded_policy(events)
        clean=measure("redact",redact_events,events,policy)
        del events
    if i==0:
        results.append(digest(clean))
    else:
        source=measure("copy",_copy_json,clean) if batch and i<3 else clean
        run=measure("model",LoadedRun.from_events,source,folder)
        run.redaction_policy=policy
        del source
        summary=hashlib.sha256()
        for test in run.tests:
            summary.update(repr(test).encode())
        results.append((digest(run.events),summary.hexdigest(),len(run.tests),run.run_status))
        del run
    if not batch:
        del clean
assert results[1]==results[2]==results[3]
print(folder.name,sys.argv[5],results[:2],round(sum(ns.values())/1e6,2),peak(),{k:round(v/1e6,2) for k,v in ns.items()},flush=True)
'@ | & $tv -B - $suite $z $p $which $mode
if($LASTEXITCODE){throw 'archive'}
}
foreach($job in @('0 batch','0 separate','1 separate','1 batch')){
    $which,$mode=$job.Split(' ')
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import time,copy,hashlib
sys.path.insert(0,str(Path("src").resolve()))
from testence.metrics import load_run
from testence.evidence.sanitize import recorded_policy,redact_events
from testence.export import LoadedRun
def digest(rows):
    h=hashlib.sha256()
    for row in rows:
        h.update(json.dumps(row,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()+b'\n')
    return h.hexdigest()
def measure(label,f,*a):
    t=time.perf_counter_ns()
    result=f(*a)
    ns[label]+=time.perf_counter_ns()-t
    return result
folders=[suite/'runs'/'s8295-chad-pairedcss',next((z/'scale306'/'0-full'/'runs').iterdir())]
import ctypes as c
from testence.export import _copy_json
from testence.evidence.reconcile import reconcile_events
class Memory(c.Structure):
    _fields_=[("cb",c.c_uint32),("faults",c.c_uint32),("peak",c.c_size_t),("more",c.c_size_t*7)]
def peak():
    mem=Memory()
    mem.cb=c.sizeof(mem)
    proc=c.c_void_p(-1)
    if not c.windll.psapi.GetProcessMemoryInfo(proc,c.byref(mem),mem.cb):
        raise c.WinError()
    return round(mem.peak/2**20,2)
ns=collections.Counter()
folder=folders[int(sys.argv[4])]
batch=sys.argv[5]=="batch"
results=[]
for i in range(4):
    if i==0 or not batch:
        events=measure("load",load_run,folder)
        policy=recorded_policy(events)
        clean=measure("redact",redact_events,events,policy)
        del events
    if i==0:
        results.append(digest(clean))
    else:
        if batch and i==1:
            clean=measure("check",reconcile_events,clean)
        source=measure("copy",_copy_json,clean) if batch and i<3 else clean
        project=LoadedRun._from_reconciled if batch else LoadedRun.from_events
        run=measure("model",project,source,folder)
        run.redaction_policy=policy
        del source
        summary=hashlib.sha256()
        for test in run.tests:
            summary.update(repr(test).encode())
        results.append((digest(run.events),summary.hexdigest(),len(run.tests),run.run_status))
        del run
    if not batch:
        del clean
assert results[1]==results[2]==results[3]
print(folder.name,sys.argv[5],results[:2],round(sum(ns.values())/1e6,2),peak(),{k:round(v/1e6,2) for k,v in ns.items()},flush=True)
'@ | & $tv -B - $suite $z $p $which $mode
if($LASTEXITCODE){throw 'archive'}
}
$files=@('src/testence/export/__init__.py','src/testence/export/_model.py','src/testence/cli.py','src/testence/report/html.py','tests/test_export_many.py')
& .venv/Scripts/ruff.exe format --no-cache @files
if($LASTEXITCODE){throw 'format'}
& .venv/Scripts/ruff.exe check --no-cache @files
if($LASTEXITCODE){throw 'ruff'}
git diff --check
if($LASTEXITCODE){throw 'diff'}
& .venv/Scripts/ruff.exe format --check --no-cache src tests bench scripts examples
if($LASTEXITCODE){throw 'format all'}
& .venv/Scripts/ruff.exe check --no-cache src tests bench scripts examples
if($LASTEXITCODE){throw 'lint all'}
& .venv/Scripts/mypy.exe --cache-dir "$z/mypy381-fc898120cdaf4547a9f8fc8e71d0fa15" src scripts
if($LASTEXITCODE){throw 'mypy'}
git diff --check
if($LASTEXITCODE){throw 'diff'}
& .venv/Scripts/mypy.exe --cache-dir "$z/mypy381-fc898120cdaf4547a9f8fc8e71d0fa15" --follow-imports=silent --check-untyped-defs @files
if($LASTEXITCODE){throw 'mypy changed'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast,math
for f in ['tests/test_export_many.py']:
    tree=ast.parse(Path(f).read_text(encoding="utf-8"),feature_version=(3,10))
    sizes={a.targets[0].id:len(a.value.elts) for a in tree.body if isinstance(a,ast.Assign) and isinstance(a.value,ast.Tuple) and isinstance(a.targets[0],ast.Name)}
    cases=[math.prod(sizes[d.args[1].id] if isinstance(d.args[1],ast.Name) else len(d.args[1].elts) for d in n.decorator_list if isinstance(d,ast.Call) and getattr(d.func,"attr","")=="parametrize") for n in tree.body if isinstance(n,ast.FunctionDef) and n.name.startswith("test_")]
    print(f,cases,sum(cases))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
```

## Следующий последовательный запуск

Фоновые тесты и рендер на основном ноутбуке ограничены. Открыты
проверки CLI, двух сторонних обработчиков с мутациями, всех политик
вложений, отказа на ошибке второго формата, повторной проверки изменённого
журнала и совпадения готовых файлов. При доступном интерактивном запуске
сохранить ID, первый сбой, логи и фактическую длительность. В каждом
timing-ms-count.txt записываются миллисекунды отдельных команд и пакета,
затем число файлов. В отдельной задаче вернуться к успешным шагам
Playwright и оценить стоимость повторных обращений к странице.

```powershell
$ErrorActionPreference='Stop'
$fw='D:/Projects/testence-s873'
$z="$fw/outputs/s8155-20261221"
$tv="$fw/.venv/Scripts/python.exe"
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-23/collection-guard'
$nd="D:/Projects/ai_rest_gid_nd058"
$suite="$nd/tests_e2e/testence"
$p='docs/audits/2026-12-23/playwright-diagnostics'
$files=@('tests/test_export_many.py','tests/test_ledger_redaction.py','tests/test_run_projection.py','tests/test_redaction_policy.py')
$out="$z/s413-$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    & $tv -B -m pytest -q --testence-headless @files --basetemp="$out/controls" --tb=short *> "$out/controls.log"
    if($LASTEXITCODE){throw 'controls'}
    & $tv -B -m pytest -q --testence-headless tests/test_evidence.py tests/test_evidence_scale.py tests/test_pack.py tests/test_report.py tests/test_export.py tests/test_export_parameters.py tests/test_export_junit.py tests/test_allure_compat.py tests/test_allure_stream.py tests/test_documentation.py tests/test_release_corpus.py --basetemp="$out/regression" --tb=short *> "$out/regression.log"
    if($LASTEXITCODE){throw 'regression'}
    $cli="$fw/.venv/Scripts/testence.exe"
    foreach($run in @("$suite/runs/s8295-chad-pairedcss","$z/scale306/0-full/runs/r-20261225-202752-a55b62")){
        $base=Join-Path $out (Split-Path -Leaf $run)
        $separate="$base/separate"
        $batch="$base/batch"
        New-Item -ItemType Directory -Path $separate -ErrorAction Stop
        $timer=[Diagnostics.Stopwatch]::StartNew()
        & $cli report $run -o "$separate/report.html"
        if($LASTEXITCODE){throw 'report'}
        foreach($format in @('allure','ctrf','junit')){
            & $cli export $run --to $format -o "$separate/$format-results"
            if($LASTEXITCODE){throw $format}
        }
        $oldMs=$timer.ElapsedMilliseconds
        $timer.Restart()
        & $cli export $run --to allure --to ctrf --to junit --html -o $batch
        if($LASTEXITCODE){throw 'batch'}
        $newMs=$timer.ElapsedMilliseconds
        $inventories=@{}
        foreach($folder in @($separate,$batch)){
            $inventory=Get-ChildItem -LiteralPath $folder -Recurse -File | ForEach-Object {
                $rel=[IO.Path]::GetRelativePath($folder,$_.FullName)
                "$rel $((Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash)"
            }
            $inventories[$folder]=@($inventory)
        }
        if(-not $inventories[$separate].Count){throw 'empty report'}
        if(Compare-Object $inventories[$separate] $inventories[$batch] -CaseSensitive){throw 'report mismatch'}
        "$oldMs $newMs $($inventories[$batch].Count)" | Set-Content "$base/timing-ms-count.txt"
    }
} finally {
    $lock.Dispose()
}
```
