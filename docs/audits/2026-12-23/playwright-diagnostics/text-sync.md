# S8-394. Три ожидания сохранения и подготовка селектора

27 декабря 2026 года, Testence от `b70b4a6fdcf94a4efe4d665e324b0702040f5fd0`.
Ветка `codex/outcome-scopes`. Windows 11, CPython 3.13.11, Playwright 1.62.0.
[Архивы](reader-clock.md) синтетических сценариев NextDish
`135437be8b459b826ef19cc776fbc177b5686580` на Chromium Headless Shell,
один воркер. Приложение, планы, его тесты и CI/CD без изменений.

## Где возникла разница

В [S8-393](text-probes.md) журнал движка содержит по 478 успешных
expect_text на прогон. У 475 есть шаг с указанным методом и отдельным
UI-утверждением. Остальные три найдены в каждом из шести архивов.
Все три ждут «Сохранено» у `.banquet-connection`. У них нет отдельного
claim_id или assertion_id. Они не добавляют покрытия. Ссылки на строки
относительно tests_e2e/testence в закреплённой версии NextDish.

| Сценарий | Шаг | Строка test_banquet_template.py | Вызов |
|---|---|---:|---|
| CORE-447 | s80 | 355 | banquet_printing.py, 67 |
| CORE-447 | s91 | 355 | banquet_printing.py, 80 |
| CORE-465 | s143 | 839 | banquet_roster.py, 80 |

[Наблюдатель](poll_probe.py) раньше относил вызовы ожидания без указанного
метода к ошибкам. В такой конфигурации опыт с драйвером остановился бы
при сверке. Это вывод по коду и архиву, новый запуск не проводился.
Теперь [разбор](poll_context.py) сверяет конкретные три адреса,
вариант default, строку, глубину, цель, намерение, отсутствие ослаблений,
завершение без дочерних шагов, набор команд и отсутствие отдельного
утверждения. Другие вызовы текстового ожидания без метода остаются
ошибкой. В каждом архиве ещё 38 шагов без метода с командой send.
Относить их к текстовым по одному имени команды нельзя.

## Результаты архивного разбора

Сопоставлены 14 700 завершений шагов и 144 записи test.waits по попыткам.
У каждой попытки итог операций expect_text и число успехов совпадают
с суммой двух групп. В исходной группе [S8-392](poll-context.md) остались
101 устойчивый повтор, 372 позиции с одним обращением и две переменные.
Там 2 850 шагов за шесть прогонов и 54 410,425 мс в send.
В отдельной группе sync only ещё 18 ожиданий, 20 дополнительных обращений
и 1 353,447 мс в send. На прогон от 197,909 до 262,886 мс. Последний
архив `s8295-chad-pairedcss` даёт 206,793 мс в send и 215,774 мс
собственного времени трёх шагов. Время включает ожидание приложения.

[Сверка драйвера](poll_report.py) требует для новых серий 24 полных
группы text_probes. Исторические шесть архивов принимаются без этих
полей только в plain. В split и paced числа команд и промежуточных
тайм-аутов, суммы бюджетов и границы времени дополнительно сверяются
по Python и Node. Каждый номер завершения должен попасть ровно в одну
группу. Общие показатели 478 операций включают обе части.

## Подготовка текста

На 475 привязанных проверок в каждом архиве приходится 141 различная
ожидаемая строка и 177 пар цели и текста. Только 47 строк состоят из
ASCII. В сумме 9 666 символов, максимум 152 в одной строке.
[Селектор](../../../../src/testence/engine/rendered_text.py) использует
один JSONEncoder с ensure_ascii=False для строки обычного, уникального
и группового поиска. Раньше каждый вызов dumps с таким параметром
создавал кодировщик. Повторно используется только настройка сериализации.
Текст, узлы и результаты не кэшируются. Сохранены фильтрация,
экранирование, строгий выбор цели, расписание и сроки.

## Выполнено

Из корня рабочей копии. Ruff по 495 файлам и отдельно шести изменённым
файлам, mypy по 152 файлам с [отдельным кэшем](network-taps.md).
Синтаксис Python 3.10, обработка шести архивов и отчёт plain последней
серии. Исходные вызовы просмотрены в трёх указанных файлах NextDish.
Нового ID прогона и замера ускорения нет.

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
$files=@('src/testence/engine/rendered_text.py',"$p/poll_probe.py","$p/poll_report.py","$p/poll_context.py","$p/test_poll_context.py",'tests/test_collection_text.py')
& .venv/Scripts/ruff.exe format --no-cache @files
& .venv/Scripts/ruff.exe check --no-cache @files
if($LASTEXITCODE){throw 'ruff'}
git diff --check
@'
from pathlib import Path
import ast,math,sys
for file in sys.argv[1:]:
    tree=ast.parse(Path(file).read_text(encoding="utf-8"),feature_version=(3,10))
    if Path(file).name not in ("test_poll_context.py","test_collection_text.py"):continue
    for s in tree.body:
        if not isinstance(s,ast.FunctionDef) or not s.name.startswith("test_"):continue
        if Path(file).name=="test_collection_text.py" and s.name not in ("test_selector_data_preserves_wire_encoding","test_same_address_gets_fresh_content_after_replacement"):continue
        n=math.prod(len(d.args[1].elts) for d in s.decorator_list if isinstance(d,ast.Call)
            and isinstance(d.func,ast.Attribute) and d.func.attr=="parametrize")
        print(s.name,n*(2 if s.name=="test_same_address_gets_fresh_content_after_replacement" else 1))
