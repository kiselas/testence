# S8-419. Пиковая память при чтении журналов

27 декабря 2026 года. Testence codex/outcome-scopes от
`7ecfb19f8f6c064fb4bd371502c1ea15cd72e048`, Windows 11, CPython 3.13.11,
reference ABI 1. Повторное чтение [архивов S8-418](shard-ends.md).
[NextDish](reader-clock.md) `135437be8b459b826ef19cc776fbc177b5686580`
на Testence `72b8e5f`, Playwright 1.62.0, один воркер Chromium Headless Shell,
архив ad `s8295-chad-pairedcss`. [Синтетический UI-набор](scale.md)
по 1 000 вариантов, четыре воркера, Chromium `r-20261225-202752-a55b62`
и Shell `r-20261225-202943-b3043e`. Нет доступа к шестичасовому прогону.

## Где остаются копии

[Метрики](../../../../src/testence/metrics.py) и
[отчёт времени](../../../../src/testence/timing.py) передают свежие данные
с диска в [объединение](../../../../src/testence/evidence/reconcile.py)
с разрешением менять словари событий внутри этого чтения.
Проверки целостности и сортировка проходят до этого шага.
Для [сравнения нагрузки](../../../../src/testence/timing_workload.py)
наблюдатель получает каждое событие до изменения. Сведения о воркерах,
границах и сборе сохраняются отдельно, включая повторные имена и пропуски.
Входящие списки публичных reconcile_events и reconcile_with_ends по-прежнему
копируются на уровне каждого словаря события. Вложенные данные остаются общими
для чтения, как раньше.

## Результаты

По одному чтению в свежем процессе в порядке база, кандидат, кандидат, база.
Слева и справа средние двух чтений. Пиковый рабочий набор процесса по
GetProcessMemoryInfo в десятичных МБ включает импорт, измерен до сериализации.
Время в мс включает чтение с диска и обработку без запуска процесса, вывода
и расчёта хеша. metrics означает load_run, normal означает timing.load,
work включает проверку эквивалентности нагрузки. В последнем столбце
первые 14 знаков SHA-256 всех логических записей в порядке чтения либо JSON
и текста отчёта. Команда сравнивает полные хеши всех четырёх чтений.

| Архив | Режим | Пик, МБ | Время, мс | SHA-256 |
|---|---|---:|---:|---|
| ad | metrics | 57,44 → 57,43 | 304,11 → 296,85 | `34498c5f3517b7` |
| ad | normal | 57,47 → 57,38 | 377,02 → 384,28 | `e444150367c49f` |
| ad | work | 57,62 → 57,52 | 467,44 → 426,58 | `64a727410a4bf3` |
| a55b62 | metrics | 129,63 → 113,66 | 1162,49 → 1022,69 | `2470b3150213eb` |
| a55b62 | normal | 129,54 → 118,11 | 1588,50 → 1522,69 | `59a3dc98eafee5` |
| a55b62 | work | 131,79 → 119,29 | 1725,09 → 1692,23 | `6577c0365c1de8` |
| b3043e | metrics | 129,70 → 113,53 | 1068,74 → 987,40 | `4d62e7abfb4326` |
| b3043e | normal | 128,86 → 117,93 | 1502,07 → 1490,46 | `06030ab8e584c8` |
| b3043e | work | 132,03 → 118,91 | 1717,30 → 1628,91 | `9707bd81d7a19d` |

На двух больших архивах вторая копия словарей стоила около 22,49 МБ
по [сумме размеров](shard-ends.md). Уменьшение пика рабочего набора
составило 16 МБ в метриках и 11–13 МБ в отчётах. Для ad разница меньше
0,11 МБ. У обычного отчёта ad среднее время выросло на 7,25 мс. Прогрев
кэша ОС и фоновая нагрузка не изолированы. Двух чтений недостаточно для
гарантии времени. Эти данные не измеряют скорость выполнения тестов.

В предварительной версии сбор исходных границ делался отдельным циклом.
Сравнения work тогда дали 423,72 → 443,55, 1 619,11 → 1 674,70 и
1 916,12 → 1 935,78 мс соответственно. После этого перенесли сбор
внутрь объединения. Сравнение двух вариантов с базой в разных сериях
не позволяет отделить влияние нагрузки от изменения кода.
Предварительная версия сохранена локально в
`$z/s419-45c2848e146a40eabada353360c11e11/first/change.diff`.
Во второй серии каталог базы `$z/s419-e3b9f4c95de54bf2ba30d8a35213c238`.

Во всех трёх архивах исходный SHA-256 после публичной обработки совпал,
общих словарей верхнего уровня с результатом нет. Во всех девяти сравнениях
полные результаты чтения совпали с базой. У NextDish 20 из 24 verified,
1 041 из 1 063 обязательных утверждений подтверждено. Остались CORE-455
s131, CORE-463 s45, CORE-458 s82, CORE-464 s142 и unknown_network_mock_origin.
В обоих больших архивах 996 verified из 1 000 и те же четыре нарушения
shop.record, сценарий save, visible / a.visible, v17, v267, v517, v767.
Сохранены assurance_gap, nonpassing_test и unsuccessful_run.

