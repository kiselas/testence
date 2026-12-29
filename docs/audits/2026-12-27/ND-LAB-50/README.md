# ND-LAB-50 · Почему первый клик ждёт полсекунды

27 декабря 2026 года, ветка `codex/nextdish-observation-lab`, база `2a5cf2d`.
Windows 11 build 26300, CPython 3.13.11, Playwright 1.62.0, штатный
Chromium headless, loopback. Продолжение [ND-LAB-48](../ND-LAB-48/README.md).
Проверяем гипотезу, что обработка JavaScript в документе останавливается
на всё время длинной проверки кликабельности.

**В 25 длинных проверках состояния на странице с измерителем таймер
продолжал работать.** У 24 из них интервал между вызовами
`requestAnimationFrame` достиг 300 мс. Паузы возникали на первом заказе
воркера. В этой серии нет оснований сокращать бюджеты Playwright,
пропускать проверку стабильности или ускорять канал Python → Node.

## Сравнение

[Серии](run.py) используют готовый каталог из 100 строк, 12 заказов
на запуск, четыре воркера, один браузер на воркер и новые контексты.
В каждой серии 8 пар отдельных процессов с чередованием порядка. Первой
в `pairs` идёт база, в `reverse` — вариант с [измерителем](clocks.js).
Обе стороны сохраняют диагностику Python, Node и CDP из ND-LAB-44,
одинаковый размер HTML и все вызовы Playwright. Меняются только флаги
в документе. Отдельная калибровка `session-spin` в сравнение не входит.

После доверенного ввода наблюдатель записывает `performance.now()`
при каждом вызове rAF и таймера с периодом 8 мс. Первый клик выключает
оба наблюдателя и передаёт цифры в уже существующей записи. При смене
видимости или недоверенном событии разбор должен остановиться. От ввода
до `pointerdown` учитываем и неполные интервалы по краям, последующие
вызовы отсекаем. В контрольном опыте блокируем поток документа циклом
на 100 мс после ввода. Во всех 12 заказах первый таймер пришёл через
100,8–104,9 мс, первый rAF через 100,4–163,8 мс. Обычные серии без цикла.

[Расчёт](report.py) связывает событие `pointerdown` с парой отправка/ответ
`mousePressed`. Если на шкале Node это [a, b], а проверка состояния
заняла [s, e], то при одинаковом ходе часов внутри клика интервал
[down + s − a + 0,5, down + e − b − 0,5] лежит внутри проверки.
По 0,5 мс с краёв оставлены на округление. Берём пересечение с самым
длинным промежутком rAF. CDP-окно `checkElementStates` включает передачу,
проверки и ожидание стабильности. Это не замер процессорного времени.
Время вне RPC в таблицах считается по разнице длительностей Python
и Node, включая доставку и диспетчеризацию.

| Серия | Медиана полного процесса, с, база / измеритель | Медиана парной разницы, с | Измеритель быстрее |
| --- | ---: | ---: | ---: |
| pairs | 9,331 / 10,076 | +0,526 | 1/8 |
| reverse | 9,370 / 9,507 | +0,101 | 3/8 |
| Вместе | 9,370 / 9,756 | +0,378 | 4/16 |

Сумма по процессам с созданием стенда, pytest, локальной оценкой и
остановкой 151,068 / 157,418 с. Измеритель меняет нагрузку. Его нельзя
включать по умолчанию или переносить частоты на обычный продукт.

| Первый клик по блюду 12 | n | Медиана CDP, мс | Максимум, мс | ≥300 мс |
| --- | ---: | ---: | ---: | ---: |
| База, первый заказ воркера | 64 | 232,621 | 537,342 | 29 |
| База, остальные | 128 | 13,452 | 24,831 | 0 |
| Измеритель, первый заказ | 64 | 215,095 | 528,744 | 25 |
| Измеритель, остальные | 128 | 16,067 | 22,551 | 0 |

Для 25 длинных проверок медиана CDP 379,947 мс, вне RPC 0,931 мс.
Медиана наибольшего промежутка rAF 397,2 мс, пересечения 362,596 мс.
Минимальная доля перекрытия 67,16%. Внутри промежутка было 28–66
вызовов таймера. Наибольший разрыв таймера во всём окне 56,1 мс.
В `pairs/p3-clocks/runs/session-p3-clocks`, gw0, заказ 0, s5, seq 28
шаг занял 596 мс, RPC 583,097 мс, CDP 528,744 мс. Между rAF
на 40,0 и 565,5 мс прошло 525,5 мс, из них минимум 518,357 мс
внутри CDP. Между кадрами таймер сработал 66 раз с разрывом до 9,3 мс.

