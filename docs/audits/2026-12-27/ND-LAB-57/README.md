# ND-LAB-57 · Когда задержка чтения возникает до входа в селектор

27 декабря 2026 года, ветка `codex/nextdish-observation-lab`, база
`77d8fba`. Windows 11 build 26300, CPython 3.13.11, Playwright 1.62.0,
Chromium 151.0.7922.34 headless. Локальные HTML и loopback. У соседней
сессии `799ce06`, S8-441, классификация привязок проверок. Этот опыт
продолжает [ND-LAB-56](../ND-LAB-56/README.md) и сопоставляет
диагностику после действия с [ожиданием кадров](../ND-LAB-50/README.md).

**В пяти длинных чтениях с внутренними метками основная задержка
возникла до входа в селектор.** В двух случаях интервал превысил
диагностический лимит 500 мс. Драйвер уже ответил ошибкой, когда
получил результат от браузера. Метод вернул пустой словарь при наличии
кнопки. Считать его признаком отсутствия элемента нельзя. Действия
не повторялись. Лимиты и код продукта не менялись.

## Два вида пауз

В [опыте](trial.py) работают штатные `element_fingerprint` и
`testence_scan=start / fingerprint / end`. На 3 и 1 000 кнопках
после каждой навигации последовательно выполняются три группы по
22 свежих чтения. Селекторы из [ND-LAB-56](../ND-LAB-56/repeat.py)
чередуются, цель последняя. Сверяем семь ожидаемых полей при каждом
чтении. На двух дополнительных документах прошли 72 проверки замены,
исчезновения, дубликатов, навигации и открытых теневых корней.

В обоих режимах пишутся интервалы Python, Node и CDP. [Таймер Node](pulse.cjs)
работает с периодом 8 мс. В `marked` дополнительно включены таймер
документа с тем же периодом и четыре метки `performance.now()`
из изолированного движка. Они показывают вход в `start`, начало и конец
формирования отпечатка и конец `end`. В `raw` обе функции измерения
в документе выключены. Чтение двух буферов в обоих режимах происходит
только после серии. Модификация применяется в пределах процесса опыта.

[Расчёт](analyze.py) сопоставляет вызовы Python и Node по ID, проверяет
совместимость часов и находит единственный `querySelectorAll` внутри
каждого чтения. Исходная точка `performance.timeOrigin` в странице
и изолированном мире должна совпадать. Для каждой команды `[s,e]`
по часам Node и вложенных меток `[a,d]` по часам документа сдвиг часов
лежит от `s−a−0,25` до `e−d+0,25` мс. Берём пересечение по всем
командам одного документа. При границах `L,U` консервативная оценка
ожидания до селектора снизу равна `max(0,a+L−s−0,25)`. Для таймера
проверяем интервал `[s−L+0,25,e−U−0,25]`. Допуск на округление 0,25 мс.
Предполагается одинаковый ход часов внутри короткой серии на документе.

Калибровка проводилась отдельно, по 132 чтения в каждом режиме.
В `spin` на одиннадцатом чтении внутри селектора добавлены 120 мс
занятости. Между первыми двумя метками измерено 120,3 и 121,8 мс.
В `queue` после десятого чтения таймер занимал поток документа на
120 мс до следующего поиска. Внутри поиска прошло 0,3 и 2,2 мс,
до входа в него не менее 116,23 и 114,67 мс. Все результаты совпали.
В `spin` отдельно возникла незапланированная пауза RPC 123 длительностью
474,31 мс с 467,87 мс до входа. Она не включена в основную выборку.

## Отдельные чтения

Четыре новых процесса по 40 навигаций. Из 10 560 чтений вернули
ожидаемый результат 10 558. Обе ошибки в `marked-1`. Серия и итоговая
сверка чтений завершились с кодом 1. Медианы по 20 документам каждого
размера включают все 66 вызовов на документ, в том числе неудачные.

| Запуск | Процесс, с | 3 кнопки, мс | 1 000 кнопок, мс | RPC от 100 мс | Максимум RPC, мс |
|---|---:|---:|---:|---:|---:|
| raw-1 | 21,505 | 262,67 | 458,06 | 5 | 416,05 |
| marked-1 | 21,221 | 258,54 | 491,13 | 5 | 510,58 |
| marked-2 | 18,267 | 240,73 | 440,28 | 0 | 45,62 |
| raw-2 | 17,569 | 235,32 | 421,67 | 0 | 46,78 |

