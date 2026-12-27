# ND-LAB-44 · Где останавливается первый клик Playwright

27 декабря 2026 года, `codex/nextdish-observation-lab`, база `6b3c2ee`.
Windows 11 build 26300, CPython 3.13.11, Playwright 1.62.0, Chromium
headless, loopback. Исходная точка в [ND-LAB-43](../ND-LAB-43/README.md)
содержит 456 кликов, в том числе три шага по 467–470 мс на разных воркерах
в `session-p7-6721275`. В старых данных нет границ CDP. Разложение ниже
относится к новым наблюдениям. Код продукта не менялся.

## Результат

В `primary/p3-trace`, `session-p3-trace`, `gw2`, `step.end` №26,
шаг занял 478,2 мс, из них 471,5 мс внутри операции движка. Вызов
`click` с ID 18 от входа в отправку Python до получения ответа занял
470,067 мс. Разложение этого интервала по одному и тому же вызову

| Участок | мс |
|---|---:|
| До получения драйвером | 0,420 |
| Драйвер вне ожидания CDP | 8,425 |
| CDP `Runtime.callFunctionOn` с `checkElementStates` | 434,634 |
| Остальное время в CDP | 26,113 |
| После ответа драйвера | 0,474 |

Разделение 0,894 мс на вход и выход приблизительное (±0,203 мс).
CDP включает доставку, исполнение и ожидание в браузере. Внутри окна
мыши прошло 9,23 мс. Запрос сохранения зафиксирован через 466,09 мс от
начала обработки драйвером. Ожидание заголовков 25,03 мс может пересекать
границу клика. Эти интервалы повторно к таблице не прибавляются.

В поставляемом с окружением `playwright/driver/package/lib/coreBundle.js`
перед нажатием проверяются видимость, доступность и стабильность.
`_checkElementIsStable` сравнивает геометрию по кадрам. На второй серии
добавили в синтетическую форму [измеритель](frames.js) времени с первого
`input` до `pointerdown` и доверенного `click`. Только вариант `frames`
заказывает `requestAnimationFrame`. Обе страницы имеют одинаковый размер.

В `animation/p1-frames`, `gw2`, №26 движок ждал 554,0 мс, из них
504,55 мс на `checkElementStates`. Страница оставалась видимой на момент
клика. После ввода первый callback поступил через 508,7 мс, затем через
520,0, 526,5 и 535,3 мс, нажатие через 543,2 мс. Событие нажатия
возникает внутри CDP `mousePressed`. Если перенести разницу между ним и
первым callback на границы этой команды, при близкой скорости часов
получается ориентир 484,5–494,8 мс от начала проверки состояния до
callback. Это позволяет сопоставить шкалы без равенства их начал.

| Режим | Полный процесс, медиана / сумма, с | Первый клик p50 / p95 / max, мс | ≥300 мс из 24 | Следующие 48 p50 / max, мс |
|---|---:|---:|---:|---:|
| plain | 8,537 / 50,528 | 440,9 / 474,6 / 490,6 | 19 | 39,25 / 53,5 |
| trace | 8,055 / 51,423 | 180,75 / 453,7 / 471,5 | 6 | 45,0 / 170,3 |
| stamp | 8,272 / 49,657 | 419,95 / 501,6 / 506,8 | 19 | 43,55 / 159,6 |
| frames | 8,280 / 49,859 | 404,1 / 520,9 / 554,0 | 16 | 46,3 / 162,0 |

Две отдельные серии по шесть чередующихся пар, 4 воркера, 12 заказов,
новый процесс на каждую сторону. p95 по ближайшему рангу вверх. Из 41
инструментированного клика ≥300 мс от 77,0 до 92,9% операции заняло
`checkElementStates`, медиана 88,9%. Суммарная доставка между Python
и Node дала 0,61–3,72 мс, медиана 0,86 мс. Для 16 медленных `frames`
первый callback пришёл через 296,6–508,7 мс после ввода, медиана 380,05.
От него до нажатия прошло ещё 17,9–70,5 мс, медиана 29,35. В двух
более коротких кликах `p3-frames` на gw1 и gw2 пауза >200 мс была между
третьим и четвёртым callback. Простой первый кадр сам по себе ничего
не гарантирует.

Сравниваем только внутри пары. Частота задержек меняется с наблюдателем
и фоном. Первопричина редких кадров в Chromium или ОС остаётся открытой.
Нельзя переносить доли на другие приложения или все клики ND-LAB-43.
Сокращать тайм-аут, отключать проверку стабильности или вызывать
сохранение напрямую оснований нет. Следующий опыт проверяет разнесение
старта воркеров на тех же 12 заказах с учётом всей цены запуска.

## Проверка и границы

[Обёртка](driver.py) вызывает [session_scale](../../../../bench/session_scale.py).
[Python](probe.py) привязывает границы отправки и диспетчеризации к ID
команд. [Node](meter.cjs) наблюдает JSON только в тестовом драйвере,
сохраняет числа, методы и метки, без аргументов и тел запросов.
[Анализ](analyze.py) по каждому воркеру пересекает границы смещения
часов всех RPC с совпадающими ID и методами по [ND-LAB-25](../../2026-12-26/ND-LAB-25/phases.py).
Для CDP берётся объединение пересекающихся интервалов. Строгий селектор
`Save`, `force=False`, один вызов на заказ, полная последовательность мыши,
события и сетевой запрос проверяются по доступным данным каждого режима.

