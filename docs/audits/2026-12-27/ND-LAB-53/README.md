# ND-LAB-53 · Проверка первого сохранённого чтения

27 декабря 2026 года, ветка `codex/nextdish-observation-lab`, база
`3f367a6`, исправление `ba7612e`. Windows 11 build 26300,
CPython 3.13.11, Playwright 1.62.0, локальный Chromium headless,
четыре воркера и loopback для матрицы сохранений.

## Дефект

В [ND-LAB-52](../ND-LAB-52/README.md) действия и независимые проверки
дают одинаковые исходы в двух сборках Chromium. При повторном опросе
Testence проверяет каждый реальный вызов, а в журнал пишет только первый
и последний, с общим количеством попыток у последнего. При разборе
`stored/a.stored` у `audit/save` проверялся хеш последнего GET. Первое
событие учитывалось по позиции, принадлежности попытке и `write_id`.
Поэтому читатель принимал противоречивое свидетельство о первом запросе.

Например, в `outputs/nd-lab52/pilot/runs/fresh-pilot` у `stable` события
`gw1:27` и `gw1:28` относятся к одной записи. У `delayed` первое чтение
`gw1:60` возвращает false, последнее `gw1:61` возвращает true.
[Контроль](faults.py) после загрузки журнала отдельно меняет метод первого
запроса на HEAD, дописывает к адресу `-other`, добавляет первому вызову
итоговый счётчик или подставляет null вместо ответа. В 12 запусках
с четырьмя воркерами, на двух вариантах и четырёх изменениях получено
**96 ложных подтверждений из 96**. Внешняя проверка плана также
не видела ошибок у изменённого варианта. Это модификации копий в памяти.
Манифесты и исходные файлы оставлены без изменений.

## Исправление

В [ReadGuard](../../../../src/testence/persistence.py) сохраняются ID
и уже вычисленный хеш замаскированных полей первого чтения. При нескольких
вызовах поля `first_read_id` и `first_read_digest` попадают в oracle и
его assertion. Для одного вызова формат остался прежним. Дополнительных
запросов и повторных действий нет. Схема
[evidence](../../../../src/testence/contracts/schemas/evidence.schema.json)
проверяет парность полей и минимум два вызова. Условия отражены в
[ADR 0040](../../../en/adr/0040-reviewed-persistence.md) и схемах
[RU](../../../ru/evidence-schema.md), [EN](../../../en/evidence-schema.md).

При повторном разборе первый запрос должен быть GET по тому же адресу,
без итогового счётчика, с ответом либо с ошибкой транспорта. Для новых
записей сверяются ID и хеш первого события. Допустимы изменения состояния
между ответами, а также восстановление после ошибки. При отказе
`missing or changed first fresh read` сохраняется результат клика и
`visible/a.visible`, исполнение может пройти, но подтверждения
`a.stored` нет. Без обоих полей старый формат позволяет только проверку
структуры первого чтения. Доказать исходное содержимое старого тела
или исключить согласованное удаление обеих ссылок нельзя. Промежуточные
ответы в архив не добавляются.

[Регрессии](../../../../tests/test_persistence.py) на базе дали 15 падений,
один контроль прошёл. Включены 12 одиночных повреждений событий, два
случая неполной ссылки и проверка совместимости после удаления новых
полей. Причины у последних трёх связаны с отсутствием полей на базе.
Первый целевой прогон после исправления дал 17 passed, затем 119 passed
за 38,54 с по сохранениям и переходам. На тех же старых журналах
после исправления **0 ложных подтверждений из 96**.

## Матрица и время

[Запуск](run.py) берёт два локальных снимка через `git archive` и
проверяет идентичность обвязки между ними. Чередуются шесть пар,
одна сборка Chromium, четыре воркера, один браузер на воркер и новый
контекст на попытку. Все 48 браузеров подтверждены по имени процесса.
У `stable` и `delayed` исправленные журналы содержат новые поля,
у исходных поля отсутствуют. Все 12 запусков сопоставлены по плану,
тесту, проекциям шагов, именам и результатам 22 вариантов, привязкам,
счётчикам записей и причинам отказов, как в ND-LAB-52.

