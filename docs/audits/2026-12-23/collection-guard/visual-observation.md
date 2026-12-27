# S8-398. Согласованность результата сравнения скриншотов

27 декабря 2026 года. Testence от `340c69b4c1a682cfb5d7657641622364673ab18f`
в ветке `codex/outcome-scopes`. Windows 11, CPython 3.13.11, Playwright
1.62.0. [Продолжение проверки UI-наблюдений](ui-observation.md).
Использованы только сохранённые синтетические данные. Приложение,
планы, тесты NextDish и CI/CD без изменений.

## Разбор NextDish по текущим планам

На ревизии NextDish `135437be8b459b826ef19cc776fbc177b5686580`
перечитаны [шесть архивов](../playwright-diagnostics/reader-clock.md)
банкетов, профиль pairedcss, один воркер. Последний ID данных
`s8295-chad-pairedcss`. В каждом журнале 7 149 событий, 24 попытки
и пустой список нарушений целостности. Все 1 063 утверждения каждого
журнала совпали с обязательными проверками 24 планов по case_id,
claim_id, assertion_id и oracle. Пройдена 1 041 проверка, нарушены
22. В проекции 20 verified и четыре violated. Первые известные сбои
CORE-455 s131, CORE-463 s45, CORE-458 s82 и CORE-464 s142.

Пакетная проверка плана для каждого архива вернула 23 замечания.
Из них 22 однозначно соответствуют 22 нарушенным утверждениям.
Дополнительное замечание для `banquets.ru.core-463.again` указывает
на невыполненную предпосылку `banquets.ru.core-463.work.sum`.
Проверка `again` сама прошла. В отчёте важно разделять наблюдаемый
результат шага и возможность зачесть всю последовательность.

| Архив | Загрузка и проекция, мс | Проверка 24 планов, мс |
|---|---:|---:|
| y | 333,3 | 46,3 |
| z | 345,2 | 33,8 |
| aa | 333,1 | 41,0 |
| ab | 293,7 | 39,3 |
| ac | 327,2 | 48,2 |
| ad | 294,0 | 44,2 |

Это время последнего чтения архивов. Браузер повторно не запускался.
В этих проверках нет утверждений expect_screenshot.

## Где оставался пропуск

В [оценке UI](../../../../src/testence/assurance.py) операция
`expect_screenshot` пропускала проверку содержимого наблюдения.
Вызов со статусом returned мог получить зачёт при противоречии между
исходом утверждения и данными сравнения. Обратная ошибка могла дать
ложное нарушение. Вывод сделан по коду. Проверка на специально
повреждённых записях ожидает запуска.

[Проверка в visual.py](../../../../src/testence/visual.py) сопоставляет
контрольную сумму эталона в expected и actual, схему, исход, размеры
профиля, целые значения порогов и счётчиков и границы изменённой области.
При равенстве числа изменённых пикселей допуску сравнение успешно.
Нужны ссылки на четыре разных PNG одного сравнения с корректным форматом
имён и сумм. При ненулевой разнице нельзя заявлять одинаковые байты
эталона и одного из двух стабильных кадров. Разные кодировки допустимы
при совпадении пикселей. Ошибка получения снимка с соответствующим
исходом остаётся inconclusive. Ошибочные данные завершённого сравнения
дают unverified. Одновременная запись через API также сохраняет причину
отказа. Статус pytest остаётся без изменений.

Для проверки формата отдельно прочитаны 240 сравнений из сохранённых
[симуляций клиента](../../../../bench/client_simulation/README.md)
в D:/Projects/testence/outputs/client-visual. Для final-trial и
blind-trial в каждой по 56 успешных и 40 неуспешных сравнений,
для trial-2 соответственно 28 и 20. Все записи согласованы с форматом.
У всех отсутствует step, поэтому ими нельзя доказать современную
привязку. Проверка читает только поля JSON. Она не читает пути из
журнала, не подтверждает байты PNG, подлинность полностью переписанного
журнала, корректность утверждения эталона или состояние сервера.
Размеры CSS-области могут отличаться от размеров растра при масштабировании.

## Проверки и передача

[84 новых случая](../../../../tests/test_visual_observations.py)
по статическому подсчёту используют `menu / Dish` в шаге s1.
У [контролей сравнения версий](../../../../tests/test_compare_proof_guard.py)
синтетическая запись скриншота теперь содержит структурированный результат
вместо наблюдения текста. Проверки изменения ожидаемого эталона и контекста
сохранены. [Проверки Pillow и Chromium](../../../../tests/test_visual.py)
дополнены разбором фактического результата, в том числе `visual / a.visual`.
Обновлены обе схемы доказательств, дорожные карты,
[журнал](../../../ru/nextdish-observations.md) и [очередь](../../../ru/nextdish-backlog.md).

