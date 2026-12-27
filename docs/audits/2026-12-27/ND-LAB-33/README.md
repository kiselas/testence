# ND-LAB-33 · Короткий текст, перекрывающиеся ожидания и цена стека

27 декабря 2026 года, `codex/nextdish-observation-lab`, база `2821cf6`.
Windows 11 build 26300, CPython 3.13.11, Playwright 1.62.0, один воркер,
синтетическая форма из двух строк в локальном Chromium. Продолжение
[ND-LAB-32](../ND-LAB-32/README.md). В соседней S8-394 (`93e3bc4`)
исследуют окна синхронизации и кодировщик селектора. Здесь ни то ни
другое не меняли.

**Вывод.** Устойчивого замедления коротких проверок из-за изменения
обхода слотов подтвердить не удалось. На 40 парах полных сохранений
сумма времени цикла выросла на 0,51%. При сравнении двух экземпляров
одной реализации разброс суммы был больше, +5,18%. Это не доказывает
равенства вариантов. Оставляем исправление скрытого текста и порядка
слотов, а также экономию на вложенных фрагментах. В этой итерации
изменились лабораторные проверки и отчёт, код движка остался прежним.

## Сравнение на одном документе и при его смене

В [pairs.py](pairs.py) обе версии зарегистрированы в одном изолированном
мире под именами одинаковой длины. Для A/B первый обработчик взят из
`7f9ab7a`, второй из `2821cf6`. Для A/A оба из `2821cf6`.
Меняем три префикса в сформированном селекторе синтетической цели
перед штатным ожиданием. Обе стороны платят за создание локатора.
После смены назначения сторон на обратное повторяем серию. Порядок
регистрации постоянный. В каждом измерении 4 разогревочных блока,
20 пар с балансировкой позиции, в каждом блоке 30 точных чтений
`#preview0` … `#preview29`. Входные данные задания известны до чтения.
В `ready` ввод один, в `changed` новый ввод на каждую пару,
в `navigated` перед вводом новый документ. Проверены событие ввода
с `isTrusted` и `performance.timeOrigin`. Эти три серии не доказывают
сохранение. В `save` каждый блок проходит весь путь с отдельной
навигацией, настоящим вводом, кнопкой, POST и независимым чтением.

Время в мс. В столбцах A и B медианы по 40 блокам каждой стороны,
далее медиана попарных разностей B−A, число побед B и разность сумм.
В A/A разность для такого же показателя между двумя контрольными
обработчиками. Разности сумм включают выбросы.

| Показатель | A | B | Δ пары | B быстрее | Δ суммы | Δ суммы A/A |
|---|---:|---:|---:|---:|---:|---:|
| Готовый документ, 30 чтений | 112,74 | 111,49 | −0,87 | 21 | −20,69 | +98,77 |
| После ввода, 30 чтений | 105,08 | 106,79 | +6,10 | 18 | +58,96 | +153,57 |
| После перехода, 30 чтений | 144,54 | 142,09 | +2,94 | 19 | −75,55 | +75,01 |
| Сохранение, только 30 чтений движка | 152,16 | 153,04 | +0,71 | 20 | +67,84 | +319,27 |
| Те же 30 шагов с доказательствами | 293,94 | 297,70 | −1,45 | 20 | +82,65 | +302,93 |
| Полный цикл до независимого результата | 524,17 | 528,09 | +7,82 | 18 | +116,53 | +1145,78 |

До сравнения контроль через `ND-LAB-32/compare.py` с выбором по
синтетическому URL дал 533,74 → 530,15 мс за цикл и −4,55% суммы,
12 побед из 20. В основную матрицу не включён из-за другого способа
переключения. В A/B на готовой странице за 1200 чтений каждой стороны
суммарно 2410,908 → 2411,267 мс активного CDP. При сохранении разница
сумм 30 чтений по всем парам раскладывается на +13,40 мс вне команд,
+25,36 мс транспорта, +15,20 мс драйвера и +13,88 мс CDP.

[intervals.py](intervals.py) сопоставляет по ID и методу все команды
Python и Node, проверяет попадание чтения в исходный шаг и порядок
целей. Четыре серии чтений дали 15 840 чтений и 15 846 ожиданий,
четыре серии сохранений дали 5760 чтений и 5764 ожидания, включая
разогрев и отрицательные контроли. Дополнительные опросы сохранены.
Обработчик `ab0` был запущен до явной инициализации `previous = None`
после Ruff F821. До первого сравнения эта переменная уже получала
метку готового документа.

