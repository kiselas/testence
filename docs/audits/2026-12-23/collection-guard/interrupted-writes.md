# S8-337. У какого исполнителя прервался тест

26 декабря 2026 года. Testence от `800d59c`, ветка
`codex/outcome-scopes`. Windows 11, Python 3.13.11, pytest 9.1.1,
Playwright 1.62.0, локальный Chromium без окна. Только синтетическая
страница и loopback-сервер из [S8-330](attempt-writes.md).
Изменены [сверка UI-плана](../../../../src/testence/ui_policy.py)
и [обработка конца попытки](../../../../src/testence/assurance.py).
Добавлен [регрессионный модуль](../../../../tests/test_ui_interrupted_writes.py).

## В чём была ошибка

У плана `shop.save`, сценария `save` два варианта с одинаковой
кнопкой Save и одинаковым адресом POST. В `normal` запись клиента
готовит данные перед нажатием. В `substitute` неработающую кнопку
компенсирует POST из теста. Проверки `visible / a.visible` и
`stored / a.stored` видят ожидаемые экран и состояние после
свежего GET. В новом опыте меняем только копии журналов.

В записи `r-20261226-134728-ec7768` без начала попытки gw1
перенесли его POST с идентификатором gw0 между кликом gw0 и
подтверждением на экране. Порядок событий каждого исполнителя
сохранён. Сверка обвиняла исправный `normal` в нарушении интервала
`a.visible`, запрос № 2. При отсутствии всего файла gw1 журнал
отмечал `manifest_shards`, но сама сверка плана не замечала
недостающий вариант, потому что другой вариант покрыл сценарий.
Общий контроль CI отклонял повреждённый запуск и до исправления.

При обрыве сразу после POST восстановленный `test.end` со статусом
`aborted` не содержит всех полей исходной попытки. Сравнение
объявляло это свидетельством другой попытки. Когда на исполнителе
уже работал следующий тест, поздний DELETE предыдущего считался
ошибкой привязки нового. В промежуточной реализации поздняя запись
свёрнутого повтора не попадала в диагностику. Проверка перенесена
после учёта всех подтверждённых повторов.

## Что показывают новые контроли

| Повреждение | Ожидаемая причина |
|---|---|
| Нет файла исполнителя | `incomplete`, `not_run`, `manifest_shards`, нет начала варианта `substitute`. Код сверки 10 |
| Нет начала или `proof_id` начала, POST указывает на активного соседа | Нет подтверждённого исполнителя запроса. У `normal` нет ошибки интервала |
| Прерывание сразу после POST | Нет конца попытки и обязательных результатов. До наблюдения результата интервал не подтверждён |
| При прерывании POST ещё и неправильно привязан | Дополнительно остаётся причина о привязке |
| До обрыва уже повреждён дайджест шага | Первичная ошибка другой попытки сохраняется |
| После наблюдения результата потерян только конец | Сохраняются `aborted` и нарушение интервала действий |
| Поздняя запись предыдущего варианта или свёрнутого повтора | Ошибка уровня исходного сценария. Следующая попытка проверяется отдельно |
| POST между закрытием повтора и началом новой попытки | У исходного сценария остаётся ошибка отсутствия активной попытки |
| Запись до закрытия повтора с идентификатором будущей попытки | У исходного сценария остаётся ошибка привязки запроса. Для корректной подготовки дополнительных ошибок нет |

Коллекция используется только для сообщений о потерянном начале
и запросах без подтверждённого исполнителя. Сопоставляются проект,
сценарий, вариант и pytest nodeid. Планы различаются по ID и
дайджесту. Два плана с одинаковыми ID сценария и проверок
проверены раздельно. При полном совпадении ключа и разногласии
планов сообщается неоднозначность без назначения владельца.
Если `collection.end.cases` повреждён и сопоставить конфликтующий
запрос нельзя, остаётся сообщение уровня прогона без имени теста.
Эта сверка не восстанавливает утраченные действия и не показывает
содержимое запроса. Не зарегистрированный клиентом вызов при
полностью согласованном журнале по-прежнему неотличим от отсутствия
вызова.

## Выполнение и доказательства

