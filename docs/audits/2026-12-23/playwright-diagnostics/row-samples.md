# S8-396. Совместное наблюдение полей CORE-463

27 декабря 2026 года, Testence `codex/outcome-scopes` от
`55fbab11bb03f7a5060c2f98ac03559f6ae026ab`. Windows 11, CPython 3.13.11,
reference ABI 1. [Архивы NextDish](reader-clock.md) получены для
`135437be8b459b826ef19cc776fbc177b5686580`, Chromium Headless Shell,
Playwright 1.62.0, один воркер, изолированный стенд и синтетические данные.
Приложение, планы, тесты NextDish и CI/CD без изменений.

## Где уходит время

В каждом архиве 2 450 завершённых шагов совпали с индексом
[замеров Playwright](step-clock.md) по порядку и номеру события.
Последний ID данных `s8295-chad-pairedcss`. В каждом из шести запусков
первые нарушения по сценариям остаются предметом разбора приложения
(CORE-455 s131, CORE-463 s45, CORE-458 s82, CORE-464 s142).
Здесь повторно проверяли только группы `banquets.ru.core-463`.
Идентификаторы утверждений начинаются с этого claim ID, затем
`.work.` для s45 или `.paper.` для s92 и суффикс `heading`, `count`,
`doc`, `state` или `sum`. Все 60 UI-утверждений нарушены.
Все 12 вызовов движка вернули наблюдение с условием `mismatch`.

| Архив | Сессия, мс | Обе группы, мс |
|---|---:|---:|
| y | 199015,2 | 20018,1 |
| z | 193856,5 | 20005,9 |
| aa | 185834,2 | 20010,6 |
| ab | 192365,4 | 20003,8 |
| ac | 186296,2 | 20008,3 |
| ad | 191362,1 | 20002,9 |

Доля двух групп в сессии 10,1–10,8%. За шесть прогонов 2 403 обращения
к `get_attribute` заняли 12,966 с, включая три ошибки вызова.
Ещё 2 398 пауз заняли 106,942 с. Оба значения уже входят в 120,050 с.
Старые архивы не содержат промежуточных маркеров, поэтому доля повторов
неизвестна. Длительность ожидания не даёт оценки возможного ускорения.
Для сравнения, в тех же журналах суммарное время успешных вызовов
`click` составило 164,566 с, `expect_visible` 155,413 с,
`expect_text` 56,170 с.

## Кандидат

[Опрос](../../../../src/testence/engine/row.py) по-прежнему читает весь
селектор на каждом шаге до общего срока. Если браузер вернул ту же строку
маркеров подряд, повторный разбор уже проверенной строки внутри этого
вызова пропускается. Смена строки, включая возврат к более раннему
значению, требует нового разбора. Опрос завершается при полном совпадении.
Последний своевременный снимок даёт итог для каждого поля.

[Движок](../../../../src/testence/engine/playwright_cdp.py) передаёт позицию
условия количества. Счётчик раздельных совпадений учитывает только однозначные
снимки с верным количеством. Даже при полном наборе полей из разных кадров
успех невозможен без одновременного совпадения. Одинаковые маркеры могут
скрывать разный текст. Состояние между чтениями неизвестно.
[Дополнительный браузер](../../../../src/testence/engine/secondary_waits.py)
передаёт только проверенные числа этой метрики.
[Проверка сумм](../../../../src/testence/timing_rows.py) и
[отчёт](../../../../src/testence/timing_waits.py) отделяют `row_samples`
от условий таблиц и затрат времени. Сведения о полях в метрику не входят.

Изменены справочники и схемы en/ru, обе дорожные карты,
[журнал](../../../ru/nextdish-observations.md) и
[очередь](../../../ru/nextdish-backlog.md). При повторном разборе старых
архивов `issues` пуст, `row_samples` отсутствует во всех шести.
Проверены синтаксис Python 3.10, Ruff (497 файлов), mypy (153 файла)
и git diff --check. [Новые проверки](../../../../tests/test_row_samples.py)
содержат по статическому подсчёту 62 случая. Дополнены две
[проверки Chromium](../../../../tests/test_ui_together.py). Запусков
pytest, браузера и замеров ускорения на этом изменении нет. На основном
ноутбуке фоновые тесты исключены, Laptop-2 при сверке был недоступен.
Последний прежний полный запуск `r-20261226-192432-415196`
[относится к другой ревизии](reader-schedule.md).

## Выполненные команды

PowerShell в D:/Projects/testence-s873. Входные материалы остаются
в игнорируемых каталогах. Для mypy использован отдельный кеш из-за
повреждения основного кеша.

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
def files(t):
    key="s8295-ch"+t
    return z/key/(key+"-pairedcss"),suite/"runs"/(key+"-pairedcss")/"run.jsonl"
