# ND-LAB-18 · Какому ответу можно доверить проверку сохранения

26 декабря 2026 года, `codex/nextdish-observation-lab`. База `6ec31c5`,
изменения `0eb20ed` и `2d1219d`. Windows 11 build 26300, CPython 3.13.11.
По мотивам S8-154 и сценария [ND-LAB-16](../ND-LAB-16/README.md).
Свежий GET должен показывать именно записанное значение. Здесь проверяем
собственную гипотезу о неоднозначных данных на входе Testence. Все примеры
синтетические, данных о таких ответах у NextDish нет.

## Дефект

[ambiguity.py](ambiguity.py) передаёт один `Response` на сценарий в
`observe_expected_state`. Проверяется единица `box` с ревизией от 2.
Прямой разбор `json.loads` оставлял последнее значение повторного ключа.
Кроме того, `1e999` при чтении как `float` становилось бесконечностью,
превосходящей нижнюю границу ревизии. Один `parse_constant` этого не ловит.

| Ответ | До | После |
| --- | --- | --- |
| Сначала bag, затем box в одном объекте | passed | inconclusive |
| Сначала box, затем bag | failed | inconclusive |
| Два одинаковых ключа со значением box | passed | inconclusive |
| Повтор с экранированной буквой, повтор в объекте внутри массива | 2 passed | 2 inconclusive |
| NaN, Infinity, переполнение экспоненты | 3 passed | 3 inconclusive |
| −Infinity | failed | inconclusive |
| Контроли совпадения, несовпадения, старой версии, разных объектов и строк | 3 passed, 2 failed | 3 passed, 2 failed |

Старая проверка пропускала семь из девяти непригодных ответов и ещё
два считала нарушением со стороны продукта. Теперь у всех девяти
`actual is None`. В каждом случае одна попытка. В отдельном тесте
неоднозначный ответ внутри окна устойчивости обрывает серию. Успех
возвращается лишь на пятом чтении после трёх новых валидных ответов.

Второй дефект воспроизведён на `0eb20ed`. `save_and_verify_state` после
одного клика принимал `{"id":"other","id":"widget-42"}`. Последний ID
выбирал и источник чтения, и ожидание. Обе функции получали одну
ошибочную привязку. Тот же дефект подтверждён для вложенного переполнения.
Теперь для этих контролей один вызов клика на тестовом двойнике, ноль
вызовов привязки и чтения. В журнале остаются неуспешный `oracle`
и `assertion` с `widget/persisted`, `api` и `inconclusive`.

## Границы изменений

* `src/testence/_evidence_json.py` проверяет уникальность имён после
  декодирования в каждом объекте и конечность чисел. Разделяется
  декодер. Каждый ответ разбирается заново.
* `src/testence/oracle.py` использует проверку для независимого чтения
  и выбора созданной сущности из ответа на действие. Данные ответа
  не попадают в новую причину отказа. Прежняя особая трактовка
  не-HTML 404 для `ExpectedState.absent` сохранена.
* `src/testence/engine/ws_match.py` использует тот же декодер вместо
  двух отдельных функций. Структурированное ожидание теперь отвергает
  и переполнение. Условие простого поиска подстроки не менялось.
* `tests/test_expected_state.py` и `tests/test_ws_match.py` воспроизводят
  ошибки. Обычные `Response.json` и `NetRecord.json_body()` в прикладном
  коде, алгоритм выбора сетевых кандидатов `RequestExpectation.matches`
  и запись сетевых событий не менялись. Здесь нет проверки произвольной
  точности десятичных чисел или источника каждого байта ответа.

## Стоимость

[cost.py](cost.py) сравнивает штатный `json.loads` и строгий декодер в
одном и том же пути `observe_expected_state` на валидных данных.
Один клиент, один локальный HTTP/1.1, `get_fresh`, обязательный
`no-cache`, проверка всех значений и растущей версии. Для каждого
размера 2 пары прогрева и 100 пар AB/BA. Каждое чтение видело следующую
версию, по 204 запроса на размер. В первом запуске измеряли только GET,
во втором добавили отдельное сравнение разбора POST. Время в мкс.

| Запуск / поля | GET обычный p50 / p95 | GET строгий p50 / p95 | Медиана парной разницы |
| --- | ---: | ---: | ---: |
| 1 / 2 | 473,4 / 595,7 | 459,9 / 580,7 | −1,1 |
| 1 / 100 | 573,7 / 716,3 | 580,8 / 702,5 | +0,6 |
| 2 / 2 | 480,5 / 612,9 | 469,3 / 607,3 | −7,8 |
| 2 / 100 | 575,7 / 726,8 | 604,2 / 778,5 | +32,1 |

На большой записи возможна добавка в десятки микросекунд. Машина
занята, оценки нестабильны. Изолированно для уже выбранного ответа
POST замена двух разборов одним сократила медиану на двух полях
с 4,06 до 2,21 мкс, на ста с 40,06 до 21,56 мкс. По 20 чередующихся
блоков из 100 вызовов. Это участок выбора сущности без транспорта,
поиска запроса и UI. Экономия всего сценария из него не следует.

## Воспроизведение

`outputs/nd-lab18` содержит локальные журналы. До правки на `6ec31c5`
с новыми тестами первой части в рабочей копии получено 10 failed,
66 passed. На `0eb20ed` с добавленными двумя тестами привязки получено
2 failed, 52 passed. В обоих случаях сбои относятся к добавленным
контролям. Для каждого запуска нужен свободный путь `--basetemp`.

