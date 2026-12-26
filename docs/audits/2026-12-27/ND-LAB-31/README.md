# ND-LAB-31 · Задачи Chromium и время обнаружения результата

27 декабря 2026 года, ветка `codex/nextdish-observation-lab`, база
`fe8bb0a`. Windows 11 build 26300, CPython 3.13.11, Playwright 1.62.0.
Один воркер, отдельный локальный Chromium на серию, синтетическая
форма без внешних запросов. Продолжение [ND-LAB-30](../ND-LAB-30/README.md).
В параллельной работе S8-386 (`2b22b39`) измеряются интервалы нативного
ожидания видимости. Здесь сохраняется штатное расписание ожиданий,
исследуется поток страницы и время между изменением результата
и возвратом точной проверки текста.

## Как отличить занятый поток от ожидания

- `tasksBaseWire` повторяет контроль с 1700 мс без команд Python до
  или после ввода. В 15 из 40 измеряемых циклов перерыв таймера страницы
  длительностью 309–486 мс начался через 1027–1050 мс после перехода.
  Все 15 целиком пришлись на время без команд. Наибольший разрыв
  таймера драйвера в эти моменты 16,73 мс.
- `slices.py` получает `Tracing.dataCollected` от отдельной сессии
  CDP. Запись включается непосредственно перед блоком из четырёх
  полных циклов, выгрузка идёт после блока. Время подготовки,
  передачи и анализа пакетов не входит в цикл. Нагрузка от самой
  трассировки остаётся. Сырые события остаются только в памяти.
  В `slices.json` оставлены счётчик, метки и завершённые интервалы
  от 5 мс на потоках с меткой страницы. У интервала есть ID процесса
  и потока, начало, длительность и процессорное время в микросекундах,
  отфильтрованные имена события и функции. URL, пути и содержимое
  страницы отсутствуют.
- `timing.py` связывает `performance.mark` с событием того же имени.
  Для каждого документа рассчитывает границы по навигации, вводу,
  клику, отправке, времени получения POST и чтению журнала. Проверяет
  пересечение всех 48 диапазонов с допуском в 1 мс на метку. Для
  разрыва таймера выбирает одну задачу с наибольшим перекрытием
  на том же потоке. Суммирование вложенных задач завысило бы время.
- В отдельной калибровке 90 мс занятого цикла дали 90,45 мс по часам
  и 85,06 мс процессорного времени потока. Дополнительная проверка
  в первом разогреве `tasksPilotWire` использует имеющийся в ND-LAB-25
  обработчик ввода с 75 мс занятого цикла.

### На короткой форме

В разогреве `tasksPilotWire` задача `PostTaskToMainThread` длилась
84,27 мс, из них 83,92 мс потока. Она перекрыла все 75 мс контроля.
Контроль зарегистрирован и в `PerformanceObserver`. Далее 40 циклов
дали десять разрывов таймера по 302–470 мс. Все десять совпали с
`ThreadControllerImpl::RunTask` с местом постановки `Shutdown`.
У каждой такой задачи процессорное время потока от 0,10 до 0,57 мс.
Разница между границами задачи и разрыва таймера не больше 0,31 мс.
Это долгое ожидание с малым расходом CPU. Отличить блокировку на
синхронизации от вытеснения потока по этим данным нельзя.

В `tasksShortWire` и следующей записи с трассировкой добавлено имя
исходного файла Chromium без пути. Из 40 измеряемых циклов три
показали разрыв дольше 300 мс. На каждом источник постановки задачи
`Shutdown` из `widget_base.cc`. Два дополнительных появления при
намеренной ошибке `wrong-ui` в таблицу не включены.

| Случай | Шаг | Весь шаг, мс | Задача в шаге, мс | CPU задачи, мс |
|---|---|---:|---:|---:|
| ok-0-2-0 | s25, preview.21 | 471,3 | 458,47 | 0,15 |
| ok-0-8-1 | s17, preview.13 | 493,9 | 487,01 | 1,63 |
| ok-1-2-1 | s35, saved | 453,5 | 409,11 | 0,81 |

В последнем случае от события клика до конца fetch прошло 23,3 мс,
до изменения DOM 429,6 мс. После изменения точная проверка вернулась
ещё через 33,1 мс с погрешностью 2,71 мс. Уменьшение интервала опроса
не устранит паузу в обработке уже полученного ответа.

## Изменение DOM и возврат из проверки

В синтетическом документе `MutationObserver` отмечает единственное
изменение `#result`. Метка читается вместе с журналом после цикла.
В Python записано время успешного возврата `PlaywrightCdpEngine.expect_text`
по этой цели. До неё по-прежнему проверяются уникальность, совпадение
текста и видимость. Отметка мутации показывает появление текста в DOM.
Она не доказывает момент отрисовки или корректность содержания.
Измеряется также время от возврата до `step.end`, включающее
последующее чтение отпечатка и привязку доказательства.

