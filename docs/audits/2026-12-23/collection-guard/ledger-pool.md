# S8-400. Порядок полей журнала и приоритеты ускорения

27 декабря 2026 года. Testence `codex/outcome-scopes` от
`440f37f466e439f8ebb9c9313959322b1eea3b8b`. Windows 11, CPython 3.13.11,
reference ABI 1. Изучены сохранённые синтетические данные
[четырёх воркеров](envelope-cost.md) и [одного воркера NextDish](../playwright-diagnostics/reader-clock.md)
на `135437be8b459b826ef19cc776fbc177b5686580`, Playwright 1.62.0,
Chromium Headless Shell. Нового прогона и публикации нет. Тесты приложения
и CI/CD без изменений.

## Решение

Оставлен прежний [разбор JSONL](../../../../src/testence/kernels/reference.py).
В первом большом архиве после пропуска точно совпавшей привязки
[по S8-395](../playwright-diagnostics/ledger-ranges.md) осталось 394 825 полей
и 23 порядка ключей. В ad — 104 683 поля и 33 порядка. Проверены два
способа переиспользовать строки ключей. Лимиты на вызов составляли
64 набора до 32 имён длиной до 128 символов. Значения всегда читались заново.

| Группа | Строк | База, мс | Обход ключей с event[k], мс | Парная база, мс | zip с values, мс |
|---|---:|---:|---:|---:|---:|
| Два архива по 1 000 тестов | 54 094 | 1 061,762 | 1 159,118 | 1 015,372 | 1 045,676 |
| Шесть архивов NextDish по 24 | 42 894 | 892,632 | 1 029,637 | 832,739 | 777,016 |

В первом опыте два отдельных процесса. Во втором порядок менялся после
каждого большого файла. Измерялся только parse_ledger на готовых байтах,
по одному чтению файла каждой версией. Нагрузка и прогрев не контролировались.
У второго кандидата +2,98% и −6,69% времени соответственно. Он сберёг
52 763 и 38 226 байт на ключах верхнего уровня по сумме getsizeof уникальных
объектов внутри каждого файла. Эта сумма не измеряет пик памяти.
На таком материале усложнение не окупилось. Экстраполяции на шестичасовой
прогон нет.

Все строки каждого варианта совпали с полным независимым json.loads после
одинаковой сериализации с сохранением порядка и типов. SHA-256 по цепочке
файлов в порядке команды ниже.

* `r-20261225-202752-a55b62` и `r-20261225-202943-b3043e` вместе —
  `6fc64b4b596e19edb73d6f552e4d1f7f73231993e59876bcc9e91e6eafa616af`.
  После согласования по 27 043 события, 996 verified и 4 violated.
* `s8295-ch{y,z,aa,ab,ac,ad}-pairedcss` вместе —
  `1e03ca6eb5910bebf63afdd06eeda3dca6d06f9cd96f644ac12e88703b5d072e`.
  По 7 149 событий, 20 verified и 4 violated. Сохранились CORE-455 s131,
  CORE-463 s45, CORE-458 s82 и CORE-464 s142. Последний ID данных
  `s8295-chad-pairedcss`. Во всех восьми архивах LoadedRun вернул
  пустой список ошибок целостности.

## Куда направить следующий опыт

По каждому журналу NextDish сопоставлены 2 450 пар по proof_id, номеру
шага и глубине. Из длительности родителя вычтена полная длительность каждого
непосредственного ребёнка. В миллисекундах с округлением по столбцам.

| Архив | Все шаги | Без метода | Клики | Из них вложенные |
|---|---:|---:|---:|---:|
| y | 148756 | 58643 | 30048 | 12949 |
| z | 143776 | 53559 | 30647 | 13392 |
| aa | 142148 | 53760 | 29576 | 12390 |
| ab | 148237 | 58267 | 30477 | 12883 |
| ac | 142592 | 53606 | 29926 | 12824 |
| ad | 144449 | 55955 | 29436 | 12374 |

