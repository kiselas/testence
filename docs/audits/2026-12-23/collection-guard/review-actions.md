# Запись через API между кликом и результатом

S8-320, 26 декабря 2026 года. Testence от `fcc09fa` в
`codex/outcome-scopes`. Windows 11, Python 3.13.11, pytest 9.1.1,
Playwright 1.62.0. Синтетические данные. Изменения в
[сверке с планом](../../../../src/testence/ui_policy.py),
[правилах чтения](../../../../src/testence/assurance.py) и руководствах
[RU](../../../ru/ui-quality.md), [EN](../../../en/ui-quality.md).
Без изменений NextDish, CI/CD и релиза.

## Где терялся дефект

У сценария `shop.save / save` обязательны два результата. Для
`visible / a.visible` надо нажать Save и увидеть точный текст Saved.
Для `stored / a.stored` требуется отдельное чтение с ID 7.
В [контрольном приложении](../../../../tests/test_ui_policy.py)
кнопка варианта `test_between` не имеет обработчика. Проверяем 404
до клика и сразу после него. Затем сам тест делает POST, заново
открывает страницу, видит Saved и получает ID 7 при свежем чтении.
Каждая попытка работает со своей пустой записью.

Проверка отдельного UI-шага ловила POST внутри чтения текста.
Между действием и проверкой оставался промежуток. Два одинаковых
прогона по определению не показывают разницу в `--compare-all`.
Нужен утверждённый отдельно `--ui-plan` с непустым `actions`.
Он защищает и этот промежуток. Сравнение и статус выполнения
сохраняют прежнее значение.

Для `edits / save` в [сценарии с двумя сохранениями](../../../../tests/test_ui_action_windows.py)
исходный разбор записи `r-20261226-102246-910041` из
`$z/pytest-full317/two-saves0/runs` пропустил семь из семи подмен.
Добавляли по одному событию в памяти. Проверены запись сразу
после `one / a.one`, внутри fill, между fill и click, внутри click,
после клика, отсутствие метода и неизвестный метод. Ошибка относится
к `two / a.two`. Пять допустимых случаев охватывают подготовку,
GET, HEAD, OPTIONS и очистку. [Переход](../../../../tests/test_ui_transitions.py)
проверяется на двух вариантах. Меняем только промежуточное чтение
в `setup-read`, у `reference` результат должен сохраниться.

## Границы и стоимость

Индекс действий собирает позиции потенциальных записей в том же
проходе. Для каждой последовательности двоичный поиск находит
первую из них с начала первого подходящего действия либо с конца
заданной исходной проверки. Правая граница — начало проверки
результата. Внутри неё продолжает действовать S8-272. Диагностика
даёт порядковый номер `api.request` среди всех запросов попытки,
включая чтения и подготовку. Метод, адрес и тело не печатаются.
При пропущенном клике сохраняется первичная ошибка о его отсутствии.

Когда `index_attempt` уже подтвердил принадлежность всех шагов одной
попытке, для соединения двух границ достаточно номера шага.
Для несогласованных данных сохраняется полный ключ с исполнителем,
тестом и попыткой. Проверка обеих границ у каждого выбранного действия
осталась. Кэш между чтениями отсутствует.

Ограничения сохраняются для незаписанных клиентов, изменений под
видом GET и подмены до начала интервала. Для защиты от заранее
готового результата закрепите `transition_from`, для обязательной
записи сервером — правило сохранения и свежее чтение.

## NextDish

Повторный анализ `s8295-cho-pairedcss` на NextDish
`135437be8b459b826ef19cc776fbc177b5686580`.
[Скрипт](review_actions.py) читает 24 утверждённых плана и 7 149
событий. В чистом журнале 655 обязательных UI-проверок, 417 с
действиями. У 416 есть подтверждённое начало. В CORE-463 одна
зависимость уже нарушена. Для неё остаётся ошибка предыдущей
проверки. Каждая подмена производится только в памяти перед
началом проверки, по одной за опыт. Одновременные проверки могут
делить один шаг. Числа отражают проверки, а не число разных кликов.

Контроли сохранили все 23 прежних сообщения в четырёх сценариях
CORE-455, CORE-463, CORE-458 и CORE-464. Остальные 20 прошли сверку.
Для 416 проверяемых результатов исходная версия не добавила ни одной
ошибки при подстановке POST. Новая версия обнаружила все 416.
На 416 GET дополнительных ошибок нет. Время ниже относится к сверке
в памяти без импорта, чтения файлов и выполнения тестов.

В 80 парах с чередованием порядка медианы составили 24,283 мс до
изменений и 23,056 мс после. Медиана экономии внутри пар 3,97%.
Хеш SHA-256 исходного журнала до и после опыта совпал,
`5f05e8509885a7bfa0638628eeaf533a9876670d1a7a4d7e7750bcc668e55a3e`.
Ускорение всего пользовательского прогона по этому опыту неизвестно.

