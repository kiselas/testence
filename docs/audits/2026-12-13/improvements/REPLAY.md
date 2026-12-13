# Воспроизведение улучшений

PowerShell 7, корень Testence. Исходная цель из [первого протокола](../REPLAY.md) закреплена на `0dee9532f153dbbd8a7eb211596d903f8a895c5c`. Нужны собранные `bench/sut` и `matrix` в `$a`, установленные зависимости и Chromium. Перед повтором использовать новый рабочий каталог. Сохранённые журналы нужны для повторной оценки без взаимодействия со стендом.

```powershell
$a='outputs/audit-20261213'
$d='outputs/improve-' + (Get-Date -Format yyyyMMdd-HHmmss)
$doc='docs/audits/2026-12-13/improvements'
$python='.venv/Scripts/python'
New-Item -ItemType Directory $d -ErrorAction Stop
$env:TESTENCE_DEBUG_PORT='0'
$env:TEMP=(New-Item -ItemType Directory "$d/tmp").FullName
$env:TMP=$env:TEMP
$env:PYTEST_ADDOPTS=''
```

Исходный каталог `outputs/improve-20261213`, TEMP и TMP указывали на `.tmp/imp13`. Использованы отдельные процессы для нескольких команд. Для измерения на свободном хосте запускать последовательно. Проверять `$LASTEXITCODE` после каждой команды. Каждый скрипт запускается один раз на выходной путь.

## Оценка и React

```powershell
& $python "$doc/../score_probe.py" > "$d/after.json"
$start="from pathlib import Path; import sys;sys.path.insert(0,'bench/corpus'); import run; run.SUT=Path('$a/bench/sut').resolve();sys.exit(run.main())"
& $python -c $start --port 18861 --repeats 3 --runs-root "$d/runs" --output "$d/result.json" *> "$d/corpus.log"
$env:PYTEST_ADDOPTS='--testence-browser-reuse'
& $python -c $start --port 18872 --repeats 3 --runs-root "$d/reuse/runs" --output "$d/reuse/result.json" *> "$d/reuse.log"
$env:PYTEST_ADDOPTS=''
& $python -c $start --port 18874 --only healthy --only D-40-first-interaction-swallowed --only D-13-view-does-not-catch-up --repeats 3 --runs-root "$d/confirm/runs" --output "$d/confirm/result.json" *> "$d/confirm.log"
& $python "$doc/regrade.py" $d
```

В оригинале журналы двух последних команд корпуса находятся в `reuse/corpus.log` и `confirm/corpus.log`. Время внешнего процесса измерено `[Diagnostics.Stopwatch]::StartNew()`, результаты и коды в `corpus-time.txt` в соответствующих каталогах. До фикса см. `../receipt.json` и `outputs/audit-20261213/probe.json`. В первой версии записи результатов сохранялся только признак проверки exit code. Для таких полных записей [regrade.py](regrade.py) восстанавливает 0 или 1 из проверенного исхода и явно указывает число восстановленных кодов. При неполной записи без кода останавливается. Текущий код сохраняет и сам exit code.

## Переходные состояния и изоляция

```powershell
& $python "$doc/stress.py" D-40-first-interaction-swallowed 18862 "$a/bench/sut" "$d/D-40-first-interaction-swallowed"
& $python "$doc/stress.py" D-44-prefix-not-substring 18863 "$a/bench/sut" "$d/D-44-prefix-not-substring"
New-Item -ItemType Directory "$d/final"
$port=18875
foreach($key in 'C-08-restyle','C-08-wrap','C-08-reorder','C-10-slow-responses','C-13-commit-on-enter-only') {
    & $python "$doc/stress.py" $key $port "$a/bench/sut" "$d/final/$key" *> "$d/final/$key.log"
    if ($LASTEXITCODE) { throw $key }
    $port++
}
foreach($i in 1,2) {
    & $python bench/browser_lifecycle_latency.py --cases 51 --workers 1 --check > "$d/iso-$i.json" 2> "$d/iso-$i.log"
    if ($LASTEXITCODE) { throw $i }
}
& $python "$doc/pairs.py" 18880 "$a/bench/sut" "$d/pairs2" *> "$d/pairs2.log"
```

