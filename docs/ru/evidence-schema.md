# Схема доказательств `testence/2` (нормативная)

Один JSON-объект на строку в `runs/<run-id>/run.jsonl`. Формат append-only, UTF-8,
окончания строк `\n` на всех платформах. Каждое событие при записи сбрасывается в
операционную систему (flush), поэтому падение или убийство процесса ничего не теряет.
`fsync`, который сохраняет строку и при падении машины, следует `evidence.durability`:
`test` (по умолчанию) синхронизирует на каждом `test.end`, на каждом событии с падением
или ошибкой (status `fail`/`failed`/`broken`, `ok: false`, `outcome: failed`, поле
`error`), на контрольных точках манифеста запуска, когда failure pack привязывает
журнал, и при закрытии — улики упавшего теста на диске раньше его pack; `step`
синхронизирует каждое событие (на Windows — миллисекунды на каждое, около двух на шаг).
Поля только добавляются внутри major version;
breaking changes повышают версию, а parsers должны явно отклонять чужие версии.

Гарантию fsync даёт операционная система. На macOS `fsync` передаёт данные накопителю,
но не сбрасывает его собственный кэш записи: для этого нужен `F_FULLFSYNC`, который
дороже на порядки. Падение или убийство процесса и там ничего не теряет, а при потере
питания могут пропасть последние события. Testence оставляет обычный `fsync` на всех
платформах, чтобы не жертвовать бюджетом ради этого случая.

**Один файл на процесс, но не на запуск.** При `pytest -n` каждый worker пишет
`run-<worker>.jsonl` рядом с controller `run.jsonl` внутри одного каталога,
названного через `TESTENCE_RUN_ID`. Это не предпочтение: четыре процесса, пишущие один
файл, потеряли 27% событий и создали оборванные строки, потому что lock writer —
`threading.Lock`, не действующий между процессами согласно ADR-0012.

**Readers обязаны объединять файлы и не доверять `seq` между ними.** `seq`
начинается заново в каждом процессе и упорядочивает события только внутри одного
ledger. Raw files могут содержать отдельные `run.start`/`run.end` уцелевших процессов.
Читайте через `testence.metrics.load_run`: он объединяет события по timestamp,
нормализует legacy statuses, сверяет collection inventory с terminal events и
возвращает один логический `run.end`. Started case без terminal становится `aborted`,
а selected case, который не начали, — `not_run`.

В режиме xdist `each` проверяйте состав копий по воркеру и варианту.
Общее количество может совпасть при потере одной копии на одном воркере
и появлении лишней на другом. Прерванный повтор сохраняет свои результаты.
Если между попытками начался другой тест, поздний успех не наследует
этот повтор. Синтетические `aborted` и `not_run` входят в число исходов,
но исключаются из `case_duration_s`. Для полной длительности параллельного
запуска нужна ровно одна запись завершения контроллера. Ошибка воркера
по-прежнему учитывается в итоговом статусе.

Для штатного планировщика `each` в pytest-xdist 3.8.0 воркер замены
может получить отметку `each_replacement: true` в полном `collection.end`.
Контроллер после `worker.crash` записывает `worker.handoff` с полями
`crashed_worker`, `replacement_worker`, `first_index` (индекс с нуля)
и `selected` (размер всей коллекции). Передаются только позиции от
`first_index` до `selected - 1`. Попытка, её повторы и подтверждения
остаются у исходного воркера. Для переноса нужны одинаковые упорядоченные
коллекции и подтверждённое начало прерванной попытки перед этим диапазоном.
При отсутствии одной из записей или противоречии сохраняются полные списки
с ошибкой `each_handoff`. Старые журналы без обеих отметок по-прежнему
проверяются по каждому воркеру.

Каждая полная строка должна содержать JSON-объект. Чтение массива пар
из ключей и значений завершится ошибкой даже при совпадении файла
с манифестом.

Controller также ведёт `runs/<run>/manifest.json` схемы
`testence/run-manifest/2`. Файл атомарно заменяется после `run.start`,
`collection.end` и `run.end`; финальный checkpoint связывает project/run identity,
selected scope, exit status и каждый ledger shard через relative name, byte size и
SHA-256. Reader сохраняет полные JSONL-записи перед оборванным хвостом, но помечает
логический run как `incomplete`. Пустые или отсутствующие ledgers, running или
несогласованный manifest, смешанные identity, повторный event ID и несколько terminal
events одной попытки также создают явную проекцию `ledger.damage` и не могут стать
успешным run. Повреждение внутри записи с завершённой строкой и неизвестный major
отклоняются: безопасно интерпретировать такой prefix нельзя. Legacy `/1` без manifest
остаётся читаемым с assurance `unverified`.

