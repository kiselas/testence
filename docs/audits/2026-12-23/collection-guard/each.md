# S8-286 · Пропуски на отдельных воркерах xdist

25 декабря 2026 года, Windows 11, Python 3.13.11, pytest 9.1.1.
База `407560e` ветки `codex/outcome-scopes`. Работа с локальной
синтетической страницей Chromium без обращений в NextDish. Формат
существующих планов и правила оценки UI сохраняются.

## До исправления

В [S8-285](parallel.md) обнаруживали исчезновение варианта из всего
прогона. Это достаточно для load, когда у четырёх воркеров один
список задач. В each каждую строку должен выполнить каждый воркер.
Двенадцать вариантов дают 48 отдельных результатов.

В [опыте Chromium](each.py) один и тот же план shop.save и 12 ширин
300–311 запускались на четырёх воркерах. После маскирования у всех одна
подпись. Для каждой попытки проверены один успешный клик Save и отдельное
подтверждение текста Saved по visible и a.visible. Проверяется совпадение
proof_id. Записей api.request и native.used нет. В исходном журнале
r-20261225-113550-e3103a за 12,963 с прошли все 48 попыток.

По очереди исключили в памяти события каждой попытки по её proof_id.
Проверенные файлы не изменялись. До исправления при 47 исходах из 48
сводка показывала passed во всех 48 опытах. В before286.log отказ на
сравнении detected с count. Первые 20 [тестов](../../../../tests/test_each_evidence.py)
на двух воркерах дали 15 отказов до и ноль после исправления.
В пакет также входит проверка через настоящий subprocess pytest-xdist
с восемью результатами и одной потерянной копией.

## Что изменилось

* [Плагин](../../../../src/testence/pytest_plugin.py) пишет режим распределения
  в xdist_dist события run.start. У воркеров берётся настройка, которую
  передал контроллер. В collection.end каждого воркера добавляются
  xdist_dist и число воркеров xdist_workers. Повторного чтения плана нет.
* [Чтение журнала](../../../../src/testence/evidence/reconcile.py) для each
  сравнивает наборы по отдельности. Повторная попытка остаётся частью
  своего теста. Незавершённая попытка даёт один aborted, пропущенная
  строка даёт not_run с указанием воркера. Чужой результат или лишняя
  копия не могут закрыть недостачу.
* Повтор ведомости того же воркера, смешение each с общей выборкой,
  потеря данных о числе воркеров и исчезновение целого журнала приводят
  к incomplete с ошибкой целостности. При потере всей ведомости конкретные
  строки отсутствующего воркера не восстанавливаются по догадке.
* Для load и остальных режимов с общей выборкой сохраняется максимум
  кратности строки во всех ведомостях. Без признака режима исторический
  журнал читается по прежнему правилу. Для старого each потеря одной
  копии может остаться незамеченной. Для проверки всех копий нужен новый
  запуск. Полноту исходного плана контролирует отдельная ведомость.

## Контроли

| Прогон | Секунды | Наблюдение |
| --- | ---: | --- |
| r-20261225-115930-596a8c | 78,73 | 380 passed, один skipped, 381 исход, ошибок целостности 0 |
| r-20261225-120049-3535d7 | 9,480 | each, 48 verified, обнаружено 48 пропусков из 48, ложных успехов 0 |
| r-20261225-120100-6508cc | 5,633 | load, 12 verified, обнаружено 12 пропусков из 12, ложных успехов 0 |
| r-20261225-120106-6ebac4 | 11,968 | 12 verified после повтора, 48 повреждений выявлены, 24 порядка приняты |
| r-20261225-120119-495c59 | 12,506 | 11 verified, один failed и violated на ширине 300 |
| r-20261225-120132-08cd38 | 3,316 | Замена варианта остановлена до setup |
| r-20261225-120135-7e0ccc | 3,246 | Дубликат остановлен до setup |
| r-20261225-120138-9e151b | 3,301 | Перестановка привязок остановлена до setup |
| r-20261225-120142-050ee0 | 3,985 | Один явно выбранный тест verified |
| r-20261225-120146-50b227 | 5,358 | 12 verified без повторов |
| r-20261225-120151-ae03be | 10,408 | 12 violated при снятии обработчика, выход 1 |

