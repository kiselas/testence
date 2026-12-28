# S8-392. Ожидание текста после клика и перезагрузки

27 декабря 2026 года, Testence от `cd55491ea7e459d773cd890a7773d1bd8f15767c`
на `codex/outcome-scopes`. Windows 11, CPython 3.13.11, Playwright 1.62.0.
[Архивы](reader-clock.md) NextDish `135437be8b459b826ef19cc776fbc177b5686580`
получены ранее на Chromium Headless Shell с одним воркером. Изменены
лабораторная отчётность, её проверки и документы. Движок, приложение,
планы, тесты NextDish и CI/CD без изменений.

## Где проверять расписание опроса

В [S8-375](text-polls.md) поле метода предыдущего завершённого шага
дало 66 кликов и 35 шагов без метода перед 101 устойчивым повтором.
Например, в CORE-442 клик s35 вложен в s34. У самого s34 есть только
расходы на запись событий. В CORE-449 между проверками текста s73 и s75
находится s74 с командой reload. Если просто пропускать все шаги без
метода, перезагрузка исчезнет из анализа.

[Разбор](poll_context.py) сохраняет адрес непосредственно предыдущего
завершения и отдельно ближайшего завершения с методом или собственными
командами, кроме writer, event и json. Вложенное время [таймер](step_clock.py)
записывает отдельно. Набор команд внутри шага не раскрывает их порядок.
Эта классификация не видит команд ещё открытого предка и не доказывает
причину задержки.

Во всех шести журналах по 2 450 завершений, из них по 475 успешных
`expect_text` с точным UI-утверждением. Ниже только позиции, где во всех
шести запусках больше одного `send`. Время в миллисекундах. Суммы
включают шесть прогонов, диапазон относится к одному прогону.

| Ближайший шаг | Позиций | Дополнительные send | Сумма send | Диапазон суммы | Медиана на шаг |
|---|---:|---:|---:|---:|---:|
| click | 89 | 560 | 39 801,811 | 6 424,668–7 093,561 | 75,672 |
| reload | 6 | 41 | 3 316,735 | 526,474–564,487 | 89,028 |
| input_value, other, press | 3 | 18 | 1 323,043 | 203,343–263,119 | 70,110 |
| evaluate | 2 | 12 | 941,735 | 144,929–174,156 | 76,157 |
| input_value, wait_for | 1 | 6 | 428,230 | 62,128–79,568 | 70,848 |
| Всего | 101 | 637 | 45 811,552 | 7 382,565–8 091,088 | 76,987 |

У 372 позиций с одним вызовом сумма 8 478,809 мс, у двух переменных
120,064 мс и три дополнительных обращения. Всего 54 410,425 мс.
На 89 устойчивых позиций после клика приходится **73,15%** этого времени.
При сокращении времени данной группы на 5% получим примерно 332 мс
на модуль из 24 сценариев при прочих равных. Это чувствительность оценки.
Время включает ожидание приложения. Число исключений в `send` не даёт
числа внутренних опросов или ошибок продукта.

## Условия сравнения

[Отчёт](poll_report.py) использует одни и те же группы из шести архивов
для plain, split и paced. Если новый вариант укладывается в одно обращение,
его шаг остаётся в исходной группе. Подгруппы повторов входят в строку
repeated, складывать её с подгруппами нельзя. Для режимов с наблюдателем
сначала сверяются команды Python и Node, затем печатаются показатели.

Проверяются порядок и вложенность событий, число детей, один воркер,
адрес попытки, идентификаторы проекта, сценария и варианта, отметки плана,
теста и политики, однозначная связь каждого завершения со строкой таймера.
Нужны совпадение цели и успешный признак matched без diff. В каждой позиции
между архивами совпали claim_id, assertion_id, источник и отпечаток полного
ожидания, включая текст и цель. Сравнение также учитывает ближайший шаг,
его статус, число вызовов и исключений click, tap, press, fill, goto и reload.
Отчёт печатает только категории и числа. Проверка целостности наблюдений
не заменяет [сверку сценариев](channel_module.py) и независимые оракулы.

## Проведённый разбор

Оба отчёта прочитали архивы без импорта движка и запуска браузера.
Для последнего `s8295-chad-pairedcss` собственное время 89 шагов
6 918,799 мс, из них 6 502,727 мс в send, p95 шага 108,738 мс.
Чтение того же архива в plain проверяет вывод отчёта. Это повторное
использование исторических данных. Нового ID и замера ускорения нет.
Ruff проверил 494 файла и три файла лаборатории отдельно. Mypy проверил
152 файла с [отдельным кэшем](network-taps.md). Синтаксис Python 3.10
разобран. Блоки выполняются из корня ветки.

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
$files=@("$p/poll_context.py","$p/poll_report.py","$p/test_poll_context.py")
& .venv/Scripts/ruff.exe format --no-cache @files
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

[33 синтетических случая](test_poll_context.py) по параметризации,
пока без запуска pytest. Два положительных, девять изменений контекста
и 22 повреждения событий или таймера. Проверить, что смена цели или
замена обычного пробела на U+00A0 прерывает сравнение. При первом сбое
сохранить ID, параметр, шаг и журнал в `$out`.

```powershell
$out="$z/s392-$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    & $tv -B -m pytest -q "$p/test_poll_context.py" --basetemp="$out/controls" --tb=short *> "$out/controls.log"
    if($LASTEXITCODE){throw 'report controls'}
} finally {
    $lock.Dispose()
}
```

Затем выполнить [последовательность S8-375](text-polls.md) с новыми
каталогами. Сравнить 15 + 85 мс с 100 мс, стоимость наблюдателя,
число опросов и CPU драйвера, сумму, p95 шага и время модуля в обоих
порядках. Любой пропуск краткого состояния, отклонение от 1 063 наблюдений,
1 783 операций, 408 oracle или смена первых сбоев CORE-455 s131,
CORE-463 s45, CORE-458 s82 и CORE-464 s142 исключают принятие кандидата.
Предыдущий [полный запуск](reader-schedule.md) `r-20261226-192432-415196`
не проверяет новые файлы. Остаётся [регрессия проекта](../../../../CONTRIBUTING.md).
