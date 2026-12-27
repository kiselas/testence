# ND-LAB-35 · Поиск по ID и сверка параметров Playwright

27 декабря 2026 года, `codex/nextdish-observation-lab`, база `dfb658a`.
Windows 11 build 26300, CPython 3.13.11, Playwright 1.62.0, один воркер,
Chromium headless, локальная синтетическая форма на 127.0.0.1.
Продолжение [ND-LAB-34](../ND-LAB-34/README.md).
Соседняя S8-400 (`a899175`) изучает остаток времени при чтении архивов.
Здесь проверяется цена одного браузерного чтения и соответствие команд
действиям синтетического сценария.

**Решение.** Не добавлять в движок специальный путь по ID. Проверка
режима документа и синтаксиса селектора вместе с `getElementById`
заняла немного больше времени в Chromium. В полном цикле на большой
форме сумма уменьшилась на 1,61%, но вариант быстрее только в половине
пар и на короткой форме проиграл 30 пар из 40. В расчёте нет отбора
по числу команд или длительности. Изменения только в лаборатории.

## Проверка выбора и время в браузере

[lookup.py](lookup.py) сравнивает штатный `querySelector` со специальным
путём для `#id` без экранирования на документах `CSS1Compat`. Оба
используют методы прототипа на текущем корне, сохраняют `matches`
и повторяют обход теневых деревьев на каждом новом чтении.
В `BackCompat` на `#item` сначала найден элемент `ITEM`, хотя
`getElementById("item")` указывает на следующий элемент. Поэтому
на таком документе оставлен поиск CSS. Все 52 проверки прошли.
Проверены регистр, дубликаты, замена, отсутствие, два уровня открытых
теневых корней, переопределение методов экземпляра, смена документа,
а также составные и атрибутные селекторы.

На готовой форме после ввода сравнивались блоки из 30 отдельных
вызовов `element_fingerprint`. Для каждого известны все семь полей.
Из 20 пар в A/B вариант быстрее в 10 на двух строках и в 9 на ста.
Парные медианы B−A равны −0,037 и +4,426 мс. В A/A с двумя экземплярами
исходного пути −1,416 и −7,651 мс. Блоки A/A выполнялись раньше A/B.

[browser_cost.py](browser_cost.py) исключает передачу запросов и ответов
из измеряемого интервала. Два вызова `performance.now` охватывают
64 обхода по 30 целей с построением полных отпечатков. Все 1920
результатов проверяются в том же вызове сразу после остановки таймера.
Делим время блока на 64. Возвращаем только количество и время.
Это оценка на готовой странице, не доказательство сохранения.
Каждая пара читается после доверенного ввода, по 20 пар в каждом
из двух порядков назначения. В мс на 30 отпечатков

| Строк | Режим | Медиана A | Медиана B | Медиана B−A в парах | B быстрее из 40 |
|---|---|---:|---:|---:|---:|
| 2 | A/A | 0,0516 | 0,0500 | −0,0016 | 21 |
| 2 | A/B | 0,0453 | 0,0555 | +0,0125 | 7 |
| 100 | A/A | 0,0414 | 0,0430 | +0,0023 | 18 |
| 100 | A/B | 0,0398 | 0,0555 | +0,0133 | 10 |

## Полный цикл

Восемь отдельных запусков с четырьмя блоками прогрева, 20 измеренными
парами и четырьмя отрицательными контролями в каждом. Вторая серия
для каждой комбинации размера и режима меняет назначение вариантов
на обратное. В каждом сценарии идут переход, ввод, результат ввода,
30 проверок предпросмотра, клик, отправка, видимое подтверждение,
независимое чтение. Каждое чтение страницы свежее. «30 команд»
охватывают от начала сбора стека до входа ответа в `Connection.dispatch`
у команд получения отпечатков s4…s33. «30 шагов» включают ожидания
текста, отпечатки и запись доказательств. Время в мс. Последние
два столбца показывают относительное изменение суммы B к A.

| Строк | Показатель | A | B | Медиана B−A | B быстрее из 40 | A/B | A/A |
|---|---|---:|---:|---:|---:|---:|---:|
| 2 | 30 команд | 77,27 | 79,68 | +3,85 | 14 | +3,80% | +16,08% |
| 2 | 30 шагов | 292,23 | 295,49 | +11,56 | 15 | −0,85% | +12,46% |
| 2 | Цикл | 518,76 | 539,13 | +19,60 | 10 | +10,61% | +11,75% |
| 100 | 30 команд | 82,19 | 84,13 | −0,18 | 22 | −0,52% | +1,50% |
| 100 | 30 шагов | 342,27 | 340,72 | −1,61 | 21 | −0,98% | +2,55% |
| 100 | Цикл | 923,20 | 931,23 | −3,03 | 20 | −1,61% | +0,31% |

