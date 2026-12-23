# S8-279 · Сбор 1 000 вариантов одного плана

23 декабря 2026 года. Ветка `codex/outcome-scopes`. Среда и проверка
в Chromium описаны в [S8-278](README.md). Цель — ускорить обработку
повторяющегося PlanSpec с сохранением всех требований и деталей отчёта.

## Что изменили

В `src/testence/contracts/plan.py` добавлен загрузчик на один сбор pytest.
Каждому маркеру сопоставляется заново прочитанный текст. Путь и полный
текст служат ключом для восьми последних результатов разбора. Изменяемые
расширения получают отдельные глубокие копии. Вне сбора кэша нет.

В `src/testence/pytest_plugin.py` канонический корень вычисляется один раз.
Каждый путь по-прежнему разрешается и проверяется относительно корня,
каждая привязка проходит проверку требований и возможностей. Убраны
повторные вычисления идентификатора на случай отсутствия данных. Этот
резервный путь нужен только для теста без готовой записи.

В `tests/test_collection_plans.py` семь проверок. В числе контролей
замена текста при прежнем размере и времени изменения в JSON и Markdown,
невалидный и исчезнувший план, смена назначения пути, независимость
вложенных расширений, неверное требование на повторном обращении и
идентификатор без предварительного сбора.

## Измерение

[Сценарий](pairs.py) запускает каждый раз новый процесс с
`--collect-only` для 1 000 ширин от 300 до 1 299. План shop.save,
сценарий save, требование visible и проверка a.visible. Сверяем источник
импорта Testence, все записи cases в collection.end, порядок nodeid,
идентификатор варианта, привязки и успешное завершение. Запуск setup
считается ошибкой. Время подготовки стенда и действий в браузере
в измерение не входит.

* base — `89c74b2`, без ведомости.
* cached — S8-279, без ведомости.
* guard — `f475b88`, с ведомостью S8-278, до ускорения.
* both — S8-279 с ведомостью.

Первая проба pairs279a сохранилась отдельно в interim279. Без изменения
обработки корня время всего процесса сократилось по сумме восьми пар
на 3,93% без ведомости и на 2,51% с ней. В итог эти данные не входят.

В [итог](summary.py) вошли pairs279b и pairs279c. Порядок четырёх
конфигураций вращается и обращается. Из 72 запусков отброшены только
восемь заранее выделенных прогревов, по одному для каждой конфигурации
в начале серии. В каждом сравнении 16 пар. До и после — медианы времени
в мс. Процент экономии вычислен по суммам. Дельта — медиана попарных
разностей в мс. Положительные значения означают экономию времени.

| Сравнение | Этап | До | После | Экономия | Дельта | Выиграно |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| base → cached | process | 1855,959 | 1733,162 | 5,532% | 134,973 | 14/16 |
| base → cached | contracts | 499,355 | 373,546 | 26,264% | 130,245 | 15/16 |
| base → cached | finish | 414,839 | 410,17 | 0,902% | 18,681 | 11/16 |
| guard → both | process | 1922,44 | 1699,815 | 13,777% | 202,199 | 16/16 |
| guard → both | contracts | 502,309 | 367,303 | 32,167% | 133,277 | 16/16 |
| guard → both | finish | 436,507 | 416,23 | 7,356% | 22,255 | 14/16 |
| base → both | process | 1855,959 | 1699,815 | 10,2% | 153,433 | 16/16 |
| base → both | contracts | 499,355 | 367,303 | 29,554% | 131,152 | 16/16 |
| base → both | finish | 414,839 | 416,23 | 0,058% | 2,848 | 9/16 |
| cached → both | process | 1733,162 | 1699,815 | 4,942% | 14,822 | 10/16 |
| cached → both | contracts | 373,546 | 367,303 | 4,462% | 4,592 | 11/16 |
| cached → both | finish | 410,17 | 416,23 | -0,851% | -10,061 | 4/16 |

process включает запуск интерпретатора, contracts — обработку списка
в pytest_collection_modifyitems, finish — pytest_collection_finish
с записью отчёта и, если включена, сверкой. Времена вложены.
Суммировать проценты нельзя. Число выигранных пар показывает, насколько повторяемо
направление изменения на нагруженной машине.

