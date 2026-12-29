# ND-LAB-26 · Размер скрипта прямого чтения и проверка журнала

27 декабря 2026 года, `codex/nextdish-observation-lab`, база
`a928cb00d56a739ff5068b02dab91d1476006be8`. Windows 11 build 26300,
CPython 3.13.11, Playwright 1.62.0, один воркер Chromium headless.
Локальная форма на 127.0.0.1. По очереди соседней ветки
`codex/outcome-scopes` на `85e8dd5` проверка типов в доказательствах
идёт отдельно в S8-374. Здесь границы проверки задаёт конкретный
синтетический сценарий, без изменений формата отчётов Testence.

## Опыт

В [ND-LAB-25](../../2026-12-26/ND-LAB-25/README.md) редкая задержка
совпала с паузой таймера страницы при получении отпечатка. Проверили
стоимость обычного чтения. В [compare.py](compare.py) до начала замеров
из `_DIRECT_FINGERPRINT` удалили отступы и строки комментариев JS.
Размер UTF-8 уменьшился с 2 800 до 1 869 байт. Это размер исходного
текста, без обёрток протокола. Обе стороны заново ищут узел и
запрашивают все семь полей после каждой проверки. Тайм-ауты,
локаторы, аргументы, настройки записи доказательств совпадают.

Контроль по ND-LAB-25 (`short`) сверил 48 сценариев и 4 988 событий.
Обе стороны использовали исходный скрипт. В контрольном прогоне
менялась таблица полей ND-LAB-24, в сравнение скриптов он не входит.

На двух документах с разным текстом оба скрипта дали те же словари,
что `Locator.evaluate_all`. Проверены первый из дубликатов, замена
с изменением роли, атрибутов и классов, второй дубликат, два уровня
открытых shadow roots и отсутствие совпадений после удаления.
В пилоте на каждый размер по 40 пар после двух прогревочных пар.
Перед каждым блоком менялось значение поля. Для 30 свежих чтений
медианы на 2 группах 48,181 → 46,295 мс, изменение суммы −1,96%.
На 100 группах 44,815 → 46,207 мс, изменение суммы +2,04%.

## Полный цикл

[Сценарий ND-LAB-22](../../2026-12-26/ND-LAB-22/cycle.py)
и [сверка ND-LAB-24](../../2026-12-26/ND-LAB-24/browser.py).
От открытия клиента до завершения независимой проверки включены
переход, ввод, 31 проверка обновления, клик, видимое подтверждение
и чтение сохранённого состояния. Старт браузера и закрытие клиента
вне замера. Для каждой формы два свежих процесса со сменой сторон
`arm`. В процессе четыре прогрева, 20 измеренных пар с чередованием
порядка и четыре сценария с внесённым дефектом. Каждая сторона
одинаково часто занимает каждую позицию в четвёрках. Без отсечения
медленных шагов. В таблице мс, p95 включительный, изменение суммы
относительно исходного варианта. Отрицательный знак означает ускорение.

| Группы и участок | p50 | p95 | Изменение суммы | Быстрее |
|---|---:|---:|---:|---:|
| 2, 30 отпечатков | 46,73 → 49,76 | 56,40 → 57,64 | +3,76% | 16/40 |
| 2, 30 проверок целиком | 162,26 → 175,45 | 200,64 → 210,56 | +12,46% | 13/40 |
| 2, весь цикл | 338,08 → 342,30 | 371,49 → 382,16 | +5,61% | 15/40 |
| 100, 30 отпечатков | 61,03 → 57,13 | 71,61 → 77,77 | −1,81% | 20/40 |
| 100, 30 проверок целиком | 245,41 → 241,79 | 283,00 → 300,49 | −0,13% | 19/40 |
| 100, весь цикл | 745,17 → 711,07 | 989,59 → 1 080,41 | +0,52% | 18/40 |