Первая серия пяти контролей выполнялась с `$port=18864` и каталогами `$d/$key`. Сценарий stress вызывает pytest ровно один раз с 100 параметрами, новым ключом хранилища и отдельным контекстом на тест. На обоих D ожидается pytest exit 1 и выход 0 у проверяющего скрипта. В парном опыте проверяются запуск и закрытие браузеров, все фазы десяти тестов, исход каждого процесса и порог 25% для разницы медиан. Время включает создание pytest и чтение результатов, сервер поднят заранее.

## Карта и генератор

```powershell
& $python "$doc/measure.py" "$d/loaded.json" *> "$d/loaded.log"
& $python "$doc/forms.py" "$a/matrix/dist" "$d/forms2" *> "$d/forms2.log"
& $python "$a/matrix/run.py" (Join-Path (Resolve-Path $d) 'matrix') *> "$d/matrix.log"
# После завершения остальных процессов
& $python "$doc/measure.py" "$d/idle.json" *> "$d/idle.log"
& $python "$doc/measure.py" "$d/extended.json" --cycles 50 *> "$d/extended.log"
& $python "$doc/receipt.py" $d > "$d/receipt.json"
```

Первый прогон форм до добавления списка `assertions_to_review` записан в `forms`. Оба используют CLI через `testence.cli.main`. При проверке форм источник ожидаемого значения — файл кейса. Отдельная проверка от автора ограничивает точный текст областью `main`. Встроенный стенд для измерения карты обслуживается из `bench/sut/koobiq`. По умолчанию measure использует 20 пар первых снимков на 40 загрузках с чередованием порядка. Расширенная серия содержит 100 пар, отдельно измеряет время `settle`. Таймер относится к `snapshot` после появления заголовка, без навигации и запуска браузера. Объём измеряется на компактном JSON в UTF-8. Полная карта включает строки. p95 — наблюдение с рангом `ceil(0.95 * n)`.

## Проверки репозитория

```powershell
uv run ruff format --check src tests bench scripts examples
uv run ruff check src tests bench scripts examples
uv run mypy src scripts
uv run ruff format --check $doc
uv run ruff check $doc
git diff --check
$id=[guid]::NewGuid().ToString('N')
uv run pytest -q tests/test_corpus_grading.py tests/test_plan_skeleton.py tests/test_authoring_friction.py::test_cli_component_map_omits_row_and_element_enumeration tests/test_kits_discovery.py::test_component_names_are_redacted_like_the_rest tests/test_mcp.py::test_components_only_does_not_enumerate_targets --basetemp=".tmp-pytest-$id-focus"
uv run pytest -q tests/test_corpus_grading.py tests/test_plan_skeleton.py tests/test_authoring_friction.py tests/test_kits_discovery.py tests/test_mcp.py --basetemp=".tmp-pytest-$id-final" *> "$d/final.log"
uv run pytest -q --basetemp=".tmp-pytest-$id-all" *> "$d/all.log"
uv run pytest examples -q --testence-headless --basetemp=".tmp-pytest-$id-ex" *> "$d/examples.log"
uv run pytest -q tests/test_release_corpus.py tests/test_corpus_grading.py --basetemp=".tmp-pytest-$id-pin" *> "$d/pin.log"
uv run testence corpus validate corpus/r1-correctness-v2.json --structure-only --json > "$d/registry.json"
uv run pytest -q --basetemp=".tmp-pytest-$id-clean" *> "$d/clean.log"
```

В исходных запусках суффиксы были `imp13-focus`, `imp13-focus2`, `imp13-final`, `imp13-all`, `imp13-ex`, `imp13-pin` и `imp13-clean`. Не использовать эти имена повторно. Для диагностики первого полного прогона использован `uv run pytest --collect-only -q --basetemp=.tmp-pytest-imp13-list`. Целевой набор проверяет также несовпадение причин, ложные попадания и сохранение открытых вопросов и привязок.
