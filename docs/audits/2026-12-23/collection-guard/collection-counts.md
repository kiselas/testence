# S8-420. Состав запуска и ложная экономия времени

27 декабря 2026 года. Testence codex/outcome-scopes от
`3adf7f178b9df00bd543b1839874702af41261ea`. Windows 11, CPython 3.13.11.
Локальные синтетические данные. [NextDish](../playwright-diagnostics/reader-clock.md)
`135437be8b459b826ef19cc776fbc177b5686580` на Testence `72b8e5f`,
Playwright 1.62.0, один воркер Chromium Headless Shell, ac и ad.
[Набор по 1 000 вариантов](../playwright-diagnostics/scale.md)
для Chromium и Shell на четырёх воркерах. Изменений в NextDish, CI/CD и релизе нет.

## Почему проценту нельзя было доверять

В Python True сравнивается равным единице, False и 0.0 равны нулю.
В [сводке](../../../../src/testence/timing_workload.py) число 7 в списке
тестов после str могло совпасть со строкой «7». Пустой список или null
вместо числа ошибок проходили проверку истинности. Это вывод по коду.
В разобранных архивах срабатывания именно этих дефектов не обнаружены.

- [Проверка чисел](../../../../src/testence/evidence/events.py) принимает
  только целые неотрицательные значения. Для процента нужны selected
  по длине списка, errors равный нулю, успешное завершение и нулевой
  целочисленный exit_code. Записи collection.skip и collection.error
  блокируют процент независимо от счётчика ошибок.
- Если список cases есть, его имена должны совпасть с nodeids по порядку,
  включая повторы. Проверка по каждому воркеру сохраняет кратность при
  сравнении с фактическими стартами. Прямые писатели могут опустить cases,
  deselected, collection_errors и reruns. Для timing валидный отбор через
  фильтр по-прежнему допускается при совпадении измеряемого состава работы.
  [Сравнение вариантов](../../../../src/testence/variant_comparison.py)
  требует полных данных и нулевых deselected, collection_errors и reruns.
- [Объединение](../../../../src/testence/evidence/reconcile.py) помечает
  некорректные типы счётчиков, списков и имён как повреждение журнала
  до расчёта логического числа повторов. Корректные записи остаются для
  диагностики. В памяти сохранена поддержка кортежей перечня случаев.
  Оценка нагрузки ожидает список имён в формате JSON.

## Сверка на сохранённых данных

В 63 каталогах из диапазона pytest-full155…365 взяты по 13 пар
[контрольных журналов](../../../../tests/test_timing_workload.py).
Все 63 сопоставимые пары дали заданные 1 000 → 800 мс и −20%.
Все 756 несопоставимых пар дали null. В каждой из 819 пар осталась
разница времени хотя бы по одному тесту. Это повторения 13 сценариев,
включая пропуск варианта, замену UI-операции на API, отсутствие проверки,
повтор и обрыв. Измерения прироста скорости по ним нет.

На 61 243 записях повторились все шесть полных SHA-256 логического
журнала и JSON с текстом отчёта из [S8-419](../playwright-diagnostics/owned-rows.md).
В девяти записях collection.end присутствуют целые selected и errors,
строковые идентификаторы и тот же размер списка cases.
При сравнении вариантов отдельно подтверждена неизменность состава и
статусов двух пар. Сохранены исходные нарушения.

| Пара | Сохранено | passed / failed | Подтверждено в правом архиве |
|---|---:|---:|---:|
| s8295-chac-pairedcss → s8295-chad-pairedcss | 24 | 20 / 4 | 1 041 из 1 063 |
| r-20261225-202752-a55b62 → r-20261225-202943-b3043e | 1 000 | 996 / 4 | 996 из 1 000 |

В ad остались CORE-455 s131, CORE-463 s45, CORE-458 s82 и CORE-464 s142.
В большом наборе shop.record, save, visible / a.visible, v17, v267, v517,
v767. Доступа к пользовательскому шестичасовому прогону нет.

## Дальнейшая проверка

