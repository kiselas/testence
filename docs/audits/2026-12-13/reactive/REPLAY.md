# Воспроизведение проверки реактивного интерфейса

Код поверх `47a5782965967543ab4b86e53aded2fba0ed46b3` в `codex/authoring-readiness`.
Время местное, 13 декабря 2026. Windows 11 build 26300, Python 3.13.11,
Playwright 1.62.0, pytest 9.1.1, Chromium в headless-режиме. Использована
[та же сборка React 19.3.1](../REPLAY.md) из `0dee9532f153dbbd8a7eb211596d903f8a895c5c`.
Пути от корня репозитория. Сырые результаты и журналы в игнорируемом `outputs`.
Для следующего прогона создайте новый каталог результатов и новые каталоги
`--basetemp`. Порты 18890 и 18891 должны быть свободны.

## PowerShell

Исходные имена файлов и команд. Каждый блок получает одинаковое окружение.

```powershell
$d='outputs/reactive-20261213'
New-Item -ItemType Directory -Force $d | Out-Null
$env:TESTENCE_DEBUG_PORT='0'
$env:TEMP=(Resolve-Path .tmp/imp13).Path
$env:TMP=$env:TEMP
```

Каталог `.tmp/imp13` остался после предыдущей проверки. В новом клоне для него
подойдёт `New-Item -ItemType Directory -Force .tmp/imp13`.

```powershell
.venv/Scripts/python -m bench.react_view_latency --sut outputs/audit-20261213/bench/sut --port 18890 --pairs 12 --output "$d/pairs.json" *> "$d/pairs.log"
.venv/Scripts/python -m bench.react_view_latency --sut outputs/audit-20261213/bench/sut --port 18890 --pairs 12 --output "$d/pairs-final.json" *> "$d/pairs-final.log"
.venv/Scripts/python docs/audits/2026-12-13/reactive/reuse_pairs.py --sut outputs/audit-20261213/bench/sut --out "$d/paired" --port 18891 *> "$d/paired.log"
foreach($n in 1,2) { .venv/Scripts/python bench/browser_lifecycle_latency.py --cases 51 --workers 1 --check > "$d/iso-$n.json";"isolation $n rc=$LASTEXITCODE" }
```

Первое сравнение поиска запускалось до добавления поддержки настройки
`extra.test_id_attribute`. Второе проверяет итоговую версию, включая эту настройку
с её значением по умолчанию. Оба используют один запрос поиска, ожидаемые имена
из задачи `substring` и одинаковую дополнительную проверку DOM после замера.
Между сценариями выполняется новая навигация с отдельным хранилищем,
между парами меняется порядок вариантов. Новая проверка использует текущий
фрейм документа. Тест не обращается к внутреннему состоянию React.

```powershell
uv run pytest -q tests/test_reactive_view.py tests/test_mcp.py -k 'view' --basetemp=.tmp-pytest-rv13-first *> "$d/first.log"
uv run pytest -q tests/test_reactive_view.py tests/test_mcp.py tests/test_kits_koobiq.py tests/test_reference_and_timing.py tests/test_corpus_grading.py --basetemp=.tmp-pytest-rv13-focused *> "$d/focused.log"
uv run pytest -q tests/test_reactive_view.py tests/test_mcp.py tests/test_kits_koobiq.py tests/test_reference_and_timing.py tests/test_corpus_grading.py --basetemp=.tmp-pytest-rv13-attr *> "$d/attr.log"
uv run ruff format --check src tests bench scripts examples
uv run ruff check src tests bench scripts examples
uv run mypy src scripts
uv run ruff check docs/audits/2026-12-13/reactive/reuse_pairs.py
uv run pytest -q --basetemp=.tmp-pytest-rv13-final *> "$d/all.log"
uv run pytest examples -q --testence-headless --basetemp=.tmp-pytest-rv13-ex *> "$d/examples.log"
git diff --check
```

## Что произошло при проверке

