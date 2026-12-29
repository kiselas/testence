# S8-354–355. Подсчёт попыток и скорость чтения отчёта

26 декабря 2026 года, Windows 11, Python 3.13.11, pytest 9.1.1.
База Testence `da9b5d5`. Общая ветка изменений `codex/outcome-scopes`.
Сопутствующие опыты — [серверы HTTP](fixture-next.md),
[блокировка порта Chromium](../playwright-diagnostics/port-lifetime.md)
и [протокол гостя](../playwright-diagnostics/loyalty-pipe.md).

## Повтор оборвался, воркер начал следующий тест

[Ранее](retry-review.md) после перехода воркера от варианта A к B
у A появлялось сообщение о пропущенном старте. При этом у A была
записана неудачная попытка с признаком повтора. Счётчик от A также
переносился на B. Если после B начиналась новая копия A, экспорт
мог прикрепить к ней старую неудачу.

[Сверка](../../../../src/testence/evidence/reconcile.py) учитывает
зафиксированный старт один раз за оборванную цепочку, даже когда
было несколько повторов. Счётчик B начинается с нуля. Конец без
парного старта не подтверждает запуск. При режиме each учёт ведётся
отдельно по воркерам. [Экспорт](../../../../src/testence/export/_model.py)
сохраняет прерванные попытки отдельно при смене варианта, теста
или проекта на том же исполнителе. Статус остаётся `incomplete`,
диагностика `incomplete_retry` сохраняется.

* До исправления 10 из 11 новых контролей воспроизвели ошибки.
  Первое расхождение — лишний `retry_count` у B.
  [Регрессия вариантов](../../../../tests/test_reconcile_variants.py)
  проверяет 1–3 копии, одинаковые имена разных вариантов, разные имена
  одного варианта, возвращение к A, лишний конец без старта и
  повторную обработку тех же событий.
* В [проверке each](../../../../tests/test_each_evidence.py) при двух
  порядках получения журналов потеряны три копии A. Теперь выдаётся
  один настоящий пропуск gw0 и два gw1. Раньше в сумме получалось четыре.
* [Контроль архива](retry_probe.py) на `r-20261225-120049-3535d7`,
  `shop.save`, `save`, `visible / a.visible` и `stored / a.stored`
  дополнительно проверяет точное количество результатов, отсутствие
  ложных `not_run`, личность каждой оборванной попытки и её статус
  `failed / inconclusive`. Первый вариант скрипта считал номер попытки
  индексом варианта. На второй ширине gw0 это дало ошибку в
  `$z/retry354.log`. Варианты начинают нумерацию с единицы независимо.
  В итоге сравниваются идентификаторы попытки, варианта и доказательства
  с исходным `test.start` архива.
* В `$z/retry354-b.log` за 14,011 с полная копия прошла (48/48),
  все 64 испорченных дали ошибку сверки UI и код 10 в трёх локальных
  вызовах CI. Пропущенных стартов в этих 65 копиях нет. Пропажа всего
  журнала отмечена `each_count`, запуск неполный. Проверка повторена
  на дереве S8-355 за 9,030 с в `$z/retry355-final.log`.
  [S8-357](attempt-names.md) проверяет метрики, учёт контролей
  и отображение в HTML и JUnit.

## Полная идентичность попытки и имя старого теста

До исправления строковое имя старого теста `shop|save|a|attempt-gw0-1`
совпадало с внутренним ключом структурированной попытки. В синтетическом
смешанном журнале из двух исходов остался один успех, падение пропало.
Теперь внутри процесса четыре части [ключа](../../../../src/testence/identity.py)
хранятся кортежем. Имя остаётся строкой. Публичные идентификаторы, формат
журнала и правило вычисления `proof_id` не менялись.

В первом черновике проверки ожидалась привязка безымянного шага к
текущему тесту по имени. Импорт `testence/1` имеет отдельный явный
признак. Два контрольных случая различают импорт и обычный шаг
без идентификатора. Для последнего использовать чужое подтверждение
по совпадению имени нельзя. Оба контроля проходили и до изменения,
потеря падения воспроизведена в `$z/red355b.log`.

