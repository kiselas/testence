# ND-LAB-74 · Отбор тестов Allure за один проход

28 декабря 2026 года. Ветка `codex/nextdish-observation-lab`, база
`1317dbc`, изменение `f679b9f`. Windows, Python 3.13.11, Playwright
1.62.0, Chromium headless shell. Локальные синтетические данные.
Продолжение измерений импорта в [ND-LAB-72](../ND-LAB-72/README.md)
и проверки неоднозначных планов в [ND-LAB-73](../ND-LAB-73/README.md).

На четырёх воркерах и 1024 выбранных вариантах медиана парной экономии
для полного процесса pytest составила **1056 мс**. На коротком сценарии
с браузером знак разницы зависит от серии. Ошибка плана, при которой
pytest молча запускал другой тест и возвращал успех, теперь останавливает
сбор до первого setup.

## Отбор без пропуска вариантов

В исходном `src/testence/testplan.py` для каждой записи внешнего плана
заново перебиралась вся коллекция. Теперь две таблицы хранят только
запрошенные ID и селекторы и признак совпадения. На одном проходе
кандидат может одновременно подтвердить несколько записей. Сохраняются
все варианты общего ID или fullName, точный nodeid с нормализацией
разделителей и testence://. Поле id и селектор с тем же текстом различны.
Запись с обоими полями по-прежнему выбирает объединение.
Ненайденные записи вычисляются в исходном порядке. В среднем требуется
O(M + N) операций вместо O(M × N) при M записях и N кандидатах.
Память помимо самого результата ограничена запрошенными ключами.

В `src/testence/pytest_plugin.py` выборка по-прежнему идёт в порядке
коллекции. Для одних ID больше не строится fullName. Адрес testence://
создаётся только при наличии хотя бы одного такого селектора. Две
константы параметров доступны через `src/testence/allure_compat.py`
и повторно экспортируются из testplan. До обнаружения переменной
ALLURE_TESTPLAN_PATH pytest не загружает модуль отбора.

Загрузчик отклоняет повторные ключи JSON до формирования выборки.
Повторение одинаковых **записей** в массиве остаётся допустимым.
Сохранены ограничения размера, поведение неизвестных полей, режимы
warn и fail, явная политика пустого плана. В xdist ошибки этого этапа
передаются как collection.error с nodeid ALLURE_TESTPLAN_PATH до передачи
списка планировщику. В обычном режиме остаётся код UsageError.

## Синтетический дефект

В `tests/test_testplan.py` план сначала выбирает test_cases.py::test_0.
Второе поле tests либо повторный selector с экранированной буквой
подставляет test_7. В базе все четыре запуска (оба дефекта, без воркеров
и с двумя) завершились кодом 0. В каждом журнале был ровно один
test.end, test_7 passed. Тело test_0 не выполнялось. Также нарушалась
проверка отложенной загрузки модуля. Всего на базе 5 failed, 1 passed
за 7,68 с. Пересечение нескольких алиасов успешно прошло уже на базе.

После изменения серийный pytest возвращает 4, xdist 1. В обоих случаях
причина содержит duplicate JSON object key, ни setup, ни test.start, ни
штатное исключение теста из выборки не происходят. На каждом воркере
collection.error и run.end failed. Первый целевой набор дал 94 passed
за 43,96 с. В `match.py` 1600 смешанных коллекций по двум политикам
сверены с исходным resolve. Все 3200 сравнений сохранили выбранные
позиции, исходный порядок пропусков или текст исключения.

## Изолированные измерения

Первая проба `uv run --no-sync python -B -X importtime -c "import pytest, testence.pytest_plugin"`
на базе дала 152,172 мс для pytest_plugin, из них 5,529 мс для testplan.
Затем `imports.py` сравнил 20 пар свежих процессов после двух прогревочных.
В новых процессах без плана модуль отбора не загружался. Медианы импорта
124,523 и 129,598 мс, медиана парной разницы −1,761 мс, выигрыш в 11/20.
Устойчивого ускорения изолированного импорта на этой машине не видно.

У первого варианта индексирования на 32 кандидатах с одним селектором
медиана выросла с 27,814 до 33,791 мкс. Поэтому в окончательной версии
отложено построение testence://. Ниже медианы повторного сравнения
с исходным кодом в мкс. Пары чередовали AB BA после двух прогревочных.
На 1 и 32 кандидатах по 30 пар пакетов из 2000 и 32 вызовов, на 256
и 1024 по 16 и 10 пар одиночных вызовов. На одном кандидате небольшая
прибавка сохранилась.

