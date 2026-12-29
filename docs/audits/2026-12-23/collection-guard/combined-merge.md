# S8-421. Варианты и утверждения из одного объединения

27 декабря 2026 года, ветка codex/outcome-scopes от
`2d74a515bf67c166fb25eb4b8da73b0c2353ff79`. Windows 11, CPython 3.13.11,
reference ABI 1. [Два синтетических архива NextDish](../playwright-diagnostics/reader-clock.md)
на `135437be8b459b826ef19cc776fbc177b5686580`, Testence `72b8e5f`,
Playwright 1.62.0, один воркер Chromium Headless Shell. [Наборы pytest](../playwright-diagnostics/scale.md)
для Chromium и Shell на четырёх воркерах. Изменений NextDish, CI/CD и релиза нет.

## Решение

В [compare_all](../../../../src/testence/variant_comparison.py) каждый
архив читается один раз. До сортировки остаются проверки файлов, нумерации,
идентификаторов, привязки к воркеру, выбранных вариантов и итогов.
Если порядок после сортировки изменился, проверяем последовательность
номеров с единицы внутри каждого воркера. Для событий теста необходимы
полные координаты и префикс attempt с номером именно этого воркера.
Проверенные ранее project_id и run_id общие для всех записей.

Если изменилось только чередование независимых воркеров, выполняем
[объединение](../../../../src/testence/evidence/reconcile.py) в порядке
времени. Для всех попыток сохраняются последовательность наблюдений,
привязка доказательств, проверки повторов и общих пакетов.
[Проверка утверждений](../../../../src/testence/comparison.py) получает
всю хронологию. Словари событий принадлежат конкретному чтению с диска.
Результаты между сравнениями не сохраняются.

При перестановке внутри воркера, each, передаче очереди, чужой или
неполной привязке, ошибках целостности или разных описаниях выбранных
тестов сохраняем оба прохода. Вначале проверяем физическую проекцию
на копиях, затем объединяем по времени исходные записи.
В ревью Claude по снимку кода отметил риск разных описаний при совпадении
ключей. В текущем коде invalid_pytest_proof получает признак наличия
объявлений, а не их метаданные. Для различающихся описаний добавлены
консервативная проверка и отдельные случаи. Ревью не включало исполнение.

## Результаты чтения

В исходном профиле одного архива на 1 000 вариантов два объединения
заняли 495,6 из 1 698,2 мс и 525,6 из 1 647,2 мс. В ad одно объединение
заняло 56,7 из 371,5 мс. В больших архивах перестановок внутри воркера
и чужих координат среди строк с test не найдено. Все четыре описи
внутри каждого архива совпали.

В финальном сравнении порядок база, кандидат, кандидат, база, кандидат,
база, база, кандидат. Время compare_all в мс для **пары** архивов, без
рендеринга. Один процесс, сборка мусора перед замером, кэш ОС и нагрузка
не изолированы. Скрипт проверяет полный SHA-256 JSON и текста против
отдельных compare_variants и compare_runs. Обе версии читали по два архива.

| Пара | Версия | Четыре измерения, мс | Медиана, мс | Объединений |
|---|---|---|---:|---:|
| NextDish ac → ad | База | 737,66 / 862,20 / 807,67 / 823,94 | 815,81 | 2 |
| NextDish ac → ad | Кандидат | 706,29 / 814,61 / 766,21 / 826,26 | 790,41 | 2 |
| Chromium → Shell | База | 4 141,06 / 3 340,60 / 3 469,73 / 3 463,30 | 3 466,52 | 4 |
| Chromium → Shell | Кандидат | 3 393,44 / 2 932,91 / 3 065,30 / 3 205,54 | 3 135,42 | 2 |

По медианам экономия составила 3,1% и 9,6% соответственно. До добавления
проверки описаний разница составляла 6,0% и 13,0% в другой серии.
У NextDish один из четырёх парных замеров был медленнее. Снижение времени
запуска тестов по этим данным не оценивается.