total=collections.Counter()
shapes=collections.Counter()
for t in "y z aa ab ac ad".split():
    root,log=files(t)
    raw=json.loads((root/'step-clock.json').read_text())
    clocks={seq:ops for seq,_,_,ops in raw}
    events=list(map(json.loads,log.open("rb")))
    ends=[e for e in events if e['kind']=='step.end']
    assert len(ends)==len(clocks)==len(raw)==2450
    assert [r[0] for r in raw]==[e['seq'] for e in ends]
    checks=[e for e in events if e['kind']=='assertion']
    groups=[e for e in ends if (e.get('operation') or {}).get('method')=='expect_together']
    for e in groups:
        sub=[a for a in checks if a.get('step')==e['step'] and e['proof_id']==a['proof_id']]
        ops=clocks[e['seq']]
        assert e["case_id"]=="banquets.ru.core-463" and e["step"] in {"s45","s92"} and e["status"]=="fail" and len(sub)==5
        assert all(a["outcome"]=="failed" and a["oracle_kind"]=="ui" for a in sub)
        claim="banquets.ru.core-463"
        prefix=claim+(".work." if e["step"]=="s45" else ".paper.")
        assert all(a["claim_id"]==claim for a in sub)
        assert [a["assertion_id"] for a in sub]==[prefix+k for k in ("heading","count","doc","state","sum")]
        shapes[tuple(a["expected"]["check"] for a in sub)]+=1
        for key in ["get_attribute","wait_for_timeout"]:
            calls,ns,errors=ops[key]
            total.update({key:calls,key+"_ns":ns,key+"_errors":errors})
    assert len(groups)==2
print(dict(total),shapes)
'@ | & $tv - $suite $z $p

if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys
sys.path.insert(0,str(Path("src").resolve()))
from testence.timing_aggregate import load_aggregate
from testence.kernels import active_backend
print(active_backend())
totals={}
for tag in "y z aa ab ac ad".split():
    f=Path(sys.argv[1])/"runs"/f"s8295-ch{tag}-pairedcss"
    summary=load_aggregate(f)
    waits=summary["wait_outcomes"] or {}
    print(tag,summary["issues"],summary["wall_ms"],summary["phases_ms"],
          waits["together_conditions"]["mismatch"],"row_samples" in waits)
    for op,parts in waits["by_op"].items():
        for outcome,part in parts.items():
            if part["n"]:
                totals.setdefault((op,outcome),[]).append(part["ms"])
print([(k,round(sum(v)/1000,3)) for k,v in sorted(totals.items(),key=lambda x:-sum(x[1]))[:4]])
'@ | & $tv -B - $suite
if($LASTEXITCODE){throw 'aggregate'}
$files=@('src/testence/engine/row.py','src/testence/engine/playwright_cdp.py','src/testence/engine/secondary_waits.py','src/testence/timing_waits.py','src/testence/timing_rows.py','tests/test_ui_together.py','tests/test_row_samples.py')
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

## Ближайшая проверка в интерактивном окне

После задания переменных выше выполнить последовательно. Журналы
появятся в уникальном подкаталоге `outputs/s8155-20261221/s396-*`.
Затем нужны полная регрессия и примеры из [CONTRIBUTING](../../../../CONTRIBUTING.md).

```powershell
$out="$z/s396-$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    & $tv -B -m pytest -q --testence-headless tests/test_row_samples.py --basetemp="$out/controls" --tb=short *> "$out/controls.log"
    if($LASTEXITCODE){throw 'row controls'}
    & $tv -B -m pytest -q --testence-headless tests/test_release_corpus.py tests/test_ui_together.py tests/test_ui_headings.py tests/test_issued_row.py tests/test_text_probes.py tests/test_wait_deadlines.py tests/test_wait_outcomes.py tests/test_secondary_waits.py tests/test_timing_aggregate.py tests/test_reference_and_timing.py --basetemp="$out/regression" --tb=short *> "$out/regression.log"
    if($LASTEXITCODE){throw 'regression'}
    & $tv -B -u bench/assertion_latency.py *> "$out/latency.log"
    if($LASTEXITCODE){throw 'assertion latency'}
} finally {
    $lock.Dispose()
}
```

Критерии для сравнения с базой в обоих порядках на одном воркере
включают одинаковые исходы всех полей, сохранение ошибок неоднозначности,
срока и свежих чтений. На фиксированной последовательности из десяти
ответов ожидаются пять разборов и пять повторов. В живом опыте сравнить
медиану и p95 успешных групп и полное время. Отдельно проверить
`split` на смене кадров. При повторе NextDish сверить все 1 063 утверждения,
1 783 операции и 408 событий oracle. Преждевременный выход из ожидания
по числу одинаковых ответов недопустим.
