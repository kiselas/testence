# ND-LAB-25 · Где задерживается одиночное чтение

26–27 декабря 2026 года, `codex/nextdish-observation-lab`, база
`675cbeb`, исполняемый код `8c633f8`. Windows 11 build 26300,
CPython 3.13.11, Playwright 1.62, локальный Chromium headless, один
воркер. Только синтетическая страница на 127.0.0.1. Продолжение
[ND-LAB-24](../ND-LAB-24/README.md) и [ND-LAB-15](../ND-LAB-15/README.md).

## Задержка 463 мс

В `beat100Wire` у `ok-1-1-0` на `s32` (проверка `unit/preview.28`)
время между записью начала шага и подготовкой его завершения
составило 462,993 мс. Временная шкала в мс от конца записи начала шага.

| Наблюдение | Начало | Конец |
| --- | ---: | ---: |
| Python №1923, waitForSelector | 1,07 | 5,14 |
| Python №1924, evaluateExpression | 6,26 | 462,61 |
| Драйвер, CDP №4897 Runtime.callFunctionOn | 6,58 | 462,04 |
| Пробел между двумя срабатываниями таймера страницы | 6,77 | 461,77 |

Сама проверка текста успела завершиться до задержки. Долгим оказалось
следующее обращение за свежим отпечатком. Для простого CSS на главной
странице `Actions._fingerprint` обращается к `element_fingerprint`,
который вызывает `Page.evaluate` с `_DIRECT_FINGERPRINT`.
Максимальный промежуток между срабатываниями таймера Node на этом
шаге составил 16,17 мс, сборка мусора Python с шагом не пересекалась.
Суммарная неопределённость привязки часов страницы и Node к Python
по окнам вызовов около ±2,02 мс при стабильном ходе часов.
Событие пришлось на старую сторону таблицы ключей ND-LAB-24.

Измерение локализует паузу в интервале ожидания ответа CDP, одновременно
с которым приостановились вызовы таймера страницы. Оно не означает,
что JavaScript отпечатка работал на CPU 455 мс. Длительность включает
обмен с Chromium и планирование. Нет данных, отделяющих задержку потока
отрисовки от приостановки процесса или других работ Chromium.
Сокращать тайм-аут, повторять чтение при сбое, использовать старый
отпечаток или отключать сборку мусора оснований нет.

## Другие медленные шаги

По восьми обычным сериям с трассой, без двух калибровочных серий,
в 320 измеренных сценариях 11 200 шагов. Порог разбора 300 мс.
Насчитано 53 таких шага, из них 40 ожиданий сохранения, 9 вводов,
2 перехода, один клик и одно чтение предварительного просмотра.
Максимальное перекрытие со сборкой мусора Python в этой подгруппе
1,59 мс. Максимальная сумма времени до и после обработки команд
драйвером внутри транспорта Python 5,38 мс.

| Серия и случай | Шаг | Всего | Вне отправленных команд Python | Туда / обратно | Драйвер вне ожидания CDP | При незавершённых запросах CDP |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| beat100Wire, ok-1-1-0 | s32 | 462,99 | 2,57 | 0,39 / 0,63 | 0,81 | 458,58 |
| large, ok-0-9-0 | s34 | 528,36 | 1,82 | 0,24 / 0,72 | 1,44 | 524,14 |
| beat100Wire, ok-0-6-1 | s2 | 431,77 | 2,47 | 0,62 / 0,82 | 1,24 | 426,62 |
| beat100Wire, ok-1-6-0 | s1 | 527,23 | 0,76 | 0,20 / 0,40 | 496,36 | 29,51 |
| beat100Wire, ok-1-3-0 | s35 | 500,66 | 5,31 | 1,26 / 1,89 | 30,23 | 461,96 |
| short, ok-1-0-1 | s35 | 499,92 | 6,03 | 1,29 / 1,71 | 1,71 | 489,19 |

- В `large` №1713 при клике три `Input.dispatchMouseEvent` длились
  примерно 457, 469 и 472 мс. Их интервалы пересеклись. Суммирование
  завысило бы задержку. В `beat100Wire` №1152 на вводе 342,6 мс
  пришлись на `Input.insertText`. При этом максимальный разрыв таймера
  страницы внутри шага 47,5 мс. Долгая команда возможна и без длинной
  остановки таймера.