Измерены вызовы в документе. Нет данных об аппаратном выводе кадров,
причинах планирования в Chromium или конкретной паузе в NextDish.
Отдельные короткие остановки потока возможны.

## Контроль объёма

Все 384 заказа в 32 запусках прошли проверку, 1 536 строгих кликов,
1 152 успешные привязки `session.scale/save`, по одной
`selection/a.selection`, `visible/a.visible` и `stored/a.stored`
на заказ. Сверены идентификаторы вариантов, хеши теста и плана, нагрузка,
последовательность кликов 12, 54, 93, Save и счётчики запросов.
Проверены Pending и Empty, видимый выбор, Saved, отдельный свежий GET
заказа и выбора, очистка и GET пустого состояния. POST создаётся формой.
Пропусков и повторов действий нет. В [контролях](controls.py) проверены
четыре временные шкалы и отклонены 13 повреждённых копий записи.
Два необязательных параметра [драйвера](../ND-LAB-48/driver.py) и
[разбора](../ND-LAB-48/measure.py) позволяют передать страницу и чтение
меток. Исходные серии ND-LAB-48 повторно разобраны без изменения итогов.
Ruff прошёл на 442 файлах, mypy на 141, 14 тестов документации прошли.
Код продукта не менялся.

Локальные данные в `outputs/nd-lab50`, сводка `combined.json`,
`combined.log`, `controls.log`, `prior.log`, `spin.log`, `pairs.log`,
`reverse.log` и `docs.log`. Последний запуск `reverse/p7-clocks/runs/session-p7-clocks`.
Следующая проверка — на той же сетке сравнить Chromium и Headless Shell,
сначала по первому CDP-окну, затем по полному циклу без диагностики.
В соседней ветке S8-306/307 уже сравнивали суммарное время на других
сценариях, а S8-433 (`53f02b5`) проверяет кратковременные сигналы.
Настройки браузера и визуальные эталоны не менялись.

## Воспроизведение

Из корня рабочей копии с новым каталогом результатов. Для `prior.log`
нужны сохранённые серии ND-LAB-48. Перед повтором использовать новый путь
`$z`, в том числе для временного каталога pytest.

```powershell
$ErrorActionPreference='Stop'
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-27/ND-LAB-50'
$z="$PWD/outputs/nd-lab50"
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

Invoke-SerialLab {
uv run --no-sync python -B "$d/../ND-LAB-48/measure.py" outputs/nd-lab48/traced outputs/nd-lab48/stock *> "$z/prior.log"
$r=$LASTEXITCODE
Get-Content "$z/prior.log" -Tail 6
if($r){exit $r}
}
$env:NO_PROXY='127.0.0.1,localhost'
Invoke-SerialLab {
uv run --no-sync ruff format "$d"
uv run --no-sync python -B "$d/run.py" "$z/spin" spin *> "$z/spin.log"
$r=$LASTEXITCODE
Get-Content "$z/spin.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/run.py" "$z/pairs" *> "$z/pairs.log"
$r=$LASTEXITCODE
Get-Content "$z/pairs.log" -Tail 18
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/run.py" "$z/reverse" reverse *> "$z/reverse.log"
$r=$LASTEXITCODE
Get-Content "$z/reverse.log" -Tail 18
if($r){exit $r}
}
$env:NO_PROXY=$original
Invoke-SerialLab {
uv run --no-sync ruff format "$d"
uv run --no-sync python -B "$d/report.py" "$z" *> "$z/combined.log"
$r=$LASTEXITCODE
Get-Content "$z/combined.log" -Tail 12
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/controls.py" "$z" *> "$z/controls.log"
$r=$LASTEXITCODE
Get-Content "$z/controls.log" -Tail 15
if($r){exit $r}
}
Invoke-SerialLab {
$dirs='src','tests','bench','scripts','examples','docs/audits/2026-12-27/ND-LAB-44/series.py','docs/audits/2026-12-27/ND-LAB-48/driver.py','docs/audits/2026-12-27/ND-LAB-48/measure.py','docs/audits/2026-12-27/ND-LAB-50'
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