'@ | & $tv - @files
if($LASTEXITCODE){throw 'syntax'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
def files(t):
    key="s8295-ch"+t
    return z/key/(key+"-pairedcss"),suite/"runs"/(key+"-pairedcss")/"run.jsonl"
allrows=[]
for t in "y z aa ab ac ad".split():
    root,log=files(t)
    raw=json.loads((root/'step-clock.json').read_text())
    clocks={seq:ops for seq,_,_,ops in raw}
    events=list(map(json.loads,log.open("rb")))
    ends=[e for e in events if e['kind']=='step.end']
    assert len(ends)==len(clocks)==len(raw)==2450
    assert [r[0] for r in raw]==[e['seq'] for e in ends]
    text={(e['proof_id'],e['step']):e for e in ends if (e.get('operation') or {}).get('method')=='expect_text' and e['status']=='ok'}
    checks=[e for e in events if e["kind"]=="assertion" and (e.get("proof_id"),e.get("step")) in text]
    assert len({(e['proof_id'],e['step']) for e in checks})==len(checks)==len(text)==475
    values=[a["expected"]["text"] for a in checks]
    assert all(type(v) is str for v in values)
    print(t,len(values),len(set(values)),sum(v.isascii() for v in values),sum(len(v) for v in values),len(set((a["expected"]["target"],a["expected"]["text"]) for a in checks)), max(map(len,values)))
'@ | & $tv - $suite $z $p
& $tv -B "$p/poll_context.py" $suite $z
if($LASTEXITCODE){throw 'history'}
& $tv -B "$p/poll_report.py" $suite "$z/s8295-chad/s8295-chad-pairedcss" plain
if($LASTEXITCODE){throw 'plain ad'}
& .venv/Scripts/ruff.exe format --check --no-cache src tests bench scripts examples
& .venv/Scripts/ruff.exe check --no-cache src tests bench scripts examples
& .venv/Scripts/mypy.exe --cache-dir "$z/mypy381-fc898120cdaf4547a9f8fc8e71d0fa15" src scripts
git diff --check
```

## Ближайшая проверка в разрешённой сессии

[Контроли отчёта](test_poll_context.py) содержат 58 случаев по
параметризации, 25 новых. В [проверках селектора](../../../../tests/test_collection_text.py)
ещё 14 проверок кодирования и две замены элемента с трассировкой
и без неё. В этой итерации фоновые pytest и Chromium не запускались.
При расхождении сохранить первый сбойный шаг, параметр, ID и путь в
`$out`. Для оценки сериализации сравнить медианы 12 пар в каждом
порядке при совпадении всех строк. Время подготовки не заменяет
измерения полного шага.

```powershell
$out="$z/s394-$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    & $tv -B -m pytest -q "$p/test_poll_context.py" --basetemp="$out/controls" --tb=short *> "$out/controls.log"
    if($LASTEXITCODE){throw 'report controls'}
    & $tv -B -m pytest -q --testence-headless tests/test_collection_text.py tests/test_text_probes.py tests/test_rendered_fragments.py tests/test_unique_text.py tests/test_ui_together.py tests/test_expect_text.py tests/test_release_corpus.py --basetemp="$out/regression" --tb=short *> "$out/regression.log"
    if($LASTEXITCODE){throw 'regression'}
    & $tv -B -u bench/assertion_latency.py *> "$out/latency.log"
    if($LASTEXITCODE){throw 'latency'}
    & $tv -B -u "$p/poll_lab.py" "$out/lab" *> "$out/lab.log"
    if($LASTEXITCODE){throw 'driver'}
    @'
import json, statistics, timeit
from testence.engine.rendered_text import rendered_text
texts=["Saved", 'Заказ "готов" >> 42', "🍲\t\n", "A"*152]
def before(text,exact):
    mode="x" if exact else "s"
    return f"testence_rendered={mode}{json.dumps(text,ensure_ascii=False)}"
for exact in [True,False]:
    for text in texts:
        assert before(text,exact)==rendered_text(text,exact)
timers=[timeit.Timer(lambda fn=fn:[fn(t,mode) for mode in (True,False) for t in texts]) for fn in (before,rendered_text)]
for first in (0,1):
    series=[[],[]]
    for i in range(12):
        start=(i+first)%2
        for k in (start,1-start):
            series[k].append(timers[k].timeit(2500))
    print(first,series,[statistics.median(s) for s in series])
'@ | & $tv -B - *> "$out/encoder.log"
    if($LASTEXITCODE){throw 'encoder'}
} finally {
    $lock.Dispose()
}
```

Далее [полевой опыт](text-polls.md) с незанятыми каталогами, двумя
порядками и теми же 1 063 наблюдениями, 1 783 операциями сценариев
и 408 oracle. Сохранить первые нарушения CORE-455 s131, CORE-463 s45,
CORE-458 s82 и CORE-464 s142. При смене версии приложения отдельно
проверить три адреса ожиданий перед сравнением. Последний
[полный запуск](reader-schedule.md) `r-20261226-192432-415196`
предшествовал правке. Остаётся [регрессия проекта](../../../../CONTRIBUTING.md).