- При `goto` №2582 в `beat100Wire` команда `Page.navigate` вернулась
  за 29,51 мс. По Navigation Timing документ получен к 23,9 мс,
  `domContentLoadedEventEnd` пришёлся на 520,5 мс относительно начала
  навигации. Время драйвера без активного вызова CDP может включать
  ожидание событий браузера. Интерпретировать его как CPU Node нельзя.
- В `largeWire` 12 длинных `s35` совпали с ожиданием заголовков
  после отправки POST в Chromium от 304,75 до 802,89 мс.
  От появления строки запроса на сервере до выхода из `do_POST`
  прошло 0,37–0,90 мс. Это согласуется с [ND-LAB-23](../ND-LAB-23/README.md).
  В `beat100Wire` у `ok-1-3-0` на `s35` время до заголовков всего
  194,78 мс. Таймер страницы прервался на 459,1 мс. Пять запущенных
  в разных окнах ожидания `Runtime.callFunctionOn` завершились с 459,31
  до 462,44 мс от начала шага. POST, таймеры, ожидания текста и
  интервалы CDP перекрываются. Складывать их нельзя.
- В `tasks100Wire` разрывы таймера 505,3, 407,6 и 363,0 мс при
  сохранениях `ok-0-1-0`, `ok-0-7-1`, `ok-1-3-0` не сопровождались
  записями `longtask`. Ни в одном из 96 циклов `tasks2Wire` и
  `tasks100Wire` наблюдатель не получил такой записи до завершающего
  чтения. Отдельная проверка в `tasksPilotWire` зарегистрировала
  намеренно созданную задачу на 75 мс как 78 мс. Запись `longtask`
  зависит от вида работы и момента доставки. Нельзя исключить всю
  работу страницы на основании пустого списка. В серии с задержкой
  №1924 этого наблюдателя ещё не было.

## Как проверяли

[Сценарий](../ND-LAB-22/cycle.py) и порядок из
[ND-LAB-24](../ND-LAB-24/browser.py). В каждом новом процессе один
браузер, один размер (2 или 100 групп по семь полей), два варианта
таблицы маскирования в выровненном порядке. В каждом 48 циклов,
включая 4 прогрева, 40 измерений и 4 дефекта. Время цикла от создания
клиента перед навигацией до завершения независимой проверки.
Время запуска, последующей диагностики и закрытия клиента не входит.

`s1` открывает форму, `s2` заполняет поле «Единица продажи» в своей
строке. `unit/updated` на `s3` и `unit/preview.0`…`unit/preview.29`
на `s4`…`s33` проверяют результаты ввода. `s34` нажимает «Сохранить»,
`unit/saved` на `s35` требует точного нового текста. `unit/persisted`
проверяет всю карту после одного GET с `no-cache`. Проверяются
доверенные события ввода, клика и отправки и ровно один POST
со значениями из собственного ввода. `wrong-ui` останавливается
на `s35` без независимого чтения, `neighbor` обязан провалить
`persisted` при правильном сообщении на экране.

Во всех 11 сериях 528 циклов, 54 868 событий и 17 402 привязки.
[Сверка](../ND-LAB-22/review.py) проверила порядок, назначение
и фактическое содержимое, включая исходный файл и строку.
В каждой серии отклонены 13 изменений копий, в том числе подмена
UI на API, отсутствие клика и пропуск независимого чтения. Это
специальная проверка эксперимента. Запуски NextDish и аттестация
внешнего плана в неё не входят.

### Измерители и контроли

1. [capture.py](capture.py) фиксирует вход в `PipeTransport.send`,
   выход и вход в `Connection.dispatch`, границы `step.start` и
   `step.end`, интервалы `gc.callbacks`. Длительность шага здесь
   от выхода из записи начала до входа в запись конца.
2. [meter.cjs](meter.cjs) загружен только для локального драйвера.
   Сохраняет ID, методы и времена на границах JSON. Тела команд,
   ответы и URL в трассу не пишутся. В режиме `--wire` учитываются
   события единственного Fetch и его тайминги, а обработчик стенда
   фиксирует получение строки, вход и выход POST.
