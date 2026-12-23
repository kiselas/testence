# S8-274 · Стоимость диагностики Playwright

23 декабря 2026, Windows 11, Python 3.13.11, Playwright 1.62.0, Chromium,
pytest 9.1.1. База `d823ef3`, ветка `codex/outcome-scopes`. Наработки
лабораторной ветки до `4043416` перенесены выборочно. Поверх них добавлена
диагностика поля внутри строки через один уровень `within` и её контроли.
Без публикации, стенда приложения и CI/CD.

## Что стало дешевле

* В изолированном контексте селектора Playwright читаем актуальные
  признаки первого элемента. Сводка совпадений получает количество и до
  трёх примеров текста за одно обращение. Временный результат остаётся
  внутри запроса. Для следующего шага снова ищем элемент.
* Для ограниченного набора CSS с `:has` и `:text-is` сначала ищем
  маркер, затем его предков и пересечение с исходным типом строки.
  Учитываем порядок элементов и открытые теневые деревья. Для `within`
  дочерний локатор строит штатный код. Проверяем точное соответствие
  исходному селектору. Неизвестный синтаксис остаётся на общем пути.
  Ограничения версии и режима см. в `playwright_cdp.py`.
* Это оптимизация диагностического чтения. Клики, строгая уникальность,
  ожидания, независимые чтения и проверяемые значения сохраняются.
  Ошибка диагностики не вызывает повтор действия. Сравнение в
  `bench/fingerprint_latency.py` теперь отключает оба быстрых пути
  в контрольной группе.

## Полевой повод и граница вывода

[inventory.py](inventory.py) подсчитывает формы по сохранённым описаниям
целей. В двух локальных сериях по 164 случая нашлись 617 из 5 562
(`nd058-470`) и 623 из 5 571 (`nd058-476`) потенциально подходящих полей
в строках. Во второй серии это 234 CSS, 228 по роли, 161 по подписи.
При ограничении простыми CSS было 539. Это оценка частоты, она не учитывает
все ограничения во время исполнения. Ускорение NextDish здесь не измерялось.

## Парный эксперимент

[pairs.py](pairs.py) использует [восемь шагов](../../2026-12-21/visibility-window/row_actions.py)
через Actions и EvidenceWriter. Синтетическая строка меняется и перемещается
через 350 мс после единственного нажатия Refresh. Проверяем личность строки,
переход Pending → Ready, уникальность и привязки событий. В каждой группе
есть положительный контроль и три отрицательных. Обновление соседа проваливает
`ready`, повтор строки и повтор состояния останавливают `one-row` и `one-state`
со строгой ошибкой. Нет подтверждения бэкенда или независимой приёмки плана.

По одной прогревочной паре и 12 учитываемых в двух направлениях с чередованием
порядка и позиции строки. Медианы и p95 в мс. Процент вычислен по суммам
внутри пары серий, победы считаются по отдельным парам.

| Нагрузка | Медиана до → после | p95 до → после | Выигрыш | Побед |
| --- | --- | --- | --- | --- |
| Общий CSS, 50 строк | 470,44 → 450,36 | 528,90 → 510,76 | 3,08% | 15/24 |
| Общий CSS, 1 000 строк | 899,42 → 791,58 | 1 102,37 → 1 014,88 | 11,59% | 24/24 |
| Только добавка для within, 50 | 465,06 → 451,41 | 473,59 → 477,87 | 1,00% | 16/24 |
| Только добавка для within, 1 000 | 857,51 → 784,03 | 924,28 → 845,84 | 7,75% | 23/24 |
| Четыре свежих чтения | 7,83 → 6,78 | 10,67 → 9,89 | 15,35% | 17/24 |
| Четыре совпадения Save | 6,64 → 1,69 | 8,87 → 2,55 | 73,50% | 24/24 |

В A/C подменены два диагностических метода и константа базовой версии
в том же браузере. A измерена после переноса, C ещё и с простым `within`
для кнопки. В B/D выключали только оптимизацию `scoped_row` на сценарии
с отдельными дочерними целями. Все четыре серии предшествуют расширению
грамматики сложных полей. Поэтому это промежуточные оценки, доли пересекаются.
У малой таблицы в A/C время потока рендерера выросло на 0,69%, в B/D вырос
p95 цикла. На большой таблице время потока снизилось на 13,41% и 9,78%.
Тысяча строк в одном сценарии не задаёт выигрыш тысячи тестов.

Контроль после расширения, 16 проверок на повтор. Медианы обычного
локатора и прямого чтения 96,652 → 89,124 мс, с потомками 107,987 → 98,591 мс.
Изменение цели обновило диагностику, дубли и неверный текст отклонены.
Первый вызов обёртки PowerShell неверно передал аргумент потомков,
в результат вошёл прямой запуск с `--descendants`.

## Проверки и воспроизведение

Файлы реализации и тестов в корне репозитория

* `src/testence/engine/outcome_snapshot.py`
* `src/testence/engine/playwright_cdp.py`
* `src/testence/engine/playwright_wait.py`
* `bench/fingerprint_latency.py`
* `tests/test_failure_diagnostics.py`
* `tests/test_fingerprint_reuse.py`
* `tests/test_role_detachment.py`

Здесь также [summary.py](summary.py), два сценария измерений и этот протокол.
Обновлены обе дорожные карты, журнал и очередь NextDish. Локальные файлы
лежат в `outputs/s8155-20261221`. Повтор требует свежих имён файлов и
каталогов pytest. Серии выполнялись последовательно с портом 0.

