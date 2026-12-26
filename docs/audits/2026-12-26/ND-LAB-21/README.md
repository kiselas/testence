# ND-LAB-21 · Когда одного записанного POST недостаточно

26 декабря 2026 года, ветка `codex/nextdish-observation-lab`. База
`365f4ed`, реализация `94dff6a`. Windows 11 build 26300, CPython 3.13.11,
pytest 9.1.1, Playwright 1.62, локальный Chromium headless.
Продолжение [ND-LAB-20](../ND-LAB-20/README.md) о подсчёте
запросов после клика. Стенд синтетический на 127.0.0.1.

## Гипотеза

Буфер Playwright хранит до 2000 сетевых записей. Действует также
общий лимит 8 МиБ. Если два POST пришлись на последнее свободное
место, то даже идеальное сравнение записанного запроса, сообщения
«Сохранено» и свежего GET не докажет однократность отправки.
Похожая проблема возникает в отдельном пути привязки `verify_state`
к рассмотренному UI-плану. Проверка должна учитывать потери от начала
конкретного действия до связывания записи, включая ожидание ответа.

## Что изменилось

* `src/testence/engine/network.py` отмечает счётчик исчерпания лимитов
  и поколение сетевого журнала. Ошибку получения счётчика не включаем
  в журнал. Непригодный счётчик не даёт подтвердить сохранение.
  Для движков без такого счётчика сохраняется прежняя проверка записей.
* `src/testence/engine/playwright_cdp.py` отмечает сброс буферов даже
  при неизменном количестве пропусков. `network_log_since` копирует
  только новые элементы списка. Объекты записей остаются прежними,
  так что завершение ответа по-прежнему обновляет ту же запись.
* `src/testence/oracle.py` запрещает `save_and_verify_state` подтверждать
  однократную запись после потери захвата. Неполные данные дают
  `inconclusive` и `operation.incomplete_capture`. До привязки сущности
  и вызова чтения выполнение не доходит. Обнаруженный дубль, mock
  или определённая ошибка HTTP по-прежнему дают `failed`.
* `src/testence/dsl/steps.py` и `src/testence/persistence.py` сохраняют
  начало интервала для клика с правилом привязки. Если до связывания
  записи были потери, в том числе при ожидании её статуса, `persistence.write`
  не выдаётся. Самостоятельная проверка значений через `verify_state`
  может успешно выполниться, но проверка полноты доказательств
  должна отклонить такой результат.
* `tests/test_network_completeness.py` проверяет и старые потери, и
  потерю при клике, при получении ответа, между кликом и чтением,
  сброс, неподходящие значения счётчика и идентичность записей.

Счётчик охватывает весь наблюдаемый сетевой поток движка, включая
отброшенные из-за размера тела. При исчерпании лимита нельзя достоверно
связать потерю с конкретным маршрутом. Поэтому посторонний запрос
в этот интервал также может сделать доказательство неполным. Отказ
по обычной политике захвата тела вне этого счётчика. Фильтр
`api_prefix`, события за пределами окна и ответы, для которых захват
тел отключён, остаются отдельными ограничениями. Поведение не меняет
число обращений к продукту ради получения успешного результата.

## Проверки до и после

Первая группа воспроизвела девять сбоев на базе. В четырёх случаях
с единственной оставшейся записью ожидалось исключение, но его
не было. В двух случаях без записи потеря была ошибочно принята за
отсутствие отправки. Ещё три контроля обнаружили ошибочную выдачу
ссылки на запись для UI-плана. После правки прошли все 13 тестов.
Дополнительная проверка HTTP 503 поймала регрессию в первой версии
защиты. Известная ошибка получила `inconclusive`. После исправления
порядка классификации прошли 111 тестов, включая 20 новых.

## Цена проверки при разной длине истории

