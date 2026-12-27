# S8-418. Время подготовки отчёта по воркерам

27 декабря 2026 года, Windows 11, CPython 3.13.11, reference ABI 1.
Ветка codex/outcome-scopes от `cd37bb1a57db784be8ec1ff5fb9f4e4748ae276e`.
Повторное чтение трёх локальных синтетических архивов.
[NextDish](reader-clock.md) `135437be8b459b826ef19cc776fbc177b5686580`
на Testence `72b8e5f`, Playwright 1.62.0, Chromium Headless Shell, один воркер.
[Два прогона по 1 000 вариантов](scale.md) с четырьмя воркерами.
Нет доступа к пользовательскому шестичасовому прогону.

## Где убрали работу

- В [reconcile.py](../../../../src/testence/evidence/reconcile.py) возвращаем
  по запросу уже собранные копии исходных run.end в порядке поступления.
  Логическая запись с худшим статусом и временем контроллера остаётся отдельной.
  Существующая reconcile_events выдаёт прежний список. Дубликаты сохраняются,
  синтезированное завершение не попадает в число реальных.
- В [timing.load](../../../../src/testence/timing.py) считаем завершения
  и извлекаем данные фикстур по этим записям. Профиль получает все логические
  события по порядку в цикле подсчёта времени. Для проверки эквивалентности
  нагрузки describe по-прежнему получает также полный исходный журнал.
- По cProfile в большом архиве разбор JSONL занял 1,914 из 4,434 с.
  [Предыдущие опыты](ledger-strings.md) с кэшем строк дали неоднозначные
  результаты. В этом изменении парсер и правила подтверждения прежние.

## Сравнение чтения

Медианы в мс. Первая пара столбцов с временем относится только к извлечению
данных фикстур и подсчёту завершений из готовых списков, 12 пар в двух порядках.
Остальные к полному timing.load с диска в одном процессе, по четыре пары
с чередованием порядка. Сериализация и вывод за пределами таймера.

| Архив | События / завершения | Извлечение до → после | Обычный до → после | С workload до → после |
|---|---:|---:|---:|---:|
| s8295-chad-pairedcss | 7 149 / 1 | 1,4773 → 0,0046 | 334,49 → 312,52 | 476,25 → 479,09 |
| r-20261225-202752-a55b62 | 27 047 / 5 | 24,1556 → 0,0224 | 1 892,59 → 1 566,33 | 2 216,62 → 1 776,57 |
| r-20261225-202943-b3043e | 27 047 / 5 | 18,6486 → 0,0141 | 1 752,36 → 1 745,90 | 2 108,63 → 2 067,83 |

В обычном чтении первого большого архива база колебалась от 1 458 до
2 506 мс. Нагрузка и кэш ОС не изолированы. Нельзя приписывать весь разброс
устранённым обходам. У NextDish с workload медиана выросла на 2,84 мс.
Ускорение выполнения pytest или Playwright здесь не измерялось.

В каждом архиве совпали SHA-256 исходных завершений и их копий, логического
журнала до и после изменения, JSON и текстового отчёта в обоих режимах.
Совпала и контрольная сумма сравнения двух больших архивов
`38b47f292b9eee88fe92c4ec15f0edde695b8223ac34238fbb112922230dd1ec`.
Каждый большой архив содержит 27 043 логических события и 996 подтверждённых
вариантов. Нарушения shop.record, save, visible / a.visible остались у v17,
v267, v517, v767. В NextDish 20 из 24 verified, 1 041 из 1 063 обязательных
утверждений подтверждено. Сохранились CORE-455 s131, CORE-463 s45, CORE-458
s82, CORE-464 s142 и unknown_network_mock_origin. В обоих больших архивах и
NextDish сохранились assurance_gap, nonpassing_test и unsuccessful_run.

## Проверки и остаток

В [test_fixture_timing.py](../../../../tests/test_fixture_timing.py)
добавлены четыре варианта с худшим статусом воркера и отдельным временем
контроллера, включая пропуск, дубликат и отсутствие данных фикстур.
Отдельный контроль для пустого журнала и синтезированного конца.
Исправлены девять замечаний mypy в прежних тестах фикстур и три
в тестах профиля, включая явную проверку наличия результата и тип
обработчика, который намеренно выбрасывает ZeroDivisionError. Ruff по
510 файлам и mypy по 155 исходным и четырём изменённым файлам прошли.

