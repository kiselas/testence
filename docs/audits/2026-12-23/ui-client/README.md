# S8-272 · Клиент теста не должен создавать проверяемое состояние

23 декабря 2026 года. Testence `codex/outcome-scopes`, предыдущий код
проверки UI в `77cd40e` и `09f50b0` одинаковый. В общую регрессию
включён [S8-271](../secondary-waits/README.md). Windows 11, Python 3.13.11,
pytest 9.1.1, Chromium через Playwright 1.62. В NextDish `135437be`
использованы локальные синтетические журналы и соответствующие планы.
Работа приложения и файлы прогонов не изменялись.

## Дефект

В локальном проекте `shop` на странице `/during` у кнопки Save нет
обработчика. При проверке надписи тестовый клиент сохраняет запись,
затем страница перезагружается и показывает Saved. Независимое чтение
тоже видит запись. До правки pytest проходил, оценка попытки была
verified. Теперь pytest по-прежнему проходит, оценка unverified.
Из двух обязательных наблюдений в `shop.save` / `save` остаётся
подтверждённым `stored/a.stored`, отказ относится к `visible/a.visible`.
См. [локальную проверку](../../../../tests/test_ui_policy.py).

Перенесены части ND-LAB-11 из `7dcaf5b`, включая тесты совместного
чтения. На ветке лаборатории `4043416` сценарий CORE-134 уже защищён,
но план CORE-342 не открывается из-за поля `by` в правиле выбора.
В этой ветке сохранены выбор по значению или подписи, одновременные
заголовки, таблицы и разбор ошибок действия при отказе результата.

### Что проверяется

От step.start до step.end включаем запросы клиента даже после
наблюдения и во вложенных шагах. Весь набор одновременно собранных
свидетельств теряет силу, если в этот момент клиент теста записал данные
или метод неизвестен. Исходная хронология сохраняется для диагностики.
Проверка UI-плана также отклоняет завершение skipped, aborted, not_run.
Это контроль зарегистрированных событий `api.request`, включая методы
кроме GET, HEAD и OPTIONS. Само приложение по-прежнему может отправить
POST при клике. Незаписанный запрос другого клиента таким способом
обнаружить нельзя. Оценивать полноценный UI-сценарий нужно по его плану.

## Проверка на копиях NextDish

[audit.py](audit.py) сверяет хеши планов и исходные оценки, помещает
событие в каждую позицию внутри успешного шага, пересчитывает номера
и проверяет оценку попытки и список замечаний UI. Никаких HTTP-вызовов.
Методы POST, PUT, PATCH, DELETE, UNKNOWN. Контроль GET, HEAD, OPTIONS.

| Серия и требование | Исход | Успешные шаги | Распознанные подмены до → после | Чтения без изменений |
| --- | --- | ---: | ---: | ---: |
| 511, public-menu.ru.core-134, first и again | verified, 4 из 4 | 2 | 0 → 20 из 20 | 12 |
| 514, training-admin.ru.core-342, включая profile | violated, 26 из 30 | 24 | 0 → 240 из 240 | 144 |

В каждом изменённом варианте исключено ровно одно наблюдение.
Независимая сверка с планом и проверка попытки выявили все 260 подмен.
В исходном журнале 511 остались две ошибки CORE-117. В 514 осталось
четыре замечания. Выводы `272-main.log`, `272-lab.log`, `272-trial.log`,
`272-fixed.log` в каталоге ниже. Красный контроль ui272a дал 9 отказов,
3 успеха и 93 исключённых фильтром теста за 5,59 с. В ui272b прошли
все 178 за 37,10 с, включая таблицы и переходы. Ruff 438 файлов,
mypy 142 файла.

## Открытая граница действия

[windows.py](windows.py) отдельно проверяет промежутки от конца
предыдущего шага до начала шага результата в CORE-342. Неподвижные
границы взяты из плана. Шаг 30 выбирает профиль сразу для profile,
telegram.available и max.available. При 255 подменах затронуты 470
привязок. В S8-272 все 470 пока пропущены именно в этих промежутках.
Для 120 вариантов GET результаты сохранены. Ещё 345 вариантов записи
находятся вне этих промежутков. Они могут попадать внутрь отдельного
шага. Первоначальный подсчёт 455 ошибочно начинал отсчёт max.available
от подсказки s21. Теперь при старте проверяется ID исходного условия
max.blocked в s20. Локальный прототип S8-273 распознал все 470, включая
десять вариантов вмешательства в последний клик или сразу после него
при неуспешном telegram.result. Проверить его на свежем браузере
и всей регрессии до включения.

## Воспроизведение

Из корня Testence в PowerShell. Каталог `$z/base271` содержит пакет
77cd40e. Для исторических замеров использовать соответствующие снимки
и свободные имена для новых запусков. Ветку лаборатории не менять.

