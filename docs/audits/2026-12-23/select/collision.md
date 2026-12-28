# S8-259 · Значение совпало с подписью

23 декабря 2026 года. Testence `7ea4abe` с этой правкой. Windows 11,
Python 3.13.11, Playwright 1.62.0, pytest 9.1.1, Chromium headless.
Исходная [проверка S8-258](README.md) показала ложный успех выбора
по значению. В нативном списке после исходного пункта встречается
подпись wanted со значением other и лишь затем значение wanted.
При вызове `ex.select(slot, "wanted")` браузер выбрал other, произошло
одно событие change, шаг завершился успешно. Данные в `dispatch258.log`.

В установленном пакете `playwright/_impl/_element_handle.py` функция
`convert_select_option_values` передаёт строковое значение как
`valueOrLabel`. В `playwright/driver/package/lib/coreBundle.js` действие
проверяет как значение, так и подпись. Передача `value=` по имени этого
не меняет. Это наблюдение о локальной версии пакета.

## Условие приёмки

В [адаптере](../../../../src/testence/engine/playwright_cdp.py)
проверять весь список, возвращённый `select_option`, без дополнительного
чтения страницы. Ожидается единственное переданное значение. Пустой ответ,
другое значение или лишняя выбранная строка останавливают действие, даже
в режиме сбора независимых расхождений. Не повторять выбор.
[Регрессия](../../../../tests/test_ui_select.py) допускает точное попадание,
если будущий драйвер начнёт искать строго по значению. Для нынешнего драйвера
[опыт](dispatch.py) требует воспроизведения ошибки отдельно в исходном API.

Это контроль ответа после действия. Он не предотвращает первый обработчик
изменения, не откатывает автосохранение и не различает два пункта с одним
значением. Использовать изолированные данные. Для выбора по подписи сверять
публичное значение в отдельном наблюдении. Три проверки некорректного ответа
выполнены без браузера за 0,11 с, по одному вызову на ошибку.

## Результат

Выборка `r-20261223-122927-90db7d` прошла 142 проверки за 76,27 с.
В `dispatch259.log` исходный вызов и вызов через DSL установили другое
значение. Во втором случае получена ошибка, произошло ровно одно change.
Новый тест требует записи `dispatch=raised`. В 50 парах медианы
старой и новой записи с одной и той же проверкой ответа составили 6,594
и 6,649 мс по значению, 6,669 и 6,942 мс по подписи. P95 соответственно
8,297 и 9,154 мс, 8,640 и 8,385 мс. Это сравнение способов ведения
журнала в текущей версии. Стоимость самой сверки нельзя оценивать
вычитанием времени предыдущего опыта на иначе нагруженной машине.

Форматирование и Ruff прошли для 427 файлов, mypy для 139.
В полном прогоне `r-20261223-123049-61079f` за 1 203,45 с прошли
2 933 теста, 4 пропуска, одно прежнее предупреждение PytestWarning
в `test_pytest_id_escapes_are_a_known_form`. В примерах
`r-20261223-125055-576d07` за 9,24 с прошли 5 тестов, 1 пропуск.

## Где имеет смысл общий срок

[Разбор](deadlines.py) ищет последовательные привязанные проверки UI
со статусом отказа в режиме сбора, каждая длилась не менее 9 с.
Нужны смежные тройки начало, утверждение, конец, одна глубина, один
контекст в журнале, одно доказательство и одно требование. Совпадение
пустых полей контекста не подтверждает общее окно. Сумма за вычетом
максимума — оценка при полном перекрытии ожиданий. Это поиск кандидатов,
без изменения планов и без зачёта экономии.

В 476 среди 12 таких отказов одна смежная пара, `public-menu.ru.core-117`
с `venue` и `dish`. Оценка 10 012,1 мс согласуется с предыдущим
[замером](../headings/README.md). Для изменения контракта требуется
решение об одновременности. 23 декабря по поручению владельца выбрана
одновременная видимость обоих заголовков. В 505 оба ожидания по 10 с относятся к
`training-admin.ru.core-342`, но разделены чтением результата s36
для проверки отсутствия данных получателя. Ноль смежных пар.
`expect_together` пока не принимает произвольную смесь `expect_visible`
и текста. Переупорядочение наблюдений может изменить смысл проверки.

Из папки NextDish `tests_e2e/testence` на `a15ef7cb` с локальным
CORE-342, DOM приложения не менялся.

```powershell
$env:PYTHONPATH="$fw/src"
uv run --no-project --python $tv python "$fw/docs/audits/2026-12-23/select/deadlines.py" runs/nd058-476 runs/nd058-505 *> "$z/deadlines259.jsonl"
```

## Команды

Запуск из каталога Testence. Для повторов нужны новые временные каталоги.
Браузерные проверки по одному процессу под общей блокировкой S8-258.

```powershell
$fw='D:/Projects/testence-s873'
$z="$fw/outputs/s8155-20261221"
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$env:TESTENCE_DEBUG_PORT='0'
$env:PYTHONUTF8='1'
uv run --no-sync pytest -q tests/test_ui_select.py::test_unexpected_select_reply_is_not_success -p no:cacheprovider --basetemp="$z/pytest-unit259" --tb=short *> "$z/unit259.log"
uv run --no-sync ruff format --check src tests bench scripts examples
uv run --no-sync ruff check src tests bench scripts examples
uv run --no-sync mypy src scripts *> "$z/mypy259.log"
$base="$z/pytest-select259a"
uv run --no-sync pytest -q tests/test_ui_select.py tests/test_ui_contexts.py tests/test_ui_policy.py tests/test_dsl_vocabulary.py tests/test_failure_diagnostics.py --basetemp=$base --tb=short -p no:cacheprovider *> "$z/select259a.log"
$env:PYTHONPATH="$fw/src"
uv run --no-sync python docs/audits/2026-12-23/select/dispatch.py *> "$z/dispatch259.log"
Remove-Item Env:PYTHONPATH
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/pytest-full259" --tb=short *> "$z/full259.log"
uv run --no-sync pytest examples -q --testence-headless -p no:cacheprovider --basetemp="$z/pytest-examples259" --tb=short *> "$z/examples259.log"
$d='docs/audits/2026-12-23/select'
uv run --no-sync ruff format --check $d
uv run --no-sync ruff check --no-fix $d
uv run --no-sync pytest -q tests/test_documentation.py tests/test_reference_and_timing.py -p no:cacheprovider --basetemp="$z/pytest-doc259" --tb=short *> "$z/doc259.log"
```

Для документации прошли 19 тестов за 0,45 с. После исправления
приложения повторить CORE-342 с новыми ID и ещё раз измерить интервалы.
При обновлении Playwright первым запускать `dispatch.py` на локальном
HTML и проверить, сохраняется ли исходное совпадение по подписи.
