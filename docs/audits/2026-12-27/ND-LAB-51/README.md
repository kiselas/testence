# ND-LAB-51 · Как сборка Chromium влияет на первые клики воркера

27 декабря 2026 года, ветка `codex/nextdish-observation-lab`, база `14428e5`.
Windows 11 build 26300, CPython 3.13.11, Playwright 1.62.0, loopback.
В [ND-LAB-50](../ND-LAB-50/README.md) длинные проверки состояния кнопки
совпадали с паузами между кадрами. Сравниваем штатные варианты
`chromium` и `chromium-headless-shell` на той же сетке из 100 строк.
В соседней ветке опыты S8-306 и S8-307 (`482655d` и `2a8ceb7`) измеряли
тысячу коротких вариантов и 24 сценария с одним воркером соответственно.
Здесь проверяем длительность CDP внутри четырёх кликов заказа и полный
цикл на четырёх воркерах при одинаковом объёме проверок.

## Метод

[Запуск](run.py) использует [драйвер ND-LAB-48](../ND-LAB-48/driver.py)
с необязательным параметром `channel`. Он передаёт `--channel` в
[session_scale](../../../../bench/session_scale.py). В каждом заказе сверяем
`ex.engine.browser_channel` с `TESTENCE_BROWSER_CHANNEL`. Дополнительная
строка в шаблоне нужна из-за пробелов в `value =` у ND-LAB-48.
Обычная подстановка из session_scale ищет `value=`. Прежние серии
без параметра сохраняют исходный тест.

В `traced` [наблюдатель](launch.cjs) фиксирует только имя запущенного
файла браузера с каналом отладки, а ND-LAB-44 связывает вызовы Python,
Node и CDP. Документ сообщает доверенные нажатия кнопок. Дополнительных
таймеров и rAF из ND-LAB-50 нет. В `stock` отключены все эти наблюдатели,
остаются штатный журнал и проверка канала в тесте. На каждую серию
8 пар с чередованием порядка. Первой в `traced` идёт полная сборка,
в `stock` — Shell. Один процесс на 12 заказов, 4 воркера, браузер
на воркер, свежий контекст на заказ, смещение запуска 0 мс.
Отдельный `session-pilot` в сравнение не входит.

[Разбор](report.py) сверяет SHA-256 теста и плана с файлами,
сопоставимость вариантов, четыре завершения браузеров и отсутствие
повторных попыток. Для каждого заказа проверяет исходы и порядок
`selection/a.selection`, `visible/a.visible`, `stored/a.stored`
в `session.scale/save`, строгие клики по 12, 54, 93 и Save, выполнение
шагов и количество запросов. [Тест](../ND-LAB-48/case.py) видит
Pending и Empty до ввода, затем порядок блюд и Saved. POST создаётся
доверенным нажатием в форме. Отдельный свежий GET сверяет номер заказа
и выбор, после DELETE другой GET проверяет пустое состояние.

## Результаты

**Без диагностики полное время восьми запусков сократилось с 78,003 до
53,218 с (−31,77%).** Shell быстрее в 8 из 8 пар. На длинной серии
доля первого заказа будет меньше. Для короткой локальной проверки,
в которой допустим Shell, исследованный выбор задаётся явно через
`TESTENCE_BROWSER_CHANNEL=chromium-headless-shell`. Для приведённой
ниже обвязки нужен именованный параметр запуска, поскольку session_scale
очищает унаследованные настройки Testence перед pytest.

| Время | Chromium | Shell | Медиана выигрыша в паре |
|---|---:|---:|---:|
| Процесс целиком, traced, с | 9,646 | 6,644 | 2,811 |
| Процесс целиком, stock, с | 9,573 | 6,641 | 3,027 |
| pytest, stock, мс | 8 928,9 | 6 041,8 | 3 009,4 |
| До конца локальной оценки, stock, мс | 8 991,5 | 6 099,8 | 3 009,2 |
| Первая подготовка, stock, мс | 2 304,3 | 1 293,4 | 1 036,9 |
| Закрытие браузера, stock, мс | 394,3 | 73,2 | 309,4 |