```powershell
$fw='D:/Projects/testence-s873'
$z="$fw/outputs/s8155-20261221"
$tv="$fw/.venv/Scripts/python.exe"
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$d="docs/audits/2026-12-23/ui-client"
$env:PYTHONPATH="$fw/src"
# До правок, с добавленными тестами
uv run --no-sync pytest -q tests/test_ui_together.py tests/test_ui_policy.py -k 'test_client_write_interrupts or test_complete_observations_do_not or test_save_injected' --basetemp="$z/pytest-ui272a" --tb=short -p no:cacheprovider *> "$z/ui272a.log"
foreach($mode in @("main","lab")){
 if($mode -eq 'lab'){$env:PYTHONPATH="C:/Users/kisel/.codex/worktrees/ae60/testence/src"}else{$env:PYTHONPATH="$fw/src"}
 & $tv -c "import testence;print(testence.__file__)"
 & $tv "$d/audit.py" "D:/Projects/ai_rest_gid_nd058/tests_e2e/testence" *> "$z/272-$mode.log"
 $rc=$LASTEXITCODE
 Get-Content "$z/272-$mode.log"|Where-Object {$_ -match '^\{|^\w+Error:|^  File .*audit.py' -and $_ -notmatch 'password|secret|token|key|\@|dsn|://'} |Select-Object -First 7
 if($rc){throw 'audit'}
}
# После переноса
$env:PYTHONPATH="$fw/src"
& $tv "$d/audit.py" "D:/Projects/ai_rest_gid_nd058/tests_e2e/testence" --require *> "$z/272-fixed.log"
uv run --no-sync pytest -q tests/test_ui_together.py tests/test_ui_policy.py tests/test_ui_table.py tests/test_ui_transitions.py --basetemp="$z/pytest-ui272b" --tb=short -p no:cacheprovider *> "$z/ui272b.log"
& $tv "$d/windows.py" "D:/Projects/ai_rest_gid_nd058/tests_e2e/testence" *> "$z/windows272c.log"
uv run --no-sync ruff format --check src tests bench scripts examples docs/audits/2026-12-23/secondary-waits docs/audits/2026-12-23/ui-client
uv run --no-sync ruff check --no-fix src tests bench scripts examples docs/audits/2026-12-23/secondary-waits docs/audits/2026-12-23/ui-client
uv run --no-sync mypy src scripts *> "$z/mypy272.log"
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/pytest-full272" --tb=short *> "$z/full272.log"
uv run --no-sync pytest examples -q --testence-headless -p no:cacheprovider --basetemp="$z/pytest-examples272" --tb=short *> "$z/examples272.log"
# Изолированный прототип
$env:PYTHONPATH="$z/stage273/src"
& $tv "$d/windows.py" "D:/Projects/ai_rest_gid_nd058/tests_e2e/testence" --require *> "$z/windows273c.log"
```

## Цена и регрессия

[review.py](review.py) читает журнал 476 и 95 планов по точным хешам.
В первой попытке скрипт считал за попытки и служебные события. Теперь
он берёт все 164 proof_id из test.start, проверяет по одному test.end
и допускает за их пределами только события прогона, сбора и заметки.
Двенадцать серий в каждом процессе, первые две исключены. Медианы
сверки планов / оценки всех попыток в мс по порядку запуска.

| Вариант | Сверка планов | Оценка попыток |
| --- | ---: | ---: |
| 77cd40e, первый | 46,372 | 28,800 |
| S8-272, первый | 49,898 | 29,863 |
| S8-272, второй | 48,554 | 28,969 |
| 77cd40e, второй | 49,678 | 31,128 |

Все 126 исходных сообщений, их порядок и оценки 125 verified, 39 violated
совпали. Хеш сериализованного сравнения
`7cfe86523c1fe6ba2a5441f580713c18a416c7a63974098e1508e4d7b71fe9b6`.
Разницы времени в одну сторону не видно. Исходные данные берутся из
`.local/oldspec-8d39669d` в отдельном checkout NextDish.

При отдельной проверке прототипа S8-273 (`$z/review272b-actions1.log`)
сравнение остановилось на расхождении. Остались все исходные оценки
попыток, количество замечаний выросло со 126 до 156. В 23 проверках
CORE-282 между действиями и результатами присутствуют POST прогресса
с ответами 422 (seq 2639, 2642, 2703). В шести проверках CORE-283
есть POST попыток с ответами 409 (seq 1138 и 1232). В CORE-322 visit.card
выбранные действия пересекли завершение предыдущей сессии, seq 24313.
Проверить привязку к первому действию второй сессии. Один HTTP-код
не доказывает неизменность состояния. Исходные тесты и планы не менялись.

