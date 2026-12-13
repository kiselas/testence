# Воспроизведение профиля

13 декабря 2026, Windows 11 build 26300, Python 3.13.11, pytest 9.1.1,
Playwright 1.62.0, Chromium headless. База `62a90f830a169beb55588772962e8a1ec6c2f08c`.
React 19.3.1 из `0dee9532f153dbbd8a7eb211596d903f8a895c5c`, подготовлен
по [протоколу](../REPLAY.md). Запуск из корня проекта в PowerShell.
Локальные данные в `outputs/profiler-20261213`. Для нового запуска задайте
новый `$d` и свежие `--basetemp`. Порты 18894 и 18895 должны быть свободны.
Каждый блок ниже получал одинаковое окружение в отдельном процессе.

```powershell
$d='outputs/profiler-20261213'
New-Item -ItemType Directory -Force $d | Out-Null
$env:TESTENCE_DEBUG_PORT='0'
$env:TEMP=(Resolve-Path .tmp/imp13).Path
$env:TMP=$env:TEMP
git archive -o "$d/base.zip" 62a90f8 src
Expand-Archive -Path "$d/base.zip" -DestinationPath "$d/base"
```

`.tmp/imp13` — существующий каталог из предыдущих серий. В новом клоне для
него подойдёт `New-Item -ItemType Directory -Force .tmp/imp13`.

## PF-01. Стоимость отчёта

[Сравнение](measure.py) проверяет путь импортируемого пакета в каждом процессе.
По 40 параметризованных тестов, 25 шагов на тест в каждом процессе, одна
недостижимая пауза. Порядок версий чередуется. Время `perf_counter` включает
запуск pytest, запись свидетельств, отчёт и выход. Артефакты серий раздельны.
Для каждой пары вычисляется `100 × (after − before) / before`. Отдельно
[проверяется](profile_cost.py) загрузка и последующая обработка готовых событий
в 40 повторах. p95 по ближайшему рангу. Эти интервалы не включают импорт,
поиск исходной строки, запись событий и время начала процесса.

```powershell
.venv/Scripts/python docs/audits/2026-12-13/profiler/measure.py --base "$d/base/src" --out "$d/pairs" --pairs 10 *> "$d/bench.log"
.venv/Scripts/python docs/audits/2026-12-13/profiler/measure.py --base "$d/base/src" --out "$d/stream" --pairs 10 *> "$d/stream.log"
.venv/Scripts/python docs/audits/2026-12-13/profiler/profile_cost.py "$d/stream/runs/after-1" --out "$d/cost.json"
.venv/Scripts/python docs/audits/2026-12-13/profiler/measure.py --base "$d/base/src" --out "$d/clean" --pairs 10 *> "$d/clean.log"
```

Первая команда выполнялась на промежуточной реализации с повторным чтением
журнала. На итоговой версии она повторит измерение с потоковым сбором.
`stream` — первая версия потокового сбора, `clean` — итоговый повтор.
Разброс времени процесса важен при интерпретации. Измерение стоимости работы
на записанных событиях не подтверждает ускорение запуска всего pytest.

## PF-02. Параллельное исполнение и сравнение

Синтетический модуль создаёт `measure.py`. Не наследуйте переменные этого
блока при последующем запуске других тестов.

```powershell
$env:TESTENCE_AUTH='none'
$env:TESTENCE_RUNS_ROOT=(Join-Path (Resolve-Path $d) 'runs')
$env:TESTENCE_RUN_ID='profile-parallel'
uv run pytest -n 2 -q "$d/stream/test_case.py" --basetemp=.tmp-pytest-pf13-xd *> "$d/xd.log"
```

Идентификатор `profile-parallel`, два файла воркеров плюс контроллер. В
`runs/profile-parallel` проверены 1000 шагов, 0 непарных или некорректных записей
и одна уникальная статическая подсказка. Встроенный тест профиля MCP удаляет
временный синтетический исходник перед чтением, чтобы проверить отсутствие
зависимости от текущей версии файла.