В первых двух столбцах медианы запусков. Время процесса включает
создание и остановку локального стенда. Для первой подготовки в каждом
запуске берём медиану setup первого заказа четырёх воркеров, для закрытия
`browser_close.p50_ms`. Эти фазы идут параллельно на разных воркерах,
складывать их для объяснения всей разницы нельзя.

| Наблюдение, мс | n на сборку | Медиана Chromium / Shell | Максимум Chromium / Shell |
|---|---:|---:|---:|
| Первый заказ, кнопка 12, CDP traced | 32 | 378,983 / 23,253 | 485,072 / 210,228 |
| Следующие заказы, кнопка 12, CDP traced | 64 | 13,196 / 23,580 | 21,875 / 31,508 |
| Следующие заказы, другие кнопки, CDP traced | 192 | 11,831 / 23,542 | 22,281 / 32,593 |
| Первый заказ, кнопка 12, шаг stock | 32 | 316,5 / 57,2 | 587,6 / 265,5 |
| Следующие заказы, кнопка 12, шаг stock | 64 | 54,6 / 50,15 | 73,4 / 66,8 |

CDP — окно `checkElementStates` с передачей и ожиданием браузера.
В первом клике 22/32 таких окна на Chromium заняли ≥300 мс, на Shell
0/32. Медиана вне RPC на первом клике 0,937 / 0,703 мс. В
`traced/p3-full` сразу четыре воркера после длинной первой проверки
ждали 409–429 мс и во второй, seq 30. В `stock` на Chromium 17 первых
и 20 вторых шагов клика заняли ≥300 мс, все на первом заказе воркера.
На Shell таких шагов не было. Максимум stock на Chromium в
`session-p7-plain-full`, gw2, заказ 4, s5, seq 28.

Для первого заказа медиана суммы четырёх шагов клика в stock
816,55 / 188,1 мс, для следующих 192,9 / 184,55 мс. Более длинная
проверка стабильности на следующих заказах Shell не дала сопоставимого
замедления четырёх шагов. Два разных режима диагностики нельзя
попарно связывать по конкретным заказам. Соседний аудит S8-434
(`e7cb9bd`) показывает перемещение задержки между шагами. У CORE-460
s10 основное время прошло до первой попытки, поэтому данный опыт
на готовой сетке его причину не устанавливает.

## Проверки и ограничения

32 запуска, 384 проверенных заказа, 1 536 строгих кликов, 1 152 успешные
привязки. Все четыре запуска браузера в каждом процессе traced
подтверждены по `chrome.exe` или `chrome-headless-shell.exe`.
В stock проверена конфигурация движка, имена дочерних процессов
не снимались. В `traced/p0-shell/node-gw1.json` последний пакет
`Browser.close` с id −9999 отправлен на 2 830,749 мс без полученного
ответа CDP. Внешний RPC закрытия завершился за 85,454 мс, ошибок
закрытия в штатном журнале нет. Анализатор первоначально упал на
сравнении с `None`. Теперь он печатает отдельную запись и разбирает
завершённые команды до этого пакета. Обязательны конечная позиция,
точная форма пакета, завершение всех предыдущих команд, попадание
внутрь последнего RPC закрытия после всех кликов и четыре успешных
завершения в журнале. Время ответа этому пакету неизвестно. Вся пара
учтена в полном времени. Действия повторно не запускались.

[Контроли](controls.py) отклонили девять повреждений в памяти, включая
замену клика на POST, лишний POST, потерянную привязку, дубль,
ослабление действия и пропущенный ответ именно в проверке клика.
При разработке анализатора сортировка импортов нарушила путь к
`measure`. В первом контроле подмена результата затронула чтение
CDP, затем не дошла до второго чтения счётчиков. Исправлен адрес
подмены в обоих модулях. При повреждении начала клика разбор попадал
на `KeyError: target`. Теперь [ND-LAB-48](../ND-LAB-48/measure.py)
требует восемь границ четырёх кликов до обращения к полям.
Сохранённые серии ND-LAB-48 и ND-LAB-50 разобраны повторно.
Ruff прошёл на 442 файлах, mypy на 141, 14 тестов документации прошли.
Это контроли анализатора опыта. Реализация приёмки Testence не менялась.

