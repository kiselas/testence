# S8-423. Порядок событий при сравнении двух прогонов

27 декабря 2026 года, codex/outcome-scopes от
`2d7ad0021ab8e7c3e9f5b197da5d1551c8d4fe8e`. Windows 11, CPython 3.13.11,
reference ABI 1. [Архивы S8-421](combined-merge.md), включая NextDish
`135437be8b459b826ef19cc776fbc177b5686580`, Chromium Headless Shell,
Playwright 1.62, Testence 72b8e5f, один воркер и [два набора по 1 000
вариантов](../playwright-diagnostics/scale.md) с четырьмя воркерами.
Read-only разбор локальных журналов. Новых UI-прогонов нет.

## Изменение

В [проверке вариантов](../../../../src/testence/variant_comparison.py)
имя каждого нового воркера проверяется регулярным выражением один раз.
Каждая запись проходит проверку типа и непрерывности seq, event_id,
принадлежности проекту, прогону и схеме. Физические проверки остаются до
сортировки. Для сравнения с утверждениями при строковых ts используем
itemgetter. У единственного контроллера порядок при равном времени уже
совпадает с seq. На нескольких воркерах нужен ключ (ts, seq), при равенстве
обоих сохраняется исходный порядок. Отсутствие хотя бы одной метки или
нестроковый тип возвращают прежние преобразования для всего списка.
Чтение отдельных отчётов и публичная сортировка не менялись.

Claude проверил фрагмент в поручении 26. По замечанию о равных метках
проверили позиции записей при сортировке только по времени. В больших
архивах сместились 2 086 и 4 677 записей, у NextDish ни одной.
В принятом варианте совпали все объекты в каждой позиции во всех 72
измерениях ниже.

## Измерения

Первоначальный cProfile на архиве Chromium отнёс 101 мс собственного времени
к созданию ключей сортировки, 881 мс к parse_ledger. Профилировщик меняет
стоимость операций. В отдельной пробе две стабильные сортировки через
itemgetter сократили пик временных выделений с 1,94 до 0,43 МБ на крупных
архивах, но на Shell время выросло с 26,11 до 27,70 мс. Перенос проверки
типов в общий reader на всех путях не оправдался. Изменение ограничено
сравнением вариантов, где seq проверяется в том же цикле.

| Архив | Событий | До, мс | После, мс | Разница медиан |
| --- | ---: | ---: | ---: | ---: |
| s8295-chad-pairedcss | 7 149 | 18,075 | 13,725 | −4,350 |
| r-20261225-202752-a55b62 | 27 047 | 170,720 | 144,344 | −26,376 |
| r-20261225-202943-b3043e | 27 047 | 123,230 | 106,182 | −17,048 |

Для каждой версии 12 чтений уже декодированных записей в чередующемся
порядке от начала _validated до входа в _reconcile. Так из времени исключены
диск, JSON, объединение и сама проверка утверждений. В полных чтениях
compare_all по четыре раза на версию медианы NextDish 667,125 → 636,890 мс,
большой пары 3 018,790 → 2 459,415 мс. Разница общего времени гораздо
больше экономии в изменённом участке. На загруженной машине нельзя приписать
её этой правке или перенести на время выполнения пользовательских тестов.

Контрольные суммы JSON и текста совпали с базой и двумя раздельными
сравнениями из [S8-421](combined-merge.md). В NextDish 20 успешных и
4 нарушения (CORE-455 s131, CORE-463 s45, CORE-458 s82, CORE-464 s142).
В двух больших архивах 996 успешных и 4 нарушения. Против 32 вариантов
r-20261225-202732-1915a4 сохранены все 968 удалений и в обратную сторону
968 добавлений. Ноль расхождений в отчётах.

В [136 архивах](record-types.md) на 139 116 событий сверены результаты
_validated, включая порядок, и точные тексты отказов. Восьми архивам
соответствуют одинаковые успешные результаты, 128 одинаково отклонены.
У 126 отсутствует подходящая конфигурация проекта или прогона, у двух
test_reports_change_for_matchi0 отсутствует collection_errors в run.end.
SHA-256 серии `7897f81b24222aed079507cb367883acbe45b473e74324767c2c9fcefe40f644`.
Следующий кандидат — называть недостающее поле в диагностике, не открывая
содержимое события и не допуская неполный прогон к сравнению.