Claude рассмотрел снимок изменений до расширения тестов. Получены
замечания по тексту без исполнения. Вручную проверен порядок обработки
run.end. Сразу после dict(source) запись попадает в run_ends до фильтрации
и нормализации. Вложенные данные фикстур остаются общими и используются
только для чтения. По итогам ревью добавлены случаи отсутствующего worker,
чужого завершения, ledger.damage и worker.crash. В [профилировании](../../../../tests/test_profiling.py)
добавлено сравнение со standalone summarize для вложенных и незакрытых шагов
при лимите в один шаг. Всего подготовлено десять новых случаев.

Последний полный [pytest](reader-schedule.md) r-20261226-192432-415196
относится к более ранней версии. Для S8-418 pytest и браузеры не запускались
по ограничениям основного ноутбука. Приложение, CI/CD и релиз без изменений.

## Следующая гипотеза

Сумма sys.getsizeof верхнеуровневых словарей при объединении, без списков,
вложенных значений и синтезированного итога, составила 5 935 632 байта
для копий NextDish и 22 486 320 байт в каждом большом архиве. Это размер
дополнительных словарей, не пик памяти процесса. Ни один словарь событий
до финальных run.end не совпал по идентичности с исходным. У одинаковых
по содержимому словарей всего 94 992 и 3 344 672 байта соответственно.
В NextDish изменились все 4 900 записей начала и конца шагов и 1 063
утверждения. Следом оценить освобождение уже обработанных записей в частном
чтении timing.load, оставив исходные данные для анализа нагрузки. Проверить
соответствие всех полей, сохранность входа общего reconcile_events и пик
памяти. Сравнение сериализации само по себе не проверяет общие ссылки.

## Выполненные команды

Из корня рабочей копии. Результаты выведены в консоль, исходные файлы
лежат в каталогах runs ниже. Профилирование относится к базе cd37bb1.
Остальные сравнения и итоговая статика относятся к кандидату.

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
from testence import timing
from testence.timing_aggregate import load_aggregate
roots=[suite/"runs"/"s8295-chad-pairedcss", *[next((z/"scale306"/mode/"runs").iterdir()) for mode in ("0-full","0-shell")]]
import cProfile,pstats
for target in roots[:2]:
    print(target.name)
    prof=cProfile.Profile()
    report=prof.runcall(timing.load,target,include_workload=True)
    stats=pstats.Stats(prof)
    stats.strip_dirs().sort_stats('tottime').print_stats(14)
    stats.sort_stats('cumulative').print_stats(16)
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
sys.path.insert(0,str(Path("src").resolve()))
from testence import timing
from testence.timing_aggregate import load_aggregate
roots=[suite/"runs"/"s8295-chad-pairedcss", *[next((z/"scale306"/mode/"runs").iterdir()) for mode in ("0-full","0-shell")]]
from testence.kernels import reference as r
for f in roots[:2]:
    rows=r.parse_ledger(max(f.glob('run*.jsonl'),key=lambda p:p.stat().st_size).read_bytes())
    print(f.name,len(rows))
    count=collections.Counter();strings=collections.defaultdict(set)
    shapes=collections.Counter()
    for row in rows:
        shapes[tuple(k for k in row if k not in r._BINDING_KEYS)] +=1
        for k,v in row.items():
            if k not in r._BINDING_KEYS and type(v)==str:
                count[k]+=1;strings[k].add(v)
    print([(k,c,len(strings[k])) for k,c in count.most_common(24)])
    for keys,n in shapes.most_common(4):print(n,keys)
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
sys.path.insert(0,str(Path("src").resolve()))
from testence import timing
from testence.timing_aggregate import load_aggregate
roots=[suite/"runs"/"s8295-chad-pairedcss", *[next((z/"scale306"/mode/"runs").iterdir()) for mode in ("0-full","0-shell")]]
import subprocess, types, hashlib, time, gc, statistics
from testence.evidence import reconcile
from testence import metrics, profiling
from testence.timing_workload import describe
from unittest.mock import patch
def prior(name):
    source=subprocess.check_output(["git","show","cd37bb1:src/"+name.replace(".","/")+".py"])
    module=types.ModuleType(name+"_prior")
    sys.modules[module.__name__]=module
    exec(compile(source,name+".py","exec"),module.__dict__)
    return module
before=prior("testence.timing")
old=prior("testence.evidence.reconcile")
def digest(obj):
    return hashlib.sha256(json.dumps(obj,separators=(",",":"),allow_nan=False).encode()).hexdigest()
def process(i,root,with_work):
    lib=(before,timing)[i]
    with patch.object(reconcile,"reconcile_events",(old,reconcile)[i].reconcile_events):
        gc.collect()
        start=time.perf_counter_ns()
        doc=lib.load(root,include_workload=with_work)
        elapsed=(time.perf_counter_ns()-start)/1e6
    return doc,elapsed,digest((doc,lib.render(doc)))