Все длинные чтения `marked-1`, мс. Время RPC от отправки до диспетчеризации
ответа в Python. Внутри селектора учтены все четыре метки. Последний
столбец показывает максимальный перерыв таймера Node в окне CDP.

| RPC | Кнопок | RPC целиком | До входа, минимум | Внутри | Перерыв таймера страницы | Перерыв Node |
|---:|---:|---:|---:|---:|---:|---:|
| 199 | 1 000 | 510,58 | 516,78 | 1,4 | 518,05 | 18,26 |
| 478 | 1 000 | 507,72 | 512,84 | 2,8 | 515,38 | 16,75 |
| 684 | 1 000 | 404,95 | 397,14 | 2,8 | 401,70 | 16,00 |
| 895 | 3 | 296,55 | 293,40 | 0,3 | 293,48 | 16,06 |
| 1542 | 1 000 | 338,69 | 333,15 | 1,7 | 334,60 | 16,09 |

У RPC 199 (блок 1, индекс 48, `#catalog > .selected > button`)
и 478 (блок 3, индекс 47, `div.selected > button.pick:not(.gone)`)
ответ команды CDP пришёл на 11,12 и 11,83 мс позже ответа RPC в Node.
Поэтому ожидание до входа может быть длиннее RPC. В каждом случае
подтверждены лимит 500 мс, ошибка RPC и пустой отпечаток. Текст исключения
этот измеритель не сохраняет. Поздний результат не принят за успешный.

Во всех пяти окнах внутри измеряемого интервала не было ни одного
вызова таймера страницы. Время вне обработчика Node в RPC составляло
0,54–1,22 мс. В `raw-1` длинные чтения также встречаются, разложить их
по этапам внутри страницы нельзя. Источник остановки потока или задержки
планирования ещё неизвестен. Четыре запуска не позволяют установить,
как метки влияют на частоту отказа.

## Полный цикл на четырёх воркерах

[Четыре пары](orders.py) в обычном Chromium, по 12 заказов, 100 кнопок,
один браузер на воркер и новый контекст на заказ, начальное смещение 0.
Порядок режимов меняется после каждой пары. Оба режима сохраняют
трассировку и забирают буферы [после очистки](observe.py). Сравнивается
стоимость включения меток. Медианы процесса с запуском, pytest, локальной
оценкой и выходом 8,772 с без внутренних меток и 8,932 с с ними. Разности
`marked − raw` внутри пар −0,326, +1,006, −0,129 и −0,287 с.
Вывода об ускорении по этим временам нет.

[Сверка](check_orders.py) подтвердила состав четырёх пар, все 96 заказов,
384 обычных строгих клика без `force`, 288 результатов обязательных
проверок, 96 POST /save и 288 GET /state. План `session.scale/save`
проверяет последовательность `12,54,93` (`selection/a.selection`),
видимый результат Saved после нажатия Save (`visible/a.visible`) и
совпадение номера заказа и выбора в отдельном свежем чтении
(`stored/a.stored`). Проверены пустые состояния до и после, привязки
воркеров, события мыши и метки трёх выборов, порядок запросов тестового
клиента и граница ответа браузерного Fetch до окончания наблюдения UI.
Для этой границы исключено служебное чтение таймера. Используются
контракт синтетической формы и счётчики, без `x-testence-persistence`.
У каждого варианта на копиях журналов отвергнуты десять повреждений
[ND-LAB-54](../ND-LAB-54/controls.py), включая пропуск проверки, лишний
API POST и подмену Save. Для `marked` дополнительно отвергнуты смена
источника времени, потеря и перестановка меток, скрытый документ и
отсутствие таймера. Всего 25 отрицательных контролей.

В 480 чтениях отпечатка после заполнения и кликов максимум обработчика
Node 17,49 мс в `session-p1-raw`, gw3, заказ 6, s6. Медианы 4,68 и
4,52 мс в `raw` и `marked`. Отдельно у 13 проверок `checkElementStates`
длительностью от 100 мс с метками максимальный разрыв таймера страницы
не превышал 9,9 мс. Самая длинная из них заняла 410,47 мс
в `session-p1-marked`, gw1, заказ 2, s5, seq 28, шаг 462,0 мс, разрыв
9,3 мс. Такое поведение отличается от остановки таймера при чтении.

