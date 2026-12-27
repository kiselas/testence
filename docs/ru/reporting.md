# Отчётность: экспортёры поверх журнала

Testence создаёт один authoritative artifact на запуск —
`runs/<run-id>/run.jsonl` ([схема `testence/2`](evidence-schema.md)). Всё, что читают
люди или платформы, рендерится **из него**: [HTML-отчёт](adr/0005-html-report.md),
`metrics.json` и описанные здесь форматы.

Фреймворк нигде не импортирует reporting library, а тесты не вызывают reporting API.
Capture является ambient: шаги уже несут intent, записываемый DSL, поэтому call site
не может забыть об отчёте и не возникает второй версии событий. Обоснование,
альтернативы и tripwires находятся в [ADR-0013](adr/0013-reporting-as-export.md).

## Как сравнить варианты и проверки одной командой

Если оба прогона содержат привязанные проверки, выполните
`testence inspect runs/after --compare-all runs/before --json`.
Команда читает каждый файл журнала один раз на прогон. Разделы
`variants` и `assertions` совпадают с отдельными отчётами ниже.
В отчёт попадают идентификаторы проверок. Ожидаемые и фактические
значения остаются в журналах.

- Код 0 означает отсутствие изменений в отчётах. В обоих прогонах
  могут остаться одни и те же падения.
- Код 1 означает `changed=true`. Посмотрите оба раздела. Поводом для
  разбора может стать новый успешный тест, исправление или изменение
  одной проверки внутри по-прежнему падающего теста.
- Код 2 означает отказ хотя бы одного сравнения. Частичного результата
  нет. Например, повторы варианта в xdist с `--dist=each` можно сверить
  по воркерам через `--compare-variants`. Для привязанных проверок
  такие повторы неоднозначны.

За один вызов укажите один из трёх режимов. Ни один из них не подтверждает
успешность прогона или одинаковую нагрузку при замерах скорости.

## Как найти пропавшие варианты pytest

Выполните `testence inspect runs/after --compare-variants runs/before --json`.
Команда работает и для тестов без плана. Исходный прогон — **before**.
Даже при `preserved=true` проверьте `current_outcomes`. Прежние падения
и пропуски могут сохраниться.

- Код 0 означает, что все прежние варианты сохранили статус, а все новые
  прошли. Код 1 требует разбора, если исчез вариант, изменился статус
  (включая исправление) или новый тест не прошёл.
- Код 2 означает отказ от сравнения. Нужны полные журналы pytest текущего
  формата с одной попыткой в одном настроенном проекте, без внесения
  контрольного дефекта, отсева тестов,
  пропущенных при сборке модулей или ненайденных пунктов плана.
  Выборки у всех воркеров должны совпадать. По неполному журналу нельзя
  заключить, какие варианты удалили.
- Сопоставляются сценарий, вариант и полный записанный `nodeid`.
  При распределении нагрузки тест может сменить воркер. В режиме
  `--dist=each` воркер входит в ключ. Оба прогона должны использовать этот режим,
  если он включён хотя бы в одном.

Для каждой строки найдите `test.end` по `event_id` в соответствующем
прогоне. Например, `gw3:37` указывает на событие 37 в `run-gw3.jsonl`.
Строка `variant_id_changed` объясняет одно удаление и одно добавление,
уже включённые в итоги. Связать их можно лишь по уникальному открытому
имени внутри сценария с учётом режима воркеров. При неоднозначности
останутся две строки. Если журнал полностью скрывает различия между
двумя вариантами, восстановить их по записи невозможно.

Эта диагностика не подтверждает полноту проверок или равенство нагрузки.
Для привязанных проверок используйте `--compare` или `--compare-all`. В
[примере из 24 тестов](../audits/2026-12-23/collection-guard/variant-comparison.md)
изменились два результата проверок при тех же статусах всех тестов.

## Сравнение проверок

Если число падений совпадает, выполните
`testence inspect runs/after --compare runs/before --json`.
За исходный прогон берётся **before**. По номерам событий в `first_failure`
найдите в каждом журнале первую упавшую проверку. Если она упала раньше,
часть последующих проверок могла не выполниться.

Даже при прежних статусах посмотрите причины изменений в `--compare`
или разделе `assertions` команды `--compare-all`.

