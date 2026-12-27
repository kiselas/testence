# S8-399. Связь между падением утверждения и невыполненной предпосылкой

27 декабря 2026 года, Windows 11, CPython 3.13.11, Playwright 1.62.0.
Testence `codex/outcome-scopes` от `771bc5d89f4a5daf916ecf7f77d736ee5a92bf67`,
NextDish `135437be8b459b826ef19cc776fbc177b5686580`. Разобраны сохранённые
[синтетические прогоны](../playwright-diagnostics/reader-clock.md)
на одном воркере в Chromium Headless Shell. Нового запуска приложения,
изменения планов, CI/CD или публикации нет.

## Результат

В [S8-398](visual-observation.md) для 22 упавших утверждений нашлось
23 замечания проверки плана. В каждом архиве текущий
[проверяющий модуль](../../../../src/testence/ui_policy.py)
отнёс 22 замечания к записанным падениям и одно к зависимости.
У всех 132 падений совпали ID, источник и шаг при наличии последнего.
По каждой из 24 попыток с падением проверена отметка первого
неуспешного утверждения по порядку событий в её журнале.

Пример из последнего архива `s8295-chad-pairedcss`. В сценарии
`banquets.ru.core-463` зарегистрировано 12 неуспешных утверждений и
13 замечаний. Номера относятся к списку замечаний внутри этого плана.

| Номер | Суффикс assertion_id | Шаг | Что произошло |
|---|---|---|---|
| 1 | work.heading | s45 | Первое зарегистрированное падение в попытке |
| 5 | work.sum | s45 | Падение проверки суммы в той же группе |
| 7 | again | s50 | Наблюдение прошло, для зачёта нужен успешный work.sum |

Все шесть ссылок с номера 7 ведут к номеру 5. Заголовок и сумма
проверялись одновременно. Порядок записи внутри группы не устанавливает
причину сбоя. Другие первые известные нарушения в прогонах остаются
CORE-455 s131, CORE-458 s82 и CORE-464 s142. У соответствующих custom
assertions поле step отсутствует. Добавлять его по соседнему событию нельзя.

При повторной оценке CORE-463 через [evaluate_ci](../../../../src/testence/ci.py)
в памяти три общие ошибки предшествуют 13 замечаниям плана. Во всех
архивах quality exit равен 10, итоговый код равен переданному коду
исполнения 1. Время пакетной проверки 24 планов без загрузки журнала
в последнем чтении для y, z, aa, ab, ac, ad составило соответственно
49,7, 52,0, 47,7, 52,8, 31,1 и 50,6 мс. Это отдельные наблюдения,
о влиянии изменения на время по ним судить нельзя.

## Контракт отчёта

В `quality.ui_plan.diagnostics` коды ошибок берутся из места отказа.
Исходные тексты остаются на прежних позициях. Классификация выполняется
без повторного чтения журнала и разбора строк сообщений.
`ui_plan_errors_batch(run, plans, diagnostics=reports)` дописывает в список
по одной сводке на каждый план, включая повторы и планы без ошибок.
В квитанции с одним планом разбивка появляется только при ошибках плана.

Связь требует одной попытки, полностью завершённой предыдущей проверки
и её записанного падения. Варианты с одинаковым отображаемым именем
разделяются. Доступны номера сообщений, ID из плана, тип действия и
короткие идентификаторы шагов из s и цифр ASCII. Селекторы, значения,
имена контекстов и параметры в эту разбивку не входят. Для неизвестных
или повреждённых записей остаётся категория other. В частности, контексты
участников context_from не получают предположительных связей.
Детали формата в [RU](../../../ru/ui-quality.md) и [EN](../../../en/ui-quality.md).
Обновлены обе дорожные карты, [журнал](../../../ru/nextdish-observations.md)
и [очередь](../../../ru/nextdish-backlog.md).

В [проверках формы выбора времени](../../../../tests/test_ui_select.py)
для claim slot, утверждений ready, selected и later подготовлены 22 новых
случая. В двух старых имитациях падения оставалось успешное actual.
При действующей [проверке наблюдения](ui-observation.md) такая запись
не могла моделировать штатный отказ. Теперь у обеих есть запись ошибки.
Противоречие проверяется отдельно. Ожидаемые результаты и критерии
приёмки в существующих проверках сохранены.

## Проверка

Ruff по 499 файлам и mypy по 153 прошли. Синтаксис изменённых файлов
проверен с правилами Python 3.10. Код работал на указанных архивах.
Запуска pytest на этой ревизии нет, фоновые тесты на основном ноутбуке
исключены, при сверке Laptop-2 недоступен. Последняя прежняя полная
[регрессия](../playwright-diagnostics/reader-schedule.md)
`r-20261226-192432-415196` относится к другой ревизии.