## Измерения

[Измеритель](attempt_projection.py) загружает две версии чтения
в один процесс через отдельные модули. В каждой паре меняется
порядок запуска. Перед замерами сравниваются все события и поля
двух объектов `LoadedRun`. Сборка по списку событий включает
повторную сверку журнала. Чтение с диска включает проверку
манифеста, журналов и сборку. Это вложенные операции.

В каждом из двух локальных прогонов S8-306 по 27 047 событий,
1 000 вариантов, четыре воркера, 996 passed и 4 failed. По каждому
прогону все поля совпали с базой. Значения — медианы по 8 или 6
парам в миллисекундах, первичные данные в `$z/projection355.log`.

| Канал и операция | Было | Стало | Снижение | Быстрее в парах |
| --- | ---: | ---: | ---: | ---: |
| Chromium, из событий | 281,055 | 260,217 | 7,41% | 6/8 |
| Chromium, из каталога | 1 092,588 | 1 050,851 | 3,82% | 5/6 |
| Headless Shell, из событий | 184,434 | 171,318 | 7,11% | 7/8 |
| Headless Shell, из каталога | 734,385 | 725,414 | 1,22% | 5/6 |

Исходные прогоны — `r-20261225-202752-a55b62` и
`r-20261225-202943-b3043e`. Разница нагрузки между сериями заметна.
Изменение скорости относится к обработке отчёта на этой машине.
Длительность выполнения сценариев в браузере здесь не измерялась.

## Команды

Перед повтором выберите новые каталоги `--basetemp`. Файлы
`red354` и `red355b` фиксируют проверки до соответствующего
исправления. Команды на итоговом дереве должны пройти.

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
uv run --no-sync pytest -q tests/test_reconcile_variants.py tests/test_each_evidence.py -k 'changed_selection_keeps or retry_cannot_jump or orphan_retry_end or interrupted_retry_never' -p no:cacheprovider --basetemp="$z/pytest-red354" --tb=short *> "$z/red354.log"
uv run --no-sync pytest -q tests/test_reconcile_variants.py -k 'legacy_name or explicitly_imported' -p no:cacheprovider --basetemp="$z/pytest-red355b" --tb=short *> "$z/red355b.log"
uv run --no-sync pytest -q tests/test_reconcile_variants.py tests/test_each_evidence.py -k 'not test_real_xdist_each' -p no:cacheprovider --basetemp="$z/pytest-unit355" --tb=short *> "$z/unit355.log"
& $tv -B "$d/retry_probe.py" "$z/each286" *> "$z/retry354-b.log"
& $tv -u "$d/attempt_projection.py" "$z/scale306" *> "$z/projection355.log"
uv run --no-sync ruff format --check src tests bench scripts examples "$d/combined_cli.py" "$d/comparison_scale.py" "$d/compare_proof_cost.py" "$d/review_actions.py" "$d/each_coverage.py" "$d/each_probe.py" "$d/retry_probe.py" "$d/attempt_projection.py" "$d/loopback_cost.py" "$d/small_rules.py" "$d/scenario_filled.py" "$d/scenario_scale.py" "$d/attempt_batch.py" $p
uv run --no-sync ruff check --no-fix src tests bench scripts examples "$d/combined_cli.py" "$d/comparison_scale.py" "$d/compare_proof_cost.py" "$d/review_actions.py" "$d/each_coverage.py" "$d/each_probe.py" "$d/retry_probe.py" "$d/attempt_projection.py" "$d/loopback_cost.py" "$d/small_rules.py" "$d/scenario_filled.py" "$d/scenario_scale.py" "$d/attempt_batch.py" $p
uv run --no-sync mypy --cache-dir "$z/mypy-cache332" --show-traceback src scripts *> "$z/mypy355-final.log"
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/pytest-full355" --tb=short *> "$z/full355.log"
uv run --no-sync pytest examples -q --testence-headless -p no:cacheprovider --basetemp="$z/pytest-examples355" --tb=short *> "$z/examples355.log"
& $tv -B "$d/retry_probe.py" "$z/each286" *> "$z/retry355-final.log"
```