Для каждого журнала Testence сверяет с манифестом размер и SHA-256 тех
же байтов, из которых прочитаны события. В расчёт входит и оборванный
хвост, хотя события из него не извлекаются. Если во время чтения обнаружено
изменение состава журналов или их файловых метаданных, Testence добавляет
`ledger.damage` с кодом `ledger_changed` и считает прогон неполным.
Эта проверка помогает заметить параллельную запись. Атомарный снимок
всего каталога она не гарантирует.

Для проверки порядка строк до сортировки и согласования исходов есть
`testence.evidence.read_serial_ledger(run_dir)`. Требуется один полный
журнал контроллера `testence/2` с корректным манифестом, одним событием
на строку и целыми номерами от 1 без пропусков от `run.start` до
`run.end`. Падение теста допустимо. Повреждение или параллельный прогон
вызывают `LedgerIntegrityError`. Границы попыток и выполнение плана
по-прежнему проверяет вызывающий код. Для нескольких воркеров, старых
журналов и восстановления остаётся `read_run_ledgers`.

## Envelope каждого события

| Поле | Тип | Значение |
|---|---|---|
| `v` | string | версия схемы, `"testence/2"` |
| `project_id` | string | namespace репозитория, не зависящий от checkout path |
| `run_id` | string | ID запуска `r-YYYYMMDD-HHMMSS-xxxxxx`, общий для workers |
| `run` | string | deprecated compatibility alias для `run_id` |
| `worker` | string | ID процесса/shard либо `controller` |
| `event_id` | string | уникальный `<worker>:<seq>` внутри run |
| `seq` | int | монотонный **внутри процесса**, начинается с 1 |
| `ts` | string | UTC ISO-8601, миллисекунды, суффикс `Z`; единственный порядок между файлами |
| `kind` | string | вид события, см. ниже |
| `test` | string? | ID теста; отсутствует у run-level событий |

Каждое test-событие также содержит `case_id`, `variant_id`, `attempt_id`, `proof_id`
и digest-only `parameters`. Полный pytest `nodeid` без суффикса `@<group>`, который
pytest-xdist добавляет при `--dist loadgroup`, остаётся source locator. ID scenario
из PlanSpec служит явным логическим case ID; fallback по source не обещает пережить rename.

При зачёте результатов по плану проверяем, что имена параметров и их
дайджесты записаны строками, а словарь совпадает с началом попытки.
Если в начале попытки словарь повреждён, результаты не засчитываются.
В старых автономных записях поле может отсутствовать во всех событиях.
Явный JSON null отличается от пропуска. Для подтверждения через UI
нужен один непустой строковый идентификатор шага у начала, наблюдений
и завершения. Независимым API-проверкам идентификатор UI-шага не нужен.
Для идентификаторов и дайджестов попытки, если они заданы, требуются
строки. В дополнительном поле старых записей `attempt` допускается строка
или целое число. Тип должен совпадать во всех событиях, включая завершающее.

Для зачёта обычного UI-шага нужен результат `actual` с той же целью.
Для текста требуется `matched: true`, для видимости `visible: true`,
для значения поля оба признака. У кнопки флаг `enabled` должен совпадать
с проверяемым состоянием. Числа вместо логических значений не принимаются.
Для исходов failed и inconclusive записывается строка `error`.
Противоречивое наблюдение не подтверждает ни успех, ни дефект продукта.
Статус выполнения сохраняется. У групповых проверок и сравнения снимков
свои форматы результатов.

Для попыток pytest в журнале `testence/2` при чтении проверяется совпадение
ID в начале попытки со значением
`testence.identity.proof_id(run_id, case_id, variant_id, attempt_id)`.
Идентификатор запуска берётся из самого прогона. Для тестов из ведомости
pytest учитывается формат номера попытки с именем воркера. При неполном
журнале также проверяются записи начала с полями `file`, `code` и `nodeid`.
У старых импортированных журналов и самостоятельных источников со своим
форматом попыток сохраняются прежние правила.

При несовпадении возникает ошибка целостности `pytest_proof`, а весь
прогон получает статус `incomplete`. Статус выполнения и наблюдения
сохраняются. Попытке не засчитывается ни одно обязательное утверждение.
Подтверждение получает статус `unverified`, а для пропущенных, оборванных
и не начатых тестов сохраняется `inconclusive`. Сверка проверяет согласованность
данных внутри записи. Она не устанавливает подлинность источника.

## Виды событий и payload

