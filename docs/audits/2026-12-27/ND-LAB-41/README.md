# ND-LAB-41 · Запись клиента между кликом и независимой проверкой

27 декабря 2026 года, ветка `codex/nextdish-observation-lab`, база
`d4962a6`, исправление `b3febbb`. Windows 11 build 26300, CPython
3.13.11, Playwright 1.62.0, локальный Chromium headless, loopback.
Продолжение [ND-LAB-40](../ND-LAB-40/README.md) и проверка условий
[ADR 0040](../../../en/adr/0040-reviewed-persistence.md).

## Как получалось ложное подтверждение

В плане `audit`, сценарий `save`, `visible/a.visible` проверяет сообщение
Saved, `stored/a.stored` проверяет `stored=true` отдельным чтением.
В варианте `repaired` сервер принимает POST из браузера, но первая запись
не меняет состояние. После экранного результата тест получает
`stored=false`, сам вызывает POST и только потом передаёт независимой
проверке свежий ответ GET с `stored=true`. Раньше каждый фрагмент цепочки
по отдельности соответствовал плану. Проверка действий заканчивалась
на сообщении Saved. Привязка `persistence.write` описывает более ранний
клик и регистрируется уже после записи теста.

[Проверка цепочки](../../../../src/testence/persistence.py) теперь в своём
проходе запоминает позиции `api.request` клиента для методов за пределами
`GET`, `HEAD`, `OPTIONS`. Для каждого связанного клика проверяется первая
такая позиция после его начала. Адрес, тело и успешность ответа не служат
исключениями. Если запись попала до финального чтения или до более поздней
проверки на экране, `a.stored` не подтверждается. Интервал внутри экранной
проверки уже защищён `ui_steps`. Это важно и при `save_and_verify_state`,
где сначала может идти чтение, и при повторном опросе с ожиданием
стабильности. Байты запросов, ожидания и последовательность действий
прежние. Данные не кэшируются. Подготовка перед действиями и очистка
после обеих проверок допустимы. Условия отражены в инструкциях
[RU](../../../ru/ui-quality.md) и [EN](../../../en/ui-quality.md).

Оценка попытки и внешняя сверка правил используют одну проверку. Для
попавшего в попытку события несовпадение отдельного поля идентичности
не снимает запрет на запись клиента. Положительные доказательства должны
по-прежнему совпадать по всем восьми полям. Для полного события
`itemgetter` получает их одним вызовом. Отсутствие поля исключает
использование события как подтверждения. Список полей сохранён.

## Контроли

В [матрице сохранений](../../../../bench/persistence_proof.py) к четырнадцати
отрицательным примерам добавлен `client-repair` с явной проверкой первого
отрицательного GET. [Регрессия](../../../../tests/test_persistence.py)
проверяет обе оценки, два POST и два GET. Дополнительно на копиях успешных
попыток проверяются положение запроса, чтения, нестандартные и отсутствующие
методы, изменение идентичности, опрос и оба порядка проверок.

В `outputs/nd-lab41/red.log` 13 падений. Пять положительных контролей
сначала теряли `run.start` при выделении одной попытки для оценки плана.
После исправления фикстуры в `baseline.log` на исходном коде 10 ошибок и
43 успешные проверки за 19,25 с. Все пять разрешённых вариантов прошли.
`client-repair` ошибочно получил `verified`. После проверки интервала
`green.log` содержит 53 успешных теста за 19,12 с. После оптимизации
сравнения полей и добавления контроля пропущенного `worker` в `candidate.log`
54 прошли за 18,14 с. Это разные наборы, времена не используются как замер
ускорения. Артефакты каждого этапа лежат в одноимённых каталогах, запуски
`fresh-gaps` и `fresh-valid`.

[Один воркер](../ND-LAB-40/repair_gap.py), исходный запуск
`r-20261227-101111-cc3c86` в `outputs/nd-lab40/repair`, новый
`r-20261227-101739-dca998` в `outputs/nd-lab41/repair`. По два
успешных исполнения pytest, одинаковые номера событий и счётчики сервера.
В обоих журналах seq 59 показывает успех, 61 возвращает false, 62 меняет
состояние, 63 привязывает браузерный запрос, 64 возвращает true, 66
фиксирует утверждение. В `repair.log` у `reference` остаётся `verified`.
У `repaired` теперь `unverified`, подтверждено одно из двух обязательных
утверждений. Сверка плана указывает `a.stored` и причину
`unexpected test API request between click and fresh read`. Повторное
чтение старого журнала новым кодом даёт такой же отказ.