На двух строках из +2289,60 мс суммы циклов на переходы приходится
+774,85 мс, на клики +1193,67 мс. Они не читают отпечатки по ID.
На 100 строках из −693,10 мс суммы −230,03 мс приходится на переходы
и −169,50 мс на клики. Медиана и p95 времени цикла на ста строках
у A составили 923,20 и 1726,09 мс, у B — 931,23 и 1695,30 мс.
Разницу нельзя целиком приписать методу поиска.

## Что стало проверяемым

[witness.py](witness.py) до отправки сохраняет в памяти параметры
команд только синтетического прогона и по окончании сопоставляет
их с независимо построенными значениями. Сохраняются на диске только
ID проверенных команд, шаг и случай в `validated.json`. Порядок,
идентичность методов обеих трасс, границы и время проверяются повторно
в [matrix.py](matrix.py). Всего 26 745 команд в 13 056 шагах s2…s35.
Переход s1 проверяется на уровне метода в отчёте ND-LAB-34.

- Проверяются точный локатор и значение ввода s2, локатор кнопки
  s34, флаги `force` и `strict`, способ чтения обоих отпечатков.
- На каждом опросе сравниваются полный селектор со строкой ожидания,
  фильтр точного текста, видимость и строгий режим. Проверены
  выражение и аргумент каждого прямого чтения, включая ID цели.
- 12 подмен параметров на копиях отклонены в каждом запуске. Среди
  них подмена чтения вызовом `fetch` при том же `evaluateExpression`,
  замена цели последнего отпечатка на первую, режим `trial` у клика,
  число вместо флага и замена видимости на присутствие в DOM.
  Строка `fetch` никогда не исполняется. Ещё пять изменений списка ID
  отклонены при сверке, включая пропуск, повтор, перестановку,
  чужой случай и неверный тип. Это контроль аргументов данного
  сценария в Python. Он не устанавливает подлинность драйвера.
- Сохранены проверки ND-LAB-22, 25, 26, 30 и 34. На каждом размере
  совпали проекции 4988 событий всех четырёх серий, включая 1582
  утверждения, их ID, операции, привязки, источники, ожидаемые значения,
  отпечатки и успешные результаты. Изменяющиеся времена, порты и тексты
  исключений не сравниваются побайтно. Проверены `unit/updated`,
  `unit/preview.0` … `unit/preview.29`, `unit/saved`, `unit/persisted`,
  доверенные ввод, клик и отправка, единственный POST всех полей.
  Два `wrong-ui` в каждой серии завершаются на s35 без GET, два
  `neighbor` обнаруживаются одним свежим GET после успеха UI.

Первоначальный запуск `ab2-0Wire` вне `matrix` в `ab-2-0.log`
завершился `KeyError: 11` в проверке s2. Наблюдатель не записал
параметры `evalOnSelectorAll` после ввода. Проверки интерфейса
к этому моменту прошли, подтвердить параметры постфактум нельзя.
Добавлена проверка отдельного чтения поля и `getAttribute` у кнопки
и описания ошибки. В матрицу вошли только восемь полных запусков
с этим наблюдателем, каждый в новом каталоге.

## Следующая гипотеза

В `matrix.log` для 100 строк 46 из 160 шагов s35 длились от 300 мс.
На них медиана шага 871,16 мс. По CDP от конца отправки POST до
начала заголовков прошло 865,88 мс, по часам сервера от чтения строки
запроса до выхода из обработчика 0,61 мс. От начала клика до чтения
строки запроса 921,52 мс. На двух строках только 2 из 160 шагов s35
столь длинные, на них медиана ожидания заголовков 23,46 мс.
Интервалы пересекаются. Как и в [ND-LAB-31](../ND-LAB-31/README.md),
эти данные не отделяют задержку до приёма соединения от ожидания
первых байтов и планирования потока.

