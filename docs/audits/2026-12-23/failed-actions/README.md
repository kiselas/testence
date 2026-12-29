# S8-261 · Не терять действие при ошибке экрана

23 декабря 2026 года. Гипотеза из [S8-260](../academy/README.md).
При отказе видимого результата можно отдельно проверять действия,
если есть привязанный шаг нужного типа, цели и попытки. Сохранить
первичную причину и вердикт. Не восстанавливать отсутствующие шаги
и не обвинять приложение при недоступном браузере.

Цель — выявить все 36 подмен в сериях 512–514 через ui_plan_errors,
сохранить прежние сообщения в трёх исходных журналах. Проверить
сценарий с двумя ошибками в Chromium и разбор с несколькими планами.
Сравнить время и полный список ошибок на 164 сценариях серии 476.

## Что изменилось

В [ui_policy.py](../../../../src/testence/ui_policy.py) оставляем первой
ошибку `missing approved ui proof`. Если результат `failed` привязан
к нужной проверке, цели и попытке, дополнительно проверяем порядок
объявленных действий. Пропущенный клик теперь виден и в одиночном,
и в пакетном разборе. Ранее успешная проверка в другом варианте не может
служить исходным состоянием или определять контекст. Не меняем контракт
PlanSpec, исходный статус pytest, уровень assurance или жёсткость проверок.
Порядок обнаруживает расхождения в доверенном журнале. Он не подтверждает
причинную связь между действием и сообщением.

[Контроль](../../../../tests/test_ui_select.py) в Chromium создаёт
сценарий `time`, требование `slot`, проверки `ready`, `selected`,
`later`. Отдельный файл не выполняет последний выбор вечернего времени.
Значение остаётся дневным. Для этого синтетического отказа установлен
срок 500 мс. Требуем обе ошибки для `later`, код выхода теста 1 и
ошибку качества. Вариант с реальным действием и неверным результатом
должен сообщить только об отсутствии подтверждённого результата.
При отсутствии шага, ошибке предыдущего экрана или чужом окне нельзя
достоверно определить, что действие пропущено.

## Сравнение на NextDish

Windows 11, Python 3.13.11, Playwright 1.62, pytest 9.1.1. Testence от
`3c5b11d`, NextDish `f38c06cc`, синтетические журналы из отдельной копии
`D:/Projects/ai_rest_gid_nd058/tests_e2e/testence`. [Скрипт](review.py)
сравнивает текущий код со снимком `ui_policy.py` родителя через git show.
Архивный [замер S8-260](../academy/README.md) воспроизводить на родителе.

В `training-admin.ru.core-342` изменяли только копии событий.
Для трёх кликов и одного выбора по имени поочерёдно подменяли факт вызова,
контекст и источник операции. Измеряем появление отдельного сообщения
о действии. Исходный отказ Telegram сохраняется.

| Журнал | Первичных сообщений | Обнаружено раньше | Теперь |
|---|---:|---:|---:|
| nd058-512 | 4 | 9/12 | 12/12 |
| nd058-513, контроль | 5 | 9/12 | 12/12 |
| nd058-514 | 4 | 9/12 | 12/12 |

В `review261a.log` исходный код воспроизвёл пропуск. В `review261b.log`
все 36 подмен обнаружены, но для CORE-285 появилось лишнее сообщение.
При ошибке `position.empty` нельзя использовать её как начало интервала
для `final.two`. В `review261c.log` эта ошибка устранена. После уточнения
сравнения попыток провели ещё три серии. Для `nd058-476` на 164 сценариях
и 95 планах версии `8d39669d` все 126 сообщений совпали в каждом проходе.

| Журнал | Медиана до, мс | После, мс |
|---|---:|---:|
| review261d.log | 50,877 | 49,960 |
| review261e.log | 53,112 | 53,931 |
| review261f.log | 55,556 | 54,434 |

В каждом процессе две пары прогрева и 16 измеренных пар с чередованием
порядка. Измеряли только `ui_plan_errors_batch` на уже загруженных данных,
при фоновой нагрузке. Устойчивого изменения времени не видно.