## Цена проверки и полный цикл

[check.py](check.py) использует одни и те же четыре успешные попытки
из `candidate/proof0/valid/runs/fresh-valid`, суммарно 126 событий.
На 1600 вариантах пропуска или изменения полей идентичности результаты
и причины совпали со старой функцией. Контроль относится к исходно
корректным цепочкам без дополнительных записей клиента. В `check.log`
сравнивается `persistence_errors` с готовыми привязками UI, по 12 серий
из 500 повторов всех четырёх попыток, порядок меняется. Медиана на
попытку снизилась с 105,54 до 62,62 мкс (−40,7%). В каждом из двенадцати
сравнений новая проверка быстрее.

[pairs.py](pairs.py) извлекает две локальные версии `src` в каталог
замеров. Обе запускают одну матрицу `b3febbb`. Путь пакета проверяется
также в дочерних процессах. Четыре воркера в каждом запуске как в штатной
матрице. Один запуск включает новый процесс, локальный сервер, pytest,
проверку плана, перечитывание и сверку результатов. Извлечение исходников
в это время не входит. Пары по 22 попытки на сторону, время в секундах
по `pairs.log` и `pairs/times.json`.

| Пара | Порядок | A, `d4962a6` | B, `b3febbb` |
|---|---|---:|---:|
| 0 | AB | 14,106 | 16,314 |
| 1 | BA | 12,736 | 13,377 |
| 2 | AB | 12,362 | 12,304 |
| 3 | BA | 12,274 | 12,089 |
| 4 | AB | 12,103 | 11,955 |
| 5 | BA | 11,458 | 11,643 |
| Медиана | | 12,318 | 12,196 |
| Сумма | | 75,040 | 77,681 |

Медиана снизилась на 0,99%, медиана парных разностей B−A равна
+63 мс, B быстрее в трёх парах. Сумма выросла на 3,52%. Первая
пара дала 2,208 с из лишних 2,641 с. Ничего не исключалось.
Порог ADR в 3% относится к медиане. Доказательств ускорения
полного цикла нет. Наблюдается снижение времени обеих сторон к концу
серии, есть смысл отдельно проверить влияние прогрева процессов.

[compare.py](compare.py) по исходным журналам сверяет идентификаторы
кейса и варианта, дайджесты теста и плана, шаги, адреса UI, методы,
результаты, привязки и порядок внутри каждой попытки. В `compare.log`
12 запусков, по 44 утверждения и 24 записи на сервере. Реальное число
чтений от 63 до 68, опрос ограничен прежними сроками, в журнале остаются
первое и последнее чтения. Во всех 264 исполнениях матрицы только
`client-repair` меняет оценку между версиями. Для B четыре `verified`,
шестнадцать `unverified`, `lost` остаётся `violated` и `offline` —
`inconclusive`. В каждом запуске ожидаемые падения `other-write`, `lost`
и `offline` дают pytest 1. Итоговый запуск `fresh-p5-d4962a6`, последняя
проверка кандидата `fresh-p5-b3febbb`. Пути имеют вид
`pairs/p5-b3febbb/runs/fresh-p5-b3febbb/run-gw0.jsonl`, соседние файлы
других воркеров, `pytest.log`, `result.json` и `ci.json` в каталоге пары.

## Остаточный риск и следующий опыт

В соседней сессии S8-409 (`dcd1625`) проверяется принадлежность вызовов
в сравнении нагрузки. Здесь [readback.py](readback.py) сравнивает
оценку попытки и внешний план после загрузки обоих синтетических
журналов. Проверяются SHA-256 исходных файлов до и после опыта.
В `readback.log` при изменении `attempt_id` в памяти возникла лишняя
строка `not_run`. В `readback2.log` её вывели отдельно. В итоговом
`transfer.log` сохранён список всех попыток без свёртки по названию.

Если изменить только `proof_id` на seq 62, оценка попытки по-прежнему
отклоняет результат, а внешний план больше не видит запроса. При переносе
всех идентификаторов на завершившийся `reference` прежнее место запроса
в потоке воркера сохраняется. Обе попытки становятся `verified`, сверка
плана не сообщает ошибок. Это опыт над копиями событий после чтения,
не проверка обхода манифеста или возможность произвольной подмены на диске.
Произвольные HTTP-клиенты вне журнала и изменение состояния через GET
также не обнаруживаются этим правилом.