Ruff прошёл по 499 файлам, mypy по 153 после исправления типа порога.
Синтаксис изменённых файлов разобран с правилами Python 3.10.
Фоновые тесты на основном ноутбуке исключены, Laptop-2 при сверке
недоступен. Запусков pytest, визуального рендера или сборки нет.
[Последняя прежняя полная регрессия](../playwright-diagnostics/reader-schedule.md)
`r-20261226-192432-415196` относится к другой ревизии.

Выполненные команды в PowerShell из D:/Projects/testence-s873.
Для mypy указан отдельный кеш из-за повреждения основного кеша.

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
for tag in "y z aa ab ac ad".split():
    f=suite/"runs"/f"s8295-ch{tag}-pairedcss"
    start=perf_counter()
    run=LoadedRun.from_directory(f)
    middle=perf_counter()
    errors=ui_plan_errors_batch(run,plans)
    stop=perf_counter()
    required={(plan.scenarios[0].id,a.claim_id,a.id):a.oracle
        for plan in plans for a in plan.assertions if a.required}
    events=[e for e in run.events if e["kind"]=="assertion"]
    recorded={(e["case_id"],e["claim_id"],e["assertion_id"]):e["oracle_kind"] for e in events}
    assert len(events)==len(required)==1063 and recorded==required and not run.integrity_errors
    assert {t.case_id[-3:] for t in run.tests if t.assurance=="violated"}=={"455","463","458","464"}
    failed={e["assertion_id"]:e["oracle_kind"] for e in events if e["outcome"]=="failed"}
    problems=[reason for batch in errors for reason in batch]
    for key,oracle in failed.items():
        matches=[r for r in problems if r.endswith(f" / {key}: missing approved {oracle} proof")]
        assert len(matches)==1
        problems.remove(matches[0])
    extra,=problems
    assert extra.endswith(" / banquets.ru.core-463.again: missing earlier successful UI check banquets.ru.core-463.work.sum")
    assert len(failed)==22 and "banquets.ru.core-463.work.sum" in failed
    again,=[e for e in events if e["assertion_id"]=="banquets.ru.core-463.again"]
    assert again["outcome"]=="passed" and again["oracle_kind"]=="ui"
    assert len(run.tests)==24 and sum(t.assurance=="verified" for t in run.tests)==20
    assert len(run.events)==7149 and sum(e["outcome"]=="passed" for e in events)==1041
    print(tag,len(run.tests),len(run.events),collections.Counter(t.assurance for t in run.tests),
        collections.Counter(e["outcome"] for e in events),sum(map(len,errors)),
        round((middle-start)*1000,1),round((stop-middle)*1000,1))
sys.path.insert(0,str(Path("src").resolve()))
from testence.visual import observation_error
client=Path("D:/Projects/testence/outputs/client-visual")
counts=collections.Counter()
for label in ("final-trial","blind-trial","trial-2"):
    paths=list((client/label).rglob("run.jsonl"))
    for path in paths:
        for e in map(json.loads,path.open("rb")):
            if e["kind"]!="assertion" or not isinstance(e.get("expected"),dict) or "baseline_digest" not in e["expected"]:
                continue
            reason=observation_error(e["expected"],e["actual"],e["outcome"])
            counts[(label,"step" in e,e["outcome"],reason)]+=1
print(counts)
assert sum(v for k,v in counts.items() if k[2]=="passed")==140
assert sum(v for k,v in counts.items() if k[2]=="failed")==100
assert sum(counts.values())==240 and all(not row[1] and row[-1] is None for row in counts)
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@('src/testence/assurance.py','src/testence/visual.py','tests/test_compare_proof_guard.py','tests/test_visual.py','tests/test_visual_observations.py')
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

Следующая последовательная проверка в интерактивном окне после задания
переменных выше. Логи появятся в `outputs/s8155-20261221/s398-*`.

```powershell
$out="$z/s398-$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    & $tv -B -c "import PIL.Image"
    if($LASTEXITCODE){throw 'visual dependency missing'}
    & $tv -B -m pytest -q --testence-headless tests/test_visual_observations.py --basetemp="$out/controls" --tb=short *> "$out/controls.log"
    if($LASTEXITCODE){throw 'visual receipt controls'}
    & $tv -B -m pytest -q --testence-headless tests/test_release_corpus.py tests/test_visual.py tests/test_redaction_policy.py tests/test_assurance_scope.py tests/test_ui_observations.py tests/test_compare_proof_guard.py tests/test_combined_comparison.py tests/test_ui_policy.py --basetemp="$out/regression" --tb=short *> "$out/regression.log"
    if($LASTEXITCODE){throw 'regression'}
} finally {
    $lock.Dispose()
}
```

После фокусной проверки нужны регрессия и примеры из
[CONTRIBUTING](../../../../CONTRIBUTING.md). Для подтверждения всей цепочки
требуется отдельная свежая симуляция с привязкой к шагу и проверкой
манифеста. Визуальный дефект должен нарушить ровно указанное утверждение,
отсутствие эталона должно оставить результат неопределённым.