Наиболее устойчив выигрыш при разборе контрактов. Без ведомости
весь процесс сократился по сумме на 5,53%, с ней на 13,78%.
От прежней версии без сверки до новой со сверкой выигрывают
16 пар из 16, медиана разницы 153,43 мс. Это сравнение двух
изменений сразу. По нему нельзя приписать ускорение самой сверке.
При одинаковой оптимизации сверка удлинила этап finish в 12 парах
из 16, типичная разница 10,06 мс. Время процесса в этом сравнении
нестабильно, часть пар выиграна ещё до сверки. Для разных планов
с малым числом повторов нужен отдельный опыт. На многочасовой
прогон с браузером эти проценты не переносим.

## Регрессия и воспроизведение

Форматирование и Ruff прошли на 441 файле, mypy на 143. В ходе работы
40 тестов прошли за 0,31 с, после добавления контроля пути 41 за
0,34 с. Расширенная группа — 295 за 68,58 с. Документация — 19 за 0,37 с.
Основной прогон r-20261223-181350-a41efd завершился за 1 149,93 с.
Прошли 3 310 тестов, 4 пропуска, 1 предупреждение. При сравнении
по имени, статусу и количеству с r-20261223-173725-c7267c сохранены
все 3 289 прежних исходов. Добавились 18 успешных проверок S8-278
и 7 для S8-279. Примеры r-20261223-183301-929a84 заняли 8,24 с,
5 прошли, один пропуск. Для ошибки в метаданных или отсутствующего
плана во время сбора нужна отдельная проверка первичной диагностики
в S8-280.

Копии исходников в base278 и base279 содержат каталог testence из src
соответствующих версий base и guard. Для повторения создать чистые
каталоги из этих ревизий и использовать S8-279 как текущую. У каждой
серии новый каталог. Команда для pairs279a запускалась на промежуточной
версии. Процессы выполнялись последовательно. Журналы под
`outputs/s8155-20261221`, в каждой серии summary.jsonl с ID,
в каталоге каждого запуска times.json и runs. Сводка в summary279.log.

```powershell
$fw='D:/Projects/testence-s873'
$z="$fw/outputs/s8155-20261221"
$tv="$fw/.venv/Scripts/python.exe"
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
uv run --no-sync pytest -q tests/test_collection_plans.py tests/test_contracts.py --basetemp="$z/pytest-plan279" --tb=short -p no:cacheprovider *> "$z/plan279.log"
uv run --no-sync pytest -q tests/test_collection_plans.py tests/test_contracts.py --basetemp="$z/pytest-plan279root" --tb=short -p no:cacheprovider *> "$z/plan279root.log"
uv run --no-sync ruff format --check src tests bench scripts examples docs/audits/2026-12-23/collection-guard
uv run --no-sync ruff check --no-fix src tests bench scripts examples docs/audits/2026-12-23/collection-guard
uv run --no-sync mypy src scripts *> "$z/mypy279.log"
uv run --no-sync pytest -q tests/test_documentation.py tests/test_reference_and_timing.py -p no:cacheprovider --basetemp="$z/pytest-doc279" --tb=short *> "$z/doc279.log"
uv run --no-sync pytest -q tests/test_collection_plans.py tests/test_contracts.py tests/test_variant_collection.py tests/test_schedule.py tests/test_ui_policy.py tests/test_ui_transitions.py tests/test_negative_proof.py tests/test_ui_contexts.py tests/test_ui_select.py --basetemp="$z/pytest-plan279b" --tb=short -p no:cacheprovider *> "$z/plan279b.log"
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/pytest-full279" --tb=short *> "$z/full279.log"
uv run --no-sync pytest examples -q --testence-headless -p no:cacheprovider --basetemp="$z/pytest-examples279" --tb=short *> "$z/examples279.log"
& $tv "docs/audits/2026-12-23/playwright-diagnostics/compare.py" r-20261223-173725-c7267c r-20261223-181350-a41efd 25 > "$z/compare279.log"
$env:PYTHONPATH="$fw/src;$fw"
& $tv "docs/audits/2026-12-23/collection-guard/pairs.py" "$z/pairs279a" "$z/base278" "$z/base279" "$fw/src" *> "$z/pairs279a.log"
& $tv "docs/audits/2026-12-23/collection-guard/pairs.py" "$z/pairs279b" "$z/base278" "$z/base279" "$fw/src" *> "$z/pairs279b.log"
& $tv "docs/audits/2026-12-23/collection-guard/pairs.py" "$z/pairs279c" "$z/base278" "$z/base279" "$fw/src" --reverse *> "$z/pairs279c.log"
& $tv "docs/audits/2026-12-23/collection-guard/summary.py" "$z" > "$z/summary279.log"
```