```powershell
$d='docs/audits/2026-12-26/ND-LAB-18'
$z="$PWD/outputs/nd-lab18"
New-Item -ItemType Directory -Force "$z/tmp" | Out-Null
$env:TESTENCE_DEBUG_PORT='0'
# До исправления
uv run --no-sync python -B "$d/ambiguity.py" > "$z/before.log"
uv run --no-sync pytest -q tests/test_expected_state.py tests/test_ws_match.py --tb=line --basetemp=outputs/nd-lab18/tmp/red *> "$z/red.log"
# С проверкой GET
uv run --no-sync python -B "$d/ambiguity.py" --strict > "$z/after.log"
uv run --no-sync pytest -q tests/test_expected_state.py tests/test_expected_absence.py tests/test_ws_match.py --tb=line --basetemp=outputs/nd-lab18/tmp/green *> "$z/green.log"
# После добавления контролей POST
uv run --no-sync pytest -q tests/test_expected_state.py --tb=line --basetemp=outputs/nd-lab18/tmp/bind-red *> "$z/bind-red.log"
# С обеими правками
uv run --no-sync pytest -q tests/test_expected_state.py tests/test_expected_absence.py tests/test_ws_match.py --tb=line --basetemp=outputs/nd-lab18/tmp/bind-green *> "$z/bind-green.log"
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/cost.py" > "$z/cost2.log"
```

`green.log` содержит 91 passed, `bind-green.log` содержит 93 passed.
Первая версия `cost.py` без функции `creation` писала `cost.log`.


## Полная проверка

Запуск на `2d1219d` в свежих процессах, pytest 9.1.1. Пока машина
была занята, ожидали освобождения общей блокировки. Внутри интервала
владения выполнялись только проверки. Переменные окружения отдельного
процесса для замеров HTTP на этот прогон не переносились.

```powershell
$z="$PWD/outputs/nd-lab18"
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$env:TESTENCE_DEBUG_PORT='0'
$path='D:/Projects/testence-s873/outputs/s8155-20261221/serial-lab.lock'
$lock=[IO.File]::Open($path,'OpenOrCreate','ReadWrite','None')
try {
    uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/full" --tb=short --durations=12 *> "$z/full.log"
    uv run --no-sync pytest examples -q --testence-headless -p no:cacheprovider --basetemp="$z/examples" --tb=short *> "$z/examples.log"
} finally { $lock.Dispose() }
$dirs='src','tests','bench','scripts','examples','docs/audits/2026-12-26/ND-LAB-17','docs/audits/2026-12-26/ND-LAB-18'
uv run --no-sync ruff format --check @dirs
uv run --no-sync ruff check @dirs
uv run --no-sync mypy src scripts
```

* `full.log` и `runs/r-20261226-161112-b55cdc/run.jsonl` — 3029 passed,
  4 skipped, 1 warning за 1106,48 с. Предупреждение `pytest_plugin.py:768`
  о параметре `secret` в ID теста `test_pytest_id_escapes_are_a_known_form`
  сохранено с [ND-LAB-15](../ND-LAB-15/README.md).
* `examples.log` и `runs/r-20261226-162940-8d78e4/run.jsonl` — 5 passed,
  1 skipped за 8,37 с. Прежние 3021 исход основного набора и шесть исходов
  примеров совпали с ND-LAB-15, включая кратность. Добавились 11 passed
  в `test_expected_state.py` и один в `test_ws_match.py`.
* Оба запуска Ruff и mypy прошли. При первой проверке Ruff указал
  на окончание строки в новом модуле. Исправлено командой
  `uv run --no-sync ruff format src/testence/_evidence_json.py`.
  Дополнительная проверка формы в браузере записана в
  [ND-LAB-17](../ND-LAB-17/README.md).

Сверка исходов по журналам

```powershell
@"
from collections import Counter
import json
from pathlib import Path
def outcomes(run):
    with (Path("runs")/run/"run.jsonl").open(encoding="utf-8") as file:
        return Counter((e["test"], e["status"]) for line in file if (e:=json.loads(line))["kind"]=="test.end")
for a,b,n in [("r-20261226-120449-304f31","r-20261226-161112-b55cdc",12),("r-20261226-122655-b85b8a","r-20261226-162940-8d78e4",0)]:
    old,new=map(outcomes,(a,b))
    print(a,b,old.total(),new.total(),Counter((case.split("::")[0],status) for case,status in (new-old).elements()))
    assert not old-new and (new-old).total()==n
"@ | uv run --no-sync python -
```

Следующая гипотеза касается идентификации изменяющего запроса до чтения
его ответа. При повторном `operationName` или ключе корреляции нужно
отдельно проверить, что `RequestExpectation.matches` не засчитывает
подмену и не скрывает вторую отправку. Начать с синтетического
`NetRecord` и проверки счётчика кликов, доопределив негативные случаи
в `tests/test_expected_state.py`.

```powershell
uv run --no-sync pytest -q tests/test_expected_state.py --tb=short --basetemp=outputs/nd-lab18/tmp/identity
```

После записи обоих отчётов отдельно прошли 14 тестов документации
за 0,47 с.

```powershell
uv run --no-sync pytest -q tests/test_documentation.py -p no:cacheprovider --basetemp=outputs/nd-lab18/tmp/docs --tb=short *> outputs/nd-lab18/docs.log
```
