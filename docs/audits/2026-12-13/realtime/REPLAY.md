# Воспроизведение RT-01…05

Запуск из корня репозитория в PowerShell 7. Windows 11 build 26300,
Python 3.13.11, Playwright 1.62.0, pytest 9.1.1. Браузер Chromium из установленного
окружения. Установку зависимостей и сборку React 19.3.1 из `0dee953` описывает
[основной протокол](../REPLAY.md). Применена та же локальная сборка
`outputs/audit-20261213/bench/sut`. Сначала убедитесь, что она существует.
Файлы `outputs`, `.tmp` и каталоги pytest остаются локальными. Для повторного запуска
выберите новый `$d`, каталоги `--basetemp` и свободные порты. Текущие имена ниже
относятся к исходной серии, время в журнале хоста по Москве.

```powershell
$d='outputs/realtime-20261213'
New-Item -ItemType Directory -Force $d | Out-Null
$env:TESTENCE_DEBUG_PORT='0'
$env:TEMP=(Resolve-Path .tmp/imp13).Path
$env:TMP=$env:TEMP
```

`.tmp/imp13` — существующий локальный временный каталог. В новом клоне создайте его
через `New-Item -ItemType Directory -Force .tmp/imp13`. Последующие блоки запускались
в отдельных процессах с этими параметрами. Во внешнем клиенте не требуются ключи модели.

## MCP и сетевые сигналы

```powershell
.venv/Scripts/python bench/realtime_latency.py --pairs 12 --output "$d/mcp.json" *> "$d/mcp.log"
git archive -o "$d/initial.zip" 1c12636 src
Expand-Archive -Path "$d/initial.zip" -DestinationPath "$d/base"
$env:PYTHONPATH=(Resolve-Path "$d/base/src").Path
.venv/Scripts/python -c "import testence;print(testence.__file__)"
.venv/Scripts/python -m bench.ws_wait_latency --repeats 30 --deadlines-only --output "$d/before.json"
$env:PYTHONPATH=(Resolve-Path src).Path
.venv/Scripts/python -m bench.ws_wait_latency --repeats 30 --output "$d/after.json"
$env:PYTHONPATH=(Resolve-Path .).Path; .venv/Scripts/python docs/audits/2026-12-13/realtime/stdio_probe.py > "$d/stdio.json"
.venv/Scripts/python bench/wait_inventory.py src tests bench examples --output "$d/waits.json"
```

Проверка импорта вернула путь под `outputs/realtime-20261213/base/src`.
Ожидания измерены по `perf_counter`. Процентили новых стендов линейно
интерполированы между соседними наблюдениями. В итогах RT-01 учитываются
только успешные сценарии, все 108 вошли в выборку. Два отрицательных контроля
учитываются отдельно. Начало измерений базы частично совпадало с концом RT-01.
Сравнение RT-02 последовательное, порядок версий не менялся.

## React

```powershell
.venv/Scripts/python -c "from pathlib import Path; import sys;sys.path.insert(0,'bench/corpus'); import run; run.SUT=Path('outputs/audit-20261213/bench/sut').resolve();sys.exit(run.main())" --port 18886 --repeats 1 --only healthy --runs-root (Join-Path (Resolve-Path $d) 'runs') --output (Join-Path (Resolve-Path $d) 'healthy.json') *> "$d/healthy.log"
.venv/Scripts/python -c "from pathlib import Path; import sys;sys.path.insert(0,'bench/corpus'); import run; run.SUT=Path('outputs/audit-20261213/bench/sut').resolve();sys.exit(run.main())" --port 18887 --repeats 3 --only healthy --only C-10-slow-responses --only D-40-first-interaction-swallowed --only D-13-view-does-not-catch-up --only D-15-placeholders-persist --runs-root (Join-Path (Resolve-Path $d) 'delay-runs') --output (Join-Path (Resolve-Path $d) 'delay.json') *> "$d/delay.log"
.venv/Scripts/python -c "from pathlib import Path; import sys;sys.path.insert(0,'bench'); import react_latency as r; r.SUT=Path('outputs/audit-20261213/bench/sut').resolve();sys.exit(r.main())" --port 18888 --repeats 5 --check --output "$d/react.json" *> "$d/react.log"
```

