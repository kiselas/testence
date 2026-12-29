# ND-LAB-55 · Порядок кликов и время проверки состояния

27 декабря 2026 года, ветка `codex/nextdish-observation-lab`, база
`c98bf73`. Windows 11 build 26300, CPython 3.13.11, Playwright 1.62.0,
Chromium и Chromium Headless Shell, loopback. В [ND-LAB-54](../ND-LAB-54/README.md)
медианы третьего клика составили 28,4 и 48,9 мс. Меняем местами первое
и третье блюда, чтобы проверить, зависит ли разница только от конкретной
кнопки. Отдельно проверяем, где проходит время кликов от 470 мс.

## План эксперимента

[Два плана](../ND-LAB-48/driver.py) заданы до запуска. В `session.scale/save`
порядок выбора 12, 54, 93, в `session.scale.reverse/save` порядок 93, 54, 12.
В обоих обязательны `selection/a.selection`, `visible/a.visible` и
`stored/a.stored`. Сначала пустое состояние, Pending и Empty в UI, затем
заполнение Order, три клика CSS, точный текст выбора, клик Save по роли,
Saved и отдельный `get_fresh` с проверкой номера и состава заказа.
После удаления нужен свежий ответ о пустом состоянии. [Страница](../ND-LAB-48/catalog.html)
содержит 100 кнопок, учитывает только доверенные нажатия после pointerdown
и отправляет реальный POST с заголовком выбора. По [сверке](../ND-LAB-54/proof.py)
проверяем полученные тексты всех четырёх кнопок, полные привязки проверок,
результаты UI, содержимое и порядок клиентских запросов и oracle.

[Матрица](experiment.py) содержит четыре блока по четыре отдельных процесса.
В каждом блоке две пары сборок, по паре на направление. Каждое сочетание
занимает каждую позицию один раз. В процессе 96 заказов и четыре воркера
без начального смещения, один браузер на воркер и новый контекст на заказ.
Сравниваем время от запуска процесса до выхода, включая локальную оценку
доказательств и завершение. Сначала `traced` с проверкой параметров клика
и наблюдением Python, Node, CDP и страницы. Затем `stock` с фиксацией
имени программы при запуске, без наблюдателей внутри заказа. Оба режима
используют штатный клик Playwright. В `traced` дополнительно проверены
`strict=True`, `force=False`, один поиск, одна проверка состояния,
последовательность команд мыши и метки трёх выборов на видимой странице.

В [анализаторе](analyze.py) время каждого шага разделено на восемь частей.
По времени Python отдельно берём отправку клика до ответа, следующее чтение
отпечатка через `getAttribute` и остаток шага. Из первого интервала вычитаем
длительность обработчика Node и получаем время вне обработчика, включая
передачу и планирование. В Node измеряем время до отправки
`checkElementStates`, ожидание ответа на него, интервал до отправки движения
мыши, окно от движения до ответа на отпускание и завершение обработчика.
Сверяем ID и совместимость часов. Для каждого клика сумма совпадает с
длительностью шага. Во всех 6 144 кликах с трассировкой интервалы команд
мыши пересекаются. Складывать их длительности было бы ошибкой.
Время команды CDP включает обмен с браузером, выполнение и ожидания.
Оно не даёт отдельного измерения загрузки CPU или ожидания кадра.

## Полный процесс и клики

**Замена блюда на третьей позиции сохранила разницу.** На последующих
заказах третий клик в Shell медленнее в каждой из восьми пар без
трассировки. При этом по полному процессу Shell выиграл все восемь пар.
Медианы времени процесса и отдельно медиана разностей внутри четырёх
пар на строку приведены в секундах.

| Режим | Порядок | Chromium | Shell | Экономия в паре |
|---|---|---:|---:|---:|
| stock | 12, 54, 93 | 26,049 | 17,399 | 8,693 |
| stock | 93, 54, 12 | 27,647 | 17,572 | 9,749 |
| traced | 12, 54, 93 | 27,839 | 18,325 | 9,543 |
| traced | 93, 54, 12 | 26,428 | 17,816 | 8,492 |

Медианы длительностей шагов без трассировки в мс. По 368 заказов
на строку после исключения первого на каждом воркере. Все заказы
включены в полное время процесса и в проверку доказательств.

| Сборка | Порядок | Первый | Второй | Третий | Save |
|---|---|---:|---:|---:|---:|
| Chromium | 12, 54, 93 | 43,60 | 39,70 | 29,80 | 42,50 |
| Shell | 12, 54, 93 | 48,25 | 46,75 | 48,80 | 39,50 |
| Chromium | 93, 54, 12 | 46,60 | 40,60 | 38,85 | 44,70 |
| Shell | 93, 54, 12 | 47,85 | 47,00 | 48,80 | 39,60 |