В таблице медиана и p95 в мс с включёнными концами выборки. В первой
числовой колонке по 20 циклов на вариант, далее по 40 на серию.
Время полного цикла включает переход, ввод, 30 чтений, клик, проверку
результата, отдельный GET и запись доказательств. В Base и Pilot
преднамеренная тишина 1700 мс, показан вариант до ввода. В остальных
показан вариант без паузы, у второго варианта добавлено 140 мс после
ввода. Указана максимальная погрешность привязки DOM к Python.

| Серия | Цикл | Клик → DOM | DOM → точная проверка | Погрешность, ±мс | Проверка → конец шага |
|---|---:|---:|---:|---:|---:|
| Base | 2254 / 2402 | — | — | — | — |
| Pilot | 2257 / 2355 | 26,6 / 40,9 | 5,2 / 11,3 | 4,12 | 4,0 / 5,3 |
| Short | 563 / 811 | 24,9 / 39,0 | 4,4 / 9,5 | 3,79 | 3,8 / 5,0 |
| Large | 903 / 1648 | 128,4 / 818,4 | 20,4 / 46,6 | 3,80 | 3,6 / 5,8 |
| LargeTrace | 892 / 1670 | 32,5 / 799,9 | 16,3 / 33,3 | 3,58 | 3,6 / 5,2 |

На 100 группах в Large без трассировки 12 из 40 шагов `s35` превысили
300 мс. В этой группе медиана от отправки до начала получения заголовков
574,11 мс, обработка на локальном сервере после получения строки запроса
0,63 мс. В LargeTrace с обратным порядком вариантов и трассировкой
соответственно 10 шагов, 700,06 и 0,66 мс. Нагрузка между процессами
различается. Разница медиан не оценивает выигрыш от включения трассировки.

В Large два соседних цикла показывают, почему полезно разделять
подтверждение и завершение шага. В `ok-0-7-0` таймер страницы замер
на 413 мс после успешной проверки, от возврата до конца шага прошло
416 мс. В `ok-0-7-1` от изменения до возврата прошло 502 мс, включая
480 мс паузы таймера. Источник конкретных пауз в этом запуске неизвестен.
В LargeTrace оба разрыва более 300 мс на `s35` совпали с `Shutdown`
из `widget_base.cc`. Длительности задач 524,48 и 373,38 мс,
процессорное время 2,62 и 0,35 мс соответственно.

**Вывод.** В трёх сериях с трассировкой все 15 разрывов таймера страницы
от 300 мс в измеряемых циклах пришлись на `Shutdown`. Имя файла получено
в двух последних сериях для пяти из них. Источник постановки задачи
не раскрывает причину её ожидания. Остаются и задержки без такого
разрыва, в частности ожидание заголовков HTTP. Оснований менять режим
Chromium, повторять действия или сокращать проверки нет. В продукт
изменения не вносились, ускорение не заявляется.

## Контроли и воспроизведение

Пять серий по 48 циклов, по четыре разогрева, 40 измеряемых и четыре
с намеренными ошибками. В каждом журнале 4988 событий и 1582 привязки.
Сохранены `unit/updated`, `unit/preview.0` … `unit/preview.29`,
доверенный ввод, клик `s34` и отправка, ровно один POST всех полей,
`unit/saved` на `s35` и `unit/persisted` с одним свежим GET после
успеха. `wrong-ui` прекращает сценарий на `saved`, `neighbor` отвергнут
по `persisted`. Повторно выполнены 13 + 7 + 4 подмены доказательств
из ND-LAB-30, включая вызов API вместо UI, пропуск последней проверки
и смену источника, пять повреждений журнала команд и три сдвига часов.
Проверки относятся к измерительному сценарию. В четырёх сериях с меткой
DOM дополнительно отвергнуты отсутствие мутации, дубликат и поздняя
метка. Для трёх трасс проверены подмена меток предыдущим блоком,
отсутствие всех блоков при наличии команд CDP и чужой поток.

Последний ID `source` внутри `tasksLargeTraceWire`. Артефакты остаются
в `outputs/nd-lab31`. Подкаталоги `tasks<серия>Wire` содержат
`source/run.jsonl`, `cycles.jsonl`, `python.json`, `driver.json`,
`page.json` и, кроме Base, `slices.json`. В `final.log` для каждой
группы указаны минимум, медиана, p95 и максимум для цикла, клик → DOM,
DOM → проверка, погрешности, проверка → конец шага, клик → конец fetch
и конец fetch → DOM. В `base.log`, `checks.log`, `checkreverse.log`
сверены команды, шаги и доказательства. `probe.log` содержит калибровку.

Запускать из корня ветки с новым каталогом вывода. Имя `tasksPilotWire`
включает контрольную задачу только в первом разогреве. В первоначальной
записи Pilot поле имени файла ещё отсутствовало. Анализ поддерживает
обе формы. Анализ `final.log` выполнен после добавления сверки с CDP.