**Решение — оставить исходный скрипт.** Обе серии на короткой
форме дали рост суммы времени на отпечатки (+4,73% и +2,77%).
На длинной форме выигрыш на отпечатках не сократил общую сумму
цикла ни при одном распределении сторон (+0,94% и +0,08%).
На 100 группах медиана парной разности цикла +26,44 мс, хотя
две отдельные медианы выглядят выгодно для сокращённого скрипта.
По этому опыту нельзя приписать всю разницу размеру скрипта.

В `2-0` у `ok-0-5-1` на `s33`, `unit/preview.29`, весь шаг занял
516,7 мс. Внутри `element_fingerprint` прошло только 3,499 мс,
а все вызовы `emit` за полный цикл заняли 29,266 мс. Сам цикл
занял 884,693 мс. Здесь, в отличие от ND-LAB-25, пауза была вне
чтения отпечатка. Не записывали транспорт в этой серии, поэтому
различить ожидание видимости, работу драйвера и планирование
процессов в этом эпизоде нельзя. В 4 800 измеренных чтениях
максимум 4,881 мс. Среди 5 600 измеренных шагов порог 300 мс
также пересекли 12 ожиданий результата, четыре ввода и два клика.

## Проверка доказательств

В четырёх сериях 192 сценария, 19 952 события, 6 328 привязок
к файлу и строке проверки. Все 5 760 отпечатков предварительного
просмотра сверены по семи полям сразу после сценария. Для `unit`
сверены `updated`, `preview.0`…`preview.29`, `saved` и `persisted`.
Проверены доверенный ввод, клик `s34` и отправка формы, единственная
запись всех значений и отдельное свежее чтение без кеширования.
У `wrong-ui` ожидался отказ `saved` на `s35` без последующего
чтения. При изменении соседнего поля (`neighbor`) видимый результат
правильный, отказывает `persisted`. Все такие дефекты обнаружены.
Непредусмотренных падений нет.

На каждой серии старый протокол отклонил 13 искажений, включая
пропуск клика и подмену типа проверки с `ui` на `api`.
[receipts.py](receipts.py) проверил ещё семь отдельных изменений
на копиях событий `ok-0-0-1`. Для каждого сначала воспроизведён
пропуск по `cycle.verify` и `review.check_content` из ND-LAB-22,
затем подтверждён отказ по новому критерию.

- У клика изменён производитель на `ApiClient.post` при сохранённом
  имени `click` либо класс движка на `ApiClient`.
- В начало ввода добавлено ослабление проверки.
- У первого отпечатка подменена роль при сохранённых ID и тексте.
- По отдельности записана единица вместо логических `exact` и
  `matched`, а также `true` вместо целого числа попыток чтения.

Это усиление проверки синтетической серии. Изменений штатного
анализатора, движка или публичных контрактов в ND-LAB-26 нет.
Полная регрессия той же версии продукта приведена в
[ND-LAB-24](../../2026-12-26/ND-LAB-24/README.md).

## Воспроизведение

В корне рабочей копии, PowerShell 7, в новом каталоге.
В `outputs/nd-lab26` находятся журналы, в каждом из `2-0`, `100-0`,
`100-1`, `2-1` есть `cycles.jsonl` и `source/run.jsonl`. Последний
run ID `source`, серия `2-1`. Сводка в `report.log`, проверка подмен
в `receipts.log`. В сводке всегда сначала исходный вариант, затем
сокращённый. В логах отдельных запусков строки ND-LAB-24 следуют
порядку `arm`, для серий с суффиксом `-1` он обратный.