## Что проверить дальше

[13 случаев](../../../../tests/test_owned_ledger.py) для корректного архива,
потери или подмены доказательства, пропуска варианта, повтора, обрыва,
повторного объекта, одиночной записи работника и пяти повреждений состава
запуска. Ruff прошёл по 511 файлам, mypy по 155 и отдельно по пяти изменённым.
Фоновый pytest и браузеры на основном ноутбуке не запускались. Последний
полный [прогон](reader-schedule.md) r-20261226-192432-415196 предшествует
правке. NextDish и CI/CD без изменений, публикации нет.

Дальше проверить неоднозначности типов в collection.end на одном тесте.
Логическое true сравнивается с единицей, а приведение имён через str
может скрыть различие типов. Сохранить строгий учёт дубликатов, пропусков
и исходных ошибок.

## Повторное чтение и проверки

Из корня рабочей копии. Скрипт измерения выполнялся до переноса сбора
внутрь объединения и после. Сверка публичного API и итоговая статика
относятся к окончательной версии. Результаты выведены в консоль.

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
import hashlib,io,os,subprocess,uuid,zipfile
base=z/("s419-"+uuid.uuid4().hex)
src=Path("src").resolve()
with zipfile.ZipFile(io.BytesIO(subprocess.check_output(
        ["git","archive","--format=zip","7ecfb19","src/testence"]))) as tree:
    tree.extractall(base)
print(base,flush=True)
roots=[suite/"runs"/"s8295-chad-pairedcss", *[next((z/"scale306"/mode/"runs").iterdir()) for mode in ("0-full","0-shell")]]
child=r"""
import ctypes as c,hashlib,sys,json,time,gc
from pathlib import Path
src,root,kind=sys.argv[1:]
sys.path.insert(0,src)
from testence import metrics,timing,timing_workload,profiling
from testence.evidence import reconcile
for mod in (metrics,timing,timing_workload,reconcile):
    if not Path(mod.__file__).resolve().is_relative_to(src): raise RuntimeError(mod.__file__)
class Counters(c.Structure):
    _fields_=[("cb",c.c_uint32),("faults",c.c_uint32)]+[(s,c.c_size_t) for s in (
        "peak_ws","ws","pp","p","pn","n","file","peak_file")]
def peak():
    m=Counters()
    m.cb=c.sizeof(m)
    if not c.windll.psapi.GetProcessMemoryInfo(c.c_void_p(-1),c.byref(m),m.cb):
        raise c.WinError()
    return m.peak_ws
gc.collect()
start=peak()
t=time.perf_counter_ns()
if kind=="metrics":
    doc=metrics.load_run(Path(root))
else:
    doc=timing.load(root,include_workload=kind=="work")
ms=(time.perf_counter_ns()-t)/1e6
high=peak()
h=hashlib.sha256()
for row in (doc if kind=="metrics" else (doc,timing.render(doc))):
    h.update(json.dumps(row,separators=(",",":"),allow_nan=False).encode()+b"\n")
info={k:doc["workload"][k] for k in ("verified","confirmed","issues")} if kind=="work" else {}
print(json.dumps([round(ms,2),start,high,h.hexdigest(),info]))
"""
for path in roots:
    for mode in ("metrics","normal","work"):
        values=[[],[]]
        for i in [0,1,1,0]:
            line=subprocess.check_output([sys.executable,"-B","-c",child,
                str((base/"src",src)[i]),str(path),mode],env=dict(os.environ,PYTHONHASHSEED="19"))
            values[i].append(json.loads(line))
        hashes={r[3] for pair in values for r in pair}
        print(path.name,mode,[[r[:3] for r in pair] for pair in values],len(hashes),sorted(hashes)[0],values[1][0][4],flush=True)
        if len(hashes)!=1: raise RuntimeError("archive divergence")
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
import hashlib
from testence.metrics import read_raw_run
from testence.evidence.reconcile import reconcile_with_ends
from testence.timing_workload import describe
def digest(rows):
    h=hashlib.sha256()
    for r in rows:
        h.update(json.dumps(r,separators=(",",":"),allow_nan=False).encode()+b"\n")
    return h.hexdigest()
for folder in roots:
    raw=read_raw_run(folder)
    before=digest(raw)
    logical,ends=reconcile_with_ends(raw)
    work=describe(raw,logical)
    ids=set(map(id,raw))
    print(folder.name,len(raw),before==digest(raw),len(ids.intersection(map(id,logical+ends))),
          digest(logical),work["verified"],work["confirmed"],work["issues"])
    del raw,logical,ends,ids
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@('src/testence/evidence/reconcile.py','src/testence/metrics.py','src/testence/timing.py','src/testence/timing_workload.py','tests/test_owned_ledger.py')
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
$files=@('tests/test_owned_ledger.py','tests/test_fixture_timing.py','tests/test_timing_workload.py','tests/test_timing_fingerprints.py','tests/test_timing_network.py')
$out="$z/s419-$([guid]::NewGuid().ToString('N'))"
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