Первая проверка Koobiq завершилась на шаге `wait for 2 view conditions together`
после 3000 мс, 21 passed и 1 failed. Тест сравнивал весь журнал со списком событий
одного выбора. [Стенд](../../../../bench/sut/koobiq/src/main.tsx) монтирует ещё и
вкладку `general`. Диагностическое чтение до и после единственного `choose("Safe")`
показало `tab: general` уже до выбора. Теперь проверяется исходная запись, затем
строго одна новая запись `mode: safe`, закрытие списка и значение самого поля.
След в `kprobe`, тест `test_real_koobiq_select_closes_and_logs_one_choice`. Серия
`focused.log` прошла 132/132 за 69,98 с. В ходе общего прогона добавлены поддержка
`extra.test_id_attribute` и отдельный контроль, исключающий возврат к стандартному
атрибуту. Для итоговой версии профильные тесты запущены в отдельном процессе (`attr.log`).

Итог `attr.log` — 133 passed за 86,48 с. Общая серия `all.log` — 1573 passed,
4 skipped, одно предупреждение о параметре `secret` в ID теста за 1066,69 с.
Она стартовала до добавления отдельного теста проектного атрибута. Её число
не суммируется с профильной серией. `examples.log` — 5 passed, 1 skipped за 7,47 с.
На итоговых файлах прошли Ruff format, Ruff check и mypy (117 исходных файлов).
`git diff --check` сообщил о нормализации CRLF в двух файлах, код выхода 0.

Первая попытка сравнить браузеры прервана после пары `healthy-1`.
Команда в этой попытке отличалась путями вывода.

```powershell
.venv/Scripts/python docs/audits/2026-12-13/reactive/reuse_pairs.py --sut outputs/audit-20261213/bench/sut --out "$d/reuse" --port 18891 *> "$d/reuse.log"
```

Оба прогона выполнили тесты. Замер ожидал 10 контекстов и получил 11 в варианте
с общим браузером. У записи `browser.worker_start` отсутствует идентификатор теста.
Владелец создаёт собственный служебный контекст. Сверка теперь требует по одному
созданному и закрытому контексту на каждый из десяти тестов, равного числа открытий
и закрытий в целом и точного числа процессов. Статистика отдельно учитывает
служебный контекст. Его затраты входят в полное время. Первые данные `reuse.log`
исключены из сравнения целиком. В новом каталоге `paired` серия начата с нуля.

Сбор времени по `perf_counter`. Для набора измеряется вызов `run_item` вместе
с запуском процесса, pytest, завершением и чтением результатов. Процентили
линейно интерполируются. Ускорение пары считается как `1 − reuse / fresh`.
Общий pytest, проверка изоляции и часть профильных тестов шли одновременно
с измерениями жизненного цикла. Все пары включены, в том числе замедления.
Это диагностика на одном хосте, результаты не задают порог для других машин.

## Файлы и передача

- `src/testence/engine/{view,protocol,playwright_cdp}.py`, `src/testence/dsl/steps.py`, `src/testence/mcp.py`.
- `src/testence/agent/skills/testence-author/SKILL.md`, `docs/{en,ru}/{reference,mcp}.md`.
- `tests/test_{mcp,reactive_view}.py`, `bench/react_view_latency.py`, этот каталог и ссылка из основного аудита.

Идентификаторы RV-01…03 обозначают эксперименты. Новых пользовательских PlanSpec
нет. Права на утверждения и исходные проверки `bench/corpus` не менялись.
Следующий шаг на целевом проекте — `uv run testence timing <run-1> <run-2>`
для одинакового сценария с теми же данными. Для сравнения браузеров в изолированном
режиме используйте `uv run pytest <путь> --testence-headless` и тот же вызов
с `--testence-browser-reuse`. Проверьте последствия медленного ответа, неверных
данных и проглоченного действия в обоих режимах. Не смешивайте этот флаг
с attached, persistent или warm-сессией.
