# ND-LAB-37 · Размер HTML и задержка после отправки формы

27 декабря 2026 года, `codex/nextdish-observation-lab`, база `5f1d6f1`.
Windows 11 build 26300, CPython 3.13.11, Playwright 1.62.0, один воркер,
локальный Chromium headless и HTTP/1.0 на 127.0.0.1. В соседней S8-402
(`79273aa`) изучается чтение заголовка по роли. Здесь продолжаем
[ND-LAB-36](../ND-LAB-36/README.md) с контролем тела документа.

## Условия

В [document.py](document.py) обе страницы содержат два fieldset,
одинаковые скрипты и 30 блоков предварительного просмотра. В A сервер
отдаёт исходные 2305 байт. В B после скрипта добавлен комментарий из
56 024 байт, включая ограничители. Получается 58 329 байт, как у формы
со ста строками. Комментарий добавляет узел, число элементов формы,
обработчики и JSON запроса на сохранение те же. Хеш и длина относятся
к байтам, переданным обработчиком для ответа. Хеширование входит во
время перехода, сетевой дамп не записывается.

[Сервер](../ND-LAB-36/transport.py) теперь допускает преобразование
документа перед ответом. HTTP/1.1 действует лишь в режимах `pair` и
`close` из прошлого опыта. В `html` и `base` соединение закрывается
после каждого ответа. В `base` запускаем исходную страницу со ста
строками без изменений с обеих сторон. Эта серия проверяет, воспроизводятся
ли задержки на той же машине. Сравнение `base` с `html` не является парным.

В каждом режиме два назначения A и B по сторонам пары, по четыре
разогрева, 20 измеренных пар и четыре намеренных дефекта на серию.
Время `goto` относится к s1, `wait` — от конца отправки POST до
начала приёма заголовков ответа по часам Chromium, `cycle` — от
начала работы с клиентом перед открытием страницы до результата
отдельного чтения. Порог длинного ожидания `wait ≥ 300 мс` тот же,
что в ND-LAB-36. Все измеренные пары включены.

## Прерванный запуск

Первый каталог `outputs/nd-lab37/html` оставлен отдельно. Серия
`aa2-0Wire` создала 48 записей, каталог создан в 04:31:29, последнее
изменение в 04:51:42. Вторая началась в 04:51:43. В 12:03:40
в `html-1.log` зафиксирован `BrowserType.launch: Timeout 180000ms exceeded`,
`aa2-1Wire/cycles.jsonl` пуст. Причина разрыва по часам неизвестна.
После завершения процесса для сравнения запущена целиком новая
матрица в `fresh`. Первая серия не смешана с ней, отдельные действия
не повторялись, тайм-ауты не менялись.

## Результаты

По 40 наблюдений на строку. В ячейках времени — медиана и p95 в мс.
Длинные ожидания подсчитаны по POST, без времени отрисовки ответа.

| Страница | goto | wait | cycle | Сумма cycle, с | Длинные POST |
|---|---:|---:|---:|---:|---:|
| 2, исходная A | 60,94 / 76,37 | 20,50 / 28,55 | 515,85 / 571,34 | 18,474 | 0 |
| 2, комментарий B | 58,42 / 76,38 | 18,68 / 30,45 | 501,11 / 594,30 | 18,649 | 0 |
| 100, контроль A | 142,37 / 295,51 | 38,71 / 1094,78 | 914,44 / 1995,73 | 43,154 | 12 |
| 100, контроль B | 163,56 / 398,47 | 68,59 / 1061,03 | 873,03 / 1859,38 | 41,347 | 8 |

Для `html` медиана парных разностей B−A равна +2,85 мс на переходе,
+0,007 мс в ожидании заголовков и +3,08 мс в полном цикле. B быстрее
в 17 из 40 циклов. Суммарная разница +175,52 мс (+0,95%). Раздельно
по назначениям +1,35% и +0,69%. Сводка в `html-1.log` группирует
по стороне пары (`arm`), поэтому знак второй разницы там обратный.
В [compare.py](compare.py) используется фактический `variant`,
который сверяется с порядком и хешем документа. Разница сумм у
одинаковых больших страниц достигает 4,19%. Малый эффект по двум
строкам нельзя уверенно отделить от разброса.

На той же длине документа, что у ста строк, ожидание POST у двух
строк достигло максимум 50,00 мс. В контрольных сериях со ста
строками было по 10 длинных ожиданий, максимум 1761,62 мс. Для
длинных случаев в A и B медианы `pending` составили 685,20 и
763,14 мс. Это оценка времени до чтения строки запроса после
отправки и входа сервера в обработчик. Максимальная полуширина
допустимого сдвига часов 3,98 мс. Медианы времени от строки запроса
до конца обработки POST — 0,75 и 0,70 мс.

**Решение.** Объём HTML отдельно не воспроизвёл длинную паузу.
Данных для изменения ожиданий, сервера или движка Testence нет.
Содержание формы, число контролов, полезная нагрузка и время до
отправки различаются между `html` и `base`. Причина паузы открыта.

## Целостность

Сверены 13 334 команды s2…s35 с параметрами, порядок s1…s35,
проекции 4988 событий с 1582 утверждениями между двумя сериями
каждого размера. Сохранены `unit/updated`, `unit/preview.0` …
`unit/preview.29`, клик s34, `unit/saved` на s35 и `unit/persisted`
по отдельному GET без кэша. В каждой серии 48 сценариев с настоящими
событиями ввода, клика и отправки и ровно одним POST всех полей.
Два `wrong-ui` падают на s35 без GET и два `neighbor` на независимом
чтении. Это ожидаемые отказы.