* `ui_actions_changed` у варианта означает изменение последовательности
  или свойств записанных операций click, click_with, fill и select.
* `ui_check_changed` у проверки указывает на смену метода, движка
  или связи между контекстами браузера.
* `ui_action_position_changed` означает, что проверка сдвинулась
  относительно действий. Например, итог стали проверять до нажатия.

Сверьте различия с [утверждённым UI-планом](ui-quality.md).
Если действие отсутствовало в обоих запусках, сравнение этого не покажет.
Введённый текст, выбранное значение и модификаторы click_with по этим
сигналам установить нельзя. Динамические цели могут дать расхождение.

Для изменившегося варианта поле `failed_steps` показывает ID первого
и последнего события `step.end` с ошибкой в каждой попытке, если они
есть. Например, до проверки очистки мог не запуститься браузер, а после
проверок интерфейса мог сорваться отзыв приглашения. Откройте события
в соответствующих журналах. Указатели показывают только порядок.
Названия шагов, цели и текст ошибок остаются в журнале. Изменение
номеров событий само по себе не влияет на результат сравнения.

Сводка учитывает все выполненные обязательные проверки, включая упавшие.
Внутри одного сценария и варианта `lost_required` и `restored_required`
показывают потерю и восстановление проверки с теми же ID требования и
проверки, обязательной в обоих запусках. Пропуск в обоих запусках не даёт
разницы. Отдельно видны добавление и удаление вариантов, изменения состава,
обязательности, источников, контрольных сумм и результатов проверок.
`expected_changed` сравнивает записанные после маскирования ожидания JSON
у проверок, выполненных в обоих прогонах. На ожидания могут влиять тестовые
данные. Значения ожиданий и фактические данные в отчёт не попадают.
Нулевые счётчики опускаются.

Нужны два полных прогона одного проекта с привязкой к плану и одной
попыткой на вариант. Допустимы успешные варианты с `verified` и упавшие
с `violated`. При повреждении журналов, искусственной поломке, исключении
тестов из запуска, неоднозначной или неполной попытке команда возвращает 2.
Код 0 означает, что сравнение выполнено, даже если проверки исчезли.
Сохраните контроль по согласованному плану UI и проверку assurance.

## Стабильность между запусками

`testence metrics runs/r-a runs/r-b -o metrics.json` добавляет раздел
`stability` со схемой `testence/stability/1`. Начните с `stability.ordinary`.
Если из десяти сопоставимых кейсов один менял результат первой попытки,
получится `{"compared": 10, "different": 1, "rate": 0.1}`.
При отсутствии подходящих пар `rate` равен `null`. Ноль означает, что
сравнение состоялось и расхождений нет. Два одинаковых падения тоже дают
ноль. Успешность и доказательство утверждений проверяйте отдельно.

### Как обозначить условия

Для новых запусков настройте чтение версии цели в начале и конце прогона.
Пример для стенда, который явно сообщает сборку, версию данных и тип опыта.

```json
{
  "target_info": {
    "path": "/api/info",
    "fields": {
      "build": "/revision",
      "dataset": "/fixtures/version",
      "stability_kind": "/experiment/kind"
    }
  }
}
```

Для сохранённых журналов можно передать собственный `series.json`. Ключи
`runs` — точные ID из журнала. Тип `ordinary` обозначает обычную сборку,
`defect` — намеренный дефект с именем контроля, `restored` — восстановленную
цель. Используйте публичные идентификаторы версий, исключите значения
переменных окружения, содержимое данных и адреса стендов.

```json
{
  "schema": "testence/series/1",
  "runs": {
    "r-a": {"kind": "ordinary", "build": "rev-a", "dataset": "seed-4", "page_reuse": "test"},
    "r-b": {"kind": "ordinary", "build": "rev-a", "dataset": "seed-4", "page_reuse": "test"},
    "r-c": {"kind": "defect", "control": "drop-save", "build": "rev-a", "dataset": "seed-4", "page_reuse": "test"}
  }
}
```

```bash
testence metrics runs/r-a runs/r-b runs/r-c --series-manifest series.json -o metrics.json
```

