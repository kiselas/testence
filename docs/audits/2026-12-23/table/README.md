# S8-265 · Сверка всей таблицы за одно чтение

23 декабря 2026 года. Windows 11, Python 3.13.11, pytest 9.1.1,
Playwright 1.62.0, Chromium без окна, один процесс. Testence от
`d96cdf5`, изменения S8-265 в `codex/outcome-scopes`. NextDish
`135437be`, дерево frontend `da400a5d`. Только локальный стенд RU.
Предыстория и исходные проверки в [S8-263](../academy-launch/README.md).

## Задача и границы

Нужно доказать, что после действия добавилось ровно одно зачисление
нужного сотрудника и сохранились оба прежних. Счётчик пропустит подмену
статуса или доли. Поочерёдные обращения к ячейкам занимают время
и могут собрать строку из разных состояний страницы.

В [экспериментальном правиле](../../../ru/ui-quality.md) автор указывает
в плане колонки и полные строки. Для каждой попытки чтения движок делает
один вызов Playwright. В изолированном контексте сравнивает набор строк
с учётом числа повторов. Порядок строк свободный. В журнале проверки
остаются цель, число строк и хеш задания. Текст в описании элемента очищен.
Использовать синтетические данные. Сам план, снимки экрана, исходный HTML
и сторонние трассы браузера могут содержать значения.

Реализация в `src/testence/table.py`, `engine/table.py`,
`engine/playwright_cdp.py`, `dsl/steps.py`, `contracts/plan.py`,
`contracts/schemas/evidence.schema.json`, `pytest_plugin.py`,
`assurance.py`, `ui_policy.py`, `timing_waits.py`, `profiling.py`.
Проверки в `tests/test_ui_table.py` и `tests/test_wait_outcomes.py`.
Справка обновлена в обеих версиях `ui-quality` и `evidence-schema`.

Простая HTML-таблица с непустыми видимыми значениями, без объединений
в теле. Отдельно проверяются скрытая копия, повтор, старая выдача,
чужой сотрудник, подмена плана и отказ чтения. Результат ограничен
выбранными колонками текущей страницы. Нельзя вывести из него сохранение
в базе, содержимое других страниц, отсутствие перекрытия элемента
или одновременность с отдельной проверкой счётчика.

## Время одного сравнения

[Измерение](timing.py) меняет порядок трёх способов чтения на статической
странице. Один разогрев и девять замеров каждого способа. Три выбранные
колонки, одинаковые ожидаемые значения. После измерений одна доля заменена
на `9 / 9`. Все способы заметили ошибку при каждом размере.

| Строк | Отдельные вызовы, мс | Ручной JS, мс | expect_table, мс |
|---:|---:|---:|---:|
| 3 | 46,060 | 1,047 | 1,908 |
| 25 | 337,703 | 2,070 | 2,491 |
| 100 | 1483,103 | 4,264 | 5,606 |

Медианы для движка. Поэлементный способ делает два вызова для подсчётов
и по три на строку. Ручной JS выполняется в контексте страницы и не
собирает описание элемента. Встроенный вариант быстрее поэлементного
и проигрывает ручному JS. На 25 строках экономия против отдельных
вызовов 335,21 мс. Это измерение одной операции на данной машине.
Данных о доле таких операций в шестичасовом прогоне нет.

## CORE-336

[Копия](prepare.py) сохраняет все 32 обязательные проверки
`training-admin.ru.core-336.launch` и добавляет `before.table`,
`draft.table`, `active.table`. План `nextdish.academy-launch-probe.ru`,
`sha256:323833856fbf3f476cbb587bc204a61fa9cba658cee4e09af04ae385bd99407e`.
[Разбор](review.py) попарно сравнил серии 516–518 с 519–521. Совпали
все 96 прежних результатов и ожиданий. В каждом новом журнале 35
наблюдений, из них 28 UI. Все 282 события типизированных шагов
новой серии соответствуют схеме. Проверены и привязки плана.