Следующий опыт ND-LAB-42 должен проверять принадлежность по открытой
попытке на конкретном воркере до разбиения по ID. Проверить перенос,
пропущенные поля, отдельный воркер, легитимную настройку вне попытки
и чередование двух исполнений. Сохранить результат `reference`, оба
ID утверждений и локализованную причину для `repaired`. Начать с команды
`uv run --no-sync python -B docs/audits/2026-12-27/ND-LAB-41/readback.py outputs/nd-lab40/repair outputs/nd-lab41/repair`.

## Регрессия и воспроизведение

На `b3febbb` полный pytest в новом процессе, `full.log` и
`runs/r-20261227-101827-d55f9f/run.jsonl`. Прошли 3122 теста за
1807,08 с, четыре пропуска. Прежнее предупреждение `pytest_plugin.py:768`
из синтетического теста `test_pytest_id_escapes_are_a_known_form`.
В `examples.log` и `runs/r-20261227-104836-55ecf9/run.jsonl` пять
примеров прошли за 12,90 с, один пропуск. По `test.end` совпали все
пропущенные ID в сравнении с `r-20261227-093958-ac07f5` и
`r-20261227-101052-39312e`. Это две проверки файловых ссылок, две
дерева процессов и `test_pack_assembly_demo`. Итоговые Ruff format и Ruff check прошли,
проверены 440 файлов. Mypy прошёл на 141 файле. В `docs.log` 14 тестов
документации за 0,73 с.

Артефакты под `outputs/nd-lab41`. Для нового прогона нужен пустой путь
`$z`, для повторного чтения также архив ND-LAB-40. Проверки вариантов
`red`, `baseline`, `green` использовали команду профильного запуска ниже
с заменой `candidate` соответствующим именем до и после изменений.
Без внешнего стенда и удалённого CI. Код 10 принадлежит локальному
вычислению качества на заведомо дефектных сценариях.

```powershell
$ErrorActionPreference='Stop'
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-27/ND-LAB-41'
$z="$PWD/outputs/nd-lab41"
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
uv run --no-sync ruff format --check src tests bench scripts examples
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync ruff check src tests bench scripts examples
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync mypy src scripts
if($LASTEXITCODE){exit $LASTEXITCODE}
}
$env:NO_PROXY='127.0.0.1,localhost'
Invoke-SerialLab {
uv run --no-sync python -B "$d/../ND-LAB-40/repair_gap.py" "$z/repair" *> "$z/repair.log"
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync pytest -q tests/test_persistence.py -p no:cacheprovider --basetemp="$z/candidate" --tb=short --durations=3 *> "$z/candidate.log"
$r=$LASTEXITCODE
Get-Content "$z/candidate.log" -Tail 18
if($r){exit $r}
}
$env:NO_PROXY=$original
Invoke-SerialLab {
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/full" --tb=short --durations=12 *> "$z/full.log"
$r=$LASTEXITCODE
Get-Content "$z/full.log" -Tail 18
if($r){exit $r}
uv run --no-sync pytest examples -q --testence-headless -p no:cacheprovider --basetemp="$z/examples" --tb=short *> "$z/examples.log"
Get-Content "$z/examples.log" -Tail 6
if($LASTEXITCODE){exit $LASTEXITCODE}
}
uv run --no-sync python -B "$d/readback.py" outputs/nd-lab40/repair "$z/repair" *> "$z/transfer.log"
$r=$LASTEXITCODE
Get-Content "$z/transfer.log" -Tail 14
if($r){exit $r}
$env:NO_PROXY='127.0.0.1,localhost'
Invoke-SerialLab {
uv run --no-sync python -B "$d/pairs.py" "$z/pairs" *> "$z/pairs.log"
$r=$LASTEXITCODE
Get-Content "$z/pairs.log" -Tail 16
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/check.py" "$z/pairs" "$z/candidate/proof0/valid/runs/fresh-valid" *> "$z/check.log"
$r=$LASTEXITCODE
Get-Content "$z/check.log" -Tail 8
if($r){exit $r}
uv run --no-sync python -B "$d/compare.py" "$z/pairs" *> "$z/compare.log"
$r=$LASTEXITCODE
Get-Content "$z/compare.log" -Tail 16
if($r){exit $r}
}
$env:NO_PROXY=$original
Invoke-SerialLab {
$dirs='src','tests','bench','scripts','examples','docs/audits/2026-12-27/ND-LAB-41'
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
