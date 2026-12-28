# Как обнаружить замену вариантов при росте числа успешных тестов

S8-302, 25 декабря 2026 года. Testence от `68b8b58` в отдельной рабочей копии
`codex/outcome-scopes`. Windows 11, Python 3.13.11. Проверяем локальные
журналы Testence и сохранённые записи синтетического стенда NextDish
[серии S8-295](../playwright-diagnostics/module-replay.md). Приложение,
планы, тесты NextDish и CI/CD без изменений.

## Дефект, который должна найти команда

В [S8-300](../playwright-diagnostics/worker.md) при изменении запуска
Chromium выросло число успешных тестов. При этом у двух тестов видео
изменилась идентичность вариантов при прежних именах. До этой доработки
`timing` увидел различия `variants` и `revisions` и не стал выводить
процент ускорения. Обычный `inspect --compare` отказал с кодом 2 на
регрессии без привязанных проверок. Причина — требование подтверждённых
успехов либо нарушений. Оба ограничения сохранены.

Новый режим [inspect](../../../ru/reporting.md) проверяет выборку pytest,
начало и завершение попыток. Для каждого проекта сопоставляет точный
`case_id`, `variant_id`, полный записанный `nodeid` и в режиме each воркер.
Доверяет только журналам текущей схемы с проверенным манифестом, согласованным
составом воркеров, последовательностью событий, привязкой доказательств и одним
исходом на выбранный ключ. Использует общую сверку попыток. Смена статуса
в обе стороны требует внимания. Маски и совпадающие имена не дают основания
связать старый и новый идентификаторы. В вывод попадают только числа,
фиксированные категории и адреса событий. Одинаковая запись после маскирования
ограничивает точность сравнения.

| От исходных 3 532 | Всего | Сохранились | Убраны | Добавлены | Смена ID | Код |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| До исправления | 3 541 | 3 530 | 2 | 11 | 2 | 1 |
| После исправления | 3 541 | 3 532 | 0 | 9 | 0 | 0 |

Обе замены сохранили статус passed. В первом случае `controller:1773`
соответствует `controller:1803`, во втором `controller:1778` соответствует
`controller:1808`. Две пары входят в число удалений и добавлений. Окончательный
код процесса проверять после полного чтения вывода. Преждевременная остановка
конвейера PowerShell через `Select-Object -First` однажды оставила старый код 0.
Полный JSON и код 1 подтвердили замену.

## Почему нужны две команды

В архиве S8-295 (NextDish `135437be`) по 24 варианта CORE-442–465.
Указаны суффиксы каталогов `s8295-*`. Все исходы прочитаны заново.

| Пара | Изменились статусы | Итог второго прогона | Код сравнения вариантов |
| --- | ---: | --- | ---: |
| a-serial → a-paired | 14 | 6 passed, 18 failed | 1 |
| c-serial → b-paired | 0 | 20 passed, 4 failed | 0 |
| h-serial → i-pairedcss | 0 | 20 passed, 4 failed | 0 |

В паре c → b отдельный `--compare` показал `outcome_changed=2` и
`first_failure_changed=1`. Изменились `banquets.ru.core-455.list` и
`banquets.ru.core-455.navigation`. В b это seq 3861 и 3889. В h → i
дельта проверок пуста. Оба вызова `--compare` вернули 0 по контракту
построения отчёта. Абсолютный вердикт прогона, полноту UI и независимые
чтения необходимо проверять отдельно. Подмена проверок по API и потеря
проверок внутри одного теста могут сохранить его статус.

## Воспроизведение

Рабочий каталог `D:/Projects/testence-s873`. Тяжёлые команды последовательно
под общей блокировкой `$z/serial-lab.lock`. Старые каталоги с результатами
сохраняем. При повторе назначить свежие пути pytest.

```powershell
$fw='D:/Projects/testence-s873'
$z="$fw/outputs/s8155-20261221"
$tv="$fw/.venv/Scripts/python.exe"
$d='docs/audits/2026-12-23/collection-guard'
$suite="D:/Projects/ai_rest_gid_nd058/tests_e2e/testence"
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$env:TESTENCE_DEBUG_PORT='0'
$env:PYTHONUTF8='1'
$before='runs/r-20261225-170339-9cb0e8'
$swapped='runs/r-20261225-180133-f3d7fd'
$fixed='runs/r-20261225-182519-4d4754'
$cli="$fw/.venv/Scripts/testence.exe"
& $cli inspect $swapped --compare $before --json *> "$z/inspect302old.log"
& $cli timing $before $swapped --json > "$z/timing302old.json"
& $cli inspect $swapped --compare-variants $before --json
& $cli inspect $fixed --compare-variants $before --json
foreach($pair in @(@("a-serial","a-paired"),@("c-serial","b-paired"),@("h-serial","i-pairedcss"))){
  $data=& $cli inspect "$suite/runs/s8295-$($pair[1])" --compare-variants "$suite/runs/s8295-$($pair[0])" --json
  "$pair exit=$LASTEXITCODE"
  if($data){$data|Set-Content "$z/nd302-$($pair[1]).json";$data|ConvertFrom-Json|Select-Object preserved,baseline,current,retained,status_changed,current_outcomes|ConvertTo-Json -Compress}
}
foreach($pair in @(@("c-serial","b-paired"),@("h-serial","i-pairedcss"))){
 $r=& $cli inspect "$suite/runs/s8295-$($pair[1])" --compare "$suite/runs/s8295-$($pair[0])" --json
 "$pair exit=$LASTEXITCODE"
 if($r){$j=$r|ConvertFrom-Json;$j.counts|ConvertTo-Json -Compress; $j.changes|ForEach-Object {$_.assertions}|Where-Object {$_.assertion_id -match 'core-455\.(list|navigation)$'}|ForEach-Object { $_.assertion_id; $_.reasons } }
}
```