[snapshot.py](snapshot.py) использует движок без запуска браузера,
синтетические GET до отметки и единственный POST после неё. Время в
мкс на вызов. По три блока прогрева и 30 блоков по 1000 вызовов
в каждом режиме, порядок циклически сдвигается. Замер пика Python
через `tracemalloc` выполняется отдельно, после создания истории.
Идентичность возвращаемой записи обязательна.

| Старых записей | Копия всего списка и срез | Только срез | Срез с двумя проверками счётчика | Пик до → после, байт |
| ---: | ---: | ---: | ---: | ---: |
| 0 | 0,166 | 0,180 | 0,823 | 80 → 72 |
| 100 | 0,380 | 0,184 | 0,835 | 880 → 72 |
| 1000 | 1,828 | 0,180 | 0,847 | 8080 → 72 |
| 1999 | 4,222 | 0,252 | 0,998 | 16 064 → 72 |

При пустом журнале медиана парной добавки 0,658 мкс, около предела
экономия 3,207 мкс. Это цена снимка и отметок. Весь цикл дополнительно
включает выбор кандидатов, работу браузера и свежий GET.


## Воспроизведение в Chromium

[overflow.py](overflow.py) запускает обе версии `oracle.py` на одном
движке и одной странице с отдельным переходом для каждого случая.
В режиме `overflow` лимит числа записей временно равен текущей отметке
плюс один. Меняется только предел тестового захвата. Два POST с
идентичными байтами делает обработчик отправки формы при одном
доверенном клике. Барьер на сервере не пропускает даже первый ответ
до получения обеих записей. Сверены входные события, запись, результат
на странице, маршрут, счётчик потерь и порядок всех шагов в журнале.

| Сценарий | POST на сервере / в журнале | Раньше / GET | Теперь / GET |
| --- | ---: | --- | --- |
| single | 1 / 1 | passed / 1 | passed / 1 |
| double | 2 / 2 | failed / 0 | failed / 0 |
| overflow | 2 / 1 | passed / 1 | inconclusive / 0 |
| after | 1 / 1 | passed / 1 | passed / 1 |

В `after` накопленный счётчик равен единице ещё до клика. Потерь
внутри действия нет. Проверка не срабатывает на старый пропуск.
Все восемь проверок квитанции `unit/saved` действительно выполнены,
а `unit/persisted` имеет отдельный исход. При `inconclusive` в
библиотечном вызове сохраняется запись с нулём попыток. Журнал
`outputs/nd-lab21/overflow/overflow/run.jsonl`, run ID `overflow`.

[reviewed.py](reviewed.py) использует неизменённый PlanSpec и локальный
запуск из `bench/persistence_proof.py` на его штатных четырёх воркерах.
Вариант `twice` ограничивает число сетевых записей только в своём
тесте. Сервер увидел два POST и один свежий GET. Обе проверки
`a.visible` и `a.stored` успешны, но нет `persistence.write`,
а в привязке отмечена неполнота захвата. Проверка качества вернула
`unverified` для `twice` и для `shortcut` с записью напрямую через API.
`reference` и `helper` получили `verified`. Результат pytest — четыре
успешных теста за 3,80 с, код локальной оценки качества 10, как
требуется для двух пробелов. Run ID `fresh-reviewed`, артефакты
`outputs/nd-lab21/reviewed/{runs/fresh-reviewed,result.json,ci.json,pytest.log}`.

## Полный цикл

[Сценарий ND-LAB-20](../ND-LAB-20/cycle.py) на одном воркере
чередует старый и новый модуль `oracle` на общем движке текущей версии.
Первый обращается к прежнему `network_log` и делает полный снимок.
Второй запрашивает срез и проверяет счётчик. Сравнение изолирует
изменение в пути `save_and_verify_state`. Стоимость полного
`PersistenceTracker` эти пары не измеряют. В каждом процессе
по две стороны в 12 измеряемых парах на каждый размер и по одной
прогревочной паре. В B обращены порядок размеров и первая сторона.
Сверены все 112 сценариев, включая восемь отрицательных контролей
`lost`, `neighbor`, `wrong-ui` и `ambiguous`. Все 12 искажений
копий журнала отклонены, включая удаление клика и подмену UI на API.

