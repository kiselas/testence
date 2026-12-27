# S8-393. Сколько обращений нужно до совпадения текста

27 декабря 2026 года. Testence от `d3cafd2d243001fe488adf315f50d8c7d95e359a`
на `codex/outcome-scopes`. Windows 11, CPython 3.13.11, Playwright 1.62.0.
[Шесть архивов](reader-clock.md) синтетических сценариев NextDish
`135437be8b459b826ef19cc776fbc177b5686580` получены на Chromium
Headless Shell, один воркер. Последний ID данных `s8295-chad-pairedcss`.
Приложение, планы, тесты NextDish и CI/CD без изменений.

## Две разные выборки

В [S8-392](poll-context.md) на каждом запуске 475 успешных шагов
с методом expect_text и однозначной привязкой к утверждению UI.
Из них 89 устойчиво повторяющихся после клика дают 73,15% времени
этих шагов в send. В журналах test.waits по 478 успешных операций
expect_text на запуск и по 24 записи test.waits. В сумме 2 868 операций
против 2 850 шагов. В step.end ни одной операции с методом expect_unique_text.
Нельзя приписывать разницу уникальному поиску, считать эти 18 наблюдений
новыми проверками или распределять их по сценариям без адреса операции.

В архивах нет text_probes. Текущая правка не восстанавливает измерения
задним числом. В отчёте операций появляется отдельный счётчик. Для оценки
расписания по шагам сохраняем фиксированные группы S8-392.

## Изменения

- [Движок](../../../../src/testence/engine/playwright_cdp.py) возвращает
  число промежуточных тайм-аутов, сумму их лимитов и время до последнего
  из них. Используется уже прочитанное время. Новых обращений к странице,
  задержек, вызовов часов и повторов действий нет. Сохранили начальные
  окна 15 и 85 мс, строгую проверку и общий крайний срок. При позднем
  ответе, неоднозначности или ошибке обработки ответа замер не засчитывается.
- Обычный поиск одним селектором и уникальный поиск учитывают один
  последний успешный вызов. Короткий уникальный поиск и трассировка
  с get_attribute тоже выполняют одно чтение. В двухэтапном поиске
  промежуточный успех кандидата не даёт замера всей операции.
- [Отчёт](../../../../src/testence/timing_waits.py) и
  [дополнительные браузеры](../../../../src/testence/engine/secondary_waits.py)
  учитывают все измеренные операции, включая те, что не вошли в пять
  самых долгих. [Проверка данных](../../../../src/testence/timing_visibility.py)
  сверяет одиночную последовательность с допустимыми суммами интервалов.
  Для нескольких повторяющихся проверок доступны только суммарные границы.
  Неверная группа подавляет разбивку текста отдельно от видимости.
  См. [схему](../../../ru/evidence-schema.md) и [справочник](../../../ru/reference.md).
- [Лаборатория](poll_lab.py) сопоставляет число вызовов и лимиты с записью
  Python и подтверждением команд в Node. Сумма времени предыдущих вызовов
  Python должна помещаться в измеренный интервал с учётом округления.
  Время уже входит в операцию, включает ожидание приложения и не отражает
  количество опросов DOM внутри команды.

## Работа сборщика

В 144 записях 11 664 операции, 1 542 группы методов и 1 542 группы исходов.
При сборке одного отчёта на тест прежний setdefault создавал два словаря
на операцию для группы и её outcomes и ещё один для исхода, в том числе
при повторных ключах. Теперь при повторном ключе обходится без них.
На таком составе разница составляет 2 × (11 664 − 1 542) + (11 664 − 1 542)
= 30 366 временных словарей. При чтении группы больше не нужен запасной
словарь unknown при наличии outcomes. В 678 группах со сроками можно
переиспользовать уже проверенные данные успешного исхода.

Это расчёт по коду и составу старых журналов. Новые поля тоже требуют
времени и места. Изменение итоговой длительности и памяти не измерено.

## Выполнено

