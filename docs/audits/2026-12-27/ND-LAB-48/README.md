# ND-LAB-48 · Первый клик по строке после ввода

27 декабря 2026 года, `codex/nextdish-observation-lab`, база `fd775d7`.
Windows 11 build 26300, CPython 3.13.11, Playwright 1.62.0, Chromium
headless, loopback. Основание — S8-417 и S8-422 (`2d7ad00`) соседней
ветки. Там на 138 тройках первый поиск дольше среднего двух следующих
на 30,522 мс в медиане. В S8-428 (`9c4d4c9`) отдельно проверяют конфликты
исходов. Здесь меняется момент появления строк в синтетическом каталоге.

**Разница около 30 мс воспроизводится при втором поиске внутри одного
клика.** На готовой странице избыток составил 1,92 мс, при добавлении
по таймеру 18 мс — 31,90 мс. Это возможный механизм. Архивов с точным
моментом появления строки в NextDish этот опыт не даёт.

## Метод

[Страница](catalog.html) либо сразу содержит 100 строк, либо строит их
по таймеру 18, 36 или 70 мс от доверенного ввода, по номеру заказа
по модулю 3. [Тест](case.py) открывает форму, проверяет Pending и Empty,
заполняет заказ, нажимает кнопки 12, 54 и 93 по одному разу, сверяет
порядок в видимом тексте, сохраняет через Save, проверяет Saved и
отдельным GET сверяет номер заказа и выбор. Сервер хранит выбор из
заголовка POST в той же сессии. После удаления GET проверяет очистку.
Один план `session.scale/save` на обе стороны. Привязки
`selection/a.selection`, `visible/a.visible` и `stored/a.stored`.
Никакой подготовки локатора перед нажатием. Штатные бюджеты, строгие
клики с проверкой действия и свежие чтения сохранены.

[Серии](pairs.py) используют [session_scale](../../../../bench/session_scale.py)
и [обёртку](driver.py). В [измерителе ND-LAB-44](../ND-LAB-44/series.py)
путь к обёртке теперь можно передать явно, старый путь остался по умолчанию.
В каждой серии 6 пар со сменой порядка, 4 воркера и 12 заказов на процесс.
В `traced` измерители Python и Node из [ND-LAB-44](../ND-LAB-44/README.md)
проверяют реальные RPC, порядок адресов и CDP. Документ сообщает время
ввода, вставки и доверенных нажатий. В `stock` отключены перехват
драйвера и отправка отметок из документа. Обе стороны строят каталог
одинакового размера. Пилот `session-pilot` в сравнение не входит.

## Фазы клика

[Разбор](measure.py) сравнивает ID и порядок RPC, требует один
`checkElementStates` и одну последовательность движения, нажатия и
отпускания мыши. `seek` от начала обработки запроса в Node до отправки
`checkElementStates` включает разрешение и получение элемента.
`query` — сумма CDP-интервалов `querySelectorAll`. Времена в мс,
медианы. Последняя колонка — медиана разностей первого `seek` и
среднего двух следующих внутри каждой попытки.

| Вставка | Троек | 1 / 2 / 3 поиска первой кнопки | query | seek | Разность |
|---|---:|---:|---:|---:|---:|
| До ввода | 72 | 72 / 0 / 0 | 3,46 | 8,69 | 1,92 |
| 18 мс | 24 | 2 / 22 / 0 | 4,91 | 38,67 | 31,90 |
| 36 мс | 24 | 0 / 21 / 3 | 5,99 | 47,38 | 40,54 |
| 70 мс | 24 | 0 / 0 / 24 | 6,86 | 98,75 | 88,98 |

Вторую и третью кнопки во всех 144 тройках нашли с первого раза.
В локальном `playwright/driver/package/lib/coreBundle.js` функции
`_retryWithProgressIfNotConnected` и `retryWithProgressAndBackoff`
начинают повторный поиск с пауз 20 и 50 мс при текущем бюджете.
При 70 мс медианы промежутков между ответом CDP и следующим запросом
составили 28,71 и 59,06 мс с учётом остальной работы. Вставка произошла
через 77,85 мс после ввода. Промежуток от вставки до отправки последнего
поиска оценён в 23,55–30,86 мс по медианам нижней и верхней границ.
Для этого длительность от вставки до `pointerdown` перенесена на оба
края `mousePressed` при близкой скорости часов. Начала часов страницы
и драйвера не вычитаются. При 36 мс в 21 случае с двумя поисками
границы −4,91…+1,59 мс допускают вставку прямо во время запроса.
В остальных трёх случаях между вставкой и третьим поиском прошло
ориентировочно 53,95–60,29 мс.

## Первая попытка на воркере