## Почему отдельная команда не показывает целую паузу

Использованы часы [ND-LAB-25](../../2026-12-26/ND-LAB-25/README.md).
Время вне команд включает подготовку и завершение на стороне Python.
Транспорт включает сериализацию, доставку и планирование до разбора
Node и после формирования ответа. Из интервала драйвера выделено время
с хотя бы одним активным запросом CDP. Это включает передачу и ожидание
браузера. Измерение не позволяет назвать это время загрузкой CPU или
приписать все перекрытия одному инициатору. Паузы GC могут пересекать
любую часть. Ширина допустимого сдвига часов 0,242–0,314 мс в четырёх
сериях сохранений. На сумме прямого и обратного пути сдвиг сокращается.

[tails.py](tails.py) выводит полную длительность запроса и его
пересечения с границами команд. Проверена модель с запросом из
предыдущей команды, двумя параллельными запросами, промежутком без
команд и выходом за конец шага. Ниже все шаги s4…s33 от 300 мс
в 240 измеренных сохранениях четырёх серий матрицы и двух серий
наблюдения стека. Время шага включает отпечаток.

| Серия, случай, шаг | Всего | Вне | Транспорт | Драйвер | Активен CDP | Длинный RPC |
|---|---:|---:|---:|---:|---:|---|
| saveAA0Wire ok-1-0-1 s33 | 491,50 | 9,42 | 6,15 | 1,30 | 474,62 | 4250, 470,88 мс |
| stackWire ok-0-0-0 s26 | 475,84 | 8,97 | 4,95 | 1,30 | 460,63 | 803, 459,15 мс |
| nativeWire ok-1-0-0 s30 | 430,80 | 4,93 | 1,29 | 1,03 | 423,56 | 4366, 420,49 мс |
| nativeWire ok-1-7-0 s32 | 489,03 | 7,59 | 4,72 | 1,16 | 475,55 | 6743, 477,05 мс |

На s33 внутри `expect_text` прошло 485,43 мс, из них 473,08 мс
перекрыты CDP. Запрос `Runtime.callFunctionOn` 4250 начался при
первом ожидании, ответ пришёл при пятом. Для пяти запросов 4250–4254
длительности 470,88, 443,58, 352,64, 245,62 и 137,48 мс, ответы пришли
в пределах 3,18 мс. Максимум внутри одной команды по прежнему
отчёту всего 137,48 мс. В штатной серии на s32 виден такой же ряд
для 6743–6747. На s30 само ожидание заняло у драйвера 3,79 мс,
долгим было получение отпечатка через `evaluateExpression`.
Уменьшение окна ожидания текста не устраняет такую паузу.
В [ND-LAB-31](../ND-LAB-31/README.md) с похожими разрывами совпадали
задачи `Shutdown`. Здесь не записывали задачи потока страницы,
поэтому связь с конкретной задачей не установлена.

## Стек и целостность доказательств

[stack_cost.py](stack_cost.py) использует локальные события входа и
возврата `sys.monitoring` CPython. Нет подмены `traceback`, запросов к
диску, стека Playwright или тайм-аутов. Из наблюдаемых вызовов пишутся
имена функций и метки времени. Наблюдатель сам даёт накладные расходы.
В `stackWire` за 30 проверок медиана времени вне команд 29,72 мс,
из них сбор и привязка стека 17,06 мс, включая 10,76 мс в
`linecache.checkcache`. Формирование `text_collection` заняло 1,01 мс.

[native.py](native.py) повторяет цикл со штатным движком, без
переключения селектора и обёртки `expect_text`. На 40 блоках получено
1205 ожиданий и 1200 отдельных чтений отпечатка. Медиана цикла 549,89 мс.
Медианы по 30 шагам приведены отдельно. Проверки файлов входят в стек.

| Команда | Сбор стека, мс | Вызовы checkcache | В них, мс |
|---|---:|---:|---:|
| waitForSelector | 14,87 | 120 | 9,20 |
| evaluateExpression | 21,99 | 210 | 15,90 |