Рендеринг, визуальные эталоны и кратковременные сигналы здесь не
сравнивались. Настройки браузера по умолчанию остаются прежними.
Следующая гипотеза — проверить обе сборки на четырёх воркерах с
настоящими ошибками сохранения, включая `client-repair` из
[ND-LAB-47](../ND-LAB-47/README.md). Сравнить объём нарушений,
привязки и длительность до завершения локальной оценки.

Локальные данные в `outputs/nd-lab51`, журналы `pilot.log`,
`traced.log`, `stock.log`, `report.log`, `controls.log`, `prior.log`,
`prior50.log`, `docs.log`. Детали времени в `{traced,stock}/summary.json`.
Последний запуск `stock/p7-plain-shell/runs/session-p7-plain-shell`.

## Команды

Запуск из корня ветки с новым `$z`. Для повторного разбора старых
серий нужны исходные каталоги ND-LAB-48 и ND-LAB-50.

```powershell
$ErrorActionPreference='Stop'
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-27/ND-LAB-51'
$z="$PWD/outputs/nd-lab51"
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
$original=$env:NO_PROXY

$env:NO_PROXY='127.0.0.1,localhost'
Invoke-SerialLab {
uv run --no-sync ruff format "$d" "$d/../ND-LAB-48/driver.py"
uv run --no-sync python -B "$d/run.py" "$z/pilot" shell *> "$z/pilot.log"
$r=$LASTEXITCODE
Get-Content "$z/pilot.log" -Tail 6
if($r){exit $r}
Get-Content "$z/pilot/*.browser"
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/run.py" "$z/traced" traced *> "$z/traced.log"
$r=$LASTEXITCODE
Get-Content "$z/traced.log" -Tail 18
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/run.py" "$z/stock" stock *> "$z/stock.log"
$r=$LASTEXITCODE
Get-Content "$z/stock.log" -Tail 18
if($r){exit $r}
}
$env:NO_PROXY=$original
Invoke-SerialLab {
uv run --no-sync ruff check --fix "$d"
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync ruff format "$d"
uv run --no-sync python -B "$d/report.py" "$z" traced-only *> "$z/first.log"
$r=$LASTEXITCODE
Get-Content "$z/first.log" -First 16
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/controls.py" "$z" *> "$z/controls.log"
$r=$LASTEXITCODE
Get-Content "$z/controls.log" -Tail 15
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/report.py" "$z" *> "$z/report.log"
$r=$LASTEXITCODE
Get-Content "$z/report.log" -Tail 13
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/../ND-LAB-48/measure.py" outputs/nd-lab48/traced outputs/nd-lab48/stock *> "$z/prior.log"
$r=$LASTEXITCODE
Get-Content "$z/prior.log" -Tail 6
if($r){exit $r}
uv run --no-sync python -B "$d/../ND-LAB-50/report.py" outputs/nd-lab50 *> "$z/prior50.log"
$r=$LASTEXITCODE
Get-Content "$z/prior50.log" -Tail 1
if($r){exit $r}
}
Invoke-SerialLab {
$dirs='src','tests','bench','scripts','examples','docs/audits/2026-12-27/ND-LAB-44/series.py','docs/audits/2026-12-27/ND-LAB-48/driver.py','docs/audits/2026-12-27/ND-LAB-48/measure.py','docs/audits/2026-12-27/ND-LAB-51'
uv run --no-sync ruff format --check @dirs
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync ruff check @dirs
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync mypy src scripts
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync pytest -q tests/test_documentation.py -p no:cacheprovider --basetemp="$z/tmp/docs" --tb=short *> "$z/docs.log"
Get-Content "$z/docs.log" -Tail 4
if($LASTEXITCODE){exit $LASTEXITCODE}
}
```
