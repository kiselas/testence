# ND-LAB-40 · Идентичность цели и размер HTML на ста строках

27 декабря 2026 года, `codex/nextdish-observation-lab`, база `94cd5c3`.
Windows 11 build 26300, CPython 3.13.11, Playwright 1.62.0, один воркер,
локальный Chromium headless. В S8-404 (`b80b844`) соседняя сессия
исследует правила сетевого ожидания. Здесь фильтры и время ожидания
не меняются. Продолжение [ND-LAB-39](../ND-LAB-39/README.md).

## Два разных клика с одинаковым описанием

При замере подготовки строк для доказательств обнаружена коллизия.
В Playwright пропуск фильтра имени и поиск по пустому доступному
имени приводят к разным локаторам. На странице с кнопкой Save и
кнопкой без имени `Target("role", "button", nth=0)` выбирает первую.
`Target("role", "button", name="", nth=0)` выбирает вторую. До
исправления [Target.describe](../../../../src/testence/engine/protocol.py)
возвращал для обеих `role='button' nth=0`. Обе кнопки в синтетическом
примере показывают одинаковое подтверждение Saved.

На базе новый [тест окна действий](../../../../tests/test_ui_action_windows.py)
воспроизвёл два ошибочных решения при успешном исполнении двух сохранений.
Клики s3 и s6 приходились на `anonymous`. Для `a.one` и `a.two` проверка
приняла широкий адрес вместо фактического узкого (код 0 вместо 10).
С явным `name=''` в обоих правилах отклонила правильную привязку
(10 вместо 0). [Тест хранилища](../../../../tests/test_fingerprint_reuse.py)
показал третий дефект. При `fingerprints: once` и смене родительской
группы в `within` шаг s2 получил `fingerprint_kept=stored` и сохранился
отпечаток `first` вместо `second`.

Исправление сохраняет явно заданное пустое имя на любой глубине. Строка
строится без промежуточного списка. Кэша адресов, DOM, отпечатков или
результатов наблюдения не добавлено. Правила сравниваются как прежде,
запрещённая подмена теперь даёт отказ по обоим ID. В тесте групп
оба клика доверенные, отпечатки последовательно `first` и `second`.
Значения планов пользователей и старые журналы не переписывались.
Старые адреса без фильтра могут оставаться неоднозначными. Если в
сценарии было пустое имя, сверить утверждённые цели, получить свежие
отпечатки и повторить исполнение. Это отражено в инструкциях
[RU](../../../ru/ui-quality.md) и [EN](../../../en/ui-quality.md).

Первичный запуск `red.log`, 3 падения за 12,31 с. После исправления
`green.log`, 3 успешных проверки за 12,54 с. ID в `outputs/nd-lab40`,
журналы под каталогами соответствующих тестов в `red` и `green`.

| Сценарий | До | После |
|---|---|---|
| План без фильтра имени | `r-20261227-093459-503d63` | `r-20261227-093544-751350` |
| План с пустым именем | `r-20261227-093504-2edc54` | `r-20261227-093549-f78273` |
| Смена родительской группы | `r-20261227-093458-4bde84` | `r-20261227-093544-d45cbb` |

## Цена формирования адреса

[describe.py](describe.py) сравнивает старую функцию, новую функцию
из исходников и отдельную быструю ветвь для простого точного адреса.
Для каждого вида 12 измерений по 30 000 вызовов, чередование порядка
и направления. Медиана наносекунд за вызов по `actual.log`.
В последнем столбце число более быстрых серий новой функции против
старой. Это стоимость построения строки, без чтения страницы.

| Цель | До | После | Отдельная ветвь | Выигрыши из 12 |
|---|---:|---:|---:|---:|
| CSS | 402,7 | 346,0 | 363,5 | 12 |
| Роль с именем | 702,1 | 616,0 | 713,2 | 10 |
| Подстрока | 534,9 | 472,7 | 718,2 | 11 |
| Поле в группе | 1158,0 | 947,3 | 967,1 | 11 |
| Кнопка в строке таблицы | 2626,5 | 2310,7 | 2815,9 | 12 |