Время в мс. `save` включает клик, ожидание и свежий GET. Цикл
начинается до навигации и заканчивается проверкой квитанции.
Числа p95 рассчитаны включительно для 24 случаев на сторону.

| Группы и интервал | p50 до → после | p95 до → после | Сумма до → после | Изменение | Быстрее |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2, save | 68,55 → 75,15 | 91,81 → 88,99 | 1693,22 → 1751,80 | +3,46% | 13/24 |
| 2, цикл | 183,27 → 192,72 | 215,60 → 211,27 | 4513,52 → 4567,07 | +1,19% | 13/24 |
| 100, save | 131,03 → 124,33 | 1385,23 → 1411,56 | 10 452,94 → 10 372,64 | −0,77% | 13/24 |
| 100, цикл | 395,39 → 380,07 | 1627,08 → 1637,64 | 16 451,44 → 16 384,65 | −0,41% | 15/24 |

На двух группах полная сумма изменилась на +111,21 мс в A и −57,66 мс
в B. На ста группах −339,65 и +272,87 мс. В каждой большой серии по три
сохранения дольше 500 мс на каждую сторону. На короткой таких случаев
нет. Знак меняется с порядком. Устойчивый выигрыш на времени браузера
не подтверждён. Артефакты в `outputs/nd-lab21/{A,B}/cycles.jsonl` и
`binding/run.jsonl` под каждым из этих каталогов, run ID `binding`.

## Команды

Запуск из рабочей копии. Для нового опыта нужны пустые каталоги
артефактов и ранее не использованные пути pytest. Каждая группа
тяжёлых проверок выполняется отдельно, захват одного и того же
дескриптора перед запуском. При занятости повторялся только захват
с интервалом 4 с. Для `A` и `B` было одно общее окно.

```powershell
$d='docs/audits/2026-12-26/ND-LAB-21'
$z="$PWD/outputs/nd-lab21"
$env:TESTENCE_DEBUG_PORT='0'
New-Item -ItemType Directory -Force "$z/tmp" | Out-Null
git show 365f4ed:src/testence/oracle.py | Set-Content -Encoding utf8NoBOM "$z/baseline.py"
git rev-parse 365f4ed:src/testence/oracle.py
git hash-object --path=src/testence/oracle.py outputs/nd-lab21/baseline.py
# На основе с первыми 13 новыми тестами, затем с первой правкой
uv run --no-sync pytest -q tests/test_network_completeness.py -p no:cacheprovider --basetemp=outputs/nd-lab21/tmp/red --tb=short *> "$z/red.log"
uv run --no-sync pytest -q tests/test_network_completeness.py -p no:cacheprovider --basetemp=outputs/nd-lab21/tmp/green --tb=short *> "$z/green.log"
# С добавленным HTTP 503 до исправления приоритета
uv run --no-sync pytest -q tests/test_network_completeness.py -p no:cacheprovider --basetemp=outputs/nd-lab21/tmp/http --tb=short *> "$z/http.log"
# На исправленной версии
uv run --no-sync pytest -q tests/test_network_completeness.py tests/test_expected_state.py tests/test_network_signals.py tests/test_persistence.py::test_wait_only_for_the_original_pending_write --tb=short -p no:cacheprovider --basetemp=outputs/nd-lab21/tmp/focused2 *> "$z/focused2.log"
uv run --no-sync python -B "$d/snapshot.py" > "$z/snapshot.log"
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
function Invoke-SerialLab([scriptblock]$body) {
    $path='D:/Projects/testence-s873/outputs/s8155-20261221/serial-lab.lock'
    $lock=[IO.File]::Open($path,'OpenOrCreate','ReadWrite','None')
    try { & $body } finally { $lock.Dispose() }
}
$env:NO_PROXY='127.0.0.1,localhost'
Invoke-SerialLab { uv run --no-sync python -B "$d/reviewed.py" "$z/reviewed" *> "$z/reviewed.log" }
Invoke-SerialLab { uv run --no-sync python -B "$d/overflow.py" "$z" "$z/overflow" *> "$z/overflow.log" }
Invoke-SerialLab {
    foreach ($n in ('A','B')) {
        uv run --no-sync python -B "$d/../ND-LAB-20/cycle.py" "$z" $n *> "$z/$n.log"
        if ($LASTEXITCODE) {throw $n}
    }
}
uv run --no-sync python -B "$d/../ND-LAB-20/review.py" "$z" > "$z/review.log"
```