3. [phases.py](phases.py) сверяет все команды по ID и методу.
   Для смещения часов Node относительно Python берётся пересечение
   интервалов от `send − parse` до `dispatch − stringify`. Ширина
   общего интервала 0,1495–0,1985 мс в зависимости от запуска.
   Используется середина, оценка ошибки для одного направления
   равна половине ширины, умноженной на число вызовов. Передача
   включает сериализацию, доставку и планирование. Внутри шага
   проверена последовательность команд Python. Перекрывающиеся
   интервалы CDP объединяются, учитывается только их пересечение
   с обработкой команд драйвером. Даже оставшийся после истечения
   окна запрос может попасть в следующий интервал. Это наблюдение
   одновременности, без утверждения о причинности каждого запроса.
4. [beats.py](beats.py) добавляет в синтетическую страницу и в Node
   таймеры по 10 мс. Вместе с уже существующим чтением `window.audit`
   возвращаются отметки Navigation Timing, Fetch и таймера.
   Доверенные события сверяются прежним кодом. Часы страницы
   совмещаются по границам этого чтения. Дополнительных команд
   Playwright внутри действий нет. В `tasks*` добавлен наблюдатель
   длинных задач. Внешняя нагрузка и эти зонды могут влиять на ритм.
5. В первом прогреве `pilot` драйвер на заполнении остановлен на 70 мс,
   перед отправкой клика в Python добавлено 60 мс, показ сохранённого
   результата отложен на 150 мс. Получено соответственно 85,37 мс
   вне CDP в драйвере, 61,68 мс перед драйвером и 172,52 мс на `s35`.
   В `tasksPilotWire` добавлена только контрольная задача на вводе
   в первом прогреве. Обе серии исключены из анализа редких пауз.
   Пять дополнительных искажений пассивной трассы (потеря, подмена
   метода, сдвиг часов, повтор ID Python или CDP) отклонены.

По десяти трассам сопоставлены 34 180 команд Playwright и 87 320
запросов CDP, восстановлены 16 800 интервалов шагов. Полные циклы ниже
даны без отбрасывания выбросов, p95 inclusive по 40 измерениям.

| Серия | Группы | p50, мс | p95, мс | Сумма, мс |
| --- | ---: | ---: | ---: | ---: |
| direct2, без новых зондов | 2 | 342,65 | 380,66 | 13840,59 |
| short | 2 | 346,13 | 390,48 | 14370,01 |
| large | 100 | 580,86 | 1449,30 | 29962,17 |
| largeWire | 100 | 659,43 | 1157,59 | 30393,50 |
| shortWire | 2 | 336,61 | 372,84 | 13768,43 |
| beat2Wire | 2 | 346,28 | 398,41 | 14132,06 |
| beat100Wire | 100 | 612,03 | 1388,48 | 31637,37 |
| tasks100Wire | 100 | 584,82 | 1486,66 | 30608,40 |
| tasks2Wire | 2 | 350,52 | 391,61 | 14282,27 |

Серии снимают разные измерения и запускались последовательно.
Разница между их суммами не оценивает выигрыш от правки фреймворка.


## Воспроизведение

Для повтора выбрать новый каталог результатов. При занятой машине
повторяется только захват эксклюзивного дескриптора. В `pilot`,
`short` и `large` сетевой зонд ещё не добавлялся. В итоговых скриптах
он выключен без `--wire`. Журналы прошлых запусков читаются с теми же
границами. Измерители зависят от внутреннего протокола Playwright 1.62.
Не использовать для внешних страниц.