| Kind | Поля payload |
|---|---|
| `run.start` | `testence` (version), `fingerprint` {os, python, base_url, attach, worker}, optional `redaction` (`testence/redaction-policy/1`: `keys`, `allow_keys`, `url_params`, `pii` — только имена), `allure_naming` (`allure-pytest`/`nodeid`), `allure_parameters` (`values`/`digest`) |
| `run.end` | `duration_ms`, `exit_code`, `run_status`, counts `passed`/`failed`/`broken`/`skipped`/`aborted`/`not_run` |
| `test.start` | `display_name`, `file`, `code` (12-hex digest файла теста), `nodeid`, `markers`, optional `owner` PlanSpec, `risk` scenario, `requirements` и `issues`; `allure` {`full_name`, `test_case_id`, `history_id` (формулы allure-pytest), `title_path`, `package`, `suite`, `test_class`, `test_method`, `labels`, `links`, `tags`, `parameters` (замаскированные пары name/value), optional `title`, `description`, `description_html`, `docstring`, `plan_scenario` {title, claims, plan}} |
| `test.phase` | `nodeid`, `display_name`, `phase`, pytest phase status, duration и optional error/xfail/xpass metadata |
| `test.end` | `nodeid`, `display_name`, canonical `status` (`passed`/`failed`/`broken`/`skipped`/`aborted`/`not_run`), `phase`, `duration_ms`, optional `pack`/error/xfail/xpass metadata, `error_kind` (`assertion`/`oracle`/`infrastructure`/`test_code`), `error_trace` (ограниченный, замаскированный), `screenshot` (относительно прогона, `evidence.screenshots: always`), `recordings` (`[{kind: trace\|video, path, redaction: none}]`, `evidence.trace`/`video`), `rerun: true` у повторённой попытки, `retries` и `flaky` у итоговой, `allure_dynamic` {`title`, `description`, `description_html`, `labels`, `links`} из вызовов `allure.dynamic.*` этой попытки |
| `target.info` | `phase` (`start`/`end`), `path`, `status`?, `fields`? (имя → значение, 200 знаков) или `body`? (4 000 знаков), `error`?, `changed` (у `end`) |
| `test.deadline` | `phase` (`setup`/`call`/`teardown`), `deadline_s`, `in_driver` (тест стоял в вызове браузера), `killed` (сколько деревьев процессов убито), `stack` (где стоял тест) |
| `test.waits` | `waited_ms`, `ops` (число операций), `by_op` {op: {ms, n, outcomes?}}, `top` (5 самых медленных). У API-теста без браузера операция называется `api.request`. Для каждого встреченного исхода (`ok`, `failed`, `unknown`) записаны `ms` и `n` вызовов движка без вложенных операций. Признак успеха относится только к вызову. Вердикт теста и HTTP-статус учитываются отдельно. |
| `step.start` | `step` (id), `intent` (фраза человека), `target`? (описание), `depth` |
| `step.end` | `step`, `status`, `duration_ms`, `depth`, `children`, `fingerprint`?, `fingerprint_kept`?, `fingerprint_status`?, `error`?, `navigation`? (`navigate`/`goto`, `ex.open`), `read`? (объём прочитанного без самого значения) |
| `net` | одно на тест с браузером, в конце фазы call: `mutations` [{`method`, `origin`, `path` (идентификаторы как `{id}`), `status`, `failure`?, `mocked` ([S8-382](../audits/2026-12-23/playwright-diagnostics/oracle-hints.md)+), `read_match`?, `request_keys`, `response_keys`, `id_path`?, `reads_after`}], `reads` [{`method`, `path`, `n`, `status`}], `capture_incomplete`? (потерян хотя бы один запрос при захвате), `bodies` (был ли включён захват тел). Только имена и формы; читает `testence oracle suggest` |
| `console` | зарезервировано по той же причине |
| `oracle` | `name`, `ok`, `oracle_kind`? (заявленный источник), `diff`? либо типизированные `expected`/`actual`, `observation` и связанная `operation`. В том числе для `custom` ключи `diff[].ui` и `diff[].api` содержат ожидаемое и фактическое значения. Без `oracle_kind` источник неизвестен. |
| `persistence.write` | `step`, `assertion_ref`, `method`, `status`, `rule_digest` для записи из браузера. Связанное событие `api.request` получает `write_id`. В oracle и assertion объект `persistence` содержит тот же ID, итоговый `read_id`, хеш замаскированных полей `read_digest` и `calls` либо ошибку `error` |
| `assertion` | `assertion_id`, `claim_id`, `oracle_kind`, `outcome`, typed/redacted `expected`, `actual` и `source` |
| `pack` | `dir` (relative), `sections_est_tokens` {aria, network, console, oracle}, `error` |
| `network.mocked` | `pattern`, `outcome` (статус или `abort`), `content_type`, `size` — `ex.route` отвечает на подходящие запросы из теста; их `NetRecord` помечены `mocked` |
| `native.used` | `intent` — выполнен блок `ex.native`; действия внутри не записывались по одному |
| `websocket.gated` | `action`: `installed` (`pattern`, `protocol`, `custom_drop`, `offline`), `offline` (`pattern`, `drain_ms`), `online` (`pattern`, `dropped` за окно, `drain_ms`), `summary` в конце теста (`pattern`, `protocol`, `custom_drop`, `offline`, `sockets`, `dropped`, `delivered`); с `source: native` — `installed` (`pattern`) и `routed` (`url`) для сырого `route_web_socket` внутри `ex.native`. Задержанные кадры сервера не дошли до страницы и отсутствуют в буфере WebSocket |
| `api.request` | один вызов `testence_api` или `api` актора: `method`, `url`, `duration_ms`, `request` {`body`}, затем либо `status` и `response` {`content_type`, `bytes`, `body`, `omitted`? (`binary`)}, либо `error` (ответа нет: отказ соединения, таймаут); `role` у актора; `attempts` у последнего вызова опроса оракула — первый вызов тоже записан, промежуточные нет. Заголовки не записываются никогда; тело сначала проходит redaction, потом обрезается до 4 000 символов и остаётся JSON-значением, если помещается |
| `testplan.unresolved` | `count`, `policy` (`warn`/`fail`), `entries` [{`id`?, `selector`?}] — записи test plan Allure без совпавшего теста |
| `note` | `text` и произвольные поля |
| `attachment` | собственный файл теста (`ex.attach`, `allure.attach`): `name`, `path` (относительно запуска, в `attachments/` каталога теста), `media_type`, `size`, `redaction` (`redacted` для текста, `none` для бинарных) |
| `ledger.damage` | созданные reader поля `integrity_code`, `error` и optional shard `path`; raw ledgers не меняются |

