# Два отчёта по одной записи каждого прогона

S8-304, 25 декабря 2026 года. Testence от `880c01e`, ветка
`codex/outcome-scopes`. Windows 11, Python 3.13.11. Опыт
[S8-303](variant-comparison.md) показал экономию при подготовке
данных в памяти. Теперь измеряем исполнение команды целиком.

## Как читать результат

`testence inspect runs/after --compare-all runs/before --json`
возвращает те же два объекта, что и отдельные команды `--compare-variants`
и `--compare`. Если поменялся хотя бы один, включая добавление,
исправление или изменение привязанной проверки, `changed=true`,
код 1. Если построение хотя бы одного отчёта невозможно, код 2
и пустой stdout. При отсутствии отличий код 0. Одинаковые падения
могут сохраниться. Это инструмент разбора. Оценка качества и
сопоставимость времени остаются отдельными задачами.

[Чтение](../../../../src/testence/evidence/reader.py) проверяет
состав файлов, манифест, контрольные суммы и соответствие событий
своему воркеру. [Сравнение вариантов](../../../../src/testence/variant_comparison.py)
требует физического порядка событий. Для [привязанных проверок](../../../../src/testence/comparison.py)
используется общий порядок по времени и локальному номеру. Если
порядок совпал, общее восстановление попыток и оценка доказательств
выполняются один раз. При расхождении повторно обрабатываем в памяти
те же прочитанные записи в нужном порядке. До чтения второго прогона
освобождаем полные события первого. Кеша между вызовами нет.

## Контроли

[Тесты](../../../../tests/test_combined_comparison.py) используют
настоящий EvidenceWriter и привязки pytest. Проверены независимые
сигналы обоих отчётов. Переименование узла видно только в составе,
изменение UI на API и потерю обязательного наблюдения видно внутри
теста. Пропущен шаг UI, подменена привязка или повторено наблюдение —
команда отказывает. Встречная проверка не даёт выполнить сверку при
неверной выборке, даже если доступен отчёт по привязкам. Отдельно
проверены одинаковое время событий двух воркеров, перенос теста
между ними и обратный ход часов в середине попытки. Счётчик чтений
фиксирует по одному чтению каждого JSONL на сторону. После дописывания
оборванной строки к журналу воркера следующий вызов снова читает его
и отказывает.

В четырёхворкерном Chromium load из S8-286 сохранены все 12 тестов.
В each (48 исполнений) код 2 из-за повторных пар сценария и варианта,
сами исполнения доступны через `--compare-variants`. Непривязанная
регрессия Testence также получает 2. В архиве NextDish (S8-295,
`135437be`) a-serial → a-paired с 14 сменами статуса отклонена по
привязкам текущего прогона. У c-serial → b-paired поменялись
`banquets.ru.core-455.list`, `banquets.ru.core-455.navigation`
и первая упавшая проверка. У h-serial → i-pairedcss отличий нет.
Обе пары сохранили 20 passed и 4 failed из 24 тестов. На каждый
прогон приходится 1 063 наблюдения.

## Скорость и память

[Измерение](combined_cli.py) сравнивает два последовательных запуска
testence.exe с одним совместным. Каждый в свежем процессе. Шесть
пар на набор NextDish, четыре на load. Порядок чередуется, кеш ОС
не сбрасывается. Внешний таймер включает вывод JSON. После остановки
таймера сверяются полные структуры и коды возврата. Память измерена
отдельными четырьмя парами на набор через GetProcessMemoryInfo
в интерпретаторе точки входа CLI. Для отдельных запусков берётся
больший из двух пиков рабочего набора. Приведены медианы в мс и МиБ.
Процент рассчитан по суммарному времени.

| Пара | Отдельно | Вместе | Экономия | Пик отдельно | Пик вместе |
| --- | ---: | ---: | ---: | ---: | ---: |
| c → b | 1 215,60 | 625,10 | 49,40% | 57,37 | 57,76 |
| h → i | 1 187,77 | 642,73 | 46,01% | 57,59 | 58,00 |
| load → тот же load | 535,27 | 228,49 | 53,60% | 27,85 | 27,74 |

Все 28 сравнений по трём запускам CLI, включая серии памяти, совпали.
Небольшое увеличение памяти на двух парах NextDish учитываем при
масштабировании. Выигрыш относится только к работе с готовыми журналами.

## Воспроизведение

Тяжёлые команды последовательно под блокировкой `$z/serial-lab.lock`.
Для повторного pytest нужны новые пути basetemp и имена логов.