```powershell
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$env:NO_PROXY='127.0.0.1,localhost'
$d='docs/audits/2026-12-26/ND-LAB-25'
$z="$PWD/outputs/nd-lab25"
New-Item -ItemType Directory -Path "$z/tmp" | Out-Null
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
git show 87ff79b:src/testence/evidence/sanitize.py | Set-Content -Encoding utf8NoBOM "$z/old_sanitize.py"
git hash-object --path=src/testence/evidence/sanitize.py "$z/old_sanitize.py"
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
uv run --no-sync python -B "$d/../ND-LAB-24/browser.py" "$z" direct 2 *> "$z/direct2.log"
Get-Content "$z/direct2.log" -Tail 10
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/capture.py" "$z" pilot 2 --control *> "$z/pilot.log"
Get-Content "$z/pilot.log" -Tail 8
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/capture.py" "$z" short 2 *> "$z/short.log"
Get-Content "$z/short.log" -Tail 8
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync python -B "$d/capture.py" "$z" large 100 *> "$z/large.log"
Get-Content "$z/large.log" -Tail 8
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/capture.py" "$z" largeWire 100 --wire *> "$z/largeWire.log"
Get-Content "$z/largeWire.log" -Tail 8
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync python -B "$d/capture.py" "$z" shortWire 2 --wire *> "$z/shortWire.log"
Get-Content "$z/shortWire.log" -Tail 8
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
foreach($n in (2,100)){
    uv run --no-sync python -B "$d/beats.py" "$z" "beat${n}Wire" $n *> "$z/beat${n}Wire.log"
    Get-Content "$z/beat${n}Wire.log" -Tail 6
    if($LASTEXITCODE){exit $LASTEXITCODE}
}
}
Invoke-SerialLab {
foreach($n in (100,2)){
    uv run --no-sync python -B "$d/beats.py" "$z" "tasks${n}Wire" $n *> "$z/tasks${n}Wire.log"
    Get-Content "$z/tasks${n}Wire.log" -Tail 6
    if($LASTEXITCODE){exit $LASTEXITCODE}
}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/beats.py" "$z" tasksPilotWire 2 *> "$z/tasksPilotWire.log"
Get-Content "$z/tasksPilotWire.log" -Tail 9
if($LASTEXITCODE){exit $LASTEXITCODE}
}
uv run --no-sync python -B "$d/phases.py" "$z" pilot short large largeWire shortWire beat2Wire beat100Wire tasks100Wire tasks2Wire tasksPilotWire *> "$z/phases.log"
Select-String -Path "$z/phases.log" -Pattern "offset width|trace mutations" | ForEach-Object {$_.Line}
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync python -B "$d/aggregate.py" "$z" *> "$z/aggregate.log"
if($LASTEXITCODE){exit $LASTEXITCODE}
$dirs='src','tests','bench','scripts','examples','docs/audits/2026-12-26/ND-LAB-25'
uv run --no-sync ruff format --check @dirs
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync ruff check @dirs
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync mypy src scripts
uv run --no-sync pytest -q tests/test_documentation.py -p no:cacheprovider --basetemp=outputs/nd-lab25/tmp/docs --tb=short *> outputs/nd-lab25/docs.log
```

Сверенный blob старой таблицы `fbd8b6b6a2ff7e135b71cafceb975ec586eed743`.
Артефакты лежат в `outputs/nd-lab25/<серия>/`. Во всех сериях есть
`source/run.jsonl` и `cycles.jsonl`. Для трасс также `python.json`,
`driver.json` и `phases.jsonl`. Для таймеров `page.json`.
Сводка и точные номера команд [aggregate.py](aggregate.py) находятся
в `aggregate.log`, поэтапный разбор в `phases.log`. Последний run ID
`source` в `tasksPilotWire/source/run.jsonl`. Незапланированных ошибок
сценария не было. Исполняемый код и тесты не менялись, полная
регрессия данной версии приведена в [ND-LAB-24](../ND-LAB-24/README.md).


Ruff проверил формат 438 файлов и не нашёл нарушений, mypy прошёл
на 141 файле. 14 тестов документации прошли за 0,48 с (`docs.log`).

## Следующая гипотеза

В восьми обычных трассах у всех 9600 предварительных просмотров
последняя команда — `evaluateExpression`. Медиана времени этой
команды по сериям 0,977–1,225 мс. В среднем на 30 отпечатков за
цикл тратится 31,30–48,56 мс, включая редкие задержки. Стоит измерить,
выгодно ли уменьшить постоянную часть передаваемого скрипта
`_DIRECT_FINGERPRINT` для прямых простых CSS-локаторов. Отдельно
проверить полный цикл на 2 и 100 группах с обратным порядком.
Не хранить DOM-узлы или значения между шагами. Сравнить весь
отпечаток, поиск внутри открытых shadow roots, дубликаты, замену
узла, смену документа и удаление. Оставить проверки привязок,
доверенного действия и независимого чтения. Контроль в новом каталоге
с прежней блокировкой

```powershell
$z="$PWD/outputs/nd-lab26"
New-Item -ItemType Directory -Path "$z/tmp" | Out-Null
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$env:TESTENCE_DEBUG_PORT='0'
$env:NO_PROXY='127.0.0.1,localhost'
git show 87ff79b:src/testence/evidence/sanitize.py | Set-Content -Encoding utf8NoBOM "$z/old_sanitize.py"
Invoke-SerialLab {
    uv run --no-sync python -B "$d/capture.py" "$z" short 2 *> "$z/short.log"
}
```