## Воспроизведение

В PowerShell из каталога набора NextDish нужны прежние журналы в `runs`
и архив планов в `.local/oldspec-8d39669d`, как в [S8-257](../loyalty-devices/README.md).

```powershell
$fw='D:/Projects/testence-s873'
$tv="$fw/.venv/Scripts/python.exe"
$z="$fw/outputs/s8155-20261221"
$env:PYTHONUTF8='1'
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$env:TESTENCE_DEBUG_PORT='0'
$env:PYTHONPATH="$fw/src"
foreach($suffix in 'd','e','f'){
 uv run --no-project --python $tv python "$fw/docs/audits/2026-12-23/failed-actions/review.py" *> "$z/review261$suffix.log"
 if($LASTEXITCODE){throw 'review'}
}
```

В каталоге Testence в свежем процессе с теми же путями. Отдельно проверили
сохранённый положительный контроль S8-259 и перенос обеих границ.

```powershell
$env:PYTHONPATH="$fw/src"
@'
import sys, runpy
from pathlib import Path
import tempfile
ns=runpy.run_path("tests/test_ui_select.py")
p=Path(sys.argv[1])
r=p/"runs"/"r-20261223-124936-d1e9f6"
s=(p/"plan.json",{"run_dir":str(r)})
ns["test_real_dispatch_and_failed_result_do_not_imply_action_omission"](s)
for anchor in ("ready","selected"):
 ns["test_a_successful_result_cannot_use_another_variants_boundary"](s,anchor)
print("existing ledger passed action and both boundary controls")
'@|&$tv - "$z/pytest-full259/select-policy0"
```

Тяжёлые проверки выполняем последовательно. Использовать новые имена
временных каталогов и журналов при повторе.

```powershell
uv run --no-sync ruff format --check src tests bench scripts examples
uv run --no-sync ruff check src tests bench scripts examples
uv run --no-sync mypy src scripts *> "$z/mypy261.log"
$base="$z/pytest-select261a"
uv run --no-sync pytest -q tests/test_ui_select.py tests/test_ui_contexts.py tests/test_ui_policy.py tests/test_dsl_vocabulary.py tests/test_failure_diagnostics.py --basetemp=$base --tb=short -p no:cacheprovider *> "$z/select261a.log"
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/pytest-full261" --tb=short *> "$z/full261.log"
uv run --no-sync pytest examples -q --testence-headless -p no:cacheprovider --basetemp="$z/pytest-examples261" --tb=short *> "$z/examples261.log"
$d='docs/audits/2026-12-23/failed-actions'
uv run --no-sync ruff format --check $d
uv run --no-sync ruff check --no-fix $d
uv run --no-sync pytest -q tests/test_documentation.py tests/test_reference_and_timing.py -p no:cacheprovider --basetemp="$z/pytest-doc261" --tb=short *> "$z/doc261.log"
```

## Итог общей регрессии S8-261 и S8-262

Обе правки присутствовали до запуска проверок. Ruff прошёл на 427 файлах,
mypy на 139. Документация — 19 за 0,49 с. Пять целевых модулей — 156
за 77,86 с, запуск `r-20261223-134130-844c13`. В
`$z/pytest-select261a/select-policy0/runs` успешное исходное состояние
`r-20261223-134131-c824cb`, намеренный отказ `later` в
`r-20261223-134134-92036d`, повторный положительный контроль
`r-20261223-134138-b66f3e`.

Полный прогон `runs/r-20261223-134249-3817f5` — 2 954 успешно, 4 пропуска
и одно предупреждение pytest в `test_pytest_id_escapes_are_a_known_form`,
1 586,77 с под нагрузкой. Примеры `runs/r-20261223-140917-da1a72` —
5 успешно, один пропуск за 8,25 с. Все тяжёлые серии последовательные.
Внешний допуск не проверяли. Следующая проверка порядка — действия
фильтра на трёх последовательных чтениях таблицы CORE-336.