В каждой записи 618 успешных кликов, включая 327 вложенных. [Проверки
готовности](../playwright-diagnostics/click-cost.md) сохраняем. У 667 шагов
нет метки метода. Там могут быть [ожидания видимости](../playwright-diagnostics/visibility-probes.md),
работа сервера, браузера и обвязки. Сопоставить их с [отдельным таймером](../playwright-diagnostics/step-clock.md)
по попытке и шагу. Исключить повторное сложение таймеров, не обнулять
неизвестный остаток. Критерий — три воспроизводимых источника времени
по шести записям при неизменных 1 063 наблюдениях, 1 783 операциях,
408 событиях oracle и исходных нарушениях на архив.

## Повторное чтение и проверки

В парном опыте кандидат был в рабочем файле. Для повторения после отмены
изменения ниже он собирается в памяти из исходной ревизии. LoadedRun
в команде повторения использует текущую версию репозитория.
Последняя часть команды и статическая проверка выполнены после отмены.
Ruff проверил 500 файлов, mypy 153 с [отдельным кэшем](../playwright-diagnostics/network-taps.md).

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
sys.path.insert(0,str(Path("src").resolve()))
from testence.export import LoadedRun
from time import perf_counter
def archives():
    for name in ("0-full","0-shell"):
        folder,=(z/"scale306"/name/"runs").iterdir()
        yield folder