Ruff прошёл по 513 файлам, mypy по 155 и двум изменённым файлам.
[18 новых случаев](../../../../tests/test_comparison_merge.py) для времени,
порядка и неизвестных имён воркеров ожидают pytest. Последний полный
[контроль](../playwright-diagnostics/reader-schedule.md) до правок
r-20261226-192432-415196. Новых запусков pytest на основном ноутбуке нет.

## Команды анализа и статических проверок

В рабочей копии S8-423. Первые две пробы выполнялись на базе, общий
reader с тех пор не изменился. Остальные используют Git для чтения базы.

```powershell
Set-Location D:/Projects/testence-s873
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
from testence import variant_comparison as vc
roots=[suite/"runs"/"s8295-chad-pairedcss", *[next((z/"scale306"/mode/"runs").iterdir()) for mode in ("0-full","0-shell")]]
import cProfile,pstats
pr=cProfile.Profile()
pr.enable()
snap=vc._read_both(roots[1],"baseline")
pr.disable()
pstats.Stats(pr).strip_dirs().sort_stats('tottime').print_stats(28)
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
sys.path.insert(0,str(Path("src").resolve()))
from testence import variant_comparison as vc
roots=[suite/"runs"/"s8295-chad-pairedcss", *[next((z/"scale306"/mode/"runs").iterdir()) for mode in ("0-full","0-shell")]]
from testence.evidence.reader import order_run_events,read_pytest_shards
from operator import itemgetter
import statistics,time,gc,tracemalloc
def stable(rows):
    rows.sort(key=lambda e:int(e.get('seq') or 0))
    rows.sort(key=lambda e:str(e.get('ts') or ''))
def guarded(rows):
    if all(type(e.get('ts')) is str and type(e.get('seq')) is int for e in rows):
        rows.sort(key=itemgetter('seq'))
        rows.sort(key=itemgetter('ts'))
    else:order_run_events(rows)
def normalized(rows):
    rows.sort(key=itemgetter('seq'))
    rows.sort(key=itemgetter('ts'))
def single(rows):
    rows.sort(key=itemgetter('ts','seq'))
for root in roots:
    rows=read_pytest_shards(root)
    assert all(type(e.get("ts")) is str and type(e.get("seq")) is int for e in rows)
    expected=rows.copy()
    order_run_events(expected)
    print(root.name,len(rows),sum(a["ts"]==b["ts"] for a,b in zip(expected,expected[1:])),sum(a["ts"]==b["ts"] and a["seq"]==b["seq"] for a,b in zip(expected,expected[1:])))
    methods=[order_run_events,stable,guarded,normalized,single]
    samples=[[] for _ in methods]
    for turn in range(10):
        for j in range(len(methods)):
            i=(turn+j)%len(methods)
            cp=rows.copy()
            start=time.perf_counter_ns()
            methods[i](cp)
            samples[i].append((time.perf_counter_ns()-start)/1e6)
            assert all(a is b for a,b in zip(expected,cp,strict=True))
    for fn,t in zip(methods,samples):
        cp=rows.copy()
        gc.collect()
        tracemalloc.start()
        fn(cp)
        peak=tracemalloc.get_traced_memory()[1]
        tracemalloc.stop()
        print(fn.__name__,[round(n,2) for n in (min(t),statistics.median(t),max(t))],peak)
    del rows,expected,cp
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
sys.path.insert(0,str(Path("src").resolve()))
from testence import variant_comparison as vc
roots=[suite/"runs"/"s8295-chad-pairedcss", *[next((z/"scale306"/mode/"runs").iterdir()) for mode in ("0-full","0-shell")]]
import types,subprocess,time,statistics,gc,hashlib
from testence.evidence import reader
def old(name,path):
    source=subprocess.check_output(["git","show","2d7ad00:src/testence/"+path+".py"])
    module=types.ModuleType(name)
    sys.modules[name]=module
    exec(compile(source,path+".py","exec"),module.__dict__)
    return module
prior=old("testence.evidence._prior423","evidence/reader")
before=old("testence._prior423","variant_comparison")
before.order_run_events=prior.order_run_events
before.read_pytest_shards=prior.read_pytest_shards
from testence.comparison import compare_runs
def digest(result,engine):
    payload=(result,engine.render_all(result))
    return hashlib.sha256(json.dumps(payload,separators=(",",":"),allow_nan=False).encode()).hexdigest()
small=next((z/"smoke306b/0-full/runs").iterdir())
for a,b in [(suite/"runs"/"s8295-chac-pairedcss",roots[0]),(roots[1],roots[2]),(roots[2],small),(small,roots[2])]:
    variants=vc.compare_variants(a,b)
    assertions=compare_runs(a,b)
    expected=dict(diagnostic_only=True,changed=bool(variants["changes"] or assertions["changes"]),variants=variants,assertions=assertions)
    h=digest(expected,vc)
    print(a.name,b.name,h,variants["retained"],variants["current_outcomes"],len(assertions["changes"]),flush=True)
    times=[[],[]]
    for i in ([0,1] if small in (a,b) else [0,1,1,0,1,0,0,1]):
        engine=(before,vc)[i]
        gc.collect()
        t=time.perf_counter_ns()
        report=engine.compare_all(a,b)
        times[i].append(round((time.perf_counter_ns()-t)/1e6,2))
        assert digest(report,engine)==h
    print(times,list(map(statistics.median,times)),flush=True)
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
sys.path.insert(0,str(Path("src").resolve()))
from testence import variant_comparison as vc
roots=[suite/"runs"/"s8295-chad-pairedcss", *[next((z/"scale306"/mode/"runs").iterdir()) for mode in ("0-full","0-shell")]]
import types,subprocess,time,statistics,gc,hashlib
from testence.evidence import reader
def old(name,path):
    source=subprocess.check_output(["git","show","2d7ad00:src/testence/"+path+".py"])
    module=types.ModuleType(name)
    sys.modules[name]=module
    exec(compile(source,path+".py","exec"),module.__dict__)
    return module
prior=old("testence.evidence._prior423","evidence/reader")
before=old("testence._prior423","variant_comparison")
before.order_run_events=prior.order_run_events
before.read_pytest_shards=prior.read_pytest_shards
from unittest.mock import patch
class Stop(Exception): pass
def stop(rows,*,copy_events):
    assert not copy_events
    raise Stop(rows)
for root in roots:
    rows=reader.read_pytest_shards(root)
    expected=rows.copy()
    prior.order_run_events(expected)
    times=[[],[]]
    count=0
    for i in [0,1,1,0,1,0,0,1]*3:
        engine=(before,vc)[i]
        with patch.object(engine,"_reconcile",stop):
            t=time.perf_counter_ns()
            try:engine._validated(rows,chronological=True)
            except Stop as exc:
                times[i].append((time.perf_counter_ns()-t)/1e6)
                assert all(a is b for a,b in zip(expected,exc.args[0],strict=True))
                count+=1
            else:raise AssertionError
    print(root.name,count,[[round(f(v),3) for f in (min,statistics.median,max)] for v in times],
          sum(a is not b for a,b in zip(sorted(rows,key=lambda e:e["ts"]),expected)),flush=True)
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
sys.path.insert(0,str(Path("src").resolve()))
from testence import variant_comparison as vc
roots=[suite/"runs"/"s8295-chad-pairedcss", *[next((z/"scale306"/mode/"runs").iterdir()) for mode in ("0-full","0-shell")]]
import types,subprocess,time,statistics,gc,hashlib
from testence.evidence import reader
def old(name,path):
    source=subprocess.check_output(["git","show","2d7ad00:src/testence/"+path+".py"])
    module=types.ModuleType(name)
    sys.modules[name]=module
    exec(compile(source,path+".py","exec"),module.__dict__)
    return module
prior=old("testence.evidence._prior423","evidence/reader")
before=old("testence._prior423","variant_comparison")
before.order_run_events=prior.order_run_events
before.read_pytest_shards=prior.read_pytest_shards
def mock_runs(pattern):
    for f in sorted(z.glob('pytest-full*/'+pattern+'/*/runs/*/run.jsonl')):
        if any(s.endswith('current') for s in f.parts):continue
        if 'pytest-full155'<=f.parents[4].name<='pytest-full365':
            yield f.parent
base=z/'pytest-full365'/'test_reports_change_for_matchi0'
total=collections.Counter()
hashes=hashlib.sha256()
for label,folders in [
  ('nextdish',[suite/'runs'/f's8295-ch{tag}-pairedcss' for tag in "y z aa ab ac ad".split()]),
  ('scale', roots[1:]),
  ('aligned',[base/'first',base/'second']),
  ('mock',mock_runs('test_mocking_in_a_real*')),
  ('native',mock_runs('test_native_mocking_in_a_real*'))]:
    counts=collections.Counter()
    for folder in folders:
        values=[]
        for engine in (before,vc):
            try:
                with engine._checking("sample"):
                    events=engine.read_pytest_shards(folder)
                    n=len(events)
                    stock,merged=engine._validated(events,chronological=True)
                payload=[stock.project,stock.each,list(stock.outcomes.items()),merged]
                digest=hashlib.sha256(json.dumps(payload,separators=(",",":"),allow_nan=False).encode()).hexdigest()
                values.append(("ok",n,len(merged),digest))
                del events,stock,merged,payload
            except engine.ComparisonError as exc:
                values.append(("rejected",n,str(exc)))
        assert values[0]==values[1],(label,folder.name)
        hashes.update(json.dumps(values[0]).encode())
        counts[values[0][0]]+=1
        counts["events"]+=n
    print(label,dict(counts),flush=True)
    total+=counts
print(dict(total),hashes.hexdigest())
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
sys.path.insert(0,str(Path("src").resolve()))
from testence import variant_comparison as vc
roots=[suite/"runs"/"s8295-chad-pairedcss", *[next((z/"scale306"/mode/"runs").iterdir()) for mode in ("0-full","0-shell")]]
import traceback
for side in ("first","second"):
    root=z/"pytest-full365"/"test_reports_change_for_matchi0"/side
    try: vc._validated(vc.read_pytest_shards(root),chronological=True)
    except Exception as exc:
        print(side,type(exc).__name__,exc.args[0] if isinstance(exc,KeyError) else "-",[(Path(f.filename).name,f.lineno) for f in traceback.extract_tb(exc.__traceback__)[-3:]])
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@('src/testence/variant_comparison.py','tests/test_comparison_merge.py')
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

## Ближайшая проверка на разрешённом стенде

```powershell
Set-Location D:/Projects/testence-s873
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
$files=@('tests/test_comparison_merge.py','tests/test_combined_comparison.py','tests/test_variant_comparison.py','tests/test_comparison.py')
$out="$z/s423-$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    & $tv -B -m pytest -q --testence-headless @files --basetemp="$out/controls" --tb=short *> "$out/controls.log"
    if($LASTEXITCODE){throw 'controls'}
    & $tv -B -m pytest -q --testence-headless tests/test_reference_and_timing.py tests/test_repeated_steps.py tests/test_profiling.py tests/test_attempt_artifacts.py tests/test_ui_policy.py tests/test_timing_aggregate.py tests/test_timing_browser.py tests/test_step_operation.py tests/test_reconcile_variants.py tests/test_run_projection.py tests/test_proof_binding.py tests/test_owned_ledger.py tests/test_collection_counts.py tests/test_evidence.py tests/test_documentation.py tests/test_release_corpus.py --basetemp="$out/regression" --tb=short *> "$out/regression.log"
    if($LASTEXITCODE){throw 'regression'}
} finally {
    $lock.Dispose()
}
```