| Кандидатов | Один nodeid | Только ID | Все nodeid | Смесь ID и testence:// |
|---:|---:|---:|---:|---:|
| 1 | 2,26 → 2,60 | — | 2,03 → 2,43 | 2,06 → 2,62 |
| 32 | 22,8 → 15,7 | 75,0 → 11,4 | 750,7 → 30,9 | 860,8 → 39,2 |
| 256 | 326 → 185 | 4178 → 91 | 69102 → 289 | 70784 → 519 |
| 1024 | 764 → 481 | 96614 → 508 | 825962 → 1200 | 953654 → 1299 |

## Полный запуск с 1024 адресами

`bulk.py` запускает настоящие pytest и xdist на четырёх воркерах.
Внешний план содержит все адреса в обратном порядке. Проверены
первоначальный порядок коллекции каждого воркера, все 8192 исполнения,
хеши параметров, ID вариантов, уникальные доказательства, соответствие
начала и конца, отсутствие пропусков и повторов. Пример измеряет
исполнение pytest, без привязки UI и без статуса assurance.
Сбор — медиана времени collection.start → collection.end по четырём
воркерам. Первый тест отсчитывается от запуска процесса. Все числа в мс.

| Пара | Сбор | Первый тест | Весь процесс |
|---|---:|---:|---:|
| 0 | 1568,5 → 602,5 | 3332 → 2384 | 5417 → 5102 |
| 1 | 1582 → 582,5 | 3474 → 2701 | 5950 → 5135 |
| 2 | 1622 → 539 | 3534 → 2542 | 6126 → 4781 |
| 3 | 1639 → 581 | 3670 → 2647 | 6519 → 5223 |

## Полный заказ в браузере

В `orders.py` две серии по 4 пары AB BA, каждый запуск на 4 воркерах
по 32 заказа. В первой переменная плана отсутствует, во второй план
задаёт все 32 адреса в обратном порядке. Во всех 512 попытках сверены
хеши тестов, вариантов и плана Testence, целостность страницы,
порядок s1–s6, доверенный клик, UI и независимое чтение API по правилам
[ND-LAB-71](../ND-LAB-71/README.md). План session.scale, сценарий save,
claims visible, listing, stored. Сохранены a.visible, группа summary
(heading, count, name, state, amount), a.stored, очистка и контрольный
GET. Все попытки verified. Последние прогоны — `session-p3-old` в двух
разных корнях plain и plan.

| Медиана парных разниц, мс | Без Allure-плана | С планом |
|---|---:|---:|
| До первого теста | −77,4 | −54,1 |
| pytest целиком | +130,7 | −223,9 |
| С оценкой доказательств | +123,8 | −235,6 |
| Внешний процесс с проверкой стенда | +90,9 | −254,0 |

При отсутствии плана все первые тесты начались раньше. В трёх парах из
четырёх весь pytest занял больше времени. У воркера с последним test.end
медиана изменения времени до начала −108,9 мс, создания контекстов
+48,3 мс, кликов +66,6 мс, завершения процесса после последнего теста
+35,1 мс. Разность времени кликов колебалась от −216 до +190,5 мс.
В серии с планом pytest ускорился в трёх парах из четырёх.
Изменение поиска само по себе не объясняет такой разброс на 32 адресах.
Эти данные не дают основания обещать выигрыш каждому короткому запуску.

## Где задержался первый заказ

[Разбор](cold.py) по порядку test.start внутри журнала каждого воркера
учитывает все 3 072 шага. В столбцах медиана, p95 по ближайшему рангу
и максимум в мс. Четыре сочетания ревизии и режима сведены вместе только
для поиска длинных шагов. Первые заказы также входят в полное время.

| Шаг | 64 первых | 448 последующих |
|---|---:|---:|
| s1, открытие формы | 35,4 / 40,9 / 45,4 | 19,1 / 21,6 / 35,1 |
| s2, Pending | 56,05 / 60,2 / 62,0 | 44,3 / 47,9 / 53,5 |
| s3, ввод | 25,05 / 27,5 / 28,6 | 20,4 / 22,8 / 26,0 |
| s4, Save | 54,8 / 269,0 / 298,8 | 47,8 / 56,2 / 58,8 |
| s5, Saved | 19,6 / 21,1 / 22,0 | 19,4 / 21,1 / 31,3 |
| s6, сводка | 26,3 / 30,9 / 45,1 | 19,25 / 21,2 / 23,0 |

