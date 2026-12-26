# S8-330. Запрос с чужим идентификатором попытки

26 декабря 2026 года. Testence от `39f97a2` в
`codex/outcome-scopes`. Windows 11, Python 3.13.11, pytest 9.1.1,
Playwright 1.62.0, локальный Chromium без окна. Только синтетическая
страница и loopback-сервер. [Регрессия](../../../../tests/test_ui_attempt_writes.py)
дополняет [проверки участников](actor-writes.md).
Изменена [сверка UI-плана](../../../../src/testence/ui_policy.py).

## Воспроизведение пропуска

У `shop.save / save` вариант `normal` вызывает POST /api/save для
подготовки. Затем браузер отправляет форму кнопкой Save. В
`substitute` кнопка с тем же именем не отправляет форму. После клика
свежее чтение подтверждает 404. Клиент теста сохраняет запись тем же
POST /api/save и заново открывает страницу. У каждого варианта свой
ключ `testence_namespace.marker`. Оба видят Saved на экране
(`visible / a.visible`) и получают ID 7 при отдельном свежем GET
(`stored / a.stored`). Очистка проверяет отсутствие записи.

В единственном запросе подмены симулируется ошибка адаптера.
Он указывает посторонний `proof_id` при записи события, до формирования
манифеста. В исходном `r-20261226-133511-6cf160` у gw1 вызов
следует за `s2` и предшествует `s3` (событие 23). Подготовка gw0 —
событие 18 до его `s1`. При чтении нет ошибок целостности.
Оба варианта `passed / verified`, а `evaluate_ci` с отдельным
`approved.json` выдал 0 и пустой список ошибок. Это ложный успех.
Внешний тест упал на проверке кода 10 за 3,87 с
(`$z/attempt330-a.log`). Журнал сохранён в
`$z/pytest-attempt330-a/attempt-writes0/runs/r-20261226-133511-6cf160`.

## Исправление и границы

Группировка только по `proof_id` теряла запрос или относила его к соседу.
Теперь при том же проходе по журналу сверка хранит активную попытку
каждого исполнителя между `test.start` и `test.end`. Для потенциальной
записи клиента с отсутствующим или чужим `proof_id` она сообщает
`test API write does not match the active UI attempt` у активного теста.
Это отдельная ошибка привязки. Событие не используется в качестве
доказательства и не портит проверку соседнего теста. Кэш после
сверки не сохраняется. Действия, диагностические события и сам
журнал остаются неизменными.

Правильно привязанные запросы продолжают проверяться по границам
действий. GET, HEAD и OPTIONS не считаются записями. Вне активной
попытки, до начала первой и после завершения последней, добавление
POST обвязки без привязки не меняет результат. Для старых импортов
без номера исполнителя новый контроль не устанавливает владельца.
Он не может обнаружить запрос, ни разу не зарегистрированный клиентом,
или изменение под видом GET. Удаление события из уже записанного
файла отдельно проверяет манифест.

## Контроли

Один и тот же утверждённый план проверяется в двух режимах. Сначала
две последовательные попытки исполняются на controller, затем два
варианта получают gw0 и gw1. У каждого режима шесть проверок.

1. Реальная подмена с неверной привязкой получает код 10 только у
   `substitute`. У `normal` нет ошибок.
2. Удаление поля `proof_id` только в памяти также даёт ошибку у `substitute`.
3. Перенос идентификатора на настоящую попытку `normal` не меняет
   виновника. Для xdist задано перекрытие интервалов в памяти.
   Подготовка одного исполнителя попадает внутрь интервала другого,
   а запрос подмены приходится на время между обоими кликами и
   их проверками. Порядок шагов каждой попытки сохраняется.
4. При правильном `proof_id` первичная диагностика
   `a.visible` указывает на запрос № 2 в попытке. Подготовка соседа
   не меняет этот номер.
5. Если удалить клик `normal` из проекции, одинаковая кнопка
   `substitute` не закрывает пропуск. Сообщаются обе ошибки.
6. При удалении POST из копии файла сверка отклоняет журнал из-за
   нарушения целостности. Исходные файлы остаются нетронутыми.

В промежуточной серии `$z/attempt330-b.log` за 8,44 с прошло 6
контролей xdist, а 6 последовательных завершились ошибкой фикстуры.
Проверяющий код ожидал разные номера попыток у двух вариантов.
В `r-20261226-134206-036c5e` у каждого варианта собственная первая
попытка `attempt-controller-1`. Исправили проверку уникальности —
нужны разные пары `variant_id` и `attempt_id`, а также разные
`proof_id`. При независимом чтении этой записи и
`r-20261226-134210-4aebd3` с двумя исполнителями сверка в обоих
случаях вернула 10 с единственной ошибкой у `substitute`.

Итоговая серия с 16:47:23 проверяла S8-330 совместно с S8-332.
В `$z/attempt330-c.log` все 12 контролей прошли за 9,13 с.
Журналы находятся в `$z/pytest-attempt330-c` в двух подпапках.

- Последовательно — `attempt-writes0/runs/r-20261226-134724-f5dffb`.
- Параллельно — `attempt-writes1/runs/r-20261226-134728-ec7768`.