Сопоставлены проекции 4988 событий, включая 1582 утверждения на
каждую из шести серий. Совпали ID, порядок, операции, привязки к
исходнику, цели шагов после перехода, ожидаемые значения, успешные
наблюдения, отпечатки и исходы. Порт, метки времени и тексты ошибок
не сравнивались побайтно. В каждой серии 48 сценариев с ID запуска
`source`. Проверены `unit/updated`, `unit/preview.0` … `unit/preview.29`,
нажатие s34, видимый `unit/saved` на s35 и `unit/persisted` по отдельному
свежему GET. По два `wrong-ui` падают именно на s35 без GET, по два
`neighbor` проходят UI и обнаруживают неверную запись по GET. Сохранены
проверки доверенного ввода, клика и отправки формы, единственного POST,
всего тела и запрета кэша при чтении.

[commands.py](commands.py) дополнительно сравнивает последовательность
методов с шагами формы. Одновременная замена названия метода в Python
и Node проходит проверку соответствия двух журналов. Новый контроль
отклонил все пять таких изменений в каждой из шести серий по 1680
шагов. Подменялись ввод, клик вызовом `fetch`, последнее ожидание
предпросмотра, чтение его отпечатка и ожидание видимого сохранения
вызовом `fetch`. Это проверка копий журналов для данной формы и версии
драйвера. Она не устанавливает подлинность содержимого произвольного
скрипта или немодифицированность всей системы. Сохранены прежние
контроли из 13, 7 и 4 дефектов доказательств и пяти дефектов трассы.
Для журнала чтений дополнительно отклонены пропуск цели, замена
обработчика, повтор первой цели вместо последней, старая метка и
логическое значение вместо счётчика.

## Воспроизведение

Все пути относительно корня рабочей копии. Использовать новый пустой
каталог вывода. Игнорируемые данные лежат в `outputs/nd-lab33`,
в том числе `matrix.log`, `stack.log`, `native.log`, `tails.log`,
`commands.log`, `<серия>/python.json` и `driver.json`. Для полных
серий также `cycles.jsonl` и `source/run.jsonl`. Лабораторные версии
записывают `reads.json`, два запуска наблюдателя сохраняют `spans.json`.
Длительные команды запускались последовательно под общей блокировкой,
обратного обращения к внешнему стенду нет.