Вариант с отдельной ветвью оказался дороже на нескольких видах целей.
Проверены 1458 комбинаций вида, текста, кавычек, имени, позиции,
точности и вложенности. Отличие от старого формата разрешено только
для пустой строки в поле имени. Первичные числа на копии кандидата
в `describe.log`, итоговые на коде пакета в `actual.log`.

## Полные циклы со старым и новым описанием

[live.py](live.py) подставляет старый или текущий `Target.describe`
на время одного сценария, оставляя реальный Playwright и сервер.
По две серии с обратным назначением на размер, по 40 пар на размер.
В этом опыте нет целей с пустым именем, строки доказательств должны
совпадать. В таблице медиана и p95 полного цикла в мс. Последние
столбцы показывают медиану разностей B−A, число выигрышей B и
изменение суммы в каждом размере.

| Строк | A, исходный | B, новый | Δ пары, мс | B быстрее из 40 | Сумма A → B, с | Δ суммы |
|---|---:|---:|---:|---:|---:|---:|
| 2 | 509,43 / 582,45 | 506,69 / 596,87 | +0,012 | 20 | 20,804 → 20,733 | −0,34% |
| 100 | 854,52 / 1971,12 | 868,37 / 1952,95 | +16,952 | 19 | 42,790 → 42,214 | −1,35% |

По тридцати повторным проверкам на страницу сумма снизилась с 12,383
до 12,249 с на двух строках и с 14,466 до 14,359 с на ста. У каждой
стороны по десять длинных POST на большой форме. Разница суммы
`wait` на ста строках −737 мс превышает разницу полных циклов
−576 мс. По этим сериям нельзя приписать небольшое уменьшение суммы
форматированию адресов. Доказаны ускорение отдельной функции и
исправление идентичности. Прирост всего прогона остаётся неподтверждённым.

## Контроль длины документа

В [lengths.py](lengths.py) и [verify_lengths.py](verify_lengths.py)
все 100 групп остаются на месте во всех циклах. В `steady` после
документа всегда идёт комментарий из 28 012 байт вместе с ограничителями.
В `vary` чередуются отсутствие комментария и 56 024 байта, с обратным
назначением в другой серии. Средняя длина в обоих режимах 86 341 байт.
Проверены хеш и размер каждого ответа перед передачей, а также
равенство общего числа байтов. В каждой серии отвергнуты изменения
длины, её типа и хеша. Проверки проводились до изменения `Target`.

Четыре серии выполнены последовательно в порядке `vary-0`,
`steady-1`, `steady-0`, `vary-1`. По 80 измеренных сохранений на
режим. В ячейках времени — медиана и p95 в мс. `wait` от конца
отправки до начала получения заголовков POST по CDP. `cycle` от
начала работы с API-клиентом перед переходом до конца отдельной
проверки. Суммы в секундах.

| Режим | Переход | wait | cycle | Сумма wait | Сумма cycle | Длинные POST |
|---|---:|---:|---:|---:|---:|---:|
| Постоянная длина | 198,76 / 245,62 | 70,62 / 707,02 | 966,75 / 1543,95 | 16,207 | 87,408 | 20 |
| Переменная длина | 177,58 / 254,52 | 52,94 / 1052,05 | 891,49 / 1782,59 | 19,387 | 85,436 | 20 |

Во всех четырёх сериях задержались ровно десять четвёртых позиций
из десяти, порог от 300 мс. Сумма циклов при чередовании длины
уменьшилась на 2,26%, а сумма ожиданий ответа выросла на 19,62%.
Интервалы от первой команды запуска до ответа на последний `close`
вместе с прогревом и отрицательными контролями составили 114,98 и
111,83 с. Длина сама по себе не воспроизвела исчезновение длинных
пауз при чередовании настоящих больших и малых форм из ND-LAB-39.
Изменять HTML или порядок выполнения в Testence по этим данным
оснований нет.

## Регрессия и обнаруженный разрыв