- s8295-chac-pairedcss → s8295-chad-pairedcss. Сохранены 24 варианта,
  20 passed и четыре failed. Первые нарушения CORE-455 s131, CORE-463 s45,
  CORE-458 s82, CORE-464 s142. SHA-256
  `365d0f9fee508da03b49dc473da4a225839a05795aeb0c6f30473fe0e887aa1a`.
- r-20261225-202752-a55b62 → r-20261225-202943-b3043e. Сохранены 1 000
  вариантов, 996 passed и четыре failed, shop.record, save, visible /
  a.visible, v17, v267, v517, v767. SHA-256
  `8c7d8b1a3bd77939381a51b955e242c80aa5de75b4f5b04cbf10922066332eaf`.
- Между b3043e и r-20261225-202732-1915a4 в обе стороны сохранены 32
  варианта. Найдены все 968 удалений и при обратном сравнении 968 добавлений
  в обоих отчётах. SHA-256
  `6483e46450aa2f1e56659439c5fec6d37d9445e869c0cea7066cf1340d471c18`
  и `344083e806508f7abaa4784bf28bb4742c2ef51fd1fdfd2b476bf32767a09265`.

## Что остаётся проверить

В 180 направленных сравнениях из пяти старых серий одинаковыми оказались
отказы. В том числе в старой паре interleaved из pytest-full365 поле actual
у обеих UI-проверок строковое. Текущий код требует структурированное
наблюдение, что уже отражено в фикстуре после dedd981. Эти отказы не
подтверждают успешную обработку всех комбинаций. Хеш серии
`deb96231a82b6f53f9e87961e6b25b280abfa0d6f4fe076caf9dc35c82ce16b0`.

[14 новых случаев](../../../../tests/test_comparison_merge.py) охватывают
равные метки времени, потерю обязательной проверки, обратный ход часов,
перестановку двух физических номеров, одинаковый худший статус, расхождения
описаний, перенос и неполные координаты. Ruff по 513 файлам, mypy по
155 и отдельно двум изменённым файлам прошли. На основном ноутбуке
фоновый pytest и браузеры не запускались. Последний полный [pytest](../playwright-diagnostics/reader-schedule.md)
r-20261226-192432-415196 предшествует этим правкам.
Дальше отделить ожидание данных каталога от поиска доступного элемента
в [первом клике Playwright](../playwright-diagnostics/row-order.md).

## Команды чтения архивов и статической проверки

Из корня рабочей копии. Первое профилирование выполнялось на базе.
Для воспроизведения замера после правки нужны исходники 2d74a51 в Git.
Порядок замеров и корни данных указаны в командах, результаты в консоли.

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
from testence import variant_comparison as vc
import time,functools,collections
timings=collections.Counter()
calls=collections.Counter()
def wrap(fn):
    @functools.wraps(fn)
    def measured(*a,**kw):
        calls[fn.__name__]+=1
        t=time.perf_counter_ns()
        try:return fn(*a,**kw)
        finally:timings[fn.__name__]+=(time.perf_counter_ns()-t)/1e6
    return measured
for mod,fn in [(vc,"read_pytest_shards"),(vc,"order_run_events"),(vc,"_validated"),(vc,"reconcile_events"),(vc.comparison,"_snapshot")]:
    setattr(mod,fn,wrap(getattr(mod,fn)))