После разрыва связи у ожидавших команд не осталось процессов и
результатов. Запуск `pre320` не состоялся. В новом `focus322`
333 проверки прошли за 66,77 с. В обоих запусках браузера
`r-20261226-120314-19e2b6` и `r-20261226-120319-c70ade`
последовательность ответов одинакова — GET 404, GET 404, POST 201,
GET 200. Оба результата до внешней сверки — passed и verified.
Сравнение дало `changed=false`. Разбор тех же записей модулем
из `fcc09fa` вернул пустой список ошибок, актуальным — нарушение
`a.visible` с адресом `api.request #3 in attempt`. В обоих случаях
`evaluate_ci` с утверждённым планом вернул 10. Журналы находятся
в `$z/pytest-focus322/ui-policy0/runs/<id>/run.jsonl`.

## Воспроизведение

Тяжёлые команды выполнять последовательно с эксклюзивным
`$z/serial-lab.lock`. Для новых каталогов pytest выбирать свободные имена.

```powershell
Set-Location D:/Projects/testence-s873
$z="$PWD/outputs/s8155-20261221"
$tv="$PWD/.venv/Scripts/python.exe"
$d='docs/audits/2026-12-23/collection-guard'
$p='docs/audits/2026-12-23/playwright-diagnostics'
$suite='D:/Projects/ai_rest_gid_nd058/tests_e2e/testence'
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
@'
from pathlib import Path
import subprocess,sys
Path(sys.argv[1]).write_bytes(subprocess.check_output(['git','show','fcc09fa:src/testence/ui_policy.py']))
'@ | & $tv - "$z/ui-policy-before320.py"
& $tv "$d/review_actions.py" $suite "$z/ui-policy-before320.py" --rounds 80 *> "$z/review320.log"
uv run --no-sync pytest -q tests/test_ui_action_windows.py tests/test_ui_transitions.py tests/test_ui_policy.py tests/test_fingerprint_diagnostics.py tests/test_fingerprint_roles.py tests/test_fingerprint_reuse.py tests/test_outcome_snapshot.py tests/test_compare_proof_guard.py -p no:cacheprovider --basetemp="$z/pytest-focus322" --tb=short *> "$z/focus322.log"
```

## Итог S8-320–324

Полный локальный прогон `runs/r-20261226-122702-7835b0/run.jsonl`
занял 1 172,61 с. Прошли 3 711, пропущены 4. В Windows недоступны
проверки ссылок на каталог и файл и две проверки таблицы процессов
POSIX и повторного использования PID. Одно предупреждение о значении
в ID в `test_pytest_id_escapes_are_a_known_form`. В примерах
`runs/r-20261226-124636-459758/run.jsonl` прошли 5 за 6,13 с,
пропущен намеренно падающий `test_pack_assembly_demo`. Оба кода выхода
нулевые. Сведения о пропусках сверены по событиям test.end.
Ruff проверил 547 файлов, mypy — 149. Документация и справка — 19 проверок.

```powershell
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/pytest-full322" --tb=short *> "$z/full322.log"
uv run --no-sync pytest examples -q --testence-headless -p no:cacheprovider --basetemp="$z/pytest-examples322" --tb=short *> "$z/examples322.log"
uv run --no-sync ruff format --check src tests bench scripts examples "$d/combined_cli.py" "$d/comparison_scale.py" "$d/compare_proof_cost.py" "$d/review_actions.py" $p
uv run --no-sync ruff check --no-fix src tests bench scripts examples "$d/combined_cli.py" "$d/comparison_scale.py" "$d/compare_proof_cost.py" "$d/review_actions.py" $p
uv run --no-sync mypy --cache-dir "$z/mypy-cache322" --show-traceback src scripts *> "$z/mypy322d.log"
uv run --no-sync pytest -q tests/test_documentation.py tests/test_reference_and_timing.py -p no:cacheprovider --basetemp="$z/pytest-doc322" --tb=short *> "$z/doc322.log"
```

[Диагностика отпечатков](../playwright-diagnostics/fingerprint-status.md)
входит в ядро. [Совместное чтение](../playwright-diagnostics/read-cost.md)
и [вариант с защитой диагностики](../playwright-diagnostics/read-budget.md)
остаются лабораторными. Обновлены дорожные карты, журнал и очередь
NextDish. Прогон приложения в этом цикле не запускали.
Далее проверить трудный случай с несколькими действиями в разных
контекстах, записью до первого действия и после исходного наблюдения.
Сначала повторить действующие контроли на свободном порту.

```powershell
uv run --no-sync pytest -q tests/test_ui_policy.py tests/test_ui_action_windows.py tests/test_ui_transitions.py -p no:cacheprovider --basetemp="$z/pytest-next325" --tb=short
```