В each для каждого пропуска проверены конкретные worker и variant_id,
ровно один not_run и 47 passed. В четырёх отдельных копиях удалили
журнал целого воркера, ещё в четырёх только его collection.end.
Восемь раз получены incomplete и each_count. При удалении только новых
полей из полной записи все 48 исходов продолжают читаться.
Пара с обработчиком и без него отдельно подтвердила 12 привязок
drop-save в proven, квитанция live286/receipt.json.

## Стоимость построения отчёта

[Сравнение](projection_cost.py) двух версий чтения на одних и тех же
уже загруженных событиях. До измерения проверено равенство событий,
исходов, истории попыток и оценок на корректных данных. Время в мс,
12 пар с чередованием порядка. Отрицательная разность означает экономию.

| Журнал | Тестов | Событий | До | После | Медиана разности в паре | Быстрее |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| r-20261225-105848-89eeea | 3 373 | 16 867 | 226,630 | 226,896 | −5,122 | 7/12 |
| r-20261225-120049-3535d7 | 48 | 1 367 | 7,368 | 7,191 | −0,054 | 7/12 |

Устойчивого изменения времени не установлено. Таймер не включает
браузер, чтение файлов и доставку отчёта. Время each и load сравнивать
для оценки ускорения нельзя из-за разного количества выполненных тестов.

## Контроль подмены UI на одном воркере

[Отрицательный стенд](each_proof.py) использует тот же план и реальный
клик Save. На gw3 при ширинах 300 и 301 у кнопки нет обработчика.
Для этих двух копий намеренно записаны вымышленные утверждения
с outcome passed. В первой записи указан источник api, во второй ui
со сравнением одинаковых словарей. Запрос к API не отправляется.
У остальных 46 копий проверка Saved связана с браузером. Подмены
существуют только в этом локальном отрицательном стенде.

В первом запуске r-20261225-115903-59a322 за 11,147 с получили
46 passed и два отказа на проверке обязательного поля source
в момент записи. В новом запуске поле указывает строку вызова emit.
r-20261225-122452-349285 за 11,544 с дал 48 passed по исполнению,
46 verified и два unverified. Локальный evaluate_ci с исходным
планом и режимом assurance вернул код качества 10. У двух нужных
вариантов на остальных трёх воркерах сохранились подтверждения.
Отчёт proof286b/receipt.json содержит пять сообщений. По ним
невозможно отличить варианты с одинаковым обезличенным именем.

[Отдельная проба](each_coordinates.py) по проверенному журналу
находит все 48 исходов и точно указывает две записи test.end
в журнале gw3 с seq 37 и 62. Результат не меняется при обратном
порядке просмотра. В девяти пробах с дубликатами и повреждениями
ссылка на первую запись не выдаётся, ссылка на вторую сохраняется.
В вывод попадают только разрешённый воркер стенда и проверенный
номер события. Эта диагностика пока доступна для стенда отдельно.
Следующий контроль — добавить различимые указатели к ошибкам
качества, не раскрывая исходные имена и параметры.

## Регрессия и артефакты

В r-20261225-120210-ad936b прошли 3 390 тестов, 4 skipped, одно
ожидаемое предупреждение о параметре в имени синтетического теста
test_secret_outside_values.py. Время 1 350,11 с. В отчёте 3 394
результата без ошибок целостности. Все 21 тест из test_each_evidence.py
выполнены. Сверка с r-20261225-105848-89eeea сохранила все 3 373
прежних исхода, добавился 21 passed. На каждом из журналов найдены
36 замен и 17 перестановок. В r-20261225-122442-525b6d пять примеров
прошли за 7,95 с, один skipped в examples/test_target_page.py.
Mypy проверил 143 файла.