Во всех 264 попытках выполнен строгий клик Save и две проверки,
без повторов действия. Всего 528 привязок и 288 записей.
На процесс четыре `verified`, 16 `unverified`, один `violated` и
один `inconclusive`. Три предусмотренных падения pytest, код 1,
локальная оценка assurance вернула 10. У `client-repair`
по-прежнему выявлена запись теста между кликом и свежим чтением.
В каждом снимке разбор подтверждает также отказ при двух переносах
принадлежности POST на завершённые попытки, как в ND-LAB-42.
Последние процессы `fresh-p5-new` и `fresh-p5-base`.

На шести новых журналах к четырём типам повреждений добавлены изменение
тела ответа и ID первого события. Все **72 из 72** копий отклонены.
Для обеих групп журналов после исправления проверены основной отчёт,
независимая сверка плана в двух экземплярах и повторная сверка после
изменения события в уже загруженном отчёте. У 21 прочей попытки в каждом
запуске модель осталась прежней.

| Время отдельного процесса | База | Исправление |
|---|---:|---:|
| Медиана, с | 10,903 | 10,659 |
| Сумма, с | 65,422 | 63,757 |

Медиана парной разницы −330 мс, исправление быстрее в 4 из 6 пар.
Время включает запуск, проверку и закрытие стенда. Ухудшения медианы
выше порога ADR 0040 в этом опыте нет. Разное число опросов во всех
шести парах и ожидаемые дефекты оставили `wall_change_pct` пустым.
По этой серии нельзя заключить, что проверка ускоряет исполнение.

## Полнота и регрессия

По мотивам S8-436 и S8-437 (`b731d04` и `ef6684c`) соседней ветки
отдельный [контроль матрицы](contract.py) проверяет все снимки
`collection.end` по каждому воркеру, порядок имён и совпадение полных
объявлений со стартом и окончанием. Эталон требований берётся из
`PLAN` матрицы, включая типы значений и правило сохранения. В 24 запусках
ND-LAB-52 и ND-LAB-53 сверены 96 списков, 2 112 строк сборки и 528 пар
начала и конца. Пропусков нет. На копии отклонены шесть замен параметров,
ожидаемого значения, обязательности, варианта, claim и метода записи.
Это локальная проверка данного опыта. Алгоритм сравнения времени Testence
в этой ветке не менялся.

В `outputs/nd-lab53` лежат `red.log`, `before.log`, `green.log`,
`focused.log`, `legacy.log`, `pairs.log`, `review.log`, `after.log`,
`contract.log`, `full.log`, `examples.log` и `docs.log`. Снимки кода
и запуски в `pairs`. Для сравнения статусов с ND-LAB-49 использованы
мультимножества `(test,status)` из `test.end`.

* `runs/r-20261227-143738-b53966/run.jsonl` на `ba7612e` — 3 159 passed,
  4 skipped, одно предупреждение, 1 701,06 с. Сохранились статусы всех
  3 148 прежних тестов, добавлены 15 успешных проверок сохранения.
  Две проверки ссылок требуют привилегий Windows, две проверки дерева
  процессов неприменимы на этой платформе. Прежнее предупреждение
  `pytest_plugin.py:768` в `test_pytest_id_escapes_are_a_known_form`.
* `runs/r-20261227-150600-e1dc34/run.jsonl` — 5 passed, 1 skipped,
  11,22 с. Прежние статусы шести примеров, включая пропуск демонстрации
  `test_pack_assembly_demo`.
* Ruff прошёл на 442 файлах, mypy на 141. Все 14 тестов документации прошли за 0,70 с.

## Следующая гипотеза

В соседней сессии S8-435 (`fa1976f`) отделяют ожидание появления пункта
меню от проверок клика. Здесь осталось проверить, сохраняется ли
выигрыш Shell после первого заказа в длинном полном цикле с несколькими
кликами на каждом экране. В ND-LAB-51 на последующих заказах CDP-окна
проверки состояния на Shell стали длиннее. Сравнить 12 и 96 заказов
на готовой сетке при четырёх воркерах и одинаковых привязках, без
дополнительных опросов. Разделить запуск, открытие новой страницы,
все четыре клика и общую длительность. Сначала воспроизвести сверку
состава командой `contract.py` ниже.

## Команды

Запуск из корня ветки с новым `$z`. Для проверки старых записей нужны
сохранённые прогоны ND-LAB-52. `green` был промежуточной проверкой.
Для повторения на итоговом коде можно использовать тот же набор тестов.