Добавлена сверка `intent` перехода s1 с ID сценария, адресом loopback,
путём `/edit/` и единым портом в серии, а также порядка ответа
документа и начала POST по CDP. В каждой серии отдельно отклонены
`/read/` вместо `/edit/`, чужой сценарий, подставленная цель и
ответ после начала POST. В `html` также отклонены две подмены длины
и хеш настоящей большой формы совпадающей длины. Проверка ограничена
синтетическими журналами. CDP хранит ID вместо URL, порт отдельно
с браузером не сверяется. Это не гарантия обнаружения любых
посторонних запросов.

Повторно разобраны все десять серий ND-LAB-36 после изменения
общих скриптов. Проверены прежние три режима, сравнения и
отрицательные контроли. Профильная регрессия `focus.log` — 60 тестов
за 24,12 с. Проверки документации — 14 за 0,85 с. Ruff проверил
441 файл, mypy — 141. Изменены только материалы аудита. Полный набор и примеры
последний раз проверялись в [ND-LAB-34](../ND-LAB-34/README.md).

## Воспроизведение

Свежий каталог `outputs/nd-lab37`. Для повторения выбрать свободный
путь. Сводка `compare.log`, проверка предыдущего опыта `old-*.log`,
отдельные журналы `fresh/html-*.log` и `fresh/base-*.log`. Последний
браузерный запуск матрицы `fresh/base/aa100-1Wire`, ID `source`,
журнал `source/run.jsonl`. По каждой серии сохранены `cycles.jsonl`,
`server.json`, `network.json`, `python.json`, `driver.json`, `spans.json`
и `validated.json`. Для повторного разбора ND-LAB-36 нужны его локальные
артефакты. После прогонов добавлены проверки выбора режима измерителя
и сводка сумм по фактическому варианту.

```powershell
$ErrorActionPreference='Stop'
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-27/ND-LAB-37'
$z="$PWD/outputs/nd-lab37"
New-Item -ItemType Directory -Path "$z/tmp","$z/html" | Out-Null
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
$original=$env:NO_PROXY
$env:NO_PROXY='127.0.0.1,localhost'
# Команда первой попытки, без имитации разрыва по часам
Invoke-SerialLab {
foreach($r in 0,1) {
    uv run --no-sync python -B "$d/document.py" "$z" $r *> "$z/html-$r.log"
    Get-Content "$z/html-$r.log" -Tail 12
    if($LASTEXITCODE){exit $LASTEXITCODE}
}
}
Invoke-SerialLab {
New-Item -ItemType Directory -Path "$z/fresh/html","$z/fresh/base" | Out-Null
foreach($r in 0,1) {
    uv run --no-sync python -B "$d/document.py" "$z/fresh" $r *> "$z/fresh/html-$r.log"
    Get-Content "$z/fresh/html-$r.log" -Tail 6
    if($LASTEXITCODE){exit $LASTEXITCODE}
    uv run --no-sync python -B -c "import sys,pathlib; sys.path.insert(0,'$d'); import document; document.measure(pathlib.Path(sys.argv[1]),'base',100,$r)" "$z/fresh" *> "$z/fresh/base-$r.log"
    Get-Content "$z/fresh/base-$r.log" -Tail 6
    if($LASTEXITCODE){exit $LASTEXITCODE}
}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/compare.py" "$z/fresh" *> "$z/compare.log"
Get-Content "$z/compare.log" -Tail 6
if($LASTEXITCODE){exit $LASTEXITCODE}
foreach($mode in "pair","close","pad") {
    $sizes=if($mode -eq "pad") {2} else {2,100}
    uv run --no-sync python -B "$d/../ND-LAB-36/delays.py" "$z/../nd-lab36/$mode" @sizes *> "$z/old-$mode.log"
    if($LASTEXITCODE){Get-Content "$z/old-$mode.log" -Tail 8;exit $LASTEXITCODE}
    Select-String -Path "$z/old-$mode.log" -Pattern '^combined'
}
}
$env:NO_PROXY=$original
Invoke-SerialLab {
uv run --no-sync pytest -q tests/test_loopback.py tests/test_api_keepalive.py tests/test_api_request_evidence.py tests/test_playwright_wait.py -p no:cacheprovider --basetemp="$z/focus" --tb=short *> "$z/focus.log"
Get-Content "$z/focus.log" -Tail 6
if($LASTEXITCODE){exit $LASTEXITCODE}
$dirs='src','tests','bench','scripts','examples','docs/audits/2026-12-27/ND-LAB-36','docs/audits/2026-12-27/ND-LAB-37'
uv run --no-sync ruff format --check @dirs
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync ruff check @dirs
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync mypy src scripts
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync pytest -q tests/test_documentation.py -p no:cacheprovider --basetemp=outputs/nd-lab37/tmp/docs --tb=short *> outputs/nd-lab37/docs.log
if($LASTEXITCODE){exit $LASTEXITCODE}
}
```

## Следующая гипотеза

Между ответом документа и началом POST по CDP прошли по медиане
426–443 мс на двух строках и 698–703 мс на ста. Проверить, зависит
ли задержка от момента отправки при том же наборе полей. На локальной
двухстрочной форме с большим комментарием отдельно измерить сдвиг
отправки на 270 мс внутри синтетического обработчика после настоящего
submit. Сохранить все проверки, длину и значения JSON. Показать
полный цикл вместе с добавленным временем и отдельно интервал после
отправки. Искусственная пауза служит только диагностике. Команда
для контрольного разбора текущей матрицы

```powershell
Invoke-SerialLab {
    uv run --no-sync python -B "$d/compare.py" "$z/fresh"
}
```