Манифест дополняет отсутствующие метки. Если есть `target.info`, сборку
определяет полная пара чтений. При смене сборки, ошибке чтения, конфликте
меток или неполном журнале прогон останется в отчёте без участия в расчёте.
Записанный `run.start.control` всегда обозначает дефект. Для старого
журнала без режима страницы укажите реальное значение `page_reuse` —
`test` или `module`. Отсутствие ID проекта, варианта или хешей теста,
плана и политики манифест не компенсирует.

### Как читать отчёт

- `series` разделяет окружения, число воркеров, профили, каналы браузера,
  режимы изоляции, сборки, версии данных и виды контроля. Для сравнения
  нужны минимум два завершённых наблюдения одного кейса и варианта
  с теми же ревизиями. В `ordinary` суммируются числители и знаменатели
  обычных серий. Один кейс в двух версиях может учитываться дважды.
- `changes` показывает кейсы с разными первыми исходами и соответствующие
  ID запусков. `single_observations` считает одиночные наблюдения.
  Причину расхождения устанавливают при разборе доказательств.
- В `runs` итоговые статусы находятся в `execution`, первые — в
  `first_attempts`. Отдельно видны повторы, успехи после повтора,
  технические ошибки, отсутствующие кейсы относительно состава серии и
  причины исключения. В `excluded_runs` один запуск может иметь несколько причин.
- Один вызов обрабатывает один источник. В `duplicate_run_ids` видны
  повторные входы. Противоречивые данные одного ID исключаются.
  Дубли ключей JSON и неизвестные ID в манифесте дают код 2.
- Старые `interaction_flake_rate` и `flaky_tests` сохранены. Они учитывают
  различия статусов при одном коде теста и прохождение после повтора,
  даже если изменились сборка или условия. Для новых сравнений используйте
  `stability`.

## Экспорт запуска

```bash
testence export --list
testence export runs/r-20260827-083736-29ae2f --to allure
testence export runs/r-20260827-083736-29ae2f --to ctrf -o build/ctrf
```

Без `-o` результат записывается в `<run-dir>/<name>-results`.

Чтобы выгрузить завершённый прогон в несколько форматов, повторите `--to`.
Добавьте `--html`, если нужен и автономный отчёт команды `testence report`.

```bash
testence export runs/r-local --to allure --to ctrf --to junit --html -o build/reports
```

При нескольких форматах или с флагом `--html` параметр `-o` задаёт общий
каталог. В примере в `build/reports` появятся `allure-results/`, `ctrf-results/`,
`junit-results/` и `report.html`. Без `-o` они появятся в каталоге прогона.
Для одного экспортёра без HTML параметр `-o` по-прежнему указывает точный
каталог результата. Для одного HTML используйте `testence report`.

В Python вызов `testence.export.export_many(run_dir, ["allure", "junit"], out_dir, html=True)`
возвращает список путей к файлам. Чтение и маскирование журнала выполняются
один раз. Экспортёры получают отдельные модели и работают по очереди.
Вложения читаются по запросу, поэтому до завершения экспорта исходные файлы
оставьте без изменений. Следующий вызов заново прочитает журнал. Имена
форматов должны быть уникальны без учёта регистра. Неизвестный формат
останавливает команду до записи. При ошибке записи часть файлов может
остаться на диске. При смене политики вложений выберите новый каталог,
так как экспорт сохраняет старые файлы.