## Отпечатки элементов

После `fill` в свежем отпечатке поле `text` пустое. Приватными могут
быть как исходный текст textarea, так и новый текст редактируемой
области. Для проверки результата формы привяжите проверку значения.
В старых журналах и сохранённых эталонах текст может остаться.

При изолированном чтении отпечатка и подсказки о совпадениях
результат больше не попадает в атрибут DOM, который Playwright
показывает при `DEBUG=pw:api`. Сам отладочный вывод по-прежнему
может содержать селекторы, аргументы действий и содержимое страницы.
Считайте его приватным.

После успешного шага с целью в событии `step.end` может появиться
отпечаток элемента `fingerprint`. В режиме `evidence.fingerprints: once`,
если для того же шага и той же цели уже есть отпечаток, движок пропускает
чтение и записывает `fingerprint_kept` со значением `stored`.

Если при чтении не удалось получить отпечаток, причину показывает
`fingerprint_status`.

* `empty` означает пустой результат. Это нормально, когда кнопка исчезла
  после клика или проверка подтвердила отсутствие элемента.
* `invalid` означает, что результат не прошёл проверку. Например, при
  прямом поиске по test ID вернулся элемент с другим идентификатором.
* `error` означает, что при чтении отпечатка в Playwright возникло исключение.

Статус шага и сохранённый отпечаток остаются прежними. Поле не содержит
текста исключения или селектора. В старых журналах поле может отсутствовать.
Если адаптер при любом сбое возвращает пустой словарь, в журнале будет
только `empty`.

## Время фикстур

С опцией `--testence-fixture-timing` плагин записывает в `run.end`
каждого процесса массив `fixture_timing`. До объединения журналов
считываются строки по области действия `scope` и имени `name`.
Определения с одинаковым именем и областью объединяются. Метка должна
быть идентификатором ASCII длиной до 128 символов, иначе используется
`<other>`. Выбирайте имена без конфиденциальных данных. В агрегированном
отчёте имён нет. Аргументы, значения параметров, результаты фикстур
и тексты исключений профилировщик не записывает.

Каждое выполнение подготовки увеличивает `setups`. Получение готовой
фикстуры из кэша счётчик не меняет. Хотя бы один выполненный обработчик
очистки даёт одно завершение `teardowns`. Общее число вызовов хранится
в `callbacks`. Плагин временно оборачивает метод `addfinalizer` отдельного
запроса фикстуры. Так учитывается и завершение после `yield`. Прямые
регистрации плагинов на узле или определении фикстуры не измеряются.
Поля `setup_failed`, `setup_skipped`, `teardown_failed` и `teardown_skipped`
считают случаи ошибок и пропусков. При нескольких обработчиках ошибка
имеет приоритет над пропуском.