## Журналы и продолжение

Изменены файлы только в ND-LAB-57. В `outputs/nd-lab57` сохранены
`init.log`, `spin.log`, `queue.log`, `calibration.log`, `times.json`,
`raw-*.log`, `marked-*.log`, `audit.log`, `orders.log`, `check.log`
и `docs.log`. В `samples` для каждого опыта есть `.jsonl` документа
и JSON `-python`, `-node`, `-pulse` и `-analysis`. В `orders` находятся
`times.json`, `summary.json` и каталоги процессов с `gw*.clocks`,
трассами и доказательствами. Последний полный запуск
`orders/p3-raw/runs/session-p3-raw`. Последний контроль `samples/queue`.

Следующая гипотеза — различить долгую задачу основного потока рендерера
и перерыв перед её запуском. На этих же документах сопоставить
`PerformanceObserver` для `longtask` с отметками селектора и перерывами
таймера, проверить на `spin` и `queue`. Если причина не видна через
наблюдатель, измерить границы задач рендерера через Chromium Tracing,
сохраняя только времена и типы событий. Отдельный вопрос для ядра —
фиксировать причину пустого диагностического снимка при превышении
лимита без повторного вызова и без подмены обязательной проверки.

Ruff прошёл на 441 файле, mypy на 141. Все 14 тестов документации прошли за 0,58 с. Полный pytest в этом опыте не запускался.

Команды из корня ветки с новым `$z`. Для повторного анализа используются существующие журналы.

```powershell
$ErrorActionPreference='Stop'
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-27/ND-LAB-57'
$z="$PWD/outputs/nd-lab57"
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
uv run --no-sync ruff format "$d"
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync ruff check "$d" --fix
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/trial.py" "$z/samples" init *> "$z/init.log"
$r=$LASTEXITCODE
Get-Content "$z/init.log" -Tail 15
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/trial.py" "$z/samples" spin 1 *> "$z/spin.log"
$r=$LASTEXITCODE
Get-Content "$z/spin.log" -Tail 15
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/trial.py" "$z/samples" queue 1 *> "$z/queue.log"
$r=$LASTEXITCODE
Get-Content "$z/queue.log" -Tail 15
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/orders.py" "$z/orders" *> "$z/orders.log"
$r=$LASTEXITCODE
Get-Content "$z/orders.log" -Tail 15
if($r){exit $r}
}
$env:NO_PROXY=$original
Invoke-SerialLab {
uv run --no-sync python -B "$d/analyze.py" "$z/samples" spin queue *> "$z/calibration.log"
$r=$LASTEXITCODE
Get-Content "$z/calibration.log" -Tail 15
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/check_orders.py" "$z/orders" *> "$z/check.log"
$r=$LASTEXITCODE
Get-Content "$z/check.log" -Tail 15
if($r){exit $r}
}
Invoke-SerialLab {
$dirs='src','tests','bench','scripts','examples',$d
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

Серия чтений и её анализ запущены отдельными командами с теми же переменными. На записях этого опыта обе вернули код 1. После отказа первой анализ выполняется в отдельной сессии с тем же каталогом.

```powershell
$env:NO_PROXY='127.0.0.1,localhost'
Invoke-SerialLab {
$times=@()
foreach ($name in 'raw-1','marked-1','marked-2','raw-2'){
    $watch=[Diagnostics.Stopwatch]::StartNew()
    uv run --no-sync python -B "$d/trial.py" "$z/samples" $name 20 *> "$z/$name.log"
    $r=$LASTEXITCODE
    $watch.Stop()
    $times+=[pscustomobject]@{name=$name;sec=$watch.Elapsed.TotalSeconds;code=$r}
    $times | ConvertTo-Json | Set-Content "$z/times.json" -Encoding utf8
    Get-Content "$z/$name.log" -Tail 4
    if($r -and !(Test-Path "$z/samples/$name-python.json")){exit $r}
}
if($times.code -ne 0){exit 1}
}
```

```powershell
Invoke-SerialLab {
uv run --no-sync python -B "$d/analyze.py" "$z/samples" spin raw-1 marked-1 marked-2 raw-2 *> "$z/audit.log"
$r=$LASTEXITCODE
Get-Content "$z/audit.log" -Tail 15
if($r){exit $r}
}
```