Экспорт повторно применяет политику маскировки прогона к каждому событию и текстовому
вложению ([настройки](configuration.md#маскировка-секретов-и-маски-скриншотов)), поэтому
прогон, записанный до появления правила, не уходит наружу в открытом виде. Сам каталог
прогона не переписывается. `--attachments` выбирает, какие файлы pack попадут в экспорт:
`full` (по умолчанию, замаскированные), `minimal` (без `network.jsonl`, `aria.txt` и
скриншота), `none` или `raw`: `full` плюс незамаскированные trace, видео и бинарные
вложения. В trace есть введённый пароль, заголовки и тела, поэтому ни экспорт по
умолчанию, ни потоковая выгрузка в Allure его не отправляют; просите `raw` там, где
эти данные могут покинуть машину.

| Exporter | Что пишет | Что переносит |
|---|---|---|
| `allure` | `<n>-result.json` на attempt, fixture containers, attachments, `environment.properties`, `categories.json` | идентичности, совместимые с allure-pytest, метаданные `@allure.*` и маркера, дерево сьютов, читаемые замаскированные параметры, статус failed/broken с полным трейсом, owner/risk/requirement/issue links, steps и redacted evidence |
| `ctrf` | `ctrf-report.json` и `attachments/` | штатные поля CTRF: шаги, путь сьюта, labels (идентичность, метки Allure, ID кейсов), параметры, трейс, вложения, start/stop; идентичность и assurance Testence — в `extra` |
| `junit` | `junit.xml` и `attachments/` | сьют на каждый файл, `<failure>`/`<error>`/`<skipped>` так же, как Allure делит failed и broken, свойства идентичности `testence.*` и ID кейсов, intent шагов и строки `[[ATTACHMENT\|path]]` в `<system-out>` ([ADR-0028](adr/0028-junit-exporter.md)) |

`pytest --junitxml=…` остаётся самым простым выбором, если задаче нужен только
результат. `--to junit` добавляет то, чего в том файле нет: идентичность, ID кейсов,
шаги и evidence. Его XML — диалект pytest по умолчанию (`junit_family=xunit1`).

### ID кейсов в системах управления тестированием

Укажите кейс, который реализует тест, в тех системах, куда отчитывается команда; ID
переносятся во все экспорты:

```python
@pytest.mark.testence(tms={"testrail": "C1042", "xray": "SHOP-12"})
def test_checkout_charges_the_card_once(ex): ...
```

| Ключ системы | Свойство JUnit | Ещё |
|---|---|---|
| `testrail` (`C123` или `123`, один или несколько) | `test_id` — сопоставление по свойству в `trcli`; а также `testrail_result_step` на каждый шаг-лист и `testrail_attachment` на каждый файл evidence | метка Allure, CTRF `labels["tms.testrail"]` |
| `xray` (один ключ Test, `PROJ-12`) | `test_key` и `requirements` из PlanSpec | метка Allure, CTRF `labels["tms.xray"]` |
| любое другое имя строчными буквами | `tms.<system>` | метка Allure, CTRF `labels["tms.<system>"]` |

Имена свойств взяты из документации JUnit для `trcli` и Xray. `test_id` в `trcli` — это
кейс TestRail, а в Xray — числовой ID задачи, поэтому указывайте только те системы, для
которых предназначен отчёт.

### Ручные кейсы в файлах Markdown

Команда, которая держит кейсы в Markdown (форматы, которые читает `testence plan
skeleton`: таблица или разделы `### N. название`), помечает тест кейсами, которые он
автоматизирует, и называет файлы в `testence.json`:

```python
@pytest.mark.testence(tms={"cases": ["SHOP-12/3", "SHOP-12/4"]})
def test_checkout_charges_once(ex): ...
```

```json
{"cases": {"paths": ["cases/*.md", "../qa/cases/*.md"], "key": "^[A-Z][A-Z0-9]*-[0-9]+"}}
```

id кейса — `<ключ>/<номер>`: `key` ищется в начале имени файла (`SHOP-12-checkout.md` даёт
`SHOP-12`), а файл, чьё имя не подошло, берёт имя без расширения. `testence cases`
перечисляет каждый кейс с его тестами и итогом:

```bash
testence cases --project .                                  # по сбору, ничего не запускается
testence cases --project . --run runs/r-local --markdown    # итоги прогона, таблица на файл
testence cases --project . --json -- tests_e2e/checkout     # что выбирает сбор
```

По каждому файлу видно, сколько кейсов автоматизировано; у кейса с несколькими тестами —
худший итог, у кейса без теста — `not_automated`. Строка `- Priority: High` (или
`- Приоритет: High`) под заголовком кейса читается как его приоритет, строка
`- Removed by: ...` (`- Удалён по: ...`) выводит кейс из подсчёта. Markdown начинается со
сборки цели прогона ([настройка](configuration.md#сборка-цели)). Маркер с кейсом, которого
нет ни в одном файле, перечисляется, и команда выходит с кодом 3: id, который никуда не
ведёт, — устаревшая ссылка. id едут в каждом экспорте как `tms.cases`.

### Собственные вложения

Полезная нагрузка, которую построил тест, выдержка из лога сервера или картинка едут
вместе с evidence теста и попадают в каждый экспорт (Allure, CTRF, JUnit):

```python
ex.attach("request.json", json.dumps(payload))            # text or bytes
ex.attach("server.log", Path("logs/app.log"))             # or a file
ex.attach("diagram", png_bytes, media_type="image/png")
allure.attach(body, name="response", attachment_type=allure.attachment_type.JSON)
```

`allure.attach` и `allure.attach.file` тоже слышны, с allure-pytest и без него. Текст
маскируется как всё evidence, включая секреты, узнанные во время запуска. Бинарный файл
замаскировать нельзя: он хранится как есть (`redaction: none` в ledger), и только
`--attachments raw` его отправляет; `minimal` отправляет текст, `none` — ничего.
Одно вложение ограничено 8 МиБ.

### Повторы и нестабильные тесты

`pytest --testence-reruns 2` (или `TESTENCE_RERUNS=2`, не больше 5) повторяет упавший тест
до двух раз. Повторяется весь тест — setup, call и teardown, фикстуры с упавшей
настройкой создаются заново, метод теста получает новый экземпляр класса, — но никогда не
отдельное действие внутри теста. Ожидаемое падение (`xfail`) не повторяется, а `-x`
останавливается на первом итоговом падении. Каждая попытка записывается отдельной
попыткой: новые `attempt_id` и `proof_id`, свои шаги и, если она упала, свой evidence
pack; терминал показывает повторённую попытку как `R` и считает `reruns`. Набор, уже
использующий pytest-rerunfailures, записывается так же, но Testence от него не зависит.
Повторённая попытка заканчивается с `rerun: true`, итоговая несёт `retries`, а
если она прошла после падения, ещё и `flaky: true`.

Результат теста — его итоговая попытка, как и в коде выхода pytest. `testence inspect`
считает тесты, а не попытки, и перечисляет нестабильные; `run.end` считает `reruns`
отдельно от результатов. В Allure уходит по результату на каждую попытку с одним
`historyId`, и прежние попытки видны как retries. CTRF использует свои поля `retries`,
`flaky` и `retryAttempts`. В JUnit нет элемента для повторённой попытки, поэтому у
testcase есть свойства `testence.retries`, `testence.flaky` и по одному `testence.rerun`
на каждую прежнюю попытку. `testence ci evaluate --flaky fail` делает прохождение после
повтора ошибкой качества; по умолчанию `warn` перечисляет такие тесты в receipt.

Фикстуры модуля, класса и сессии между попытками не пересоздаются: следующий тест для
них — это повтор. Рядом с другими плагинами:

- Если pytest-rerunfailures получил ещё и `--reruns`, решает `--testence-reruns`, а
  опции пакета (`--reruns-delay`, `--only-rerun`) не действуют; используйте что-то одно.
- Метод `thread` у pytest-timeout, единственный на Windows, при таймауте завершает весь
  процесс: повтора нет, и у запуска нет `run.end`. Предпочитайте таймаут проверки
  (`timeout_ms`) или `--timeout-method=signal`, где он есть.
- Собственный `--junitxml` pytest не знает о повторённой попытке и пишет её как
  прошедший testcase; для отчёта о попытках используйте `testence export --to junit`.

## Загрузка результатов в Allure TestOps

Два способа передать результаты в TestOps; оба пишут стандартный каталог *Allure results*:

- **Потоково** (рекомендуется): `--testence-allure-results DIR` (или
  `TESTENCE_ALLURE_RESULTS`) пишет каждый результат сразу после окончания теста. Тогда
  `allurectl watch` показывает, как заполняется запуск, а job, убитый на середине,
  сохраняет готовые результаты. Файлы появляются атомарно, вложения — раньше
  ссылающегося на них результата, а байты совпадают с `testence export --to allure`
  после прогона.
- **После прогона**: `testence export <run> --to allure`, затем `allurectl upload`.

Код завершения pytest нужно сохранять явно: успешная загрузка не должна делать
упавший прогон зелёным. Задайте прогону явный id, чтобы параллельные job не подобрали
чужой каталог. Если job запущен из TestOps, сначала получите его test plan:

```yaml
run_tests:
  script:
    - |
      export TESTENCE_RUN_ID="r-${CI_PIPELINE_ID}-${CI_JOB_ID}"
      RUN="runs/${TESTENCE_RUN_ID}"
      export ALLURE_TESTPLAN_PATH="$PWD/testplan.json"
      if [ -n "${ALLURE_JOB_RUN_ID:-}" ]; then
        allurectl job-run plan --output-file "$ALLURE_TESTPLAN_PATH"
      else
        unset ALLURE_TESTPLAN_PATH
      fi
      set +e
      allurectl watch --results "$RUN/allure-results" -- \
        pytest tests_e2e/ -q --testence-allure-results "$RUN/allure-results"
      TEST_EXIT=$?
      set -e
      exit "$TEST_EXIT"
  artifacts:
    when: always
    paths: [runs/]
```

Сверьте имена флагов со своей версией `allurectl` (`allurectl watch --help`). Вариант
после прогона заменяет строку с `watch` на `pytest tests_e2e/ -q`, затем
`testence export "$RUN" --to allure` и `allurectl upload "$RUN/allure-results"`.

Для повторяемой загрузки с машинной квитанцией все идентичности задаются явно. Опции
`delivery run` идут перед каталогом прогона, потому что оставшиеся аргументы — команда
загрузчика:

```bash
testence delivery run \
  --run-id "$TESTENCE_RUN_ID" --project-id "$TESTENCE_PROJECT_ID" \
  --launch-id "$ALLURE_LAUNCH_ID" --job-run-id "$ALLURE_JOB_RUN_ID" \
  --artifact-dir "$RUN/allure-results" --receipt "$RUN/delivery-receipt.json" \
  --retries 2 --timeout 60 "$RUN" -- allurectl upload "$RUN/allure-results"

testence ci evaluate "$RUN" --run-id "$TESTENCE_RUN_ID" \
  --test-exit "$TEST_EXIT" --quality-mode assurance \
  --delivery-receipt "$RUN/delivery-receipt.json" \
  --ctrf "$RUN/ctrf-results/ctrf-report.json" --junit "$RUN/junit.xml" \
  -o "$RUN/ci-receipt.json"
exit $?
```

Квитанция доставки идемпотентна для run/project/launch/job-run и точного digest
артефакта. Успешная квитанция переиспользуется; таймауты и ненулевой код загрузчика
повторяются в пределах заданного лимита. `ci evaluate` записывает коды тестов, качества
и доставки отдельно и возвращает первый провал, поэтому успешная загрузка не скрывает
упавший или неполный прогон.

### Перенос набора с allure-pytest

По умолчанию (`export.allure.naming: allure-pytest`) результаты попадают на те же
идентичности, что создаёт allure-pytest: `fullName` — `package.module[.Class]#test` без
параметров, `testCaseId`/`historyId` считаются по формулам allure-pytest. Существующие
тест-кейсы TestOps, их история и связи ручных кейсов с автотестами сохраняются.
`@allure.feature`, `story`, `severity`, `id`, `label`, `link`, `issue`, `testcase`,
`title` и `description` читаются из создаваемых ими меток — с allure-pytest или без
него: если пакет `allure` установлен без allure-pytest, Testence сам заставляет
декораторы создавать эти метки. Вызовы `allure.dynamic.title`, `description`, `link` и
вызовы меток (`feature`, `severity`, `tag`...) во время теста попадают в результат этой
попытки, как у allure-pytest; `allure.dynamic.parameter` не попадает, параметры берутся
из pytest. `allure.step` и `allure.attach` не переносятся: шаги
результата Allure — это шаги Testence, а вложения — evidence. Каждый вызов
`testence_api` или `api` актора — отдельный шаг, `POST /api/v1/widgets → 201`, внутри
открытого в этот момент шага, с вложениями `request.json` и `response.json`: что
отправил и что получил упавший засев, после redaction и без заголовков. Вызов без
ответа — упавший шаг; HTTP-статус ошибки — это ответ, и шаг остаётся passed.
Оракул, который опрашивает API, показывает первое и последнее чтение:
`GET /api/v1/widgets/42 → 200 (last of 18 reads)`. Тест, привязанный к кейсу
PlanSpec, сохраняет идентичность
Testence: она переживает переименование. `export.allure.naming: nodeid` возвращает
идентичности, которые экспортировал Testence 0.1.0a1.

```json
{"export": {"allure": {"naming": "allure-pytest", "parameters": "values"}}}
```

Описать тест для отчётов без PlanSpec:

```python
@pytest.mark.testence(
    allure_id=1042,
    title="Оплата сохранённой картой списывает деньги один раз",
    severity="critical",
    labels={"feature": "Корзина", "story": ["Оплата картой"]},
    links=["https://docs.example.test/pay", {"url": "https://jira.example.test/PAY-7", "type": "issue"}],
)
def test_pay_with_saved_card(ex): ...
```

Если один `allure_id` стоит на двух разных тестах, выдаётся предупреждение: их
результаты делили бы один кейс TestOps. Предупреждение выдаётся и при запуске
allure-pytest с `--alluredir` рядом с загрузкой Testence: результаты задвоятся.

### Что показывает карточка

- **Статус.** Расхождение ассерта или оракула — `failed`; проблема браузера, сети или
  таймаута, неокончательный оракул и ошибка в коде самого теста — `broken`.
  `categories.json` группирует их так же.
- **Трейс.** Полный отчёт pytest о падении, ограниченный и замаскированный, а не только
  первая строка.
- **Имя и описание.** Явный заголовок (`@allure.title` или маркер), затем заголовок
  сценария PlanSpec, затем имя pytest. Явное описание, затем claims PlanSpec с
  формулировками, затем docstring.
- **Дерево.** `parentSuite`/`suite`/`subSuite`, `package`, `testClass`, `testMethod` и
  `titlePath` — как у allure-pytest.
- **Теги.** Пользовательские маркеры без аргументов, как у allure-pytest; `parametrize`,
  `usefixtures`, `skip`, `xfail` и собственные метки Testence тегами не становятся.
- **Параметры.** Читаемые замаскированные значения; параметр с именем секрета помечен
  `masked`. `export.allure.parameters: digest` возвращает значения только в виде digest.
  pytest вставляет значения параметров в id теста, который виден в каждом отчёте:
  Testence предупреждает, если значение параметра с именем секрета попало в id, —
  задайте такому `parametrize` аргумент `ids=`.
- **Вложения.** Замаскированный evidence pack падения, скриншот ещё и на упавшем шаге,
  а с `evidence.screenshots: always` — страница прошедшего теста.
- **Фикстуры, повторы и метаданные плана.** Setup и teardown становятся элементами
  container; каждый повтор — отдельный результат в одной истории; owner, risk,
  requirements и issues из PlanSpec становятся метками и ссылками `tms`/`issue`.

### Выбор тестов по плану TestOps

`ALLURE_TESTPLAN_PATH` (формат `1.0`) применяется при сборе тестов. Запись выбирает по
`id` (все варианты с этим `allure_id`, поэтому перезапуск параметризованного кейса
запускает все его варианты) или по `selector`: `fullName` в стиле allure-pytest (все
варианты), точный nodeid pytest (один вариант) или `testence://<project>/<case>/<variant>`.
Перекрывающиеся и повторяющиеся записи выбирают тест один раз; неизвестные поля
игнорируются с предупреждением.

Запись, не совпавшая ни с одним собранным тестом (кейс переименован или удалён после
сборки плана), попадает в отчёт, а остальной план выполняется: предупреждение pytest,
событие ledger `testplan.unresolved`, `testence.testplan_unresolved` в
`environment.properties`, сводка CTRF и квитанция CI. Пайплайны, которым нужно падать,
передают `--testence-testplan-unresolved=fail` (или
`TESTENCE_TESTPLAN_UNRESOLVED=fail`), а `testence ci evaluate --testplan-unresolved fail`
превращает такие записи в провал качества. План, в котором не нашлось ни одного теста,
всегда падает до выполнения. Намеренно пустой план требует
`--testence-empty-testplan=noop`.

allure-pytest, пока он загружен, сам применяет тот же план и понимает только `id` и
свой `fullName`: запись с nodeid или `testence://` у него не выбирает ничего, а
испорченный файл плана останавливает его внутренней ошибкой. Для таких запусков
отключите его: `-p no:allure_pytest`; декораторы продолжают работать (см. выше).

Проверка T15 использует закреплённый Allure Report 3.14.3:

```bash
testence export <run-dir> --to allure -o allure-results
npx --yes allure@3.14.3 awesome allure-results -o allure-report --single-file
```

## Собственный exporter

Exporter — модуль с двумя symbols:

```text
name: str
export(run: LoadedRun, out_dir: Path) -> list[Path]
```

Он получает разобранный объединённый ledger, а не raw files, и возвращает записанные
paths, чтобы caller архивировал именно их. `src/testence/export/ctrf.py` — рабочий
пример примерно из сорока строк stdlib-only логики.

```python
# acme_testops/exporter.py
import json
from pathlib import Path

name = "testops"


def export(run, out_dir: Path) -> list[Path]:
    target = out_dir / "testops.json"
    target.write_text(
        json.dumps(
            {
                "run": run.run_id,
                "environment": run.fingerprint,
                "cases": [
                    {
                        "id": test.nodeid,
                        "ok": not test.failed,
                        "ms": test.duration_ms,
                        "tags": list(test.markers),
                    }
                    for test in run.tests
                ]
            }
        ),
        encoding="utf-8",
    )
    return [target]
```

Зарегистрируйте его из собственного distribution: PR в Testence не нужен, ваши
dependencies остаются вашими.

```toml
[project.entry-points."testence.exporters"]
testops = "acme_testops.exporter"
```

`testence export --list` покажет его как entry point, а `--to testops` использует.
Встроенные names имеют приоритет при конфликте, поэтому установленный package не может
скрыто переопределить `--to allure` в давно работающем pipeline.

### Модель данных

`LoadedRun` из `src/testence/export/_model.py` — вся поверхность API:

| | |
|---|---|
| `run_id`, `testence_version`, `fingerprint` | идентичность запуска и target environment |
| `start`, `stop`, `duration_ms` | timezone-aware datetimes; `epoch_ms()` конвертирует |
| `tests` | список `Test` |
| `pack_path(test, filename)` | абсолютный путь к файлу evidence pack либо `None` |
| `events` | raw ledger как escape hatch |
| `Test` | identity/parameters, owner/risk/requirements/issues, source/plan/claims, status/assurance, fixtures, steps, oracles и pack |
| `FixturePhase` | setup/teardown name, status, duration, error и `start`/`stop` |
| `Step` | `intent`, `target`, `status`, `duration_ms`, `error`, `start`/`stop`, `substeps`, `http` (записанный вызов у шага `api.request`, иначе `None`) |

Перед форматированием важно знать два правила:

- **Steps вложены.** Composite action содержит primitives, а его duration уже включает
  их. Сумма всех steps считает время дважды. Для per-interaction latency обходите
  leaves с `not step.substeps`.
- **Поля необязательны.** Схема растёт добавлением и не переписывается задним числом.
  Старый ledger обязан экспортироваться с меньшей детализацией, а не падать. Обращение
  к `run.events` обычно означает, что данных не хватает **в ledger**: расширьте схему,
  добавив поле и обновив [evidence-schema.md](evidence-schema.md), вместо instrumentation
  тестового кода.

### Унаследованные тесты

`tests/test_export.py` параметризует contract suite по каждому
**зарегистрированному** exporter. Установка вашего exporter в test environment
автоматически проверяет каталог файлов, детерминизм — один ledger даёт byte-identical
output — и совместимость со старыми ledgers. Добавьте собственный golden по образцу
встроенных: статический ledger из `tests/fixtures/golden-run/` экспортируется и
сравнивается byte-for-byte.

```bash
pytest tests/test_export.py -k golden
TESTENCE_UPDATE_GOLDENS=1 pytest tests/test_export.py -k golden
```

Fixture ledger намеренно имеет фиксированные timestamps. Ledger от `EvidenceWriter`
получает текущее время и доказывает детерминизм внутри запуска, но не между commits.
Когда upstream format изменится, этот diff станет предметом review.

## Чувствительные значения в ID параметров

Задавайте нечувствительные ID для параметров с credentials, например
`pytest.mark.parametrize("password", [synthetic_password], ids=["valid-login"])`.
Testence предупреждает, когда чувствительное значение попадает в ID теста, в том числе
в экранированном Unicode-представлении pytest. Сообщение называет тест без суффикса
параметров и не повторяет значение. Pytest node IDs и Allure identities сохраняются;
обычный вывод pytest и другие reporters могут показывать исходный ID. Явные безопасные
ID устраняют эту утечку у источника.