В третьем клике `traced` разброс ожидания состояния объясняет разницу
в средних длительностях. Средние значения по тем же позициям в мс,
с отдельным временем чтения отпечатка и транспорта клика.

| Сборка | Блюдо | Шаг | Проверка состояния | Отпечаток | Вне Node в RPC клика |
|---|---:|---:|---:|---:|---:|
| Chromium | 93 | 40,48 | 13,02 | 4,74 | 0,79 |
| Shell | 93 | 48,58 | 26,78 | 3,85 | 0,64 |
| Chromium | 12 | 35,04 | 10,34 | 4,39 | 0,76 |
| Shell | 12 | 48,94 | 28,44 | 3,59 | 0,58 |

Во всех восьми парах с трассировкой направление разрыва такое же.
У Chromium для блюда 93 медиана третьего шага с наблюдателем 41,65 мс,
без него 29,80 мс. Серии шли последовательно. Сравнение не изолирует
влияние самого наблюдателя и нагрузки машины. Переносить разбивку
миллисекунд между сериями нельзя. На форму в одной постоянной вкладке
и визуальные эталоны эти числа не распространяются. Браузер по умолчанию
и проверки действия не менялись.

## Длинные шаги

В `stock` 19 шагов от 300 мс, все на первых заказах. Максимум 458,7 мс
в `session-p1-descending-full`, gw0, заказ 0, s5, seq 28. В `traced`
таких шагов 27, из них пять от 470 мс. Все пять приходятся на первое
нажатие первого заказа воркера в Chromium. На `checkElementStates` ушло
420,34–466,40 мс, вне обработчика Node в RPC клика 0,71–1,10 мс.
Повторных поисков нет. Самый длинный шаг в `session-p3-descending-full`,
gw0, заказ 0, s5, seq 28, блюдо 93, занял 521,0 мс. Из них 11,81 мс
прошло до проверки состояния, 466,40 мс на саму проверку, 9,23 мс до
движения мыши, 15,57 мс на ввод, 6,86 мс до конца обработчика, 0,79 мс
вне него в RPC, 6,00 мс на отпечаток, ещё 4,34 мс на остальную часть шага.
См. [ND-LAB-50](../ND-LAB-50/README.md) для отдельного опыта с кадрами.

## Контроли

Все 32 процесса завершили по 96 попыток без повторов. Проверены
3 072 заказа, 12 288 кликов, 9 216 результатов обязательных проверок,
3 072 POST /save и 9 216 GET /state. Сверены 128 списков сбора по 96 тестов,
запуски и завершения. Сравнение времени разрешено во всех 16 парах
одного направления. Для 16 пар разных направлений Testence вернул
расхождения `revisions` и `operations` без процента ускорения. Внутри
направления совпали хеши теста, плана, вариантов, привязки и счётчики
между режимами.

[Искажения](negative.py) в копиях журналов выявили пробел в прежней проверке
времени POST в лаборатории. Если первому заказу присвоить метки запроса
и ответа второго, условие «после отпускания Save» выполняется. Новый
разбор `traced` требует ответа до окончания наблюдения UI текущего
заказа. Дополнительно проверяем синхронное чтение отпечатка после клика
и совпадение кнопки с планом. На обеих сборках отклонены все 26 повреждений,
включая подмену цели, порядка UI и ответа API, лишнюю запись через клиент,
пропущенный вызов чтения и метки другой страницы. Исходные данные прошли
проверки. Для `stock` связи по времени CDP нет. В обеих сериях цепочка
опирается на конкретную синтетическую форму и счётчики сервера. Метки
времени не удостоверяют содержимое запроса. Для приёмки с явным
`x-testence-persistence` см. [ND-LAB-52](../ND-LAB-52/README.md).
Изменены только инструменты аудитов ND-LAB-48, 54 и 55.

В первом разборе Ruff указал на порядок импортов. После сортировки
в отчёт ND-LAB-51 попал одноимённый `run.py` из ND-LAB-53, и импорт
`CHANNELS` завершился ошибкой. Путь к ND-LAB-51 теперь добавляется
непосредственно перед импортом отчёта. Исправление проверено на тех же
данных без повторного запуска действий.