В командах переопределён путь к сборке. Приложение, набор утверждений и бюджеты
сохранены. Ожидаемые падения из `delay-runs` сверяются по конкретному шагу и
причине. Сам статус red не засчитывается. Серия шла параллельно с общим pytest.
Времена из неё не используются для оценки ускорения.

## Автопроверки

```powershell
uv run pytest -q tests/test_mcp.py tests/test_ws_gate.py tests/test_ws_match.py tests/test_condition_waits.py tests/test_reference_and_timing.py --basetemp=.tmp-pytest-rt13-a *> "$d/target.log"
uv run ruff format --check src tests bench scripts examples
uv run ruff check src tests bench scripts examples
uv run mypy src scripts
uv run pytest -q --basetemp=.tmp-pytest-rt13-final *> "$d/all.log"
uv run pytest examples -q --testence-headless --basetemp=.tmp-pytest-rt13-ex *> "$d/examples.log"
uv run pytest -q tests/test_wait_inventory.py tests/test_condition_waits.py --basetemp=.tmp-pytest-rt13-inv
uv run pytest -q -rs tests/test_export.py tests/test_metrics.py tests/test_process_tree.py --basetemp=.tmp-pytest-rt13-skips *> "$d/skip-reasons.log"
uv run ruff check docs/audits/2026-12-13/realtime/stdio_probe.py
git diff --check
```

В процессе разработки два теста проверки таблиц MCP падали из-за отсутствующих
строк на английском и русском языках. Добавлены строки и примеры в обе версии.
Ruff нашёл перенос строки в `ws_gates.py`, применён `uv run ruff format src/testence/engine/ws_gates.py`.
Узкая серия `target.log` завершилась 151 passed за 45,21 с. Затем добавлены проверки
учёта расходов драйвера. Тесты отдельного сканера добавлены уже после сбора полного
набора. Они прошли вместе с проверками ожиданий, 31 passed за 5,11 с. Эти результаты
пересекаются с полной серией и не суммируются.

Итоговый `all.log` содержит 1549 passed, 4 skipped, 1 warning за 874,50 с.
В `skip-reasons.log` подтверждены две недоступные символические ссылки
(WinError 1314) и две проверки поведения процессов POSIX. Предупреждение
исходит из `test_pytest_id_escapes_are_a_known_form` об использовании секретного
параметра в ID. В `examples.log` 5 passed, 1 skipped за 7,02 с, демонстрационный
`demo_failure` отключён по умолчанию в `examples/conftest.py`. Ruff format и
Ruff check прошли на итоговом дереве, mypy проверил 116 исходных файлов.
`git diff --check` завершился с кодом 0 и предупреждениями нормализации CRLF.

## Изменённые файлы и продолжение

- `src/testence/engine/{conditions,playwright_cdp,protocol,ws_gates,ws_match}.py`,
  `src/testence/dsl/steps.py`, `src/testence/{discovery,mcp}.py`.
- `src/testence/agent/skills/testence-author/SKILL.md` и `docs/{en,ru}/{mcp,reference}.md`.
- `bench/{realtime_latency,ws_wait_latency,wait_inventory}.py` и
  `tests/test_{condition_waits,mcp,wait_inventory,ws_gate,ws_match}.py`.
- Эта папка и ссылка из `docs/audits/2026-12-13/README.md`.

RT-01…05 обозначают измерения аудита. Новых пользовательских PlanSpec и claim ID нет.
В React сохранены исходные идентификаторы `bench/corpus`. Полные локальные следы в
`$d/runs` и `$d/delay-runs`. Для проверки конкретного проекта сначала запустите
`python bench/wait_inventory.py <путь-к-тестам> --output outputs/project-waits.json`.
Сопоставьте найденные строки с длительностями одного и того же сценария, затем
сравните на идентичных seed и версии продукта до и после замены ожидания.
Включите контроль с неверным результатом и отдельный с поздним ответом.