Выполненные команды из D:/Projects/testence-s873. Использован отдельный
кеш mypy из-за повреждения основного кеша.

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
from testence.assurance import evaluate_attempt
from testence.evidence import read_serial_ledger
from testence.contracts import load_plan
from testence.export import LoadedRun
from testence.ui_policy import ui_plan_errors_batch
from time import perf_counter
plans=[load_plan(f) for f in sorted((suite/"specs").glob("banquet-*.md"))]
assert len(plans)==24
from testence.ci import evaluate_ci
paths=[f for f in sorted((suite/"specs").glob("banquet-*.md"))]
idx,=[i for i,p in enumerate(plans) if p.scenarios[0].id=="banquets.ru.core-463"]
for tag in "y z aa ab ac ad".split():
    f=suite/"runs"/f"s8295-ch{tag}-pairedcss"
    run=LoadedRun.from_directory(f)
    assert len(run.tests)==24 and not run.integrity_errors
    reports=[]
    t=perf_counter()
    errors=ui_plan_errors_batch(run,plans,diagnostics=reports)
    elapsed=perf_counter()-t
    assert len(reports)==len(errors)==24
    cases={e["assertion_id"]:e for e in run.events if e["kind"]=="assertion"}
    assert len(cases)==1063
    failures={name:e for name,e in cases.items() if e["outcome"]=="failed"}
    first={}
    for e in failures.values():
        first.setdefault(e["proof_id"],e["assertion_id"])
    assert len(first)==4
    inspected=set()
    for lines,report in zip(errors,reports,strict=True):
        assert len(lines)==sum(report["counts"].values())
        for row in report["findings"]:
            if row["kind"]!="recorded_failure":continue
            aid=row["assertion_id"]
            assert aid not in inspected and aid in failures
            inspected.add(aid)
            entry=failures[aid]
            assert lines[row["error_number"]-1].endswith(f" / {aid}: missing approved {entry['oracle_kind']} proof")
            assert row["first_in_attempt"] is (first[entry["proof_id"]]==aid)
            assert row.get("step")==entry.get("step")
    assert inspected==failures.keys() and len(inspected)==22
    totals=sum((collections.Counter(r["counts"]) for r in reports),collections.Counter())
    assert totals=={"recorded_failure":22,"prerequisite":1}
    link,=[row for row in reports[idx]["findings"] if row["kind"]=="prerequisite"]
    prior=reports[idx]["findings"][link["requires_error_number"]-1]
    assert prior["assertion_id"]==link["requires"]=="banquets.ru.core-463.work.sum"
    assert prior["step"]=="s45" and link["step"]=="s50"
    assert link["assertion_id"]=="banquets.ru.core-463.again"
    assert cases[link["assertion_id"]]["outcome"]=="passed"
    assert cases[link["assertion_id"]]["proof_id"]==failures[link["requires"]]["proof_id"]
    receipt=evaluate_ci(run_dir=f,run_id=f.name,test_exit=1,ui_plan=paths[idx])
    q=receipt["quality"]
    detail=q["ui_plan"]["diagnostics"]
    offset=detail["error_offset"]
    assert detail=={"error_offset":offset,**reports[idx]}
    assert q["errors"][offset:]==errors[idx] and len(errors[idx])==13
    assert q["exit_code"]==10 and receipt["final_exit"]==1
    if tag=="ad":
        print([(failures[key]["case_id"][-3:],key.rsplit(".",1)[-1],failures[key].get("step")) for key in first.values()])
    print(tag,dict(totals),link["error_number"],link["requires_error_number"],offset,round(elapsed*1000,1))

'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@('src/testence/ui_policy.py','src/testence/ci.py','tests/test_ui_select.py')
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
        for s in tree.body if isinstance(s,ast.FunctionDef) and s.name.startswith("test_diagnostics_")]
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

Следующая последовательная проверка в интерактивном окне с переменными
выше. Логи появятся в `outputs/s8155-20261221/s399-*`. Затем нужны
регрессия и примеры из [CONTRIBUTING](../../../../CONTRIBUTING.md).

```powershell
$out="$z/s399-$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    & $tv -B -m pytest -q --testence-headless tests/test_ui_select.py --basetemp="$out/controls" --tb=short *> "$out/controls.log"
    if($LASTEXITCODE){throw 'selection and diagnostics'}
    & $tv -B -m pytest -q --testence-headless tests/test_release_corpus.py tests/test_quality_locations.py tests/test_ui_policy.py tests/test_ui_contexts.py tests/test_ui_interrupted_writes.py tests/test_ui_actor_writes.py tests/test_ui_action_windows.py tests/test_ui_attempt_writes.py --basetemp="$out/regression" --tb=short *> "$out/regression.log"
    if($LASTEXITCODE){throw 'regression'}
} finally {
    $lock.Dispose()
}
```