Самый долгий клик в `plan/session-p3-old`, gw3, test_save[6], seq 26.
В этой серии на Shell ни один шаг не достиг даже 300 мс. Предыдущие
[задержки от 470 мс](../../2026-12-27/ND-LAB-55/README.md) измерены
на другой сборке Chromium с трассировкой. По step.end нельзя установить
долю ожидания кадров или передачи и заключить, что причина исчезла.

Дальше проверить, какая часть затрат s2 связана с первой проверкой
после открытия документа. У s2 и s5 общий target `testid='message'`,
разные значения текста, положение относительно клика и привязка
доказательств. Сравнить два первых чтения одного готового состояния,
отдельно измерить RPC, поиск и сбор отпечатка. Проверить полный цикл
на тех же четырёх воркерах и смену текста после клика, без переноса
результатов наблюдения между чтениями.

## Итоговая проверка

Повтор на архиве `1317dbc` воспроизвёл те же пять отказов и один
успех за 8,83 с. В `tmp/redcopy/test_overwritten*/runs/*/run*.jsonl`
снова четыре завершения test_7 passed, ни одного test_0.
`redcopy.log` содержит только целевой набор новых синтетических тестов.
Полный запуск на `f679b9f` без фильтров в `full.log` дал 3 296 passed,
4 skipped и 1 warning за 1 717,61 с. Две проверки ссылок требуют
привилегии Windows (ошибка 1314), ещё две рассчитаны на другую модель
процессов. Предупреждение о попадании параметра secret в ID ожидаемо
в test_pytest_id_escapes_are_a_known_form. В `examples.log` прошли
5 примеров за 10,73 с, пропущен явный демонстрационный demo_failure.
Статистика по каждой ревизии в `tails.log`, по позиции на воркере
в `cold.log`. Последний большой запуск `bulk-p3-old`. Команды повторной
проверки приведены ниже, для браузерной серии сначала выполнить plain,
затем plan со сверкой идентичности. Первый итоговый ruff format --check
отметил перевод строки в конце cold.py. После ruff format каталог
аудита и основные пути прошли обе проверки Ruff (447 файлов в проверке
форматирования), mypy проверил 141 файл, 14 тестов документации прошли
за 0,74 с (`final-docs.log`).

## Воспроизведение

Локальные данные в `outputs/nd-lab74`. Журналы before, target, match,
refined, imports, bulk, plain, plan и wall. Исходный дефект записан
в `tmp/before/test_overwritten*/runs/*/run*.jsonl`. Для повтора с кодом
архива ниже tests/test_testplan.py копируется вместе с помощником,
поскольку дочерний pytest берёт src из корня своего тестового файла.
В первоначальном запуске тест был добавлен до изменения src.
Итоговые данные — `bulk/summary.json`, `plain/summary.json`,
`plan/summary.json`, `{plain,plan}/p*-*/runs/session-*/run-gw*.jsonl`.
Запускать из корня указанной ревизии со свободной папкой вывода.