Из `setup_ns` и `teardown_ns` по монотонным часам вычитается время других
вложенных замеров фикстур. В отчёте суммы переведены в миллисекунды.
Воркеры могут работать одновременно. При неполном журнале, пропуске
замера процесса или некорректной строке общая оценка недоступна.
Эти метрики не подтверждают выполнение требований сценария.

## Время сбора диагностики

Плагин pytest добавляет в `test.end` объект `failure_capture`. При статусах
`saved` и `failed` монотонный таймер измеряет `duration_ms` от начала
сбора до получения результата. В замер входят подготовка предложения
по локатору и ожидание стабилизации. При `no_engine` для запрошенного
пакета не было браузера, при `not_requested` сбор не запрашивали.
Оба случая дают нулевой вклад. Отсутствие поля в старом журнале означает,
что время неизвестно. Его нельзя восстановить по разности длительностей
или названию операции. Поле не влияет на результат теста и подтверждение
проверок.

## Execution и assurance

Для привязанного утверждения обязательны все семь полей из строки
`assertion` выше, в том числе при построении отчёта из событий в памяти.
Идентификаторы утверждения, требования и источник должны быть непустыми
строками и содержать хотя бы один непробельный символ. Явное значение
JSON null отличается от отсутствующего поля. Конкретный способ проверки
может накладывать дополнительные требования на значение. По повреждённой
записи нельзя подтвердить результат или объявить дефект продукта.

Внутри привязанной UI-проверки нельзя начинать другие шаги. Даже клик
после наблюдения до закрытия проверки лишает её доказательной силы.
Внешний шаг сценария допустим. Для плана со схемой проверка должна
завершаться с целым числом `children=0`. У старых одиночных проверок
без схемы счётчик может отсутствовать, но вложенные шаги также запрещены.
В `expect_together` счётчик нужен всегда, и все наблюдения должны
относиться к одному шагу.

Сначала закрывается последний открытый шаг. Лишнее завершение, несовпадение
ID при закрытии, незакрытый шаг или два открытых шага с одним ID лишают
силы UI-доказательства этой попытки, включая уже завершённые проверки.
Независимые результаты API оцениваются отдельно.

Для `observe_together` и `expect_table` в `test.waits.by_op` раздел `conditions`
распределяет только успешные чтения. Движок может прочитать документ,
даже если в нём нет нужного текста. Для каждого чтения количество
и время учитываются один раз в `matched`, `mismatch`, `ambiguous`
(дубликат имеет приоритет) или `unknown`. В отчёте о времени раздел
`wait_outcomes.together_conditions` входит во время успешных чтений.
Не прибавляйте его ещё раз к общему времени. В старых записях исход
условия неизвестен. Ошибка чтения не даёт результата проверки.
Если количества или длительности не сходятся, разбивка не публикуется.

Необязательная группа `test.waits.by_op.expect_visible.visibility_probes`
хранит целые суммы `measured`, `repeated`, `timeouts`, `requested_ms`
и `elapsed_us` для успешных проверок. Тайм-аут здесь относится к
промежуточному чтению внутри успешной проверки. В отчёте микросекунды
переводятся в миллисекунды. Повреждение группы скрывает только эту
разбивку. Пропущенные измерения остаются неизвестными.

Необязательная группа `test.waits.by_op.expect_text.text_probes`
использует те же целые суммы для успешных проверок текста одним
селектором. Она обрабатывается отдельно от замеров видимости. Штатное
расписание начинается с окон 15 и 85 мс. Селектор, ожидаемый текст
и результат в группу не попадают. При ошибке проверки замер не учитывается.

В необязательной группе `test.waits.by_op.observe_together.row_samples`
четыре целые суммы. Это измеренные вызовы (`measured`), своевременные
снимки (`samples`), смены маркеров внутри вызова (`changes`) и несовпадения
с раздельным выполнением всех условий (`split`). Для последнего учитывают
только однозначные снимки с верным количеством строк, если оно задано.
`changes` не превышает `samples - measured`, а `split` ограничен числом
смен, измерений и несовпадений. При нарушении скрывается только эта
разбивка. Отчёт вычисляет число повторов и вызовов без измерений.
Ошибки чтения и таблицы исключены. Значения полей здесь не сохраняются.