В `outputs/nd-lab55` сохранены `traced.log`, `stock.log`, `tracecheck.log`,
`stockcheck.log`, `controls.log`, `docs.log` и в каждом режиме `times.json`,
`summary.json` и каталоги процессов с исходными журналами. Последний запуск
`stock/p3-ascending-full/runs/session-p3-ascending-full`. Повторно разобраны
ND-LAB-48, 50, 51, объявления ND-LAB-52 и 53 и все 24 процесса ND-LAB-54.
Прежние 20 повреждений ND-LAB-54 отклонены. Журналы `prior.log`,
`prior50.log`, `prior51.log`, `contract.log`, `controls54.log` и `report54.log`.
Ruff прошёл на 445 файлах, mypy на 141. Все 14 тестов документации
прошли за 0,78 с. Полный pytest в этом опыте не запускался.

## Следующая гипотеза

Проверить [приём ND-LAB-10](../../2026-12-23/ND-LAB-10/README.md)
для чтения отпечатков сложных CSS вне строк с `:has`. На Playwright
1.62 сравнить текущую схему `start / fingerprint / end` и одиночную
проекцию `capture` с пустым ответом `missing`. Сначала сверить точные
словари при замене, отсутствии, дубликатах, открытом shadow root
и навигации. Затем измерить повторные чтения на коротком и длинном
каталогах и полный цикл на четырёх воркерах. Не хранить результаты
между шагами. Условия клика и проверку результата оставить прежними.

Команды из корня ветки с новым `$z`. Для повторной обработки прошлых
опытов нужны локальные архивы ND-LAB-48, 50, 51, 52, 53 и 54.
Повторный анализ текущих серий начинается с `analyze.py` для `traced`.

```powershell
$ErrorActionPreference='Stop'
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-27/ND-LAB-55'
$z="$PWD/outputs/nd-lab55"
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
uv run --no-sync ruff format "$d" "$d/../ND-LAB-48/driver.py" "$d/../ND-LAB-54/scale.py"
uv run --no-sync python -B "$d/experiment.py" "$z/traced" *> "$z/traced.log"
$r=$LASTEXITCODE
Get-Content "$z/traced.log" -Tail 16
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/experiment.py" "$z/stock" *> "$z/stock.log"
$r=$LASTEXITCODE
Get-Content "$z/stock.log" -Tail 16
if($r){exit $r}
}
$env:NO_PROXY=$original
Invoke-SerialLab {
$edits="$d","$d/../ND-LAB-48/driver.py","$d/../ND-LAB-48/measure.py","$d/../ND-LAB-54/scale.py","$d/../ND-LAB-54/proof.py"
uv run --no-sync ruff format @edits
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync ruff check @edits
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/analyze.py" "$z/traced" *> "$z/tracecheck.log"
$r=$LASTEXITCODE
Get-Content "$z/tracecheck.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/negative.py" "$z/traced" *> "$z/controls.log"
$r=$LASTEXITCODE
Get-Content "$z/controls.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/analyze.py" "$z/stock" *> "$z/stockcheck.log"
$r=$LASTEXITCODE
Get-Content "$z/stockcheck.log" -Tail 10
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
uv run --no-sync python -B "$d/../ND-LAB-51/report.py" outputs/nd-lab51 *> "$z/prior51.log"
$r=$LASTEXITCODE
Get-Content "$z/prior51.log" -Tail 13
if($r){exit $r}
uv run --no-sync python -B "$d/../ND-LAB-53/contract.py" outputs/nd-lab52/pairs outputs/nd-lab53/pairs *> "$z/contract.log"
$r=$LASTEXITCODE
Get-Content "$z/contract.log" -Tail 10
if($r){exit $r}
uv run --no-sync python -B "$d/../ND-LAB-54/controls.py" outputs/nd-lab54/pairs *> "$z/controls54.log"
$r=$LASTEXITCODE
Get-Content "$z/controls54.log" -Tail 15
if($r){exit $r}
uv run --no-sync python -B "$d/../ND-LAB-54/report.py" outputs/nd-lab54/pairs *> "$z/report54.log"
$r=$LASTEXITCODE
Get-Content "$z/report54.log" -Tail 13
if($r){exit $r}
}
Invoke-SerialLab {
$dirs='src','tests','bench','scripts','examples','docs/audits/2026-12-27/ND-LAB-44/series.py','docs/audits/2026-12-27/ND-LAB-48/driver.py','docs/audits/2026-12-27/ND-LAB-48/measure.py','docs/audits/2026-12-27/ND-LAB-53/contract.py','docs/audits/2026-12-27/ND-LAB-54/scale.py','docs/audits/2026-12-27/ND-LAB-54/proof.py','docs/audits/2026-12-27/ND-LAB-55'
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