```powershell
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$env:NO_PROXY='127.0.0.1,localhost'
$ErrorActionPreference='Stop'
$d='docs/audits/2026-12-27/ND-LAB-26'
$z="$PWD/outputs/nd-lab26"
New-Item -ItemType Directory -Path "$z/tmp" | Out-Null
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
git show 87ff79b:src/testence/evidence/sanitize.py | Set-Content -Encoding utf8NoBOM "$z/old_sanitize.py"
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
    uv run --no-sync python -B "docs/audits/2026-12-26/ND-LAB-25/capture.py" "$z" short 2 *> "$z/short.log"
    Get-Content "$z/short.log" -Tail 6
    if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
    uv run --no-sync python -B "$d/compare.py" *> "$z/pilot.log"
    Get-Content "$z/pilot.log" -Tail 10
    if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
    foreach($pair in '2-0','100-0','100-1','2-1'){
        $size,$reverse=$pair.Split('-')
        uv run --no-sync python -B "$d/compare.py" "$z" $size $reverse *> "$z/$pair.log"
        Get-Content "$z/$pair.log" -Tail 6
        if($LASTEXITCODE){exit $LASTEXITCODE}
    }
    uv run --no-sync python -B "$d/compare.py" "$z" *> "$z/report.log"
    if($LASTEXITCODE){exit $LASTEXITCODE}
}
uv run --no-sync python -B "$d/receipts.py" "$z/2-0" "$z/100-0" "$z/100-1" "$z/2-1" *> "$z/receipts.log"
Get-Content "$z/receipts.log"
if($LASTEXITCODE){exit $LASTEXITCODE}
Invoke-SerialLab {
    uv run --no-sync pytest -q tests/test_fingerprint_roles.py tests/test_fingerprint_reuse.py -p no:cacheprovider --basetemp="$z/focused" --tb=short *> "$z/focused.log"
    Get-Content "$z/focused.log" -Tail 10
    if($LASTEXITCODE){exit $LASTEXITCODE}
}
@"
from pathlib import Path
import json
for label in ("2-0","100-0","100-1","2-1"):
    path=Path("outputs/nd-lab26")/label
    rows={r["case"]: r for line in (path/"cycles.jsonl").read_text().splitlines() if (r:=json.loads(line))["fault"]=="ok" and r["i"]>=0}
    steps=[]
    for line in (path/"source/run.jsonl").read_text(encoding="utf-8").splitlines():
        e=json.loads(line)
        if e["kind"]=="step.end" and e["test"] in rows:
            step=int(e["step"][1:])
            t=e["duration_ms"]
            r=rows[e["test"]]
            if 4<=step<=33 and t>100:
                print(label,r["case"],e["step"],t,r["times"][step-4],r["write"],r["cycle"])
            if t>=300:
                steps.append(step)
    print(label,steps)
"@ | uv run --no-sync python -
$dirs='src','tests','bench','scripts','examples','docs/audits/2026-12-27/ND-LAB-26'
uv run --no-sync ruff format --check @dirs
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync ruff check @dirs
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync mypy src scripts
Invoke-SerialLab {
    uv run --no-sync pytest -q tests/test_documentation.py -p no:cacheprovider --basetemp=outputs/nd-lab26/tmp/docs --tb=short *> outputs/nd-lab26/docs.log
}
```

## Регрессия и следующая гипотеза

Профильная регрессия `focused.log` прошла, 103 теста за 8,37 с.
Ruff проверил формат 436 файлов и не нашёл нарушений, mypy прошёл
на 141 файле. Все 14 тестов документации прошли за 0,54 с (`docs.log`).

Следующий кандидат для замера — стоимость сборки строгого локатора
в `expect_text` на Python. Измерить отдельно `_locate`, `filter`,
`text_collection`, ожидание видимости и получение отпечатка на том
же пути. Для повторяющихся локаторов сравнить затраты после навигации
и в серии из 30 проверок. Если заметна именно сборка, проверить
возможность сократить промежуточные вызовы при точном совпадении
итогового селектора. Проверить неоднозначные узлы, скрытые значения,
кавычки в данных, iframe и замену документа. Не переносить результаты
между проверками и не упрощать правила видимости или строгости.
Контроль в новом каталоге с блокировкой из раздела воспроизведения

```powershell
$z="$PWD/outputs/nd-lab27"
New-Item -ItemType Directory -Path "$z/tmp" | Out-Null
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$env:TESTENCE_DEBUG_PORT='0'
$env:NO_PROXY='127.0.0.1,localhost'
git show 87ff79b:src/testence/evidence/sanitize.py | Set-Content -Encoding utf8NoBOM "$z/old_sanitize.py"
Invoke-SerialLab {
    uv run --no-sync python -B docs/audits/2026-12-26/ND-LAB-25/capture.py "$z" short 2 *> "$z/short.log"
}
```