При несовпадении `expect_table` выдаёт ошибку проверки. Время попадает
в `failed` один раз. В `matched` входят только успешные чтения таблицы.

Для упавшего теста `test.end.error_kind` определяется по объекту
исключения. Во вложенных группах Python учитываются все участники
и причины внутри `StepFailed`. Группа расхождений сравнений получает
`oracle`. При разных причинах действует приоритет от `test_code` к
`infrastructure`, затем к `assertion` и `oracle`. Порядок участников
на это решение не влияет. Цикл в причинах шагов считается ошибкой кода.
JUnit и Allure используют категорию, чтобы отличить ошибку исполнения
от провала проверки. Исход pytest и результаты отдельных проверок
сохраняются. Категории в старых журналах не пересчитываются.

Статус выполнения pytest и достоверность proof являются разными осями. Reconciliation
добавляет в каждый логический `test.end` поле `assurance`: `verified`, `violated`,
`inconclusive` или `unverified`. Прошедший тест становится `verified`, только если у
связанного PlanSpec есть inventory обязательных assertions, каждая обязательная
assertion выполнилась ровно один раз и успешно, claim/oracle bindings совпали, а SHA-256
digests плана, теста и policy актуальны. Обычный `pass`, пропущенная ветвь, повторная или
неизвестная assertion и stale digest остаются `unverified`. Недоступный oracle даёт
`inconclusive`, failed assertion — `violated`. Эта проекция не меняет неизменяемый
pytest status. Optional assertions не увеличивают required denominator.

Для завершённой проверки `expect_screenshot` нужен результат
`testence/visual-comparison/1` с тем же идентификатором эталона,
что и в `expected`. Исход должен соответствовать числу изменённых
пикселей и допуску. При чтении проверяются размеры в профиле, границы
области различий и ссылки на четыре PNG одного сравнения. Противоречия
дают `unverified`. Если получить снимок не удалось и записана ошибка,
исход остаётся `inconclusive`. Проверка не открывает пути из журнала.
Сверка файлов с манифестом пакета и приёмка эталона выполняются отдельно.

Expected-state observation записывает classification, причину, число reads и elapsed
time. Связанная operation содержит method/path, correlation или GraphQL identity,
response status и число совпавших requests. Reconciliation использует outcome
assertion; polling не меняет и не повторяет mutation.

Когда pytest-тест связан с PlanSpec через marker `testence`, writer аддитивно добавляет
`plan` (`schema`, `id`, repository-relative `path`, SHA-256 digest), `claims` и
контрольные суммы. Список `assertions` берите из `test.start` или `test.end`
того же `proof_id`. В старых журналах этот список может повторяться внутри
попытки. Каждая выполненная проверка сохраняет собственное событие `assertion`.
`test.start` также связывает полные digests исходника теста и
assurance policy. Старые readers могут их
игнорировать. Identity migration относится к `testence/2` и не меняет `/1` задним числом.

В пределах попытки повторно используются замаскированное имя теста и
копия плана, если все ключи и значения плана строковые. При появлении
нового секрета они сбрасываются для всех активных тестов. Подменённые
в событии значения и изменяемые поля плана обрабатываются каждый раз.
При новой привязке сбрасывается предыдущее расхождение с оракулом.
Если явно задан другой идентификатор pytest, поздние события со старым
идентификатором больше не относятся к этой попытке.

Два payload fields появились потому, что без них метрики были неверны. Любой
агрегатор ledger обязан учитывать оба:

- **`children` в `step.end`.** Метод ActionMap композитен, поэтому шаги вложены, а
  длительность composite уже включает children. Суммирование всех `step.end`
  учитывало миллисекунды дважды: в одном запуске 48 из 95 step starts были вложенными,
  и сумма шагов превысила длительность теста, что невозможно. Latency одного
  interaction считается по leaves с `children == 0`. В старых ledgers поля нет;
  агрегируйте их прежним способом, не угадывая структуру.
- **`code` в `test.start`.** Digest файла теста позволяет считать flakiness по
  паре `(test, code)`. Без него переход fail → pass во время authoring считается
  flaky: suite из девяти тестов показал 44,4% для четырёх сценариев, хотя ни один не
  флапал на неизменном коде.

Envelope key `test` в новых lifecycle events содержит полный pytest nodeid;
`display_name` остаётся короткой подписью для человека. Legacy events `pass`/`fail`
нормализуются в `passed`/`failed`. `nodeid` и `markers` нужны экспортёрам отчётности
([ADR-0013](adr/0013-reporting-as-export.md)): формату требуется полный адрес теста и
собственная таксономия suite. Это пример общего правила: нужные интеграции данные
становятся **новым полем ledger**, а не instrumentation тестового кода. Оба поля
необязательны при чтении: старые ledgers экспортируются с именем теста в качестве
адреса и без tags.

