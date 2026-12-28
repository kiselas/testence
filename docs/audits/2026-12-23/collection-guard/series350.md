# S8-345–351. Порядок проверок

26 декабря 2026 года, Windows 11, Python 3.13.11, pytest 9.1.1.
Исходная ревизия Testence `72b8e5f`, ветка `codex/outcome-scopes`.
Локальные эксперименты на синтетических данных. NextDish `135437be`
запускался вне CI/CD в отдельной рабочей копии. Тяжёлые проверки
проводились последовательно. Работали три направления.

* [Время запуска чтений и QR](../playwright-diagnostics/reader-clock.md)
  и [завершение декодера](../playwright-diagnostics/owned-decoder.md).
  Главный показатель — длительность pytest, включая подготовку.
  На шести запусках все 24 сценария сохранили исходы и все 1 063
  результата. Четыре нарушения приложения воспроизведены в каждом.
  Данные и первые шаги приведены в отчёте. Способы запуска читателя
  и декодера в поставляемый пакет не входят.
* [Проверка блокировки файла порта](../playwright-diagnostics/port-sharing.md).
  Четыре опыта на Windows, включая постоянный отказ.
* [Приёмник и перенаправления](fixture-pilot.md). Изменены фикстуры
  в `tests/test_debug_cycle.py` и `tests/test_auth.py`.

[Прямая сверка плана](each-review.md) проверена на полном наборе
из 48 копий и десяти случаях пропажи журналов. Поменялись
`src/testence/ui_policy.py`, `tests/test_ui_policy.py`,
`tests/test_each_evidence.py` и оба руководства по проверке UI.
Пример подготовки и чтения в обеих версиях справочника проверен
на открытии, двух чтениях после изменения данных и ошибке подготовки.
В обоих случаях контекст закрывается.

## Команды регрессии