На `a69c871` полный pytest в новом процессе, `full.log` и
`runs/r-20261227-093958-ac07f5/run.jsonl`. Прошли 3107 тестов
за 1851,26 с. Четыре пропуска совпали по ID с прогоном
`r-20261227-003325-30c2db` из ND-LAB-34, два теста файловых
ссылок и два дерева процессов. Прежнее предупреждение
`pytest_plugin.py:768` в синтетическом тесте защиты параметра в ID.
Примеры в `examples.log` и `runs/r-20261227-101052-39312e/run.jsonl`,
пять прошли, один пропуск за 13,42 с. Ruff проверил 440 файлов
и mypy 141 до добавления следующего диагностического сценария.
Проверки документации в `docs.log`, 14 за 0,68 с.

На фоне наблюдений S8-405 (`44508c4`) об источнике сетевых
доказательств на копии синтетического журнала `fresh-valid`
из ND-LAB-34 проверена дополнительная запись клиента после
подтверждения на экране. Затем [repair_gap.py](repair_gap.py)
воспроизвёл эффект в Chromium с настоящим локальным POST.
Один воркер, `repair.log` и `repair/runs/r-20261227-101111-cc3c86/run.jsonl`.
В `reference` браузерный POST и отдельный GET корректно дали
`verified`. В `repaired` проверка `a.visible` прошла на seq 59,
шаг завершён на 60. На 61 GET показал `stored=false`, на 62
клиент теста выполнил POST, на 63 записана привязка
`persistence.write` к прежнему клику, на 64 GET показал
`stored=true`. Утверждение `a.stored` на 66 и оценка плана
дали ложное подтверждение сохранения через UI. Успешное исполнение
здесь ожидаемо, статус `verified` ошибочен. На `a69c871`
проверка адреса уже исправлена, интервал до независимого чтения
ещё требует отдельной защиты. Следующий опыт ND-LAB-41 должен
отвергнуть `repaired`, сохранив `reference`, результат исполнения
и обе привязки.

## Сверка и воспроизведение

[Измеритель ND-LAB-39](../ND-LAB-39/mixed.py) дополнен необязательным
обработчиком документа для матрицы длины. Старый режим по-прежнему
выполняет заданный порядок форм. Для полных сохранений берутся
документы с loopback-сервера 127.0.0.1. Каждый браузерный запуск
содержит 4 прогрева, 40 измерений и 4 дефекта. Два `wrong-ui`
останавливаются на s35 без GET и два `neighbor` отвергаются при
независимом чтении. Сверены проекции 4988 событий с 1582 привязками
каждой серии с эталоном соответствующего размера из ND-LAB-38.
Зафиксированы `unit/updated`, все тридцать `unit/preview.0` …
`unit/preview.29`, клик s34, видимое подтверждение `unit/saved`
s35 и `unit/persisted` по отдельному GET без кэша. Ввод, клик и
отправка доверенные, передаётся ровно одна полная форма. Сверены
выражения диагностических чтений, в том числе сохранены отрицательные
контроли подмены UI через API. Проверены 14 064 команды для
опыта с HTML и 13 965 для сравнения описаний. Время и порт не сравниваются побайтно.

Артефакты под `outputs/nd-lab40`. Для повторения выбрать новый каталог.
`compare.log` и `live.log` требуют также артефакты `outputs/nd-lab38`.
По сериям записаны `cycles.jsonl`, `python.json`, `driver.json`,
`server.json`, `network.json`, `timer.json`, `spans.json`,
`diagnostics.json`, `validated.json` и `source/run.jsonl`.
Последний запуск матрицы `ab2/base/aa100-1Wire`, журнал `source`.
В имени каталога `aa100` сохранена старая метка транспорта, размер
из `cycles.jsonl` проверяется по сценарию. Для короткой формы это 2.

Серии длины исполнены на базе. Для повторения первоначальных отказов
нужны исходники пакета `94cd5c3` с новыми тестами, для остальных
проверок пакет `a69c871`. Команды для двух версий ниже сгруппированы
по этапам. В `describe.py` первая копия кандидата после опыта заменена
на импорт фактической функции, итоговая версия записывает `actual.log`.