## Проверки и стоимость

В первом контроле q302 намеренно переставленные маски оказались одной
и той же строкой. Вместо перестановки задаём отличный от записи
`nodeid`. После исправления самого контроля q302b дал 49 passed за 1,88 с.
Первый полный запуск r-20261225-190435-898a1a — 3 572 passed, 4 skipped,
одно предупреждение за 1 369,06 с. Примеры r-20261225-192725-37d74b —
5 passed, 1 skipped за 8,03 с. Независимый [контроль](masked_regression.py)
сохранил все 3 541 прежних исхода, добавлены 35 прошедших. На обеих
записях отклонены 36 подмен и 17 перестановок с одинаковыми именами.

До дополнительной защиты отдельные события `collection.error`,
`collection.skip`, `collection.deselected` и `testplan.unresolved`
с нулевыми итоговыми счётчиками ошибочно принимались во всех четырёх
случаях. Реальный pytest может записать пропуск модуля без ошибки сбора.
После исправления все четыре журнала отвергнуты. Добавлен отдельный
контроль отказа для запуска с внесённым дефектом (`control`).
В q302c 54 passed за 2,03 с. Первый опыт с пропущенным модулем
не записал журнал, поскольку одиночный тест не подключил Testence.
В [повторяемом опыте](compare_variants.py) явно подключены фикстура,
проект и каталог результатов. Оба pytest вернули 0 с одним passed.
Во втором pytest ещё один модуль пропущен. При попытке сравнения
получен отказ на шаге проверки сборки. Запись
`$z/probe302b/partial/runs/r-20261225-192811-db018a/run.jsonl`.

Четыре прохода с чередованием прямого и обратного порядка. Каждый
запуск CLI в новом процессе, включая чтение и вывод JSON. Файловый
кеш ОС не сбрасывался. Проверены коды и точные изменения всех 20 пар.
Медианы в миллисекундах из `$z/probe302b.log`.

| Сравниваемые записи | Время |
| --- | ---: |
| 3 532 → 3 541 с двумя заменами | 1 402,35 |
| 3 532 → 3 541 после исправления | 1 288,56 |
| 3 541 → 3 576 | 1 353,55 |
| Четыре воркера each, 48 исполнений, с собой | 257,19 |
| Четыре воркера load, 12 исполнений, с собой | 226,78 |

Речь о времени чтения результатов. Новый режим не запускает браузер
и не изменяет работу pytest при записи.

```powershell
uv run --no-sync pytest -q tests/test_variant_comparison.py tests/test_comparison.py -p no:cacheprovider --basetemp="$z/pytest-q302" --tb=short *> "$z/q302.log"
uv run --no-sync pytest -q tests/test_variant_comparison.py tests/test_comparison.py -p no:cacheprovider --basetemp="$z/pytest-q302b" --tb=short *> "$z/q302b.log"
uv run --no-sync ruff format --check src tests bench scripts examples
uv run --no-sync ruff check --no-fix src tests bench scripts examples
uv run --no-sync mypy --cache-dir "$z/mypy-cache302" src scripts *> "$z/mypy302.log"
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/pytest-full302" --tb=short *> "$z/full302.log"
uv run --no-sync pytest examples -q --testence-headless -p no:cacheprovider --basetemp="$z/pytest-examples302" --tb=short *> "$z/examples302.log"
$env:PYTHONPATH="$fw/src;$fw"
& $tv "$d/compare_variants.py" "$z/signal302"
uv run --no-sync pytest -q tests/test_variant_comparison.py tests/test_comparison.py -p no:cacheprovider --basetemp="$z/pytest-q302c" --tb=short *> "$z/q302c.log"
$env:PYTHONPATH="$fw/src;$fw"
& $tv "$d/compare_variants.py" "$z/probe302" --full runs/r-20261225-190435-898a1a *> "$z/probe302.log"
$env:PYTHONPATH="$fw/src;$fw"
& $tv "$d/compare_variants.py" "$z/probe302b" --full runs/r-20261225-190435-898a1a *> "$z/probe302b.log"
uv run --no-sync ruff format --check src tests bench scripts examples "$d/compare_variants.py"
uv run --no-sync ruff check --no-fix src tests bench scripts examples "$d/compare_variants.py"
uv run --no-sync mypy --cache-dir "$z/mypy-cache302b" src scripts *> "$z/mypy302b.log"
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/pytest-full302b" --tb=short *> "$z/full302b.log"
uv run --no-sync pytest examples -q --testence-headless -p no:cacheprovider --basetemp="$z/pytest-examples302b" --tb=short *> "$z/examples302b.log"
& $tv "$d/masked_regression.py" $fixed runs/r-20261225-190435-898a1a 35
```