* После переноса 442 passed за 93,76 с, `r-20261223-164448-07ee2f`.
* До поддержки строк 4 failed и 1 passed за 1,28 с, затем 5 passed
  за 1,58 с. Для сложных дочерних полей 6 failed за 1,33 с, затем
  6 passed за 1,41 с. Падала проверка единственного изолированного чтения.
  Включены смена строки, вложенность, теневые деревья, фрейм, изменённый
  локатор, неподдерживаемые цели и прерванная диагностика.
* В финальном профильном наборе 453 passed за 92,14 с,
  `r-20261223-165245-7fcf12`. Ruff 438 файлов, mypy 142.
* Полный прогон `r-20261223-165418-ddde5d` за 1 136,41 с дал
  3 218 passed, 4 skipped, одно прежнее предупреждение о параметре
  в ID теста. [Сверка](compare.py) по имени, исходу и кратности
  сохранила все 3 182 результата предшественника. Добавились
  37 успешных проверок признаков, две диагностики ошибки и одна
  отсоединения элемента. Примеры `r-20261223-171315-d859ba`
  за 6,86 с дали 5 passed и 1 skipped. Документация и справка
  по времени — ещё 19 passed за 0,56 с.

```powershell
$fw='D:/Projects/testence-s873'
$z="$fw/outputs/s8155-20261221"
$tv="$fw/.venv/Scripts/python.exe"
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$d="docs/audits/2026-12-23/playwright-diagnostics"
uv run --no-sync pytest -q tests/test_fingerprint_reuse.py tests/test_fingerprint_roles.py tests/test_outcome_snapshot.py tests/test_role_detachment.py tests/test_playwright_wait.py tests/test_text_wait_budget.py tests/test_failure_diagnostics.py tests/test_ui_transitions.py tests/test_ui_action_windows.py tests/test_ui_policy.py tests/test_ui_together.py tests/test_assurance.py tests/test_ui_table.py tests/test_secondary_waits.py --basetemp="$z/pytest-diag274a" --tb=short -p no:cacheprovider *> "$z/diag274a.log"
uv run --no-sync pytest -q tests/test_fingerprint_reuse.py -k scoped_row --basetemp="$z/pytest-row274a" --tb=short -p no:cacheprovider *> "$z/row274a.log"
uv run --no-sync pytest -q tests/test_fingerprint_reuse.py -k scoped_row --basetemp="$z/pytest-row274b" --tb=short -p no:cacheprovider *> "$z/row274b.log"
uv run --no-sync pytest -q tests/test_fingerprint_reuse.py -k complex_row_fields --basetemp="$z/pytest-complex274a" --tb=short -p no:cacheprovider *> "$z/complex274a.log"
uv run --no-sync pytest -q tests/test_fingerprint_reuse.py -k complex_row_fields --basetemp="$z/pytest-complex274b" --tb=short -p no:cacheprovider *> "$z/complex274b.log"
$env:PYTHONPATH="$fw/src"
& $tv "docs/audits/2026-12-23/playwright-diagnostics/inventory.py" "D:/Projects/ai_rest_gid_nd058/tests_e2e/testence/runs/nd058-470" "D:/Projects/ai_rest_gid_nd058/tests_e2e/testence/runs/nd058-476" *> "$z/shape274c.log"
uv run --no-sync python "$d/pairs.py" "$z/pair274a.jsonl" --pairs 12 *> "$z/pair274a.log"
uv run --no-sync python "$d/pairs.py" "$z/pair274b.jsonl" --pairs 12 --within *> "$z/pair274b.log"
uv run --no-sync python "$d/pairs.py" "$z/pair274c.jsonl" --pairs 12 --reverse *> "$z/pair274c.log"
uv run --no-sync python "$d/pairs.py" "$z/pair274d.jsonl" --pairs 12 --within --reverse *> "$z/pair274d.log"
& $tv "docs/audits/2026-12-23/playwright-diagnostics/summary.py" "$z" > "$z/summary274.log"
uv run --no-sync python bench/fingerprint_latency.py *> "$z/latency274-direct.log"
uv run --no-sync python bench/fingerprint_latency.py --descendants *> "$z/latency274-descendants-b.log"
uv run --no-sync ruff format --check src tests bench scripts examples docs/audits/2026-12-23/playwright-diagnostics
uv run --no-sync ruff check --no-fix src tests bench scripts examples docs/audits/2026-12-23/playwright-diagnostics
uv run --no-sync mypy src scripts *> "$z/mypy274.log"
uv run --no-sync pytest -q tests/test_fingerprint_reuse.py tests/test_fingerprint_roles.py tests/test_outcome_snapshot.py tests/test_role_detachment.py tests/test_playwright_wait.py tests/test_text_wait_budget.py tests/test_failure_diagnostics.py tests/test_ui_transitions.py tests/test_ui_action_windows.py tests/test_ui_policy.py tests/test_ui_together.py tests/test_assurance.py tests/test_ui_table.py tests/test_secondary_waits.py --basetemp="$z/pytest-diag274b" --tb=short -p no:cacheprovider *> "$z/diag274b.log"
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/pytest-full274" --tb=short *> "$z/full274.log"
uv run --no-sync pytest examples -q --testence-headless -p no:cacheprovider --basetemp="$z/pytest-examples274" --tb=short *> "$z/examples274.log"
& $tv "docs/audits/2026-12-23/playwright-diagnostics/compare.py" r-20261223-161902-57077f r-20261223-165418-ddde5d 40 > "$z/compare274.log"
uv run --no-sync ruff format --check $d
uv run --no-sync ruff check --no-fix $d
uv run --no-sync pytest -q tests/test_documentation.py tests/test_reference_and_timing.py -p no:cacheprovider --basetemp="$z/pytest-doc274" --tb=short *> "$z/doc274.log"
```

Следующий замер на свежей серии NextDish должен показать время цикла,
число подходящих чтений и совпадение исходов по вариантам. До этого
малые таблицы остаются зоной неопределённости.