Сверенный blob исходного модуля `9dabfb6f89b95930928041e82770b6d9b06edc8d`.


## Регрессия

На `94dff6a` прошли Ruff и mypy. В новых процессах со штатным
окружением, временной папкой выше и `TESTENCE_DEBUG_PORT=0`
выполнены полная проверка и примеры.

```powershell
$dirs='src','tests','bench','scripts','examples','docs/audits/2026-12-26/ND-LAB-21','docs/audits/2026-12-26/ND-LAB-20'
uv run --no-sync ruff format --check @dirs
uv run --no-sync ruff check @dirs
uv run --no-sync mypy src scripts
Invoke-SerialLab {
    uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/full" --tb=short --durations=12 *> "$z/full.log"
    uv run --no-sync pytest examples -q --testence-headless -p no:cacheprovider --basetemp="$z/examples" --tb=short *> "$z/examples.log"
}
@"
from collections import Counter
import json
from pathlib import Path
def outcomes(run):
    with (Path("runs")/run/"run.jsonl").open(encoding="utf-8") as file:
        return Counter((e["test"], e["status"]) for line in file if (e:=json.loads(line))["kind"]=="test.end")
for a,b,n in [("r-20261226-174150-42f59a","r-20261226-184909-299d51",20),("r-20261226-180240-123481","r-20261226-191021-471781",0)]:
    old,new=map(outcomes,(a,b))
    print(a,b,old.total(),new.total(),Counter((case.split("::")[0],status) for case,status in (new-old).elements()))
    assert not old-new and (new-old).total()==n
"@ | uv run --no-sync python -
```

* `full.log` и `runs/r-20261226-184909-299d51/run.jsonl` — 3063 passed,
  4 skipped, 1 warning за 1271,47 с. Предупреждение `pytest_plugin.py:768`
  о параметре `secret` в ID теста `test_pytest_id_escapes_are_a_known_form`
  сохранилось с предыдущего прогона.
* `examples.log` и `runs/r-20261226-191021-471781/run.jsonl` — 5 passed,
  1 skipped за 8,48 с.
* Все прежние 3047 исходов и шесть исходов примеров из ND-LAB-20
  сохранены, включая кратность. Добавлены только 20 passed в
  `tests/test_network_completeness.py`. Неожиданных падений в
  браузерных опытах и общем прогоне не было.

Следующий опыт — измерить отдельно стоимость определения исходного
файла и номера строки в `_source_location` на длинной серии привязанных
UI-проверок. Проверить перенос в другую рабочую папку, одноимённые
файлы, разные строки одного модуля и ссылки за пределы проекта.
Сравнивать каждое поле `source`, не убирать привязки и не кешировать
проверяемое состояние. Начать с измерения полного вызова проверки
на синтетических данных. Команда для базовой серии после подготовки
`baseline.py` в `$z`

```powershell
uv run --no-sync python -B "$d/../ND-LAB-20/cost.py" "$z"
```

Проверка ссылок после записи аудита — 14 passed за 0,55 с.

```powershell
uv run --no-sync pytest -q tests/test_documentation.py -p no:cacheprovider --basetemp=outputs/nd-lab21/tmp/docs --tb=short *> outputs/nd-lab21/docs.log
```