```powershell
$ErrorActionPreference='Stop'
$env:PYTHONUTF8='1'
$env:NO_PROXY='127.0.0.1,localhost'
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-27/ND-LAB-33'
$z="$PWD/outputs/nd-lab33"
New-Item -ItemType Directory -Path "outputs/nd-lab33/tmp" | Out-Null
git show 7f9ab7a:src/testence/engine/rendered_text.py | Set-Content -Encoding utf8NoBOM "outputs/nd-lab33/base.py"
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
function Invoke-SerialLab([scriptblock]$body) {
    $path='D:/Projects/testence-s873/outputs/s8155-20261221/serial-lab.lock'
    $until=(Get-Date).AddMinutes(100)
    while($true){
        try {
            $lock=[IO.File]::Open($path,'OpenOrCreate','ReadWrite','None')
            break
        } catch [IO.IOException] {
            if ((Get-Date) -ge $until) {throw}
            Start-Sleep -Seconds 4
        }
    }
    try { & $body } finally { $lock.Dispose() }
}
Invoke-SerialLab {
uv run --no-sync python -B "docs/audits/2026-12-27/ND-LAB-32/compare.py" "$z" 2 0 0 *> "$z/control.log"
Get-Content "$z/control.log" -Tail 6
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/pairs.py" "$z" ab0 ab 0 2 read *> "$z/ab0.log"
Get-Content "$z/ab0.log" -Tail 10
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/pairs.py" "$z" saveAB0Wire ab 0 2 save *> "$z/saveAB0Wire.log"
Get-Content "$z/saveAB0Wire.log" -Tail 10
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync python -B "$d/pairs.py" "$z" aa1 aa 1 2 read *> "$z/aa1.log"
Get-Content "$z/aa1.log" -Tail 10
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync python -B "$d/pairs.py" "$z" aa0 aa 0 2 read *> "$z/aa0.log"
Get-Content "$z/aa0.log" -Tail 10
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync python -B "$d/pairs.py" "$z" ab1 ab 1 2 read *> "$z/ab1.log"
Get-Content "$z/ab1.log" -Tail 10
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync python -B "$d/intervals.py" "$z/ab0" "$z/saveAB0Wire" "$z/aa1" "$z/aa0" "$z/ab1" *> "$z/pilot.log"
Get-Content "$z/pilot.log" -Tail 10
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/pairs.py" "$z" saveAB1Wire ab 1 2 save *> "$z/saveAB1Wire.log"
Get-Content "$z/saveAB1Wire.log" -Tail 10
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync python -B "$d/pairs.py" "$z" saveAA1Wire aa 1 2 save *> "$z/saveAA1Wire.log"
Get-Content "$z/saveAA1Wire.log" -Tail 10
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync python -B "$d/pairs.py" "$z" saveAA0Wire aa 0 2 save *> "$z/saveAA0Wire.log"
Get-Content "$z/saveAA0Wire.log" -Tail 10
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync python -B "$d/intervals.py" "$z/ab0" "$z/saveAB0Wire" "$z/aa1" "$z/aa0" "$z/ab1" "$z/saveAB1Wire" "$z/saveAA1Wire" "$z/saveAA0Wire" *> "$z/matrix.log"
Get-Content "$z/matrix.log" -Tail 10
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/stack_cost.py" "$z" --capture *> "$z/stack.log"
Get-Content "$z/stack.log" -Tail 16
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/native.py" "$z" --capture *> "$z/native.log"
Get-Content "$z/native.log" -Tail 16
if($LASTEXITCODE){exit $LASTEXITCODE}
}
uv run --no-sync python -B "$d/tails.py" "$z/saveAB0Wire" "$z/saveAB1Wire" "$z/saveAA0Wire" "$z/saveAA1Wire" "$z/stackWire" "$z/nativeWire" *> "$z/tails.log"
Get-Content "$z/tails.log"
if($LASTEXITCODE){exit $LASTEXITCODE}
Invoke-SerialLab {
uv run --no-sync python -B "$d/commands.py" "$z/saveAB0Wire" "$z/saveAB1Wire" "$z/saveAA0Wire" "$z/saveAA1Wire" "$z/stackWire" "$z/nativeWire" *> "$z/commands.log"
Get-Content "$z/commands.log"
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync pytest -q tests/test_rendered_slots.py tests/test_playwright_wait.py -p no:cacheprovider --basetemp="$z/slots" --tb=short *> "$z/slots.log"
Get-Content "$z/slots.log" -Tail 10
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
$dirs='src','tests','bench','scripts','examples','docs/audits/2026-12-27/ND-LAB-33'
uv run --no-sync ruff format --check @dirs
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync ruff check @dirs
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync mypy src scripts
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync pytest -q tests/test_documentation.py -p no:cacheprovider --basetemp=outputs/nd-lab33/tmp/docs --tb=short *> outputs/nd-lab33/docs.log
Get-Content "$z/docs.log" -Tail 8
if($LASTEXITCODE){exit $LASTEXITCODE}
}
```

## Проверки и продолжение

`slots.log` — 30 тестов прошли за 12,86 с, включая отказ для скрытого
слота, перестановки фрагментов, неоднозначной цели и проверку параметров
штатного ожидания. Журнал отрицательного контроля `unit/saved` —
`outputs/nd-lab33/slots/test_text_in_a_hidden_default_0/r-20261227-001917-fc6034/run.jsonl`.
В `docs.log` 14 тестов прошли за 0,68 с. Ruff проверил 442 файла,
mypy — 141. Исходники, примеры и пакет тестов не менялись.
Полный pytest и примеры здесь повторно не запускались. Последние
полные результаты в [ND-LAB-32](../ND-LAB-32/README.md) относятся
к `6a3a284`, 3097 и 5 прошли соответственно, 4 и 1 пропущены.
Прежнее ограничение предварительного отбора для `SavedPending` остаётся.

**Следующий опыт.** На одной и той же цели сравнить штатное
`Page.evaluate` для прямого отпечатка и имеющийся изолированный
`outcome_snapshot.fingerprint`. Сначала проверить все семь полей после
замены элемента, смены документа и удаления, первый из дубликатов,
вложенный Shadow DOM и искажение основной страницей результата
`querySelector`. При расхождениях сравнить с независимо заданным DOM.
На 2 и 100 строках измерить стеки и оба направления полных пар.
Сохранять отдельное свежее чтение после каждого успешного шага.
Зафиксировать ожидаемый метод каждого варианта до начала серии.
Первый контроль на текущем журнале после установки переменных выше

```powershell
Invoke-SerialLab {
    uv run --no-sync python -B "$d/native.py" "$z"
    if($LASTEXITCODE){exit $LASTEXITCODE}
    uv run --no-sync python -B "$d/commands.py" "$z/nativeWire"
}
```