## PF-03. React и автоотчёт

```powershell
.venv/Scripts/python docs/audits/2026-12-13/profiler/react_probe.py --out "$d/search" --sut outputs/audit-20261213/bench/sut --port 18894 *> "$d/search.log"
uv run testence timing "$d/search/runs/r-profile-search" --top 2 --json > "$d/cli.json"
uv run testence timing "$d/stream/runs/before-1" "$d/stream/runs/after-1" --top 3 --json > "$d/compare.json"
.venv/Scripts/python -c "from pathlib import Path; import sys;sys.path.insert(0,'bench'); import react_latency as r; r.SUT=Path('outputs/audit-20261213/bench/sut').resolve();sys.exit(r.main())" --port 18895 --repeats 5 --check --output "$d/react.json" *> "$d/react.log"
```

[Сценарий](react_probe.py) запускает 8 чередующихся пар, затем одну пару с
дефектом D-44. Внутренний pytest должен вернуть код 1 с двумя конкретными
падениями. Программа проверки возвращает 0 только после проверки причин
и числа результатов. Контроль `test_search.py::test_fixed[8]` падает на
`wrong names, count or placeholders`. `test_search.py::test_view[8]` падает
в `s4` на этапе `sync` с `view conditions did not hold together`. Последний
ID этой серии `r-profile-search`. Проверить `search/pytest.log`,
`search/runs/r-profile-search`, `search/result.json` и `cli.json`.
Серия и штатная проверка бюджета React шли при параллельной нагрузке pytest.

## Проверки и передача

```powershell
uv run ruff format --check src tests bench scripts examples
uv run ruff check src tests bench scripts examples
uv run mypy src scripts
uv run ruff check docs/audits/2026-12-13/profiler
uv run ruff format --check docs/audits/2026-12-13/profiler
uv run pytest -q tests/test_profiling.py tests/test_reference_and_timing.py tests/test_wait_inventory.py --basetemp=.tmp-pytest-pf13-a *> "$d/target.log"
uv run pytest -q tests/test_profiling.py tests/test_reference_and_timing.py tests/test_wait_inventory.py tests/test_mcp.py tests/test_pytest_lifecycle.py --basetemp=.tmp-pytest-pf13-focused *> "$d/focused.log"
uv run pytest -q tests/test_profiling.py tests/test_reference_and_timing.py tests/test_wait_inventory.py --basetemp=.tmp-pytest-pf13-workers *> "$d/workers.log"
uv run pytest -q --basetemp=.tmp-pytest-pf13-final *> "$d/all.log"
uv run pytest examples -q --testence-headless --basetemp=.tmp-pytest-pf13-ex *> "$d/examples.log"
git diff --check
```

На первом проходе mypy указал на сужение типа числового литерала, повторно
использованное имя и необязательный номер строки pytest. Внесены исправления.
Ruff проверил 340 файлов, mypy — 119. Узкие проверки дали 19 passed за 1,01 с,
затем 89 passed за 67,15 с. Правило про один запуск на воркер добавлено после
старта общей серии. Повтор для этого правила и связанных сценариев дал 20 passed
за 1,21 с. Серии пересекаются, их результаты не следует складывать.

Изменения затрагивают `src/testence/{profiling,wait_sites,timing,cli,pytest_plugin,application,mcp}.py`,
`src/testence/{dsl/steps,evidence/writer}.py`, `bench/wait_inventory.py`,
`tests/test_{profiling,mcp}.py`, инструкцию `src/testence/agent/skills/testence-author/SKILL.md`,
`docs/{en,ru}/{reference,mcp}.md`, эту папку и ссылку из основного аудита.
PF-01…03 обозначают эксперименты. Новых PlanSpec, привязок к продуктовым
утверждениям и верифицированных результатов клиентского проекта нет.
Следующая проверка — `uv run testence timing <run> --top 5` на журнале
клиентского теста с воспроизводимым замедлением.