## Evidence pack упавшего теста

Путь к пакету берите из `pack.dir` или `test.end.pack` после согласования
журналов. Каждая попытка получает собственную папку при первой записи.
Если имя уже занято другим воркером, вариантом или повтором, добавляется
уникальный суффикс. Для вложений, видео и трассировок используйте записанный
`path`. Встроенный движок Playwright не создаёт папку для отброшенной записи.

В старых журналах несколько попыток могут ссылаться на один пакет.
При чтении такой прогон получает статус `incomplete` и ошибку целостности
`shared_pack`. Вместо спорных ссылок появляется `pack_unavailable: shared_pack`.
Даже последний манифест может содержать файлы прошлой попытки. Результаты
попыток, остальные пакеты и исходные журналы сохраняются.

В каталоге `runs/<run>/<папка-попытки>/pack/` находятся следующие файлы.

| Файл | Содержимое | Token budget |
|---|---|---|
| `pack.json` | машинный индекс: test, PlanSpec, claims, error, page_url, размеры секций, taxonomy и путь к verdict template | — |
| `manifest.json` | `testence/pack-manifest/2`: identity, relative path, bytes и SHA-256 каждого artifact | — |
| `TRIAGE.md` | сначала для человека: ошибка, страница, какой раздел открыть; затем контракт судьи: таксономия и инструкции | — |
| `verdict.template.json` | заготовка `testence/verdict/2` с точными project/case/variant/attempt/run/proof и plan/test/claim ID | — |
| `verdict.json` | типизированный verdict агента после успешной валидации; создаётся агентом, а не runner | — |
| `aria.txt` | ARIA snapshot страницы в момент падения | 8 000 |
| `network.jsonl` | полный журнал API requests с начала теста: body для non-2xx и `failure` для aborted requests | 8 000 |
| `console.txt` | errors, warnings и pageerrors | 2 000 |
| `events.json` | ограниченная история того же test/proof/attempt из shard текущего writer (`testence/pack-events/1`) | 4 000 |
| `oracle.json` | UI↔API diff, если сработал oracle | 2 000 |
| `heal.json` | предложение при drift: новый адрес, score, rationale и suggested edit ([ADR-0011](adr/0011-heal-as-proposal.md)) | — |
| `browser.json` | manifest live attach: CDP endpoint и page URL | 500 |
| `screenshot.png` | для людей; агенты начинают с текста | — |
| `full-*` | расширенный sanitized content при срабатывании budget; не более 262 144 символов | — |

Budgets применяются обрезкой с явным marker
`<truncated: full content in …>`: агент всегда отличает маленькую секцию от
обрезанной. Token count приблизителен, около 4 bytes/token; размер в bytes можно
получить из файла.

`events.json` всегда остаётся валидным JSON: до 64 последних записей step, assertion,
oracle, native-use, network-mock и вызовов API в пределах budget (тело `api.request`
здесь обрезается до 300 символов, в ledger оно целиком). Чтение ограничено последним
1 MiB flushed prefix своего writer shard. Source filename, bytes/SHA-256 prefix и
offset/bytes/SHA-256 каждой записи связывают projection с ledger. Hash prefix проверяется
при полном чтении; при чтении tail отброшенный prefix заново не хешируется. Фильтр
требует совпадения test, шести identity fields и связанных proof digests. Allowlist
проходит повторную redaction; parameters, risk labels, source traces и посторонние
payloads не копируются. Status: `complete`, `partial`, `unavailable`; `omitted` считает
отброшенные bytes prefix, matching records сверх budget и invalid records. Отсутствие
действия в partial history не доказывает, что оно не выполнялось. Full-history companion
не создаётся. Generic step со status ok не доказывает pre-state, native dispatch или
причину handler; assurance не меняется. Старые packs без этого файла читаются как раньше.

При чтении всего окна журнала учитываются повреждённые записи, в том числе
перед сохранёнными событиями. В историю попадает самая длинная конечная
последовательность, которая помещается в лимит после маскирования, сокращения
тел запросов и ответов API и кодирования JSON. Счётчики сети и консоли
в `TRIAGE.md` относятся к записям, взятым для этих разделов до сокращения
текста. События во время последующего снимка экрана эти числа не меняют.