for root in roots:
    calls.clear();timings.clear()
    begin=time.perf_counter_ns()
    try:
        inventory,replay=vc._read_both(root,"baseline")
        status=len(replay.variants)
    except vc.ComparisonError as e:status=str(e)
    print(root.name,status,round((time.perf_counter_ns()-begin)/1e6,1),dict(calls),{k:round(v,1) for k,v in timings.items()},flush=True)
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
from testence.evidence.reader import read_pytest_shards, order_run_events
for root in roots:
    raw=read_pytest_shards(root)
    ordered=raw.copy()
    order_run_events(ordered)
    counts=collections.Counter()
    last={}
    for e in ordered:
        w=e["worker"]
        if e["seq"]!=last.get(w,0)+1: counts["reordered"]+=1
        last[w]=e["seq"]
        if e.get("test") and not str(e.get("attempt_id")).startswith(f"attempt-{w}-"):
            counts["foreign/"+e["kind"]]+=1
        if e.get("test") and not all(type(e.get(k))==str and e[k] for k in ("project_id","case_id","variant_id","attempt_id")):
            counts["partial/"+e["kind"]]+=1
        if e["kind"] in {"worker.handoff","worker.crash"}:counts["handoffs"]+=1
    print(root.name,len(raw),raw==ordered,counts)
    print([(e["worker"],e["run_status"],e.get("integrity_errors") is not None) for e in ordered if e["kind"]=="run.end"])
    print(collections.Counter((e["kind"],e.get("xdist_dist")) for e in ordered if e["kind"] in {"collection.end","run.start"}))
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
from testence.evidence.reader import read_pytest_shards
for root in roots:
    rows=read_pytest_shards(root)
    collections_=[e["cases"] for e in rows if e["kind"]=="collection.end"]
    print(root.name,len(collections_), all(c==collections_[0] for c in collections_),sorted(collections_[0][0]))
    print(collections.Counter((e["kind"],type(e.get("actual")).__name__) for e in rows if e.get("oracle_kind")=="ui"))
    del rows,collections_
for name in ("test_interleaved_workers_match0","test_changes_even_when_variant0","test_backward_timestamp_cannot0"):
    folder=z/"pytest-full365"/name/"a"
    print(name,collections.Counter(type(e.get("actual")).__name__ for e in read_pytest_shards(folder) if e.get("oracle_kind")=="ui"))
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
from testence import variant_comparison as current
from testence.comparison import compare_runs
from testence.evidence import reconcile
import gc,sys,types,subprocess,hashlib,time,statistics
from unittest.mock import patch
prior=types.ModuleType("testence._prior421")
sys.modules[prior.__name__]=prior
source=subprocess.check_output(["git","show","2d74a51:src/testence/variant_comparison.py"])
exec(compile(source,"variant_comparison_2d74a51.py","exec"),prior.__dict__)
def digest(doc):
    return hashlib.sha256(json.dumps(doc,separators=(",",":"),allow_nan=False).encode()).hexdigest()
for a,b in [(suite/"runs"/"s8295-chac-pairedcss",roots[0]),(roots[1],roots[2])]:
    print(a.name,b.name,flush=True)
    variants=current.compare_variants(a,b)
    assertions=compare_runs(a,b)
    expected=dict(diagnostic_only=True,changed=bool(variants["changes"] or assertions["changes"]),
                  variants=variants,assertions=assertions)
    h=digest((expected,current.render_all(expected)))
    print("separate",h,variants["retained"],variants["current_outcomes"],len(assertions["changes"]),flush=True)
    times=[[],[]]
    count=collections.Counter()
    def measured(events,*args,**kw):
        count["copies" if kw["copy_events"] else "owned"]+=1
        return combine(events,*args,**kw)
    combine=reconcile._reconcile
    def read(path):
        count["read"]+=1
        return physical(path)
    physical=current.read_pytest_shards
    for i in [0,1,1,0,1,0,0,1]:
        count.clear()
        lib=(prior,current)[i]
        with patch.object(reconcile,"_reconcile",measured),patch.object(current,"_reconcile",measured),patch.object(lib,"read_pytest_shards",read):
            gc.collect()
            start=time.perf_counter_ns()
            report=lib.compare_all(a,b)
            ms=round((time.perf_counter_ns()-start)/1e6,2)
        times[i].append(ms)
        if digest((report,lib.render_all(report)))!=h:raise RuntimeError("divergent reports")
        print(i,ms,dict(count),flush=True)
    print("median",list(map(statistics.median,times)),flush=True)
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
from testence import variant_comparison as current
from testence.comparison import compare_runs
from testence.evidence import reconcile
import gc,sys,types,subprocess,hashlib,time,statistics
from unittest.mock import patch
prior=types.ModuleType("testence._prior421")
sys.modules[prior.__name__]=prior
source=subprocess.check_output(["git","show","2d74a51:src/testence/variant_comparison.py"])
exec(compile(source,"variant_comparison_2d74a51.py","exec"),prior.__dict__)
def digest(doc):
    return hashlib.sha256(json.dumps(doc,separators=(",",":"),allow_nan=False).encode()).hexdigest()