В 24 процессах проверены 288 попыток, 576 утверждений, никаких повторов.
Сохранены вариант, план и тест, по 12 входов, форм, записей, удалений и
36 чтений состояния в каждом запуске. Сценарий требует доверенного
клика, результат `visible/a.visible` и независимое чтение
`stored/a.stored`. После удаления состояние пустое. В каждом процессе
четыре запуска браузера и 12 новых контекстов со страницами.
[Отрицательные контроли](controls.py) отклонили 14 изменений копий
квитанций, включая удаление проверки состояния, нажатия или отпускания,
неверный ID, потерю запроса, недоверенный клик, скрытую страницу и
нарушения временных границ. Это самопроверка диагностики, область
проверок Testence в продукте не изменилась.

Ошибки при отладке сохранены. Первый `driver.py "$z/pilot" trace`
остановился перед отправкой `Save` из-за ошибочного ожидания явного
параметра `timeout` у наблюдателя (`pilot/pytest.log`). Команда несёт
`selector`, `strict` и `force`. Тайм-аут приложения не изменяли.
Отдельные пробы `pilotb` и `pilotc` в таблицу не входят. При разборе
`p3-frames`, gw2, выяснилось, что один уже заказанный callback может
выполниться между нажатием и кликом (43,3 / 46,4 / 47,4 мс). Допускается
не более одного такого отложенного callback при наличии более ранних кадров.
Все образцы сохранены. Первоначальный отрицательный контроль удалял
первую проверку состояния в процессе, которая предшествовала клику.
Теперь он меняет точную команду внутри RPC клика.

Обе серии и контроли проверены повторным чтением журналов.
Ruff проверил форматирование и код (442 файла), mypy прошёл по 141 файлу,
14 тестов документации прошли за 0,75 с. Полная регрессия продукта
на этой версии приведена в ND-LAB-43.

## Воспроизведение

Корень рабочей копии, свежий каталог вывода. Старый `outliers.log`
воспроизводится при наличии локальных прогонов ND-LAB-43. Последний
запуск `session-p5-stamp`. В `outputs/nd-lab44/{primary,animation}/`
находятся `times.json`, `summary.json`, `p*/runs/session-p*/` и файлы
`python-gw*.json` и `node-gw*.json` для инструментированных вариантов.
Итоги в `fresh.log`, `frame-report.log`, `controls.log` и `docs.log`.

```powershell
$ErrorActionPreference='Stop'
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-27/ND-LAB-44'
$z="$PWD/outputs/nd-lab44"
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
uv run --no-sync python -B "$d/../ND-LAB-43/clicks.py" outputs/nd-lab43 *> "$z/outliers.log"
$r=$LASTEXITCODE
Get-Content "$z/outliers.log" -Tail 22
if($r){exit $r}
}
$env:NO_PROXY='127.0.0.1,localhost'
Invoke-SerialLab {
uv run --no-sync python -B "$d/driver.py" "$z/pilotb" trace *> "$z/pilotb.log"
$r=$LASTEXITCODE
Get-Content "$z/pilotb.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync ruff format "$d/series.py"
uv run --no-sync python -B "$d/series.py" "$z/primary" plain trace 6 *> "$z/primary.log"
$r=$LASTEXITCODE
Get-Content "$z/primary.log" -Tail 14
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/driver.py" "$z/pilotc" frames *> "$z/pilotc.log"
$r=$LASTEXITCODE
Get-Content "$z/pilotc.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/series.py" "$z/animation" stamp frames 6 *> "$z/animation.log"
$r=$LASTEXITCODE
Get-Content "$z/animation.log" -Tail 14
if($r){exit $r}
}
$env:NO_PROXY=$original
Invoke-SerialLab {
uv run --no-sync ruff format "$d"
uv run --no-sync python -B "$d/analyze.py" "$z/animation" *> "$z/frame-report.log"
$r=$LASTEXITCODE
Get-Content "$z/frame-report.log" -Tail 4
if($r){exit $r}
uv run --no-sync python -B "$d/analyze.py" "$z/primary" *> "$z/fresh.log"
$r=$LASTEXITCODE
Get-Content "$z/fresh.log" -Tail 4
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/analyze.py" "$z/primary" "$z/animation" *> "$z/combined.log"
$r=$LASTEXITCODE
Get-Content "$z/combined.log" -Tail 4
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/controls.py" "$z/animation/p1-frames" *> "$z/controls.log"
$r=$LASTEXITCODE
Get-Content "$z/controls.log" -Tail 16
if($r){exit $r}
}
Invoke-SerialLab {
$dirs='src','tests','bench','scripts','examples','docs/audits/2026-12-27/ND-LAB-41/pairs.py','docs/audits/2026-12-27/ND-LAB-44'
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
