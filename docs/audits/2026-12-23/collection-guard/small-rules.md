# S8-338. Цена проверки небольшого UI-плана

26 декабря 2026 года. Testence от `800d59c`, ветка `codex/outcome-scopes`.
Windows 11, Python 3.13.11, pytest 9.1.1. После [масштабирования
на тысячи сценариев](scenario-scale.md) отдельно проверены малые планы.

[Проверка правил](../../../../src/testence/ui_policy.py) строит индекс
принадлежности утверждений сценариям только при первой ссылке через
`actions_after`, `transition_from` или `context_from`. Для пустого словаря
после проверки типа не нужно перечислять утверждения. Проверка групп
нужна при наличии ключа `together`, в том числе с ошибочным значением.
При отсутствии зависимостей обход циклов не нужен. Кэш результатов
между проверками не создаётся.

[Контроли](../../../../tests/test_ui_scenario_scopes.py) меняют план
после успешной проверки. Ложная ссылка, неизвестное утверждение,
одиночная группа и действие POST должны быть отклонены. Пустой список
правил не заменяет проверку отсутствующих подтверждений. Пройдено
43 теста за 0,50 с. В [парном опыте](small_rules.py) проверены 52
мутации. Результат, тип и текст ошибки совпали, отклонены те же 47.

## Измерения

Каждая строка — 32 блока после прогрева с чередованием порядка. Все
вызовы сравнивают полное возвращаемое значение. В первом опыте в
копию старой политики подставили только новую функцию разбора.
Во втором сравнили исходную политику с текущей, включая
[защиту прерванных попыток](interrupted-writes.md). В каждой паре
используется одна и та же установленная версия остальных модулей.
Столбцы до и после — медианы по отдельности. Выигрыш рассчитан как
медиана относительных изменений в парах.

| Объект | Только разбор, до → после, мкс | Выигрыш | Вместе с защитой, до → после, мкс | Выигрыш | Побед из 32 с защитой |
| --- | ---: | ---: | ---: | ---: | ---: |
| Простой набор правил | 3,843 → 2,207 | 41,65% | 5,719 → 3,262 | 41,00% | 32 |
| Правила отсутствуют | 2,082 → 0,248 | 89,53% | 1,929 → 0,203 | 89,36% | 32 |
| 100 сценариев со ссылками | 247,356 → 219,106 | 3,04% | 218,131 → 216,706 | 1,57% | 23 |
| Вся сверка, штатное действие | 48,883 → 45,326 | 5,58% | 48,288 → 45,163 | 6,81% | 28 |
| Вся сверка, подмена через API | 57,151 → 55,973 | 0,34% | 77,646 → 72,964 | 2,08% | 20 |

В отдельном свежем процессе (`small338b.log`) изолированный опыт
повторён после регрессии. Парная экономия в порядке строк таблицы
41,71%, 89,38%, 0,94%, 6,32%, 7,58%. Для подмены разброс особенно
велик. Вывод об устойчивом ускорении всей сверки по этому опыту
делать рано.

Для полного набора из 24 планов банкетов NextDish `135437be` использован
архив `s8295-cho-pairedcss`. На 7 149 событиях во всех 80 парах совпали
все 23 сообщения для четырёх планов с ошибками. Медианы до и после
21,709 и 21,178 мс, медиана парной экономии **1,14%**. Эта величина
зависит от нагрузки. Наиболее устойчив результат для разбора простого
и пустого наборов. Пересчёт на время браузерного прогона некорректен.

## Воспроизведение

Исходный план `approved.json` и журналы `r-20261226-131455-62f886`,
`r-20261226-131505-d40ffb` лежат в `$z/pytest-full325/ui-policy0`.
Один журнал штатный, другой имитирует изменение через API теста.
Измерения сохраняются в новые файлы. Для повтора требуются свободные
имена и новый временный каталог pytest.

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
uv run --no-sync pytest -q tests/test_ui_scenario_scopes.py tests/test_contracts.py -p no:cacheprovider --basetemp="$z/pytest-unit338" --tb=short *> "$z/unit338.log"
& $tv -u "$d/small_rules.py" "$z/pytest-full325/ui-policy0" "$z/small338.json" *> "$z/small338.log"
& $tv -u "$d/small_rules.py" "$z/pytest-full325/ui-policy0" "$z/small338c.json" $suite *> "$z/small338c.log"
& $tv -u "$d/small_rules.py" "$z/pytest-full325/ui-policy0" "$z/small338b.json" *> "$z/small338b.log"
```

## Общая проверка S8-335–343

Карточки результатов — [шаги и Playwright](../playwright-diagnostics/step-clock.md),
[фикстуры](loopback.md), [попытки](interrupted-writes.md),
[пропуски в each](each-probe.md), [диагностика](../playwright-diagnostics/input-budget.md),
[QR](../playwright-diagnostics/qr-session.md) и [полнота](each-coverage.md).
Изменения ядра и тестов вошли в общую проверку. Эксперименты в
`docs/audits` запускаются отдельно. История NextDish и настройки CI/CD
не менялись.

* `runs/r-20261226-142741-bcfefa/run.jsonl` — 3 760 passed, 4 skipped,
  1 warning за 1 246,64 с. Пропущены две проверки символических ссылок
  в test_export и test_metrics, две проверки PID и дерева процессов
  в test_process_tree. Предупреждение относится к защите параметра
  в `test_pytest_id_escapes_are_a_known_form`.
* `runs/r-20261226-144829-0bf4e6/run.jsonl` — 5 passed, 1 skipped
  за 6,34 с. Не выполнялась намеренно падающая демонстрация
  `test_pack_assembly_demo`.
* В обоих процессах код 0 и нет ошибок целостности. В отчётах успешные
  строки имеют статус assurance `unverified`, пропущенные `inconclusive`.
  Результат регрессии не означает подтверждения всех продуктов и планов.
* Ruff проверил форматирование 583 файлов и прошёл без замечаний.
  mypy проверил 149 исходных файлов. После обновления руководства
  все 19 проверок документации и времени прошли за 0,73 с.

```powershell
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/pytest-full339" --tb=short *> "$z/full339.log"
uv run --no-sync pytest examples -q --testence-headless -p no:cacheprovider --basetemp="$z/pytest-examples339" --tb=short *> "$z/examples339.log"
uv run --no-sync ruff format --check src tests bench scripts examples "$d/combined_cli.py" "$d/comparison_scale.py" "$d/compare_proof_cost.py" "$d/review_actions.py" "$d/each_coverage.py" "$d/each_probe.py" "$d/loopback_cost.py" "$d/small_rules.py" "$d/scenario_filled.py" "$d/scenario_scale.py" "$d/attempt_batch.py" $p
uv run --no-sync ruff check --no-fix src tests bench scripts examples "$d/combined_cli.py" "$d/comparison_scale.py" "$d/compare_proof_cost.py" "$d/review_actions.py" "$d/each_coverage.py" "$d/each_probe.py" "$d/loopback_cost.py" "$d/small_rules.py" "$d/scenario_filled.py" "$d/scenario_scale.py" "$d/attempt_batch.py" $p
uv run --no-sync mypy --cache-dir "$z/mypy-cache332" --show-traceback src scripts *> "$z/mypy343.log"
uv run --no-sync pytest -q tests/test_documentation.py tests/test_reference_and_timing.py -p no:cacheprovider --basetemp="$z/pytest-doc339" --tb=short *> "$z/doc339.log"
```