small=next((z/"smoke306b/0-full/runs").iterdir())
for a,b in [(roots[2],small),(small,roots[2])]:
    print(a.name,b.name,flush=True)
    results=[]
    for lib in (prior,current):
        d=lib.compare_all(a,b)
        results.append(digest((d,lib.render_all(d))))
    separate=dict(diagnostic_only=True,changed=True,variants=current.compare_variants(a,b),assertions=compare_runs(a,b))
    results.append(digest((separate,current.render_all(separate))))
    print(len(set(results)),results[0],{k:v for k,v in d["variants"].items() if k!="changes"},d["assertions"]["counts"],flush=True)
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
from testence import variant_comparison as current
from testence.comparison import compare_runs
from testence.evidence import reconcile
import gc,sys,types,subprocess,hashlib,time,statistics
from unittest.mock import patch
prior=types.ModuleType("testence._prior421")
sys.modules[prior.__name__]=prior
source=subprocess.check_output(["git","show","2d74a51:src/testence/variant_comparison.py"])
exec(compile(source,"variant_comparison_2d74a51.py","exec"),prior.__dict__)
def digest(doc):
    return hashlib.sha256(json.dumps(doc,separators=(",",":"),allow_nan=False).encode()).hexdigest()
def inspect(lib,a,b):
    try:
        doc=lib.compare_all(a,b)
    except current.ComparisonError as exc:
        return ("refusal",str(exc))
    return ("changed" if doc["changed"] else "preserved",digest((doc,lib.render_all(doc))))
prefixes=("test_backward_timestamp_cannot","test_changes_even_when_variant","test_interleaved_workers_match",
          "test_never_emit_partial_succes","test_node_rename_visible_only_","test_passing_addition_also_req",
          "test_step_before_cleanup_is_co")
results=collections.Counter()
focus=collections.Counter()
hashes=hashlib.sha256()
for batch in ("339","350","355","361","365"):
    root=z/("pytest-full"+batch)
    for folder in sorted(root.iterdir()):
        if not folder.name.startswith(prefixes) or not folder.name[-1].isdigit():continue
        a,b=folder/"a",folder/"b"
        if not a.is_dir() or not b.is_dir():continue
        for x,y in ((a,b),(b,a)):
            old=inspect(prior,x,y)
            new=inspect(current,x,y)
            if new!=old:raise RuntimeError((batch,folder.name,old[0],new[0]))
            results[new[0]]+=1
            if new[0]!="refusal":
                if current.compare_all(x,y)!=dict(diagnostic_only=True,changed=new[0]=="changed",variants=current.compare_variants(x,y),assertions=compare_runs(x,y)):
                    raise RuntimeError("standalone mismatch")
            if "timestamp" in folder.name or "interleaved" in folder.name:
                focus[(folder.name,new[0])]+=1
            hashes.update(json.dumps((batch,folder.name,x.name,new)).encode())
    print(batch,results,flush=True)
print(focus,hashes.hexdigest())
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
from testence.metrics import load_run
from testence.assurance import POLICY_DIGEST
for name in ("test_interleaved_workers_match0","test_changes_even_when_variant0","test_backward_timestamp_cannot0"):
    folder=z/"pytest-full365"/name/"a"
    raw=load_run(folder)
    for row in raw:
        if row["kind"]=="test.end":print(name,row["assurance"],row.get("assurance_reasons"),row.get("policy_digest")==POLICY_DIGEST)
    print([(e["kind"],e.get("operation",{}).get("method"),e.get("operation",{}).get("dispatch"),e.get("step"),e.get("assertion_id")) for e in raw if e["kind"] in {"step.start","step.end","assertion"}][:8])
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
$files=@('tests/test_comparison_merge.py','tests/test_combined_comparison.py','tests/test_variant_comparison.py','tests/test_comparison.py')
$out="$z/s421-$([guid]::NewGuid().ToString('N'))"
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