| Прогон | Ручные чтения s14, s38, s51 в сумме, мс | s15 | s39 | s52 | s55 | pytest, с |
|---|---:|---:|---:|---:|---:|---:|
| nd058-519 | 5,9 | 5,7 | 4,1 | 4,1 | 10012,7 | 14,27 |
| nd058-520 | 6,2 | 5,4 | 4,1 | 3002,7 | 10011,1 | 16,99 |
| nd058-521 | 5,6 | 5,8 | 3,8 | 4,3 | 10018,1 | 13,90 |

Времена шагов в мс. Ручной код всегда запускался первым. В 520 подмена
`wrong-progress` изменила только `active.rows` и `active.table`. Первый
способ сразу возвращает сравнение. Второй ждёт до 3 с, чтобы разрешить
обновление UI. Успешные встроенные шаги стоят 13,9 мс в сумме. Для
этого экрана ценность в проверяемой привязке без собственного JavaScript.

Во всех трёх случаях код pytest 1. В 521 на s55 через 10 с новая
программа так и не появилась у сотрудника. Нарушены `learner`, `cards`,
`private`, `errors`. Блокировка внешних обращений сохранена. Данные
администратора не доказывают завершение пути учащегося и наставника.
Покрытие NextDish не увеличено. Основной набор, приложение и CI не меняли.

## Повторение

Из Testence. На той же машине существующие каталоги pytest и отчёты
сохранить, для новой серии выбрать свежие имена. Серии выполнялись
последовательно с блокировкой `$z/serial-lab.lock`.

```powershell
$fw='D:/Projects/testence-s873'
$tv="$fw/.venv/Scripts/python.exe"
$z="$fw/outputs/s8155-20261221"
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-23/table'
uv run --no-sync pytest -q tests/test_ui_table.py tests/test_wait_outcomes.py --basetemp="$z/pytest-table264c" --tb=short -p no:cacheprovider *> "$z/table264c.log"
uv run --no-sync python "$d/timing.py" *> "$z/timing264a.log"
uv run --no-sync python bench/assertion_latency.py > "$z/assertion265.json"
```

Первый браузерный запуск `table264a.log` выявил потерю `conditions`
в сводке, 46 успешных и одна ошибка. После доработки `table264b.log`
выявил ошибку ожидания в новом тесте. Для противоречивой разбивки
читатель возвращает null. Оба читателя проверены. Итог `table264c.log`
69 успешных за 8,85 с. Журнал `$z/pytest-table264c/table-policy0/runs/r-20261223-144253-190784`.
Проверка задержек отклонила скрытый текст и дубликат обоими путями.
Медианы Actions для видимости, текста и отложенного текста 6,39,
5,11 и 39,38 мс соответственно.

Из `D:/Projects/ai_rest_gid_nd058/tests_e2e/testence` с теми же переменными.
Для повторного разбора сохранённых журналов достаточно последней команды.
Для новых прогонов нужна отдельная чистая копия с локальной сборкой RU и
журналами 516–518. Использовать [порядок запуска](../academy-launch/README.md)
с тем же запретом внешних запросов, локальным Vite на 127.0.0.1:15158
и остановкой после тройки. Не переиспользовать занятые ID.

```powershell
$env:PYTHONPATH="$fw/src;$((Get-Location).Path)"
uv run --no-project --python $tv python "$fw/$d/prepare.py"
Push-Location .local/launch264
try {
$prefix=@('run','--no-project','--python',$tv)
foreach($n in @(519,520,521)){
 $id="nd058-$n"
 $env:ND058_RUN_ID=$id
 $ctrl=@(if($n -eq 520){'--control';'wrong-progress'})
 if((Test-Path "runs/$id") -or (Test-Path ".local/tmp/$id") -or (Test-Path ".local/$id-replay.log")){throw 'used ID'}
 New-Item -ItemType Directory -Force -Path .local/tmp|Out-Null
 uv @prefix testence plan validate launch.md --check-bindings . --json > ".local/$id-validate.json"
 if($LASTEXITCODE -or !(Get-Content ".local/$id-validate.json" -Raw|ConvertFrom-Json).bindings_valid){throw 'invalid'}
 uv @prefix testence plan prepare launch.md --json > ".local/$id-prepare.json"
 $ready=Get-Content ".local/$id-prepare.json" -Raw|ConvertFrom-Json
 if($LASTEXITCODE -or $ready.status -ne 'ready'){throw 'blocked'}
 uv @prefix testence run --project . --run-id $id @ctrl -- probe_launch.py::test_launch --testence-headless --testence-browser-reuse --basetemp=".local/tmp/$id" -q --tb=short --durations=4 *> ".local/$id-replay.log"
 $rc=$LASTEXITCODE
 if($rc -notin 0,1){throw "pytest exit $rc"}
 uv @prefix testence inspect "runs/$id" --json > ".local/$id-inspect.json"
 if($LASTEXITCODE){throw 'inspect'}
 $inspect=Get-Content ".local/$id-inspect.json" -Raw|ConvertFrom-Json
 if($inspect.integrity_errors.Count){throw 'integrity'}
 $rows=Get-Content "runs/$id/run.jsonl" |ForEach-Object {$_|ConvertFrom-Json}|Where-Object {$_.kind -eq 'assertion'}
 if($rows.Count -ne (Get-Content ".local/$id-validate.json" -Raw|ConvertFrom-Json).assertions.Count){throw 'check count'}
}
} finally { Pop-Location }
uv run --no-project --python $tv python "$fw/$d/review.py" *> "$z/review265b.log"
```