```powershell
$ErrorActionPreference='Stop'
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-28/ND-LAB-74'
$z="$PWD/outputs/nd-lab74"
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
@"
from pathlib import Path
import subprocess, zipfile
base=Path(r'$z')/'1317dbc'
base.mkdir()
archive=base/'snapshot.zip'
subprocess.run(['git','archive','--format=zip','--output='+str(archive),'1317dbc','src'],check=True)
with zipfile.ZipFile(archive) as f:
    assert f.comment.decode().startswith('1317dbc')
    f.extractall(base)
"@ | uv run --no-sync python -B -
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
$saved=$env:PYTHONPATH
try {
    $base="$z/1317dbc"
    New-Item -ItemType Directory -Path "$base/tests"|Out-Null
    Copy-Item tests/test_testplan.py,tests/owned_pytest.py,tests/__init__.py "$base/tests"
    $env:PYTHONPATH="$base/src"
    uv run --no-sync pytest -q "$base/tests/test_testplan.py" -k 'overwritten_plan or all_aliases or loading_pytest_plugin' -p no:cacheprovider --basetemp="$z/tmp/redcopy" --tb=short *> "$z/redcopy.log"
$r=$LASTEXITCODE
Get-Content "$z/redcopy.log" -Tail 6
if($r -ne 1){throw "unexpected original $r"}
} finally {$env:PYTHONPATH=$saved}
}
Invoke-SerialLab {
$files='src/testence/pytest_plugin.py','src/testence/testplan.py','src/testence/allure_compat.py','tests/test_testplan.py'
uv run --no-sync ruff format @files
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync ruff check @files --fix
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync mypy src scripts
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
uv run --no-sync pytest -q tests/test_testplan.py tests/test_contracts.py tests/test_schedule.py tests/test_startup_cost.py -p no:cacheprovider --basetemp="$z/tmp/target" --tb=short *> "$z/target.log"
$r=$LASTEXITCODE
Get-Content "$z/target.log" -Tail 16
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync ruff format "$d"
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync ruff check "$d" --fix
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/match.py" "$z" refined *> "$z/refined.log"
$r=$LASTEXITCODE
Get-Content "$z/refined.log" -Tail 55
if($r){exit $r}
}
$env:NO_PROXY='127.0.0.1,localhost'
Invoke-SerialLab {
uv run --no-sync python -B "$d/orders.py" "$z/plain" *> "$z/plain.log"
$r=$LASTEXITCODE
Get-Content "$z/plain.log" -Tail 55
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/orders.py" "$z/plan" *> "$z/plan.log"
$r=$LASTEXITCODE
Get-Content "$z/plan.log" -Tail 55
if($r){exit $r}
}
$env:NO_PROXY=$original
Invoke-SerialLab {
@"
import json, sys
from pathlib import Path
from statistics import median
sys.path.insert(0,str(Path(r'$d').parent/'ND-LAB-71'))
from wall import partition
for mode in ('plain','plan'):
    root=Path(r'$z')/mode
    data={name:partition(root/name) for name in json.loads((root/'times.json').read_bytes())}
    assert len(data)==8
    for i in range(4):
        a,b=[data[f'p{i}-{rev}'] for rev in ('old','new')]
        print(mode,i,a['count'],b['count'],{k:round(b['parts'][k]-v,1) for k,v in a['parts'].items()})
    print(mode, 'median', {k:round(median(data[f'p{i}-new']['parts'][k]-data[f'p{i}-old']['parts'][k] for i in range(4)),1) for k in a['parts']})
    (root/'wall.json').write_text(json.dumps(data))
"@ | uv run --no-sync python -B - *> "$z/wall.log"
$r=$LASTEXITCODE
Get-Content "$z/wall.log"|Select-String 'median'
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/imports.py" "$z" *> "$z/imports.log"
$r=$LASTEXITCODE
Get-Content "$z/imports.log" -Tail 55
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/bulk.py" "$z" *> "$z/bulk.log"
$r=$LASTEXITCODE
Get-Content "$z/bulk.log" -Tail 55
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
$r=$LASTEXITCODE
Get-Content "$z/docs.log" -Tail 4
if($r){exit $r}
}
Invoke-SerialLab {
if(Test-Path "$z/full"){throw 'used basetemp'}
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/full" --tb=short -rs --durations=12 *> "$z/full.log"
$r=$LASTEXITCODE
Get-Content "$z/full.log" -Tail 18
if($r){exit $r}
uv run --no-sync pytest examples -q --testence-headless -p no:cacheprovider --basetemp="$z/examples" --tb=short -rs *> "$z/examples.log"
Get-Content "$z/examples.log" -Tail 6
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
@"
from pathlib import Path
from statistics import median
import json,math
for mode in ('plain','plan'):
    for arm in ('old','new'):
        values={f's{i}':[] for i in range(1,7)}
        root=Path(r'$z')/mode
        for i in range(4):
            name=f'p{i}-{arm}'
            for file in (root/name/'runs'/('session-'+name)).glob('run-gw*.jsonl'):
                for line in file.read_bytes().splitlines():
                    row=json.loads(line)
                    if row['kind']=='step.end':
                        assert row['status']=='ok'
                        values[row['step']].append(row['duration_ms'])
        for key,v in values.items():
            assert len(v)==128
            print(mode,arm,key,round(median(v),2),sorted(v)[math.ceil(.95*len(v))-1],max(v),sum(x>=470 for x in v))
"@ | uv run --no-sync python -B - *> "$z/tails.log"
$r=$LASTEXITCODE
Get-Content "$z/tails.log"
if($r){exit $r}
uv run --no-sync python -B "$d/cold.py" "$z" *> "$z/cold.log"
$r=$LASTEXITCODE
Get-Content "$z/cold.log"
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
uv run --no-sync pytest -q tests/test_documentation.py -p no:cacheprovider --basetemp="$z/tmp/final-docs" --tb=short *> "$z/final-docs.log"
$r=$LASTEXITCODE
Get-Content "$z/final-docs.log" -Tail 4
if($r){exit $r}
}
```