## Итог S8-302

- После защиты сборки запуск `r-20261225-192854-11bd52` от 25 декабря 2026 года
  дал 3 577 passed, 4 skipped, одно прежнее предупреждение
  в test_secret_outside_values.py за 1 384,87 с. Примеры
  `r-20261225-195201-cc2816` дали 5 passed и 1 skipped
  (test_target_page.py) за 8,47 с. В обоих нет ошибок целостности.
- Новая команда и независимый скрипт подтверждают 3 541 сохранённый
  исход и 40 новых passed из test_variant_comparison.py. Пропуски
  в test_export.py, test_metrics.py и два в test_process_tree.py
  сохранены. Из 3 581 записей 70 имён замаскированы и восемь меток
  сокращены. Независимый контроль снова отклонил 36 подмен и 17
  перестановок. `--compare` по-прежнему вернул 2 на обычной регрессии.
- Ruff проверил код, формат и скрипты опыта. mypy проверил 147 файлов.
  Проверки документации и справки CLI дали 19 passed за 0,62 с.
  [Реализация](../../../../src/testence/variant_comparison.py),
  [чтение журналов](../../../../src/testence/evidence/reader.py),
  [CLI](../../../../src/testence/cli.py),
  [контроли](../../../../tests/test_variant_comparison.py).

```powershell
& $tv "$d/masked_regression.py" $fixed runs/r-20261225-192854-11bd52 40
& $cli inspect runs/r-20261225-192854-11bd52 --compare-variants $fixed --json > "$z/delta302b.json"
& $cli inspect runs/r-20261225-192854-11bd52 --compare $fixed --json *> "$z/bound302b.log"
uv run --no-sync ruff format --check src tests bench scripts examples "$d/compare_variants.py" "$d/comparison_cost.py"
uv run --no-sync ruff check --no-fix src tests bench scripts examples "$d/compare_variants.py" "$d/comparison_cost.py"
uv run --no-sync pytest -q tests/test_documentation.py tests/test_reference_and_timing.py -p no:cacheprovider --basetemp="$z/pytest-doc302" --tb=short *> "$z/doc302.log"
```

## S8-303 · Однократное чтение пары отчётов

[Опыт](comparison_cost.py) на той же версии и тех же записях. В одном
процессе измерены построения входных данных обоих отчётов по двум
журналам подряд. Вариант independent вызывает два штатных чтения
на журнал. В shared временный наблюдатель передаёт результат общей
сверки второй проекции. Сырые события читаются один раз. Вначале
проверены один воркер и совпадение физического порядка с сортировкой
штатного чтения. После перехода к следующему журналу остаются только
компактные результаты. Сравнение объектов на полное равенство с
исходными вынесено из таймера. На каждый журнал проверены 24 варианта,
1 063 наблюдения, 20 passed и 4 failed. По шесть пар с переменой
порядка на каждый набор. Время подготовки в мс, экономия по сумме.

| Прогоны | Медиана independent | Медиана shared | Сокращение | Изменились проверки |
| --- | ---: | ---: | ---: | ---: |
| c-serial → b-paired | 737,832 | 399,808 | 46,98% | 2 |
| h-serial → i-pairedcss | 904,783 | 440,660 | 48,29% | 0 |

```powershell
$env:PYTHONPATH="$fw/src;$fw"
& $tv "$d/comparison_cost.py" "$suite/runs" *> "$z/cost303.log"
```

Это время подготовки данных в уже запущенном процессе. Отрисовка,
запуск CLI и выполнение тестов вне замера. Изменений общего чтения
в продукте нет. Дальше — проверка отдельного режима построения двух
отчётов. Сохранить строгий отказ по привязкам и независимость обычных
режимов. До переноса нужны сопоставление хронологии воркеров, контроль
повреждения одной записи, пик памяти и повторное чтение изменённого
журнала между вызовами. Для воспроизведения запустить команду выше
со свежим именем файла вывода.