```powershell
$ErrorActionPreference='Stop'
$fw='D:/Projects/testence-s873'
$z="$fw/outputs/s8155-20261221"
$tv="$fw/.venv/Scripts/python.exe"
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-23/collection-guard'
$nd="D:/Projects/ai_rest_gid_nd058"
$suite="$nd/tests_e2e/testence"
$p="docs/audits/2026-12-23/playwright-diagnostics"
$before='runs/r-20261225-170339-9cb0e8'
$swapped='runs/r-20261225-180133-f3d7fd'
$fixed='runs/r-20261225-182519-4d4754'
$cli="$fw/.venv/Scripts/testence.exe"
$eachRun=(Get-ChildItem "$z/each286/runs" -Directory|Select-Object -First 1).FullName
$loadRun=(Get-ChildItem "$z/load286/runs" -Directory|Select-Object -First 1).FullName
foreach($path in @($loadRun,$eachRun,$fixed)){
 $raw=& $cli inspect $path --compare-all $path --json
 $rc=$LASTEXITCODE
 "$path code=$rc"
 if($raw){$data=$raw|ConvertFrom-Json;$data.variants.current_outcomes|ConvertTo-Json -Compress;$data.assertions.counts|ConvertTo-Json -Compress}
}
foreach($pair in @(@("c-serial","b-paired"),@("h-serial","i-pairedcss"),@("a-serial","a-paired"))){
 $r=& $cli inspect "$suite/runs/s8295-$($pair[1])" --compare-all "$suite/runs/s8295-$($pair[0])" --json
 "$pair exit=$LASTEXITCODE"
 if($r){$j=$r|ConvertFrom-Json;$j.assertions.counts|ConvertTo-Json -Compress;$j.variants.current_outcomes|ConvertTo-Json -Compress}
}
uv run --no-sync pytest -q tests/test_combined_comparison.py tests/test_variant_comparison.py tests/test_comparison.py tests/test_reference_and_timing.py -p no:cacheprovider --basetemp="$z/pytest-q304" --tb=short *> "$z/q304.log"
uv run --no-sync ruff format --check src tests bench scripts examples
uv run --no-sync ruff check --no-fix src tests bench scripts examples
uv run --no-sync mypy --cache-dir "$z/mypy-cache304" src scripts *> "$z/mypy304.log"
& $tv "$d/combined_cli.py" "$suite/runs" $loadRun *> "$z/combined304.log"
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/pytest-full304" --tb=short *> "$z/full304.log"
uv run --no-sync pytest examples -q --testence-headless -p no:cacheprovider --basetemp="$z/pytest-examples304" --tb=short *> "$z/examples304.log"
& $tv "$d/masked_regression.py" runs/r-20261225-192854-11bd52 runs/r-20261225-195836-2fa876 20
$cli="$fw/.venv/Scripts/testence.exe"
$baseline='runs/r-20261225-192854-11bd52'
$current='runs/r-20261225-195836-2fa876'
$doc=& $cli inspect $current --compare-variants $baseline --json
if($LASTEXITCODE){throw "delta"}
$doc | Set-Content "$z/delta304.json"
$doc| ConvertFrom-Json|Select-Object preserved,baseline,current,retained,removed,added,status_changed,variant_id_changed,current_outcomes |ConvertTo-Json -Compress
& $cli inspect $current --compare-all $baseline --json *> "$z/unbound304.log"
if($LASTEXITCODE -ne 2){throw 'expected assertion refusal'}
Get-Content "$z/unbound304.log" -Tail 1
```

## Итоговая проверка

79 профильных тестов за 3,24 с, Ruff и mypy (147 файлов) прошли.
Полный запуск `r-20261225-195836-2fa876` — 3 597 passed, 4 skipped,
одно предупреждение в test_secret_outside_values.py за 1 354,47 с.
Примеры `r-20261225-202111-d570fa` — 5 passed, 1 skipped
в test_target_page.py за 7,63 с. В обоих нет ошибок целостности.
Сверка вариантов и независимый скрипт подтверждают все 3 581
прежних исхода и 20 добавленных успешных тестов. Прежние пропуски
в test_export.py, test_metrics.py и два в test_process_tree.py.
Обе регрессии содержат 70 маскированных имён и восемь сокращений.
Отклонены 36 подмен и 17 перестановок на каждой записи. На этих
журналах без привязанных проверок совместный режим вернул 2 с
`baseline: requires verified passes or violated failures`.

Воспроизводимые результаты — `$z/combined304.log`, `$z/q304.log`,
`$z/mypy304.log`, `$z/full304.log`, `$z/examples304.log`,
`$z/delta304.json`, `$z/unbound304.log`. Следующая проверка
масштаба — тысяча вариантов с привязанными проверками в нескольких
воркерах. Сравнить память при перемежении событий и проверить
отказ после повреждения одного журнала, сохранив оба отчёта
эталонных запусков без изменений.