```powershell
$ErrorActionPreference='Stop'
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-27/ND-LAB-40'
$z="$PWD/outputs/nd-lab40"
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
New-Item -ItemType Directory -Path "$z/vary/html","$z/steady/html" | Out-Null
foreach($item in 'vary-0','steady-1','steady-0','vary-1') {
    $pattern,$r=$item.Split('-')
    uv run --no-sync python -B "$d/lengths.py" "$z" $pattern $r *> "$z/$item.log"
    Get-Content "$z/$item.log" -Tail 6
    if($LASTEXITCODE){exit $LASTEXITCODE}
}
}
$env:NO_PROXY=$original
Invoke-SerialLab {
uv run --no-sync pytest -q tests/test_ui_action_windows.py tests/test_fingerprint_reuse.py -k empty_accessible_name -p no:cacheprovider --basetemp="$z/red" --tb=short *> "$z/red.log"
Get-Content "$z/red.log" -Tail 30
if($LASTEXITCODE -ne 1){throw "Check red baseline"}
uv run --no-sync python -B "$d/verify_lengths.py" "$z" *> "$z/compare.log"
Get-Content "$z/compare.log" -Tail 12
if($LASTEXITCODE){exit $LASTEXITCODE}
}
# На a69c871 с лабораторными скриптами
Invoke-SerialLab {
uv run --no-sync pytest -q tests/test_ui_action_windows.py tests/test_fingerprint_reuse.py -k empty_accessible_name -p no:cacheprovider --basetemp="$z/green" --tb=short *> "$z/green.log"
Get-Content "$z/green.log" -Tail 16
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync python -B "$d/describe.py" *> "$z/actual.log"
Get-Content "$z/actual.log" -Tail 6
if($LASTEXITCODE){exit $LASTEXITCODE}
}
$env:NO_PROXY='127.0.0.1,localhost'
Invoke-SerialLab {
New-Item -ItemType Directory -Path "$z/ab2/base","$z/ab100/base" | Out-Null
foreach($item in '2-0','100-1','100-0','2-1') {
    $n,$r=$item.Split('-')
    uv run --no-sync python -B "$d/live.py" "$z" $n $r *> "$z/live-$item.log"
    Get-Content "$z/live-$item.log" -Tail 4
    if($LASTEXITCODE){exit $LASTEXITCODE}
}
uv run --no-sync python -B "$d/live.py" "$z" *> "$z/live.log"
Get-Content "$z/live.log" -Tail 5
if($LASTEXITCODE){exit $LASTEXITCODE}
}
$env:NO_PROXY=$original
Invoke-SerialLab {
$dirs='src','tests','bench','scripts','examples','docs/audits/2026-12-27/ND-LAB-39/mixed.py','docs/audits/2026-12-27/ND-LAB-40'
uv run --no-sync ruff format --check @dirs
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync ruff check @dirs
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync mypy src scripts
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync pytest -q tests/test_documentation.py -p no:cacheprovider --basetemp=outputs/nd-lab40/tmp/docs --tb=short *> outputs/nd-lab40/docs.log
Get-Content "$z/docs.log" -Tail 4
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/full" --tb=short --durations=12 *> "$z/full.log"
$r=$LASTEXITCODE
Get-Content "$z/full.log" -Tail 18
if($r){exit $r}
uv run --no-sync pytest examples -q --testence-headless -p no:cacheprovider --basetemp="$z/examples" --tb=short *> "$z/examples.log"
Get-Content "$z/examples.log" -Tail 6
if($LASTEXITCODE){exit $LASTEXITCODE}
}
$env:NO_PROXY='127.0.0.1,localhost'
Invoke-SerialLab {
uv run --no-sync ruff format "$d/repair_gap.py"
uv run --no-sync ruff check "$d/repair_gap.py"
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync python -B "$d/repair_gap.py" "$z/repair" *> "$z/repair.log"
Get-Content "$z/repair.log" -Tail 10
if($LASTEXITCODE){exit $LASTEXITCODE}
}
$env:NO_PROXY=$original
```