Все локальные результаты в outputs/s8155-20261221. У серий before286,
each286, load286, recovered286, persistent286, proof286 и proof286b
номер запуска лежит под runs в папке серии. У live286 отдельные
папки для каждой проверки. Выводы в одноимённых логах, дополнительно
red286.log, green286.log и coordinates286.log. Полные прогоны,
профильные проверки и примеры сохранены в runs в корне рабочей копии.

## Воспроизведение

Тяжёлые команды запускались по одной под общей блокировкой.
В новом опыте нужны свежие каталоги вывода и basetemp, а для
чтения результатов следует подставить полученные номера прогонов.
Для воспроизведения исходного пропуска запустить each.py с аргументами
`"$z/before286" each` на базе 407560e. Там ожидается отказ на detected.
Для следующего контроля диагностики достаточно повторить команду
each_coordinates.py на журнале proof286b.

```powershell
$ErrorActionPreference='Stop'
$fw='D:/Projects/testence-s873'
$z="$fw/outputs/s8155-20261221"
$tv="$fw/.venv/Scripts/python.exe"
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-23/collection-guard'
if(Test-Path "$z/base286"){throw 'used'}
git archive --format=zip -o "$z/base286.zip" 407560e:src/testence evidence/reconcile.py export/_model.py
if($LASTEXITCODE){throw 'archive'}
Expand-Archive -LiteralPath "$z/base286.zip" -DestinationPath "$z/base286"
uv run --no-sync mypy --cache-dir "$z/mypy-cache286" --show-traceback src scripts *> "$z/mypy286.log"
uv run --no-sync pytest -q --testence-headless tests/test_each_evidence.py tests/test_pytest_lifecycle.py tests/test_export.py tests/test_stability.py tests/test_variant_collection.py tests/test_reconcile_variants.py tests/test_reruns.py tests/test_run_projection.py tests/test_identity.py tests/test_inventory.py tests/test_parallel_evidence.py tests/test_timing_aggregate.py tests/test_timing_workload.py tests/test_negative_proof.py tests/test_evidence.py tests/test_evidence_durability.py tests/test_evidence_scale.py tests/test_assurance_inventory.py tests/test_settings_hardening.py --basetemp="$z/pytest-evidence286" --tb=short -p no:cacheprovider *> "$z/evidence286.log"
$prevPythonPath=$env:PYTHONPATH
$env:PYTHONPATH="$fw/src;$fw"
& $tv "$d/each.py" "$z/each286" each *> "$z/each286.log"
& $tv "$d/each.py" "$z/load286" load *> "$z/load286.log"
& $tv "$d/parallel_attempts.py" "$z/recovered286" *> "$z/recovered286.log"
& $tv "$d/parallel_attempts.py" "$z/persistent286" --persistent *> "$z/persistent286.log"
& $tv "$d/live.py" "$z/live286" *> "$z/live286.log"
$eachRun=(Get-ChildItem "$z/each286/runs" -Directory).FullName
& $tv "$d/projection_cost.py" "$z/base286" runs/r-20261225-105848-89eeea "$eachRun" --pairs 12 *> "$z/cost286.log"
$env:PYTHONPATH=$prevPythonPath
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/pytest-full286" --tb=short *> "$z/full286.log"
uv run --no-sync pytest examples -q --testence-headless -p no:cacheprovider --basetemp="$z/pytest-examples286" --tb=short *> "$z/examples286.log"
$env:PYTHONPATH="$fw/src;$fw"
& $tv "$d/each_proof.py" "$z/proof286b" *> "$z/proof286b.log"
& $tv "$d/each_coordinates.py" "$z/proof286b/runs/r-20261225-122452-349285" *> "$z/coordinates286.log"
$env:PYTHONPATH=$prevPythonPath
& $tv "$d/masked_regression.py" runs/r-20261225-105848-89eeea runs/r-20261225-120210-ad936b 21 *> "$z/masked286.log"
uv run --no-sync ruff format --check src tests bench scripts examples $d
uv run --no-sync ruff check --no-fix src tests bench scripts examples $d
uv run --no-sync pytest -q tests/test_documentation.py tests/test_reference_and_timing.py -p no:cacheprovider --basetemp="$z/pytest-doc286" --tb=short *> "$z/doc286.log"
```