```powershell
$ErrorActionPreference='Stop'
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-27/ND-LAB-53'
$z="$PWD/outputs/nd-lab53"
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
uv run --no-sync ruff format src/testence/persistence.py tests/test_persistence.py
uv run --no-sync pytest -q tests/test_persistence.py -k 'preserved_first_poll or legacy_poll or one_api_event or declared_events' -p no:cacheprovider --basetemp="$z/tmp/green" --tb=short *> "$z/green.log"
$r=$LASTEXITCODE
Get-Content "$z/green.log" -Tail 6
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync ruff format src/testence/persistence.py tests/test_persistence.py
uv run --no-sync pytest -q tests/test_persistence.py tests/test_ui_transitions.py -p no:cacheprovider --basetemp="$z/tmp/focused" --tb=short *> "$z/focused.log"
$r=$LASTEXITCODE
Get-Content "$z/focused.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync ruff format "$d"
uv run --no-sync python -B "$d/run.py" "$z/pairs" *> "$z/pairs.log"
$r=$LASTEXITCODE
Get-Content "$z/pairs.log" -Tail 15
if($r){exit $r}
}
$env:NO_PROXY=$original
Invoke-SerialLab {
uv run --no-sync ruff format "$d"
uv run --no-sync python -B "$d/faults.py" outputs/nd-lab52/pairs legacy *> "$z/legacy.log"
$r=$LASTEXITCODE
Get-Content "$z/legacy.log" -Tail 6
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/run.py" "$z/pairs" review *> "$z/review.log"
$r=$LASTEXITCODE
Get-Content "$z/review.log" -Tail 10
if($r){exit $r}
uv run --no-sync python -B "$d/faults.py" "$z/pairs" new *> "$z/after.log"
$r=$LASTEXITCODE
Get-Content "$z/after.log" -Tail 8
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/full" --tb=short -rs --durations=12 *> "$z/full.log"
$r=$LASTEXITCODE
Get-Content "$z/full.log" -Tail 18
if($r){exit $r}
uv run --no-sync pytest examples -q --testence-headless -p no:cacheprovider --basetemp="$z/examples" --tb=short -rs *> "$z/examples.log"
Get-Content "$z/examples.log" -Tail 6
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
uv run --no-sync ruff format "$d"
uv run --no-sync python -B "$d/contract.py" outputs/nd-lab52/pairs "$z/pairs" *> "$z/contract.log"
$r=$LASTEXITCODE
Get-Content "$z/contract.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
$dirs='src','tests','bench','scripts','examples','docs/audits/2026-12-27/ND-LAB-44/series.py','docs/audits/2026-12-27/ND-LAB-48/driver.py','docs/audits/2026-12-27/ND-LAB-48/measure.py','docs/audits/2026-12-27/ND-LAB-53'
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

На базе `3f367a6` с новыми тестами и `faults.py` до исправления выполнялись следующие команды в таком же окружении.

```powershell
$env:NO_PROXY='127.0.0.1,localhost'
Invoke-SerialLab {
uv run --no-sync ruff format tests/test_persistence.py
uv run --no-sync pytest -q tests/test_persistence.py -k 'preserved_first_poll or legacy_poll or one_api_event' -p no:cacheprovider --basetemp="$z/tmp/red" --tb=short *> "$z/red.log"
$r=$LASTEXITCODE
Get-Content "$z/red.log" -Tail 6
if($r -ne 1){throw "Check baseline failures"}
}
$env:NO_PROXY=$original
Invoke-SerialLab {
uv run --no-sync ruff format "$d"
uv run --no-sync python -B "$d/faults.py" outputs/nd-lab52/pairs before *> "$z/before.log"
$r=$LASTEXITCODE
Get-Content "$z/before.log" -Tail 6
if($r){exit $r}
}
```

Сверка локальных статусов по указанным выше запускам

```powershell
Invoke-SerialLab {
@"
import json
from collections import Counter
from pathlib import Path
def outcomes(run):
    with (Path('runs')/run/'run.jsonl').open(encoding='utf-8') as rows:
        return Counter((e['test'],e['status']) for e in map(json.loads,rows) if e['kind']=='test.end')
for a,b,n in [('r-20261227-133646-c5c694','r-20261227-143738-b53966',15),('r-20261227-140450-d421c0','r-20261227-150600-e1dc34',0)]:
    old,new=map(outcomes,(a,b))
    print(sum(old.values()),sum(new.values()),'lost',sum((old-new).values()),'added',sum((new-old).values()))
    assert not old-new and sum((new-old).values())==n
    assert all(status=='passed' and 'test_persistence.py' in test for test,status in new-old)
"@ | uv run --no-sync python -
}
```
