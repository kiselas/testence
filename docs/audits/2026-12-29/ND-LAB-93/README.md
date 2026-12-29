# ND-LAB-93 · Остановка зависшего драйвера Playwright

Windows, CPython 3.13.11. База `e0743ad31808bfde0b6bffbc013603a82a144866`,
ветка `codex/nextdish-driver-deadlines`. [Ограничение 0.2.0](../../../../release/evidence/v0.2.0/README.md)
воспроизведено с Playwright 1.66.1, Chromium 161.0.8219.4 и pytest 9.2.0.
Контрольная версия Playwright 1.62.0, Chromium 151.0.7922.34 и pytest 9.1.1.
Все данные синтетические. Внешние стенды не использовались.

## Дефект и решение

На исходной версии `test_a_real_engine_records_its_driver_and_leaves_no_process_behind`
завершился ошибкой за 7,38 с. В `tests/test_engine_close_deadline.py:222`
поле `engine._driver_tree` оказалось пустым. Это локальное подтверждение
[сбоя на Linux](https://github.com/kiselas/testence/actions/runs/52315346516).
На исходной версии проверялось обнаружение PID. Полные сценарии
с зависанием локально запускались после исправления.

В `src/testence/engine/playwright_cdp.py` функция `_driver_pid` сохраняет
прежний путь через соединение. В 1.66.1 транспорт принадлежит клиенту
синхронного менеджера. Метод `stop` привязан к менеджеру. Чтобы принять PID
из этого источника, требуются совпадение объекта Playwright и идентичность
соединения клиента. Поиск по имени или списку процессов не используется.
Текущий PID, некорректный номер и уже завершённый процесс отклоняются.
Тайм-ауты и правила владения при подключении по CDP не менялись.

В `tests/test_driver_ownership.py` добавлены отрицательные случаи и проверка
на живом Chromium. Процесс-владелец сохраняет в окне значение 41. Отдельный
клиент читает его по CDP и принудительно завершает свой драйвер. После
выхода клиента владелец увеличивает прежнее значение до 42 в том же окне.
Обновлены `docs/en/CHANGELOG.md` и `docs/ru/CHANGELOG.md`. Выпущенный пакет
0.2.0 не изменялся.

## Срок выполнения

В `tests/test_test_deadline.py` тест `test_c_stuck_in_the_driver` ожидает
незавершаемый Promise с лимитом 10 с. Во всех четырёх случаях запись
`test.deadline` указала фазу `call` и `killed=1`. Зависший тест упал,
`test_d_a_browser_after_the_kill` прошёл в том же процессе. Для отдельного
бесконечного цикла Python `killed=0`. В таблице приведены длительности
`test.end` в мс. Это наблюдения на одном компьютере, без гарантии
задержки на другой машине.

| Playwright | Браузер | Запуск | Зависший тест | Следующий тест |
|---|---|---|---:|---:|
| 1.62.0 | Новый | r-20261229-190549-4d97f6 | 10161,4 | 1997,7 |
| 1.62.0 | Повторный | r-20261229-190604-b23b24 | 10075,2 | 1972,4 |
| 1.66.1 | Новый | r-20261229-190442-c748de | 10115,4 | 4219,6 |
| 1.66.1 | Повторный | r-20261229-190501-8a5135 | 10117,2 | 2300,1 |

В `bench.browser_lifecycle_latency` один воркер выполнил четыре одинаковые
проверки с новыми контекстами. На каждой версии число запусков и закрытий
совпало, четыре в обычном режиме и один при повторном использовании.
Контроль страницы, cookie, хранилищ и пространства имён прошёл.
Результаты для 1.62.0 сохранены в `lifecycle62.json`
(`r-20261229-190625-ebffa8`, `r-20261229-190639-b73d42`), для 1.66.1
в `lifecycle66.json` (`r-20261229-190708-072015`, `r-20261229-190720-81fd8d`).

## Повторение

Локальные журналы находятся в `outputs/nd-lab93/`. Перед запуском выберите
новую папку для результатов и новые пути `--basetemp`. Каждый браузерный
прогон выполнялся отдельно под общей блокировкой с освобождением в `finally`.
Переменная `PYTHONPATH` нужна для проверки текущего исходного кода
в окружении с установленной предыдущей версией. Для `$py66` использовано
чистое окружение проверки установки 0.2.0 из PyPI. Для повторения достаточно
окружения с указанными версиями и соответствующим Chromium.

```powershell
$out="$PWD/outputs/nd-lab93"
$py66="$PWD/outputs/release-020-20261229/20bf10c324e4a294ab1b26e906d04426fb53b329/pypi-default/Scripts/python.exe"
$env:TESTENCE_DEBUG_PORT='0'
$env:PYTHONPATH="$PWD/src"
$env:TEMP="$out/tmp"
$env:TMP=$env:TEMP
$env:UV_OFFLINE='1'
# На исходной версии
& $py66 -m pytest -q -p no:cacheprovider --basetemp="$out/tmp-before" --tb=short -rfEs tests/test_engine_close_deadline.py::test_a_real_engine_records_its_driver_and_leaves_no_process_behind
# После исправления
& $py66 -m pytest -q -p no:cacheprovider --basetemp="$out/tmp-after66" --tb=short -rfEs tests/test_engine_close_deadline.py tests/test_test_deadline.py
& .venv/Scripts/python.exe -m pytest -q -p no:cacheprovider --basetemp="$out/tmp-after62" --tb=short -rfEs tests/test_engine_close_deadline.py tests/test_test_deadline.py tests/test_driver_ownership.py tests/test_browser_owner.py tests/test_release_corpus.py
& .venv/Scripts/python.exe -m bench.browser_lifecycle_latency --cases 4 --workers 1 --check
& .venv/Scripts/python.exe -m pytest -q -p no:cacheprovider --basetemp="$out/tmp-attach62" --tb=short -rfEs tests/test_driver_ownership.py
& $py66 -m pytest -q -p no:cacheprovider --basetemp="$out/tmp-attach66" --tb=short -rfEs tests/test_driver_ownership.py
& $py66 -m bench.browser_lifecycle_latency --cases 4 --workers 1 --check
$env:PYTEST_ADDOPTS='-o faulthandler_timeout=120'
git diff --check
uv run --no-sync ruff format --check src tests bench scripts examples
uv run --no-sync ruff check src tests bench scripts examples
uv run --no-sync mypy src scripts
uv run --no-sync pytest examples --testence-headless -q -rs --durations=12 --basetemp="$out/tmp-examples"
uv run --no-sync pytest -q -rs --durations=12 --basetemp="$out/tmp-full"
```

`before.log` содержит воспроизведение. В `after66.log` прошли 17 проверок
за 47,63 с, в `after62.log` прошли 49 за 51,73 с до добавления живого
CDP-контроля. Итоговый файл из 22 проверок прошёл на обеих версиях
(`attach62.log` и `attach66.log`). Ruff и mypy прошли. В `examples.log`
пять успешных примеров и одна демонстрация ошибки с отдельным маркером.

В `full.log` полный прогон с Playwright 1.62.0 завершился успешно за
2706,75 с. Прошли 9553 теста. Четыре пропуска связаны с правами на
символьные ссылки и платформенными ограничениями проверки процессов
в Windows. Четыре предупреждения `pytest_plugin.py:806` относятся
к синтетическим значениям параметров в идентификаторах тестов.
Вложенные запуски проверки тайм-аутов в полной серии имеют ID
`r-20261229-194120-034b4d` и `r-20261229-194137-8c0372`.

## Границы проверки

На 1.66.1 проверены управление процессом, дедлайны, подключение по CDP
и жизненный цикл браузера. Полная совместимость всех функций этой версии
не оценивалась. Внутренние поля Playwright могут снова измениться.
Следующий контроль на Linux и macOS с 1.66.1 и установленным Chromium
в чистом окружении с текущим исходным кодом выполняется командой
`TESTENCE_DEBUG_PORT=0 python -m pytest -q tests/test_driver_ownership.py tests/test_engine_close_deadline.py tests/test_test_deadline.py`.