Проверить вклад создания соединения в лаборатории. Сопоставить время
`accept`, запуска обработчика и чтения строки с `connectionReused`,
`sendEnd` и `receiveHeadersStart`. На том же контролируемом обработчике
с корректным `Content-Length` сравнить HTTP/1.0 и HTTP/1.1. Сохранить
единственный POST, весь ввод, отдельный клиент GET, негативные случаи,
балансировку и полный цикл. Не менять протокол внешних стендов.
Первый контроль для следующего опыта после установки переменных ниже

```powershell
Invoke-SerialLab {
    uv run --no-sync python -B "$d/matrix.py" "$z/matrix"
}
```

## Проверки и воспроизведение

`focus.log` — 138 прошли за 14,60 с. Журнал `unit/saved` в
`outputs/nd-lab35/focus/test_shadow_host_order_in_stor0/r-20261227-011353-10fb03/run.jsonl`.
Ruff проверил 439 файлов, mypy — 141. Исходники и тесты не менялись,
полный набор и примеры в этой итерации не запускались. Последние
полные результаты на `1b46e41` в [ND-LAB-34](../ND-LAB-34/README.md).

Использовать пустой каталог вывода. Данные в `outputs/nd-lab35`,
итоги `lookup.log`, `inside.log`, `matrix.log`. В каждой папке
`matrix/<режим><размер>-<направление>Wire` хранятся `source/run.jsonl`
с ID запуска `source`, `cycles.jsonl`, `python.json`, `driver.json`,
`spans.json` и `validated.json`.

```powershell
$ErrorActionPreference='Stop'
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$env:NO_PROXY='127.0.0.1,localhost'
$d='docs/audits/2026-12-27/ND-LAB-35'
$z="$PWD/outputs/nd-lab35"
New-Item -ItemType Directory -Path "$z/tmp","$z/matrix" | Out-Null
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
uv run --no-sync python -B "$d/lookup.py"  *> "$z/lookup.log"
Get-Content "$z/lookup.log" -Tail 10
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/witness.py" "$z/matrix" ab 2 0 *> "$z/matrix-ab-2-0.log"
Get-Content "$z/matrix-ab-2-0.log" -Tail 10
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/witness.py" "$z/matrix" aa 2 1 *> "$z/matrix-aa-2-1.log"
Get-Content "$z/matrix-aa-2-1.log" -Tail 10
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync python -B "$d/witness.py" "$z/matrix" aa 100 0 *> "$z/matrix-aa-100-0.log"
Get-Content "$z/matrix-aa-100-0.log" -Tail 10
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync python -B "$d/witness.py" "$z/matrix" ab 100 1 *> "$z/matrix-ab-100-1.log"
Get-Content "$z/matrix-ab-100-1.log" -Tail 10
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync python -B "$d/witness.py" "$z/matrix" ab 100 0 *> "$z/matrix-ab-100-0.log"
Get-Content "$z/matrix-ab-100-0.log" -Tail 10
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync python -B "$d/witness.py" "$z/matrix" aa 100 1 *> "$z/matrix-aa-100-1.log"
Get-Content "$z/matrix-aa-100-1.log" -Tail 10
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync python -B "$d/witness.py" "$z/matrix" aa 2 0 *> "$z/matrix-aa-2-0.log"
Get-Content "$z/matrix-aa-2-0.log" -Tail 10
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync python -B "$d/witness.py" "$z/matrix" ab 2 1 *> "$z/matrix-ab-2-1.log"
Get-Content "$z/matrix-ab-2-1.log" -Tail 10
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/browser_cost.py"  *> "$z/inside.log"
Get-Content "$z/inside.log" -Tail 10
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync python -B "$d/matrix.py" "$z/matrix" *> "$z/matrix.log"
Get-Content "$z/matrix.log" -Tail 10
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
uv run --no-sync pytest -q tests/test_fingerprint_reuse.py tests/test_fingerprint_roles.py tests/test_playwright_wait.py -p no:cacheprovider --basetemp="$z/focus" --tb=short *> "$z/focus.log"
Get-Content "$z/focus.log" -Tail 6
if($LASTEXITCODE){exit $LASTEXITCODE}
$dirs='src','tests','bench','scripts','examples','docs/audits/2026-12-27/ND-LAB-35'
uv run --no-sync ruff format --check @dirs
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync ruff check @dirs
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync mypy src scripts
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync pytest -q tests/test_documentation.py -p no:cacheprovider --basetemp=outputs/nd-lab35/tmp/docs --tb=short *> outputs/nd-lab35/docs.log
if($LASTEXITCODE){exit $LASTEXITCODE}
}
```