[28 случаев для timing](../../../../tests/test_collection_counts.py)
и [пять для сравнения вариантов](../../../../tests/test_variant_comparison.py)
написаны. Вспомогательные словари повреждённых событий явно типизированы
после четырёх замечаний mypy. Ruff прошёл по 512 файлам, mypy по 155 и
отдельно по шести изменённым файлам. Фоновый pytest и браузеры на основном
ноутбуке не запускались. Последний полный [pytest](../playwright-diagnostics/reader-schedule.md)
r-20261226-192432-415196 предшествует правкам. Новые случаи требуют исполнения.
Для следующей оптимизации проверить, сколько времени тратит compare_all
на повторное объединение в хронологическом порядке после проверки
физического порядка. Не терять проверки привязки и не перечитывать байты.

## Чтение архивов и статические проверки

Из корня рабочей копии. Инвентаризация выполнялась на базе, остальные
команды на изменённой версии. Результаты выведены в консоль.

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
from testence.metrics import read_raw_run
for root in roots:
    rows=read_raw_run(root)
    print(root.name,collections.Counter(e["kind"] for e in rows if e["kind"].startswith("collection.")))
    for kind,columns in (("collection.end",("selected","errors","deselected")),
                         ("run.end",("collection_errors","exit_code","deselected","reruns"))):
        print(kind,collections.Counter(tuple((type(e.get(c)).__name__,e.get(c)) for c in columns) for e in rows if e["kind"]==kind))
    print("ids",collections.Counter((len(e["nodeids"]),all(type(n) is str and n.strip() for n in e["nodeids"]),len(e.get("cases",[]))) for e in rows if e["kind"]=="collection.end"))
    del rows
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
    report=timing.load(folder,include_workload=True)
    print(digest([report,timing.render(report)]),report["workload"]["issues"])
    del report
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
from testence.variant_comparison import compare_variants,ComparisonError
for a,b in [(roots[1],roots[2]),(suite/"runs"/"s8295-chac-pairedcss",roots[0])]:
    try:
        result=compare_variants(a,b)
        print(a.name,b.name,{k:v for k,v in result.items() if k!="changes"})
    except ComparisonError as e:
        print(a.name,b.name,str(e))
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
result=collections.Counter()
why=collections.Counter()
for root in sorted(z.glob("pytest-full*")):
    if not "pytest-full155"<=root.name<="pytest-full365": continue
    for entry in [root/"test_reports_change_for_matchi0",*sorted(root.glob("test_incomparable_run_retains_[0-9]*"))]:
        if not all((entry/name/"run.jsonl").exists() for name in ("first","second")): continue
        a,b=[timing.load(entry/name,include_workload=True) for name in ("first","second")]
        report=timing.compare(a,b)
        w=report["workload"]
        result[("aligned" if "reports_change" in entry.name else "incomparable",
                w["wall_change_pct"],any(e["delta_ms"] is not None for e in report["by_test"]))]+=1
        why.update(w["differences"]+w["before"]["issues"]+w["after"]["issues"])
        if root.name=="pytest-full365": print(entry.name,w["wall_change_pct"],w["differences"],w["after"]["issues"])
print(result,why)
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@('src/testence/evidence/events.py','src/testence/evidence/reconcile.py','src/testence/timing_workload.py','src/testence/variant_comparison.py','tests/test_collection_counts.py','tests/test_variant_comparison.py')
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
$files=@('tests/test_collection_counts.py','tests/test_variant_comparison.py','tests/test_reconcile_variants.py','tests/test_combined_comparison.py','tests/test_owned_ledger.py','tests/test_fixture_timing.py','tests/test_timing_workload.py','tests/test_timing_fingerprints.py','tests/test_timing_network.py')
$out="$z/s420-$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    & $tv -B -m pytest -q --testence-headless @files --basetemp="$out/controls" --tb=short *> "$out/controls.log"
    if($LASTEXITCODE){throw 'controls'}
    & $tv -B -m pytest -q --testence-headless tests/test_reference_and_timing.py tests/test_repeated_steps.py tests/test_profiling.py tests/test_attempt_artifacts.py tests/test_ui_policy.py tests/test_timing_aggregate.py tests/test_timing_browser.py tests/test_step_operation.py tests/test_run_projection.py tests/test_quality_locations.py tests/test_proof_binding.py tests/test_evidence.py tests/test_documentation.py tests/test_release_corpus.py --basetemp="$out/regression" --tb=short *> "$out/regression.log"
    if($LASTEXITCODE){throw 'regression'}
} finally {
    $lock.Dispose()
}
```