Sanitization выполняется до записи ledger или текстов pack. Structured keys для
Authorization, cookies, passwords, tokens, API/private keys, значения Bearer/Basic,
секретные query parameters и настроенные username/password Testence заменяются на
`<redacted>`. Строка ledger ограничена 16 384 символами. Manifest содержит только
имена файлов относительно pack и намеренно не включает собственный hash. Screenshot
остаётся визуальным capture и может содержать данные приложения, поэтому ограничение
на production data действует до visual masking и полного security review T12.

## Метаданные engine operation

Built-in `Actions.click` и `Actions.fill` добавляют `operation` в step.start/end:
`producer` — primitive DSL, `engine_type` — qualified name runtime класса,
`method` — click/fill, `dispatch` — not_called/raised/returned. Start фиксирует запрос
с not_called; дальнейшее состояние устанавливает только matching end. Capability
или method-lookup failure остаётся not_called; исключение вызванного метода — raised.
Fast сохраняет прежние weakenings; fill values/arguments не копируются.

Generic/composite steps и остальные primitives пока без annotation; native escape
hatch сохраняет native.used. Отсутствие annotation или end не доказывает отсутствие
взаимодействия. Producer/class names — metadata при trusted source/version contract,
не implementation attestation. Custom/monkeypatched engines требуют своего контракта.
Returned engine method сам по себе не доказывает trusted/native DOM dispatch,
product success, pre-state или backend effect. Assurance не меняется.

## Совместимость `/1`

Читатель добавляет `source_schema` только при импорте записи `testence/1`.
В записи `testence/2` это поле верхнего уровня запрещено даже со значением
`null`. Вложенные данные могут использовать такое имя. Если в журнале есть
хотя бы одна запись текущей версии, нужен манифест. В нём идентификаторы
прогона и проекта должны быть строками, а размер каждого файла `bytes`
должен совпадать с фактическим и быть записан целым числом. Значение
`42.0` считается ошибкой даже при верной контрольной сумме.

Readers принимают `testence/1`, нормализуют legacy status spellings и сохраняют
неизвестные поля. Отсутствующие identity/proof обозначаются `legacy`/`unknown`, assurance
остаётся `unverified`; adapter не выдумывает успешное proof. Writers создают только `/2`.
Неизвестный major отклоняется до формирования отчёта или quality result.

## Таксономия вердиктов

`real_bug` · `test_bug` · `behaviour_change` · `ui_change` · `flaky_timing` ·
`environment`.
Определения находятся в `TRIAGE.md` каждого pack, поэтому артефакт самодостаточен.
Три жёстких правила: исчезнувший со страницы элемент — `real_bug`, а не drift;
исправление `ui_change` или `flaky_timing` является проверяемым diff, но не runtime
patch; если все наблюдаемые слои согласованы между собой и только тест расходится с
ними, PlanSpec отделяет `test_bug` от настоящего `behaviour_change` согласно ADR-0014.

`blocked_on` называет единственный факт, которого не хватает для окончательного
вердикта, обычно спецификацию. Вердикт с этим полем является provisional и явно это
сообщает.

`testence verdict validate <pack>/verdict.json --plan <planspec> --json` проверяет
версию схемы, совпадение plan/test/полного набора claims, правила abstention и четыре
неизменяемые привязки из template: `plan_digest`, `test_digest`, `policy_digest` и
`pack_digest`. Digest pack считается по точным байтам immutable manifest; manifest
покрывает `pack.json` и каждый captured artifact через byte size и SHA-256. Редактируемые
файлы `verdict.*` намеренно не входят в manifest, чтобы не создавать циклический digest.

Каждая evidence-ссылка обязана указывать на файл из manifest внутри pack. Fragment у
JSON или JSONL разрешается как RFC 6901 JSON Pointer с декодированием `~0` и `~1`.
Несуществующий pointer, изменённый artifact, файл вне manifest, stale digest,
cross-attempt event, внешний путь или URL приводят к fail-closed отказу.

## Связанное предложение repair

`testence/repair-proposal/1` связывает предлагаемый source diff с проверенным verdict,
семантикой PlanSpec и точным исходным состоянием файла. Команда проверки:

```bash
testence repair validate repair.json --verdict <pack>/verdict.json \
  --plan specs/<feature>.md --base tests/<test>.py \
  --pack <pack> --evidence-root <proof-root> --json
```

Только `ui_change`, `flaky_timing` и `test_bug` разрешают соответственно locator,
timing и test implementation repair. Proposal не может менять claims и обязан
сохранить protected plan digest. Требуются ровно три proof: healthy (`passed` и
`verified`), defect control (`failed` и `violated`) и harmless control (`passed` и
`verified`). Stale source base или отсутствующий proof artifact отклоняется до того,
как patch можно считать готовым к review.