```powershell
$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[Text.UTF8Encoding]::new()
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$env:NO_PROXY='127.0.0.1,localhost'
$d='docs/audits/2026-12-27/ND-LAB-31'
$z="$PWD/outputs/nd-lab31"
New-Item -ItemType Directory -Path "$z/tmp" | Out-Null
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
    $prior='docs/audits/2026-12-27/ND-LAB-30'
    uv run --no-sync python -B "$prior/shift.py" "$z" tasksBaseWire 2 30 quiet-before quiet-after *> "$z/tasksBaseWire.log"
    if($LASTEXITCODE){Get-Content "$z/tasksBaseWire.log" -Tail 10;exit $LASTEXITCODE}
    uv run --no-sync python -B "$prior/report_times.py" "$z/tasksBaseWire" *> "$z/base.log"
    if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
    uv run --no-sync python -B "$d/slices.py" probe *> "$z/probe.log"
    if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
    uv run --no-sync python -B "$d/slices.py" "$z" tasksPilotWire 2 trace quiet-after quiet-before *> "$z/tasksPilotWire.log"
    if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
    uv run --no-sync python -B "$d/timing.py" "$z/tasksPilotWire" *> "$z/pilot.log"
    if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
    uv run --no-sync python -B "$d/slices.py" "$z" tasksShortWire 2 trace free after *> "$z/tasksShortWire.log"
    if($LASTEXITCODE){exit $LASTEXITCODE}
    uv run --no-sync python -B "$d/slices.py" "$z" tasksLargeWire 100 plain free after *> "$z/tasksLargeWire.log"
    if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
    uv run --no-sync python -B "$d/timing.py" "$z/tasksPilotWire" "$z/tasksShortWire" "$z/tasksLargeWire" *> "$z/results.log"
    if($LASTEXITCODE){exit $LASTEXITCODE}
    uv run --no-sync python -B "docs/audits/2026-12-27/ND-LAB-30/report_times.py" "$z/tasksPilotWire" "$z/tasksShortWire" "$z/tasksLargeWire" *> "$z/checks.log"
    if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
    uv run --no-sync python -B "$d/slices.py" "$z" tasksLargeTraceWire 100 trace after free *> "$z/tasksLargeTraceWire.log"
    if($LASTEXITCODE){exit $LASTEXITCODE}
    uv run --no-sync python -B "$d/timing.py" "$z/tasksLargeTraceWire" *> "$z/reverse.log"
    if($LASTEXITCODE){exit $LASTEXITCODE}
    uv run --no-sync python -B "docs/audits/2026-12-27/ND-LAB-30/report_times.py" "$z/tasksLargeTraceWire" *> "$z/checkreverse.log"
    if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
    uv run --no-sync python -B "$d/timing.py" "$z/tasksPilotWire" "$z/tasksShortWire" "$z/tasksLargeWire" "$z/tasksLargeTraceWire" *> "$z/final.log"
    if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
    $dirs='src','tests','bench','scripts','examples','docs/audits/2026-12-27/ND-LAB-31'
    uv run --no-sync ruff format --check @dirs
    if($LASTEXITCODE){exit $LASTEXITCODE}
    uv run --no-sync ruff check @dirs
    if($LASTEXITCODE){exit $LASTEXITCODE}
    uv run --no-sync mypy src scripts
    if($LASTEXITCODE){exit $LASTEXITCODE}
    uv run --no-sync pytest -q tests/test_documentation.py -p no:cacheprovider --basetemp=outputs/nd-lab31/tmp/docs --tb=short *> outputs/nd-lab31/docs.log
    if($LASTEXITCODE){exit $LASTEXITCODE}
}
```

Ruff подтвердил формат 437 файлов, проверка правил прошла. mypy
прошёл по 141 файлу. В `docs.log` 14 тестов прошли за 0,71 с.
Изменены только материалы ND-LAB-31. Полный pytest и примеры после
[ND-LAB-29](../ND-LAB-29/README.md) не повторялись. Последние прогоны
продукта `r-20261226-222249-ee631d` и `r-20261226-225025-319bc7`.

## Следующая гипотеза

В `src/testence/engine/rendered_text.py` при точном сравнении
многосоставной подписи `painted` заново проверяет прозрачность общих
предков каждого фрагмента. Измерить число обращений к стилям и полный
цикл с одним и многими фрагментами, отдельно для двух и ста групп.
Проверить, выгодно ли повторно использовать результат только в пределах
одного синхронного запроса после первого фрагмента. Между чтениями
не переносить узлы, текст или стили. До измерения зафиксировать
регрессионные случаи для скрытого потомка, прозрачного предка, слота,
shadow root, дубликата, изменения видимости и смены документа. На одной
строке сохранить простой путь. Первое контрольное измерение под той же
блокировкой и с тем же `$d`

```powershell
$z="$PWD/outputs/nd-lab32"
New-Item -ItemType Directory -Path "$z/tmp" | Out-Null
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
Invoke-SerialLab {
    uv run --no-sync python -B "$d/slices.py" "$z" tasksSingleWire 2 plain free free *> "$z/single.log"
    if($LASTEXITCODE){exit $LASTEXITCODE}
    uv run --no-sync python -B "$d/timing.py" "$z/tasksSingleWire" *> "$z/timing.log"
    if($LASTEXITCODE){exit $LASTEXITCODE}
    uv run --no-sync python -B "docs/audits/2026-12-27/ND-LAB-30/report_times.py" "$z/tasksSingleWire" *> "$z/check.log"
}
```
