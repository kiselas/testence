# S8-280 · Ошибки до сверки вариантов

23 декабря 2026 года, ветка `codex/outcome-scopes`, база `cb0f2f0`.
Windows 11, Python 3.13.11, pytest 9.1.1, xdist 3.8.0, Playwright 1.62.0.
Локальные синтетические проекты.

## Дефект и исправление

В pytest сбор завершается через finally. До исправления после отказа
в проверке метаданных выполнялось чтение ещё не записанного идентификатора.
При `tms=False` пользователь получал INTERNALERROR с KeyError. В случае
отсутствующего файла PlanSpec сообщение о потерянных вариантах перекрывало
ошибку исходного контракта.

Плагин из `src/testence/variant_collection.py` теперь проверяет записи только
после успешной обработки набора. При обычном запуске ошибка контракта
доходит до пользователя без подмены. Если один воркер оборвал обработку,
вместо привязок он передаёт контроллеру признак сбоя. Контроллер останавливает
запуск с кодом 4 до первого setup. Ведомость не сравнивается с частичным
списком. В сообщении контроллера указана стадия сбоя, исходные параметры
и текст исключения через файл воркера не передаются.

Ещё одна ошибка воспроизвелась без ведомости. Нечитаемый JSON в
testence.json вызывал INTERNALERROR даже в чужом проекте без Testence.
В `src/testence/pytest_plugin.py` обработан тип SettingsError при чтении
настроек для распределения и инициализации сессии. Для Testence выводится
ошибка использования с именем файла и позицией, чужой набор работает без
создания каталога runs.

## Проверки

В `tests/test_variant_collection.py` два контроля исходной ошибки и один
случай отказа gw1 при корректной коллекции gw0. В `tests/test_plugin_opt_in.py`
два контроля повреждённого JSON. До исправления четыре ошибки за 2,96 с.
На отдельной копии четыре проверки прошли за 4,16 с, проверка одного
неисправного воркера за 1,51 с. После переноса сверили хеши всех четырёх
файлов. Формат и Ruff прошли на 445 файлах, mypy на 143. В расширенной
группе 314 тестов прошли за 94,58 с.

Повторён [браузерный контроль](README.md) для shop.save / save /
visible / a.visible. Подмена, дубликат и перестановка на одном воркере
остановлены до setup за 2,445, 2,558 и 2,375 с. Номера прогонов
r-20261223-183747-550be4, r-20261223-183749-193906, r-20261223-183752-151470.
Один выбранный вариант прошёл за 2,794 с (r-20261223-183754-a5f232).
12 положительных за 4,988 с (r-20261223-183757-43d034). В каждом
из 12 отрицательных контролей кнопка не меняет текст Waiting на Saved.
Проверены все 12 связей с отрицательным исходом за 9,481 с
(r-20261223-183802-4a8f10). Всего четыре воркера, по три теста на воркер
в каждой полной серии.

Основной прогон r-20261223-183812-2096e3 завершился за 1 129,62 с.
Прошли 3 315 тестов. Остались четыре пропуска и одно предупреждение
в test_secret_outside_values. Сохранились все 3 314 прежних исходов
из r-20261223-181350-a41efd. Добавились три успешные проверки
test_variant_collection и две test_plugin_opt_in. В примерах
r-20261223-185703-21f3be пять тестов прошли, один пропуск за 6,30 с.

## Повторение

Артефакты под `outputs/s8155-20261221`. Ранние проверки в iso280,
журналы red280, green280 и worker280 с расширением log. Полная
проверка в full280.log, сравнение в compare280.log, браузерные результаты
в live280/receipt.json. Все проверки последовательно, при повторении
нужны новые каталоги. Для следующего контроля проверить остановку
после замены воркера и поведение с группами.

```powershell
$fw='D:/Projects/testence-s873'
$z="$fw/outputs/s8155-20261221"
$tv="$fw/.venv/Scripts/python.exe"
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$iso="$z/iso280"
if(Test-Path $iso){throw 'exists'}
New-Item $iso -ItemType Directory |Out-Null
Copy-Item -Path src,tests,pyproject.toml -Destination $iso -Recurse
# В копии сначала добавлены новые тесты, после первого запуска применено исправление.
Push-Location "$z/iso280"
$env:PYTHONPATH="$z/iso280/src;$z/iso280"
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD='1'
& $tv -m pytest -q tests/test_variant_collection.py tests/test_plugin_opt_in.py -k 'malformed_json or original_contract_error' -p no:cacheprovider --basetemp="$z/pytest-red280" --tb=short *> "$z/red280.log"
& $tv -m pytest -q tests/test_variant_collection.py tests/test_plugin_opt_in.py -k 'malformed_json or original_contract_error' -p no:cacheprovider --basetemp="$z/pytest-green280" --tb=short *> "$z/green280.log"
& $tv -m pytest -q tests/test_variant_collection.py tests/test_plugin_opt_in.py -k 'one_worker_with_invalid_metadata' -p no:cacheprovider --basetemp="$z/pytest-worker280" --tb=short *> "$z/worker280.log"
Pop-Location
# Следующие команды выполнены в новой оболочке в корне рабочей копии.
uv run --no-sync ruff format --check src tests bench scripts examples docs/audits/2026-12-23/collection-guard
uv run --no-sync ruff check --no-fix src tests bench scripts examples docs/audits/2026-12-23/collection-guard
uv run --no-sync mypy src scripts *> "$z/mypy280.log"
uv run --no-sync pytest -q tests/test_plugin_opt_in.py tests/test_collection_plans.py tests/test_contracts.py tests/test_variant_collection.py tests/test_schedule.py tests/test_ui_policy.py tests/test_ui_transitions.py tests/test_negative_proof.py tests/test_ui_contexts.py tests/test_ui_select.py --basetemp="$z/pytest-fix280" --tb=short -p no:cacheprovider *> "$z/fix280.log"
$originalPythonPath=$env:PYTHONPATH
$env:PYTHONPATH="$fw/src;$fw"
& $tv "docs/audits/2026-12-23/collection-guard/live.py" "$z/live280" *> "$z/live280.log"
$env:PYTHONPATH=$originalPythonPath
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/pytest-full280" --tb=short *> "$z/full280.log"
uv run --no-sync pytest examples -q --testence-headless -p no:cacheprovider --basetemp="$z/pytest-examples280" --tb=short *> "$z/examples280.log"
& $tv "docs/audits/2026-12-23/playwright-diagnostics/compare.py" r-20261223-181350-a41efd r-20261223-183812-2096e3 5 > "$z/compare280.log"
```