pairs=[(0,1),(1,0)]*2
summaries=[[],[]]
for path in roots:
    print(path.name)
    raw=metrics.read_raw_run(path)
    events,ends=reconcile.reconcile_with_ends(raw)
    print(len(raw),len(events),len(ends))
    print(digest(ends)==digest([e for e in raw if e.get("kind")=="run.end"]))
    print(digest(events)==digest(old.reconcile_events(raw)))
    del raw,events,ends
    for workload in (False,True):
        docs=[{},{}]; times=[[],[]]; hashes=set()
        for pair in pairs:
            for i in pair:
                doc,elapsed,h=process(i,path,workload)
                docs[i]=doc
                times[i].append(round(elapsed,2))
                hashes.add(h)
        print(workload,times,list(map(statistics.median,times)),len(hashes),sorted(hashes)[0],flush=True)
        if workload:
            for i in (0,1): summaries[i].append(docs[i])
            print({k:doc["workload"][k] for k in ("verified","required","confirmed","issues")})
for i,lib in enumerate((before,timing)):
    comparison=lib.compare(*summaries[i][1:])
    print(digest((comparison,lib.render(comparison))))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
sys.path.insert(0,str(Path("src").resolve()))
from testence import timing
from testence.timing_aggregate import load_aggregate
roots=[suite/"runs"/"s8295-chad-pairedcss", *[next((z/"scale306"/mode/"runs").iterdir()) for mode in ("0-full","0-shell")]]
from testence.metrics import read_raw_run
from testence.evidence.reconcile import reconcile_with_ends
from collections import Counter
import statistics,time
for path in roots:
    raw=read_raw_run(path)
    events,shards=reconcile_with_ends(raw)
    times=[[],[]]
    for i in [0,1,1,0]*6:
        t=time.perf_counter_ns()
        if not i:
            ends=Counter(str(e.get("worker") or "controller") for e in raw if e.get("kind")=="run.end")
            fixtures=[e.get("fixture_timing") for e in raw if e.get("kind")=="run.end"]
        else:
            ends=Counter(str(e.get("worker") or "controller") for e in shards)
            fixtures=[e.get("fixture_timing") for e in shards]
        times[i].append((time.perf_counter_ns()-t)/1e6)
    print(path.name,len(raw),len(shards),[round(statistics.median(ts),4) for ts in times])
    del events,raw,shards
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
sys.path.insert(0,str(Path("src").resolve()))
from testence import timing
from testence.timing_aggregate import load_aggregate
roots=[suite/"runs"/"s8295-chad-pairedcss", *[next((z/"scale306"/mode/"runs").iterdir()) for mode in ("0-full","0-shell")]]
from testence.metrics import read_raw_run
from testence.evidence.reconcile import reconcile_with_ends
for path in roots:
    raw=read_raw_run(path)
    events,ends=reconcile_with_ends(raw)
    logical=[e for e in events if e["kind"]!="run.end"]
    actual=[e for e in raw if e["kind"]!="run.end"]
    print(path.name,sum(map(sys.getsizeof,raw)),sum(map(sys.getsizeof,logical+ends)))
    print(len(logical),len(actual),sum(a is b for a,b in zip(actual,logical,strict=True)))
    bykind=collections.Counter()
    same=collections.Counter()
    for a,b in zip(actual,logical,strict=True):
        if a["event_id"]!=b["event_id"]: raise ValueError("order")
        if a!=b: bykind[a["kind"]]+=1
        else: same[a["kind"]]+=sys.getsizeof(b)
    print(bykind,sum(same.values()),same.most_common(3))
    del raw,events,ends,logical,actual
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@('src/testence/evidence/reconcile.py','src/testence/timing.py','tests/test_fixture_timing.py','tests/test_profiling.py')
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
```

## Следующий контроль на разрешённом стенде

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
$files=@('tests/test_fixture_timing.py','tests/test_timing_workload.py','tests/test_timing_fingerprints.py','tests/test_timing_network.py')
$out="$z/s418-$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    & $tv -B -m pytest -q --testence-headless @files --basetemp="$out/controls" --tb=short *> "$out/controls.log"
    if($LASTEXITCODE){throw 'controls'}
    & $tv -B -m pytest -q --testence-headless tests/test_reference_and_timing.py tests/test_repeated_steps.py tests/test_profiling.py tests/test_attempt_artifacts.py tests/test_ui_policy.py tests/test_timing_aggregate.py tests/test_timing_browser.py tests/test_step_operation.py tests/test_evidence.py tests/test_documentation.py tests/test_release_corpus.py --basetemp="$out/regression" --tb=short *> "$out/regression.log"
    if($LASTEXITCODE){throw 'regression'}
} finally {
    $lock.Dispose()
}
```