Порядок выдачи заданий в xdist неравномерен. На задержку 18 мс попали
12 первых попыток, на 36 и 70 мс по 6. Ниже фазы первого клика в
`traced` и целый шаг в `stock`. Каждая ячейка разделяет первую попытку
на воркере и следующие. Медианы в мс.

| Таймер | seek | checkElementStates | Шаг без перехвата |
|---|---:|---:|---:|
| Готово | 11,92 / 7,89 | 402,63 / 9,35 | 167,15 / 44,90 |
| 18 | 40,69 / 36,37 | 380,05 / 14,45 | 252,05 / 77,10 |
| 36 | 43,75 / 50,17 | 356,25 / 11,59 | 329,70 / 84,95 |
| 70 | 101,06 / 96,72 | 296,62 / 11,08 | 399,00 / 136,80 |

В первой попытке преобладает проверка состояния. Ожидание вставки
частично перекрывает время до доступности кадров. На остальных страницах
эффект повторного поиска отчётливее. Из-за вариации и влияния измерителя
нельзя складывать значения из разных серий. В `stock` весь процесс от
вызова Python до остановки сервера занял в медиане 8,696 с с готовыми
строками и 8,906 с с таймером. Медиана парных разностей +380 мс.
В `traced` соответственно 8,559 и 8,976 с, разность пар +255 мс.
Смена условий приложения не является оптимизацией Testence.

## Контроли и следующий опыт

Во всех 24 запусках совпали дайджесты теста, плана, вариантов, счётчики
запросов и состав по `timing.compare`. 288 подтверждённых заказов без
повторов, 1 152 нажатия и 864 утверждения. [Контроли](controls.py)
отклонили 8 повреждений диагностических данных. В копии журнала
`session-p0-late`, `test_save[2]` замена каждого отдельного клика
s5/s6/s7/s9 на событие POST 201 привела к `missing ordered UI action click`
при внешней проверке. При удалении каждого из трёх утверждений пропало
соответствующее подтверждение. Остальные 11 попыток не затронуты.

Тайм-ауты и логику действий не меняли. Следующее измерение — доля
завершения локального HTTP-сервера в полном процессе. Сравнить время
между последним запросом, `shutdown` и выходом потока при одинаковых
запросах, четырёх воркерах и явных настройках интервала опроса.

После исправления порядка импортов в `controls.py` Ruff проверил код
и форматирование 442 файлов, mypy прошёл по 141 файлу. Все 14 тестов
документации прошли за 0,70 с.

## Воспроизведение

Свежий каталог под `outputs/nd-lab48`. `previous.log` получен из прежних
артефактов ND-LAB-44. Итоги в `all.log`, `controls.log`, `docs.log`,
`{stock,traced}/times.json` и `summary.json`. Последний запуск
`stock/p5-plain-late/runs/session-p5-plain-late`. Команды из корня ветки

```powershell
$ErrorActionPreference='Stop'
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-27/ND-LAB-48'
$z="$PWD/outputs/nd-lab48"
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
uv run --no-sync python -B "$d/../ND-LAB-44/analyze.py" outputs/nd-lab44/primary *> "$z/previous.log"
$r=$LASTEXITCODE
Get-Content "$z/previous.log" -Tail 4
if($r){exit $r}
}
$env:NO_PROXY='127.0.0.1,localhost'
Invoke-SerialLab {
uv run --no-sync ruff format "$d"
uv run --no-sync python -B "$d/driver.py" "$z/pilot" late *> "$z/pilot.log"
$r=$LASTEXITCODE
Get-Content "$z/pilot.log" -Tail 10
if($r){Get-Content "$z/pilot/pytest.log" -Tail 13; exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/pairs.py" "$z" traced *> "$z/traced.log"
$r=$LASTEXITCODE
Get-Content "$z/traced.log" -Tail 14
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/pairs.py" "$z" stock *> "$z/stock.log"
$r=$LASTEXITCODE
Get-Content "$z/stock.log" -Tail 14
if($r){exit $r}
}
$env:NO_PROXY=$original
Invoke-SerialLab {
uv run --no-sync ruff format "$d"
uv run --no-sync python -B "$d/measure.py" "$z/traced" "$z/stock" *> "$z/all.log"
$r=$LASTEXITCODE
Get-Content "$z/all.log" -Tail 4
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/controls.py" "$z/traced/p0-late" *> "$z/controls.log"
$r=$LASTEXITCODE
Get-Content "$z/controls.log" -Tail 18
if($r){exit $r}
}
Invoke-SerialLab {
$dirs='src','tests','bench','scripts','examples','docs/audits/2026-12-27/ND-LAB-44/series.py','docs/audits/2026-12-27/ND-LAB-48'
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