Статически разобраны шесть файлов с грамматикой Python 3.10, Ruff
проверил 495 файлов и отдельно лабораторию. Mypy проверил 152 файла
с [отдельным кэшем](network-taps.md). Выполнен следующий разбор из корня ветки.
Фоновых запусков pytest и Chromium в этой итерации не было.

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
totals=collections.Counter()
for t in "y z aa ab ac ad".split():
    root,log=files(t)
    raw=json.loads((root/'step-clock.json').read_text())
    clocks={seq:ops for seq,_,_,ops in raw}
    events=list(map(json.loads,log.open("rb")))
    waits=[e for e in events if e['kind']=='test.waits']
    methods=collections.Counter((e.get("operation") or {}).get("method") for e in events if e["kind"]=="step.end")
    print(t, len(waits), methods['expect_text'],methods['expect_unique_text'],sum(e["by_op"]["expect_text"]["n"] for e in waits))
    for e in waits:
        groups=e["by_op"]
        assert sum(g['n'] for g in groups.values())==e['ops']
        totals.update(ops=e['ops'],groups=len(groups))
        for op,g in groups.items():
            totals.update(deadline=int('deadlines' in g),parts=len(g['outcomes']),conditions=len(g.get('conditions',{})),grouped=g['outcomes'].get('ok',{}).get('n',0) if op in {'observe_together','expect_table'} else 0)
            if op=='expect_text':
                totals.update(text=g['n'],good=g['outcomes'].get('ok',{}).get('n',0),has_metric=int('text_probes' in g))
print(totals)
'@ | & $tv - $suite $z $p
$files=@('src/testence/engine/playwright_cdp.py','src/testence/engine/secondary_waits.py','src/testence/timing_waits.py','src/testence/timing_visibility.py',"$p/poll_lab.py",'tests/test_text_probes.py')
& .venv/Scripts/ruff.exe format --no-cache @files
& .venv/Scripts/ruff.exe check --no-cache @files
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
& .venv/Scripts/ruff.exe check --no-cache src tests bench scripts examples
& .venv/Scripts/mypy.exe --cache-dir "$z/mypy381-fc898120cdaf4547a9f8fc8e71d0fa15" src scripts
git diff --check
```

## Ближайшая проверка в разрешённой сессии

[45 случаев](../../../../tests/test_text_probes.py) по синтаксису параметризации,
из них четыре с живым браузером. Для обычного и уникального поиска
скрытый Saved обязан дать отказ, после показа нужна успешная проверка.
Синтетические часы проверяют интервалы, поздний ответ, отказ строгого
поиска и завершение на одном чтении. Сверить общий и подробный отчёты,
устаревшие журналы, второй браузер и повреждение счётчиков. При первом
расхождении сохранить ID, шаг и журнал из `$out`.

```powershell
$out="$z/s393-$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    & $tv -B -m pytest -q --testence-headless tests/test_text_probes.py --basetemp="$out/controls" --tb=short *> "$out/controls.log"
    if($LASTEXITCODE){throw 'text probe controls'}
    & $tv -B -m pytest -q --testence-headless tests/test_visibility_probes.py tests/test_text_wait_budget.py tests/test_wait_deadlines.py tests/test_wait_outcomes.py tests/test_secondary_waits.py tests/test_timing_aggregate.py tests/test_reference_and_timing.py tests/test_collection_text.py tests/test_unique_text.py tests/test_playwright_wait.py tests/test_expect_text.py tests/test_rendered_fragments.py tests/test_release_corpus.py --basetemp="$out/regression" --tb=short *> "$out/regression.log"
    if($LASTEXITCODE){throw 'regression'}
    & $tv -B -u bench/assertion_latency.py *> "$out/latency.log"
    if($LASTEXITCODE){throw 'assertion latency'}
    & $tv -B -u "$p/poll_lab.py" "$out/lab" *> "$out/lab.log"
    if($LASTEXITCODE){throw 'driver accounting'}
} finally {
    $lock.Dispose()
}
```

Затем сравнить базу и кандидата на одинаковом модуле в обоих порядках
по [протоколу S8-375](text-polls.md). Сохранить время агрегации, объём
журнала, полное время и p95 измеренных групп. При сравнении разных
расписаний не смешивать эффект нового отчёта с эффектом опроса.
Обязательны те же 1 063 наблюдения, 1 783 операции сценариев, 408 oracle,
первые нарушения CORE-455 s131, CORE-463 s45, CORE-458 s82 и CORE-464 s142.
[Полный запуск](reader-schedule.md) `r-20261226-192432-415196` был
до изменения. Остаётся [регрессия проекта](../../../../CONTRIBUTING.md).