Оба раза при независимой сверке получены код 10 и ровно одна ошибка
у `substitute`. Подготовка и очистка `normal` правомерны.

## Стоимость

До оптимизации S8-332 в памяти сравнивались две версии `ui_policy.py` на одной и той же
загруженной записи. Снимок S8-330 — `$z/ui-330.py`, SHA-256
`371FA5074D79BD343F8FA515C4FE6F8DD69ECADB8713A5E25207B3F635AC2E15`.
В замере ниже он был текущим модулем `testence.ui_policy`.
При запуске на более новой версии цифры будут относиться уже к ней.
После прогрева сделано 40 пар по 300 вызовов,
порядок менялся в каждой паре. Ответы должны совпасть до последнего
сообщения. В таблице приведены медианы в микросекундах за вызов
и медиана относительной разницы пар (`$z/attempt330-timing.log`).

| Архив | Результат | 39f97a2 | S8-330 | Изменение |
|---|---|---:|---:|---:|
| `r-20261226-131455-62f886` | Правильная запись через браузер | 40,667 | 43,650 | +6,04% |
| `r-20261226-131505-d40ffb` | Правильно привязанный POST после клика | 51,336 | 54,751 | +6,78% |

Контроль стоит около 3–3,4 мкс на коротком сценарии. Время чтения
файлов, запуска браузера и прохождения тестов сюда не входит.

## Воспроизведение

Тяжёлые команды выполняются по очереди под общей эксклюзивной
блокировкой `$z/serial-lab.lock`. Перед повторением выберите свежие
каталоги для pytest. Первая команда тестирования отражает исходный
контроль до исправления на xdist, вторая — промежуточную серию, третья — всю новую регрессию.
После правки mypy первоначально указал на два допускающих None
ключа словаря. Добавлены явные значения по умолчанию. Повторный
запуск и обе проверки Ruff завершились успешно.

```powershell
Set-Location D:/Projects/testence-s873
$z="$PWD/outputs/s8155-20261221"
$tv="$PWD/.venv/Scripts/python.exe"
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
uv run --no-sync pytest -q tests/test_ui_attempt_writes.py -p no:cacheprovider --basetemp="$z/pytest-attempt330-a" --tb=short *> "$z/attempt330-a.log"
uv run --no-sync pytest -q tests/test_ui_attempt_writes.py -p no:cacheprovider --basetemp="$z/pytest-attempt330-b" --tb=short *> "$z/attempt330-b.log"
uv run --no-sync pytest -q tests/test_ui_attempt_writes.py -p no:cacheprovider --basetemp="$z/pytest-attempt330-c" --tb=short *> "$z/attempt330-c.log"
uv run --no-sync mypy --cache-dir "$z/mypy-330" src/testence/ui_policy.py
uv run --no-sync ruff format --check src/testence/ui_policy.py tests/test_ui_attempt_writes.py
uv run --no-sync ruff check --no-fix src/testence/ui_policy.py tests/test_ui_attempt_writes.py
@'
from pathlib import Path
from statistics import median
from time import perf_counter_ns
from types import ModuleType
import subprocess,sys
from testence import ui_policy
from testence.export import LoadedRun
from testence.contracts import load_plan

old=ModuleType("testence._prior_policy")
old.__package__="testence"
exec(compile(subprocess.check_output(["git","show","39f97a2:src/testence/ui_policy.py"]),"baseline","exec"),old.__dict__)
z=Path(sys.argv[1])
root=z/"pytest-full325/ui-policy0"
plan=load_plan(root/"approved.json")
cases={}
for file in sorted((root/"runs").glob("r-*/run.jsonl")):
    if file.parent.name.endswith("collection"):continue
    run=LoadedRun.from_directory(file.parent)
    if run.tests and run.tests[0].nodeid.endswith(("::test_real","::test_between")):
        cases.setdefault(run.tests[0].nodeid,run)
assert len(cases)==2
for name,run in cases.items():
    expected=old.ui_plan_errors(run,plan)
    assert bool(expected)==name.endswith("::test_between")
    assert ui_policy.ui_plan_errors(run,plan)==expected
    times=[[],[]]
    count=300
    for block in range(41):
        for slot in ((1,0) if block%2 else (0,1)):
            check=(old,ui_policy)[slot].ui_plan_errors
            start=perf_counter_ns()
            for _ in range(count):
                assert check(run,plan)==expected
            elapsed=(perf_counter_ns()-start)/count/1000
            if block: times[slot].append(elapsed)
    print(name,run.run_id, [round(median(t),3) for t in times],
          round(median(100*(b/a-1) for a,b in zip(*times)),2))
'@ | & $tv - $z > "$z/attempt330-timing.log"
```

Следующий контроль — отличить потерю однозначной привязки запроса
от недоступного журнала в отчёте по нескольким планам. Сначала
повторить тесты разных исполнителей и нескольких контекстов.

```powershell
uv run --no-sync pytest -q tests/test_ui_attempt_writes.py tests/test_ui_actor_writes.py tests/test_ui_policy.py -p no:cacheprovider --basetemp="$z/pytest-attempt330-next" --tb=short
```