С четырьмя модулями прошли 55 проверок за 33,38 с, в том числе
первые десять новых. Запуск с 17:20:42 под общей эксклюзивной
блокировкой `$z/serial-lab.lock`, параллельно с изменениями S8-338
в других функциях того же файла. Результат в `$z/interrupted337.log`.
Под `$z/pytest-interrupted337` сохранены исходные вложенные журналы
`attempt-writes0/runs/r-20261226-142043-ef432f` (xdist) и
`attempt-writes1/runs/r-20261226-142047-9d6764` (последовательно).
Вариант с отсутствующим файлом проходит через `evaluate_ci`
на копии каталога. Остальные повреждения вносятся только в память.
После добавления одиннадцатой проверки свёрнутого повтора все 11
повторно выполнены на двух архивных записях S8-330.
Ruff и mypy успешны. При повторении выбрать новый каталог pytest.

Дополнительный контроль нашёл ещё два пропуска в свёрнутых повторах.
В последовательном журнале перед успешной попыткой `normal`
вставлены начало и конец неуспешной с `rerun=True`. Для проверки
используется копия реального POST подготовки с привязкой к повтору.
До исправления варианты `between` и `misbound` возвращали только
исходное нарушение у соседнего `substitute`. Вариант `during-next`
уже обнаруживал опоздавший POST, а `setup` разрешал подготовку.
Теперь проверка предыдущего владельца действует и в промежутке между
попытками. При свёртке повтора сохраняется также нарушение привязки.
Проверяется полный список сообщений с сохранением исходной ошибки
соседа. Все 14 контролей прошли в памяти на тех же двух архивах,
без нового запуска браузера. После расширения повторены проверки
Ruff для `ui_policy.py` и `test_ui_interrupted_writes.py`.

```powershell
Set-Location D:/Projects/testence-s873
$z="$PWD/outputs/s8155-20261221"
$tv="$PWD/.venv/Scripts/python.exe"
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
uv run --no-sync pytest -q tests/test_ui_interrupted_writes.py tests/test_ui_attempt_writes.py tests/test_ui_scenario_scopes.py tests/test_ui_policy.py -p no:cacheprovider --basetemp="$z/pytest-interrupted337" --tb=short *> "$z/interrupted337.log"
uv run --no-sync ruff format --check src/testence/ui_policy.py src/testence/assurance.py tests/test_ui_interrupted_writes.py
uv run --no-sync ruff check --no-fix src/testence/ui_policy.py src/testence/assurance.py tests/test_ui_interrupted_writes.py
uv run --no-sync mypy --cache-dir "$z/mypy-337" src/testence/ui_policy.py src/testence/assurance.py
@'
from pathlib import Path
import sys, json,shutil,tempfile
from testence.ci import evaluate_ci
from testence.export import LoadedRun
from testence.ui_policy import ui_plan_errors
from testence.contracts import load_plan
z=Path(sys.argv[1])
import tests.test_ui_interrupted_writes as t

def fixture(i):
    d=z/f'pytest-attempt330-c/attempt-writes{i}'
    ledger=next(p.parent for p in (d/'runs').glob('r-*/run.jsonl') if 'collection' not in p.parent.name)
    return ledger,d/'approved.json'

serial, parallel = fixture(0), fixture(1)
with tempfile.TemporaryDirectory() as tmp:
    t.test_missing_shard_is_not_an_api_violation(parallel, Path(tmp))
for collision in (False, True):
    t.test_missing_start_respects_distinct_plans_with_shared_ids(parallel, collision)
for fault in ('start', 'proof'):
    t.test_worker_missing_start_cannot_charge_the_active_neighbor(parallel, fault)
for fault in ('cut', 'binding', 'wrong-step', 'complete-check'):
    t.test_interrupted_attempt_retains_the_original_failure(parallel, fault)
t.test_late_write_from_closed_attempt_does_not_name_the_next_test(serial)
for timing in ('during-next', 'between', 'misbound', 'setup'):
    t.test_late_write_from_folded_retry_is_not_lost(serial, timing)
print("14 checks passed")
'@ | & $tv - $z
```

Следующий шаг — сверить адреса ошибок в отчёте при потере одного
из двух журналов в режиме `--dist each`, где оба исполнителя
получают один и тот же вариант. Перед этим повторить полный набор
контролей прерывания.

```powershell
uv run --no-sync pytest -q tests/test_ui_interrupted_writes.py -p no:cacheprovider --basetemp="$z/pytest-interrupted337-next" --tb=short
```