Пути временных каталогов относятся к этому запуску. Для нового
прогона нужны свободные значения `--basetemp`.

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
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/pytest-full350" --tb=short *> "$z/full350.log"
uv run --no-sync pytest examples -q --testence-headless -p no:cacheprovider --basetemp="$z/pytest-examples350" --tb=short *> "$z/examples350.log"
uv run --no-sync ruff format --check src tests bench scripts examples "$d/combined_cli.py" "$d/comparison_scale.py" "$d/compare_proof_cost.py" "$d/review_actions.py" "$d/each_coverage.py" "$d/each_probe.py" "$d/loopback_cost.py" "$d/small_rules.py" "$d/scenario_filled.py" "$d/scenario_scale.py" "$d/attempt_batch.py" $p
uv run --no-sync ruff check --no-fix src tests bench scripts examples "$d/combined_cli.py" "$d/comparison_scale.py" "$d/compare_proof_cost.py" "$d/review_actions.py" "$d/each_coverage.py" "$d/each_probe.py" "$d/loopback_cost.py" "$d/small_rules.py" "$d/scenario_filled.py" "$d/scenario_scale.py" "$d/attempt_batch.py" $p
uv run --no-sync mypy --cache-dir "$z/mypy-cache332" --show-traceback src scripts *> "$z/mypy350.log"
uv run --no-sync pytest -q tests/test_documentation.py tests/test_reference_and_timing.py -p no:cacheprovider --basetemp="$z/pytest-doc350" --tb=short *> "$z/doc350.log"
```

## История прогонов

* `r-20261226-152832-46afcb` — 3 765 passed, 4 skipped, 1 failed,
  1 warning за 1 230,35 с. В ходе работы ссылки на этот отчёт
  в двух дорожных картах появились раньше файла. Первое и единственное
  падение в `test_current_documentation_has_no_broken_local_links`.
  После добавления файла 19 проверок прошли за 0,53 с.
  Примеры `r-20261226-154904-6e62fe` — 5 passed, 1 skipped за 6,36 с.
  Во время этого прогона добавлена [проверка повторов S8-351](retry-review.md).
  Результат не используем как подтверждение итоговой версии.
* `r-20261226-154911-ea859b` — 3 763 passed, 4 skipped, 5 failed,
  1 warning за 1 220,94 с. Документация прошла. В четырёх случаях
  `test_late_write_from_folded_retry_is_not_lost` (первый — during-next)
  и в `test_report_preserves_a_recorded_rerun_under_the_same_variant`
  появился дополнительный сигнал `retry_count`. Оба генератора
  синтетических данных вставляли неудачную попытку с произвольным
  идентификатором подтверждения перед успешной без счётчика повторов.
  Примеры `r-20261226-160933-d5490d` — 5 passed, 1 skipped за 6,48 с.
* Сохранили исходную подмену истории как отрицательный контроль.
  Для положительного отдельно вычисляем идентификатор подтверждения
  первой попытки, задаём один повтор на последней и проверяем,
  что ошибок целостности нет. Проверки действий и записей API сохранены
  в обоих случаях. Менялись только `tests/test_ui_interrupted_writes.py`
  и `tests/test_ui_transitions.py`. Четыре модуля прошли полностью,
  133 passed за 37,92 с. Вывод в `$z/target351.log`.

Второй полный запуск и примеры выполнены теми же командами,
что и первый, с заменой суффикса `350` на `351`.
Документация отдельно — 19 passed за 0,51 с.
Для окончательной проверки выбраны ещё два новых временных каталога.

```powershell
uv run --no-sync pytest -q tests/test_ui_interrupted_writes.py tests/test_ui_transitions.py tests/test_ui_policy.py tests/test_each_evidence.py -p no:cacheprovider --basetemp="$z/pytest-target351" --tb=short *> "$z/target351.log"
uv run --no-sync ruff format --check src tests bench scripts examples "$d/combined_cli.py" "$d/comparison_scale.py" "$d/compare_proof_cost.py" "$d/review_actions.py" "$d/each_coverage.py" "$d/each_probe.py" "$d/retry_probe.py" "$d/loopback_cost.py" "$d/small_rules.py" "$d/scenario_filled.py" "$d/scenario_scale.py" "$d/attempt_batch.py" $p
uv run --no-sync ruff check --no-fix src tests bench scripts examples "$d/combined_cli.py" "$d/comparison_scale.py" "$d/compare_proof_cost.py" "$d/review_actions.py" "$d/each_coverage.py" "$d/each_probe.py" "$d/retry_probe.py" "$d/loopback_cost.py" "$d/small_rules.py" "$d/scenario_filled.py" "$d/scenario_scale.py" "$d/attempt_batch.py" $p
uv run --no-sync mypy --cache-dir "$z/mypy-cache332" --show-traceback src scripts *> "$z/mypy351b.log"
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/pytest-full351b" --tb=short *> "$z/full351b.log"
uv run --no-sync pytest examples -q --testence-headless -p no:cacheprovider --basetemp="$z/pytest-examples351b" --tb=short *> "$z/examples351b.log"
```

## Итог

В `$z/full351b.log` и `runs/r-20261226-163015-4c89ab` за 1 266,49 с
получены 3 768 passed, 4 skipped, одно предупреждение, код 0.
Пропуски касаются двух проверок символических ссылок, повторного
использования PID и списка потомков процесса. Предупреждение в
`test_pytest_id_escapes_are_a_known_form` относится к защите
параметров в идентификаторе pytest. Примеры в `$z/examples351b.log`
и `runs/r-20261226-165122-bef3d9` за 8,04 с — 5 passed,
пропущен `test_pack_assembly_demo`, код 0. Ruff подтвердил
форматирование и проверки для 597 файлов. mypy прошёл по 149 файлам.

В обоих журналах статус `passed` и ноль ошибок целостности.
Успешные тесты самого фреймворка имеют уровень `unverified`,
пропущенные — `inconclusive`. Это подтверждает выполнение регрессии.
Приёмка приложения по UI-планам приведена отдельно в полевом отчёте.

```powershell
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
from testence.export import LoadedRun
for name in ["r-20261226-163015-4c89ab","r-20261226-165122-bef3d9"]:
 r=LoadedRun.from_directory(Path("runs")/name)
 print(name,r.run_status,len(r.integrity_errors),collections.Counter((t.status,t.assurance) for t in r.tests))
 print([t.nodeid for t in r.tests if t.status=='skipped'])
'@ | & $tv - $suite $z $p
```

Следующий контроль перед изменением подсчёта пропусков — выполнить
[серию S8-351](retry-review.md) и сопоставить результаты с коллекцией
при повторном выборе одного варианта. По скорости приоритет у
[второго модуля с ранним запуском](../../../ru/nextdish-backlog.md).