Артефакты в `.local/launch264/runs/nd058-519` … `nd058-521`,
сводки и журналы в `.local/launch264/.local`. Код 0 у разбора
означает воспроизведение диагностической разницы.

## Регрессия

Из каталога Testence с окружением выше, в новом процессе без изменения
`PYTHONPATH`. Для чистого прогона указать новые пути к временным каталогам.

```powershell
uv run --no-sync ruff format --check src tests bench scripts examples
uv run --no-sync ruff check --no-fix src tests bench scripts examples
uv run --no-sync mypy src scripts *> "$z/mypy265b.log"
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/pytest-full265" --tb=short *> "$z/full265.log"
uv run --no-sync pytest examples -q --testence-headless -p no:cacheprovider --basetemp="$z/pytest-examples265" --tb=short *> "$z/examples265.log"
uv run --no-sync ruff format --check $d
uv run --no-sync ruff check --no-fix $d
uv run --no-sync pytest -q tests/test_documentation.py tests/test_reference_and_timing.py -p no:cacheprovider --basetemp="$z/pytest-doc265" --tb=short *> "$z/doc265.log"
```

Ruff проверил 430 файлов, mypy проверил 141 файл. В первом полном
прогоне на момент теста ссылок документ с результатами ещё не был
добавлен. Воспроизведение порядка проверок в `$z/order265.log` с
`uv run --no-sync pytest --collect-only -q -p no:cacheprovider --basetemp="$z/pytest-order265"`.

Прогон `runs/r-20261223-144414-8ae30c` за 1077,24 с дал 3000 успешных,
4 пропуска, одно предупреждение в `test_pytest_id_escapes_are_a_known_form`
и 3 отказа. Кроме ссылки два теста запуска драйвера учитывали только
два зарегистрированных селектора. В `test_engine_close_deadline.py`
и `test_isolation.py` теперь проверяется полный состав и порядок всех
трёх, изоляция каждого и освобождение драйвера при ошибке. Проверка
документации отдельно выявила отсутствие метода в обеих версиях
`reference.md`. После добавления метода `doc265b.log` содержит 19
успешных проверок за 0,37 с. Примеры `runs/r-20261223-150213-5c43b8`
дали 5 успешных и 1 пропуск за 6,33 с.

Три отказа исправлены и проверены вместе за 0,28 с. Повторный
[полный прогон с S8-266](../readiness-bindings/mapping.md)
дал 3026 успешных тестов и 4 пропуска. Примеры дали 5 успешных
и 1 пропуск. Результат CORE-336 остаётся нарушенным.

```powershell
uv run --no-sync pytest -q tests/test_engine_close_deadline.py::test_an_engine_that_opens_an_attached_session_adopts_only_the_driver tests/test_isolation.py::test_failed_start_releases_the_driver_it_already_created tests/test_documentation.py::test_current_documentation_has_no_broken_local_links -p no:cacheprovider --basetemp="$z/pytest-driver265" --tb=short *> "$z/driver265.log"
```