import hashlib
from testence.kernels.reference import parse_ledger
def digest(records):
    h=hashlib.sha256()
    for row in records:
        h.update(json.dumps(row,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode()+b"\n")
    return h.digest()
import subprocess,types
baseline=types.ModuleType("testence.kernels.previous")
source=subprocess.check_output(["git","show","440f37f:src/testence/kernels/reference.py"])
exec(compile(source,"reference-440f37f.py","exec"),baseline.__dict__)
# Reconstruct the rejected zip candidate in memory after restoring the parser.
candidate=types.ModuleType("testence.kernels.candidate")
text=source.decode().replace("\r\n","\n")
text=text.replace("    share = pool.setdefault\n","    share = pool.setdefault\n    shapes: dict[tuple[str, ...], tuple[str, ...]] = {}\n")
i=text.index("            for k, v in event.items():")
j=text.index('            claims = event.get("claims")',i)
text=text[:i]+"""            shape = tuple(event) if len(event) <= 32 else None
            keys = shapes.get(shape) if shape is not None else None
            if keys is None:
                keys = tuple(share(k, k) if len(k) <= 128 else k for k in event)
                if shape is not None and len(shapes) < 64 and all(len(k) <= 128 for k in shape):
                    shapes[keys] = keys
            for k, v in zip(keys, event.values(), strict=True):
                complete[k] = share(v, v) if type(v) is str and len(v) <= 256 else v
"""+text[j:]
exec(compile(text,"candidate.py","exec"),candidate.__dict__)
parse_ledger=candidate.parse_ledger
for group in [list(archives()), [suite/"runs"/f"s8295-ch{tag}-pairedcss" for tag in "y z aa ab ac ad".split()]]:
    total=keys=values=0
    elapsed=[0.0,0.0]
    index=0
    archive=hashlib.sha256()
    for folder in group:
        for path in sorted(folder.glob("run*.jsonl")):
            data=path.read_bytes()
            expected=digest(json.loads(line) for line in data.split(b"\n") if line.strip())
            for i in [index%2,1-index%2]:
                read=[baseline.parse_ledger,parse_ledger][i]
                t=perf_counter()
                rows=read(data)
                elapsed[i]+=perf_counter()-t
                actual=digest(rows)
                if actual!=expected: raise ValueError(path.name)
                if i: events=rows
                del rows
            if len(events)>100: index+=1
            total+=len(events)
            archive.update(actual)
            keys+=sum({id(k):sys.getsizeof(k) for row in events for k in row}.values())
            values+=sum({id(v):sys.getsizeof(v) for row in events for v in row.values() if isinstance(v,str)}.values())
            del events
        run=LoadedRun.from_directory(folder)
        print(folder.name,len(run.events),len(run.tests),len(run.integrity_errors),collections.Counter(t.assurance for t in run.tests))
        del run
    print(total,keys,values,[round(t*1000,3) for t in elapsed],archive.hexdigest())
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
from collections import Counter
for tag in "y z aa ab ac ad".split():
    f=suite/"runs"/f"s8295-ch{tag}-pairedcss"/"run.jsonl"
    status=Counter()
    elapsed_by=Counter()
    counts=Counter()
    times=Counter()
    depths=Counter()
    stack=[]
    for line in f.read_bytes().splitlines():
        e=json.loads(line)
        if e['kind']=='step.start':
            if len(stack)!=e['depth']:raise ValueError("depth")
            stack.append([(e["proof_id"],e["step"]),0])
        if e['kind']=='step.end':
            step,child=stack.pop()
            if step!=(e['proof_id'],e['step']) or e['depth']!=len(stack):raise ValueError("order")
            elapsed=e['duration_ms']
            if stack:stack[-1][1]+=elapsed
            op=(e.get('operation') or {}).get('method','group' if child else 'leaf')
            if child>elapsed: raise ValueError("overlap")
            if op in ("click","expect_visible","expect_together"):
                k=(op,e.get("status"),"outer" if not stack else "nested")
                status[k]+=1
                elapsed_by[k]+=elapsed-child
            counts[op]+=1
            depths[e["depth"]]+=1
            times[op]+=elapsed-child
    if stack:raise ValueError("unfinished")
    print(tag,sum(counts.values()),round(sum(times.values())),counts["group"]+counts["leaf"],round(times["group"]+times["leaf"]),round(times["click"]),[(k,n,round(elapsed_by[k]))for k,n in status.items()])
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@('tests/test_ledger_pool.py')
& .venv/Scripts/ruff.exe format --no-cache @files
if($LASTEXITCODE){throw 'format'}
& .venv/Scripts/ruff.exe check --no-cache @files
if($LASTEXITCODE){throw 'ruff'}
git diff --check
@'
from pathlib import Path
import ast,math,sys
for file in sys.argv[1:]:
    tree=ast.parse(Path(file).read_text(encoding="utf-8"),feature_version=(3,10))
counts=[math.prod(len(d.args[1].elts) for d in s.decorator_list if isinstance(d,ast.Call)
            and isinstance(d.func,ast.Attribute) and d.func.attr=="parametrize")
        for s in tree.body if isinstance(s,ast.FunctionDef) and s.name.startswith("test_")]
print(counts,sum(counts))
'@ | & $tv - @files
if($LASTEXITCODE){throw 'syntax'}
& .venv/Scripts/ruff.exe format --check --no-cache src tests bench scripts examples
if($LASTEXITCODE){throw 'format all'}
& .venv/Scripts/ruff.exe check --no-cache src tests bench scripts examples
if($LASTEXITCODE){throw 'lint all'}
& .venv/Scripts/mypy.exe --cache-dir "$z/mypy381-fc898120cdaf4547a9f8fc8e71d0fa15" src scripts
if($LASTEXITCODE){throw 'mypy'}
git diff --check
```

[Новые проверки](../../../../tests/test_ledger_pool.py) охватывают 28 сочетаний
по статическому подсчёту, включая дубли после декодирования экранированных
ключей, перестановки полей, границы пула, смену попыток, изоляцию объектов
и точность ошибки после длинной серии. Два независимых разбора в сессии
дали идеи для проверок. Pytest не запускался. Последний полный запуск
старой версии [r-20261226-192432-415196](../playwright-diagnostics/reader-schedule.md)
не проверяет этот пакет. Следующая последовательная проверка из корня
с переменными первого блока на доступной машине, затем [общая регрессия](../../../../CONTRIBUTING.md).

```powershell
$out="$z/s400-$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    & $tv -B -m pytest -q --testence-headless tests/test_ledger_pool.py --basetemp="$out/controls" --tb=short *> "$out/controls.log"
    if($LASTEXITCODE){throw 'ledger shapes'}
    & $tv -B -m pytest -q --testence-headless tests/test_kernels.py tests/test_reader_snapshot.py tests/test_serial_ledger.py tests/test_event_adapter.py tests/test_timing_aggregate.py tests/test_release_corpus.py --basetemp="$out/regression" --tb=short *> "$out/regression.log"
    if($LASTEXITCODE){throw 'regression'}
} finally {
    $lock.Dispose()
}
```