Общий прогон S8-271 и S8-272 `runs/r-20261223-161902-57077f` за 1 116,67 с
дал 3 178 успешных тестов и четыре пропуска. Прежнее предупреждение
для test_pytest_id_escapes_are_a_known_form. Примеры
`runs/r-20261223-163740-f468b9` за 6,37 с, пять успехов и один пропуск.
[inventory.py](inventory.py) сохранил все 3 161 прежних исхода,
добавлено 21 успешное исполнение. Проверялось мультимножество пар
имя и статус. Первоначальная проверка количества уникальных ключей
ошибочно ожидала 3 161 вместо 3 138, теперь учитывает кратность.

```powershell
$d="docs/audits/2026-12-23/ui-client"
$hash=$null
foreach($version in @('base1','bound1','bound2','base2')){
 if($version -like 'base*'){$env:PYTHONPATH="$z/base271"}
 elseif($version -like 'actions*'){$env:PYTHONPATH="$z/stage273/src"}
 else{$env:PYTHONPATH="$fw/src"}
 & $tv -c "import testence;print(testence.__file__)"
 & $tv "$d/review.py" "D:/Projects/ai_rest_gid_nd058/tests_e2e/testence" *> "$z/review272c-$version.log"
 if($LASTEXITCODE){Get-Content "$z/review272c-$version.log" | Where-Object {$_ -match '^[\w.]+Error:|^  File .*review.py'} | Select-Object -First 4;throw 'review'}
 $s=Get-Content "$z/review272c-$version.log" -Raw |ConvertFrom-Json
 "$version $($s.messages) $($s.assurance) $($s.digest) $($s.review_ms) $($s.assess_ms)"
 if($hash -and $hash -ne $s.digest){throw 'changed verdict or findings'}
 $hash=$s.digest
}
Get-Date -Format o
& $tv "$d/inventory.py"
```

Следующий шаг — сверить границы действий и API для трёх указанных
сценариев. Затем повторить windows.py --require, audit.py --require и
review.py. Не исключать все ответы 409 или 422 из анализа.

В повторной сверке `review272d-actions1.log` и `review272d-bound1.log`
выделены новые сообщения и сверено полное содержимое остальных.
После выделения 6, 23 и 1 сообщения хеш всех остальных замечаний и
результатов совпал с исходным. Локальный прототип хранится отдельно
в `$z/stage273/src/testence/{assurance,ui_policy}.py` и
`$z/stage273/tests/test_ui_{policy,table,transitions}.py`. Для сохранения
прежней границы S8-272 не подключать этот каталог к обычному pytest.
Независимый красный контроль на S8-272 в `ui273a.log` за 6,36 с дал
шесть отказов, три успеха и 22 теста вне фильтра. Сломанная кнопка
и отдельная запись клиента до начала наблюдения прошли ревью ошибочно.
Финальные проверки охватили 443 файла Ruff, 142 файла mypy и 19
тестов документации и отчётов за 0,36 с.

```powershell
uv run --no-sync pytest -q "$z/stage273/tests/test_ui_policy.py" -k "test_review_rejects_an_inert_button or test_write_window_without_an_anchor" --basetemp="$z/pytest-ui273a" --tb=short -p no:cacheprovider *> "$z/ui273a.log"
$d="docs/audits/2026-12-23/ui-client"
$hash=$null
foreach($version in @('actions1','bound1')){
 if($version -like 'base*'){$env:PYTHONPATH="$z/base271"}
 elseif($version -like 'actions*'){$env:PYTHONPATH="$z/stage273/src"}
 else{$env:PYTHONPATH="$fw/src"}
 & $tv -c "import testence;print(testence.__file__)"
 & $tv "$d/review.py" "D:/Projects/ai_rest_gid_nd058/tests_e2e/testence" *> "$z/review272d-$version.log"
 if($LASTEXITCODE){Get-Content "$z/review272d-$version.log" | Where-Object {$_ -match '^[\w.]+Error:|^  File .*review.py'} | Select-Object -First 4;throw 'review'}
 $s=Get-Content "$z/review272d-$version.log" -Raw |ConvertFrom-Json
 "$version $($s.messages) $($s.assurance) $($s.digest) $($s.review_ms) $($s.assess_ms)"
 "$($s.additional)"
 $hash=$s.digest
}
Get-Date -Format o
$env:PYTHONPATH="$fw/src"
uv run --no-sync ruff format --check src tests bench scripts examples docs/audits/2026-12-23/secondary-waits docs/audits/2026-12-23/ui-client
uv run --no-sync ruff check --no-fix src tests bench scripts examples docs/audits/2026-12-23/secondary-waits docs/audits/2026-12-23/ui-client
uv run --no-sync mypy src scripts *> "$z/mypy272d.log"
uv run --no-sync ruff format --check $d
uv run --no-sync ruff check --no-fix $d
uv run --no-sync pytest -q tests/test_documentation.py tests/test_reference_and_timing.py -p no:cacheprovider --basetemp="$z/pytest-doc272d" --tb=short *> "$z/doc272d.log"
git diff --check
```
