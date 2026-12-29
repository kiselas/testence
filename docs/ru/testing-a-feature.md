# Тестирование UI-функции с Testence

Руководство описывает нейтральный к продукту workflow превращения утверждения о
поведении в быстрый и поддерживаемый UI-тест.

## 1. Сформулируйте утверждение

Напишите одно предложение с субъектом, действием и наблюдаемым результатом:

> Когда авторизованный пользователь отправляет валидный widget, новый widget появляется
> в коллекции, а API возвращает те же значения.

Разделяйте независимые утверждения на независимые тесты. Путь create/edit/delete полезен
как smoke flow, но плох как regression unit: поздние assertions зависят от предыдущих
действий, parallelism невозможен, а одно падение скрывает остальные.

Для каждого утверждения зафиксируйте:

| Поле | Вопрос |
|---|---|
| предусловие | какое состояние должно существовать до взаимодействия? |
| UI-адрес | какая role, label или стабильный test id определяет control? |
| oracle | какое независимое наблюдение доказывает результат? |
| мутация | создаёт или меняет тест общие данные? |
| cleanup | как созданные данные идентифицируются и удаляются? |

Зафиксируйте это в PlanSpec до открытия браузера. Файл содержит человеческий контекст и
ровно один машиночитаемый блок `testence-planspec`; минимальный рабочий пример находится
в `examples/specs/target-page.md`. Проверяйте контракт сразу:

```bash
testence plan validate specs/widgets-create.md --json
```

## 2. Исследуйте поверхность

Перед написанием селекторов проверьте routes, roles и accessible names через браузер и
accessibility tree. Предпочитайте в таком порядке:

1. role и accessible name;
2. label или placeholder;
3. стабильный настроенный test-id attribute;
4. CSS, только если приложение не даёт семантического адреса.

Не выводите контракт API из отрисованной страницы. Читайте документированный API или
публичную схему, а специфичные селекторы приложения храните в проектном `ActionMap`,
не в пакете фреймворка.

### Найдите API-проверку, которую прогон уже подсказал

Когда первая версия теста отработала, спросите у прогона, что отправляло приложение:

```bash
testence oracle suggest runs/r-local
```

Для подходящих записей с ответом 2xx команда предлагает чтение, поля
и заготовку `save_and_verify_state(...)`. В `--json` видны вариант и попытка.
Подменённые записи исключаются. В старом журнале событие подмены может
исключить всю попытку. Оставшиеся старые подсказки перепроверьте без подмен.

Для `read_source=traffic` нужен GET без подмены с ответом 200 на том же
сервере и с точным путём. Он должен начаться после начала записи и до
следующей записи. Адреса с параметрами запроса проверьте вручную.
Даже сильное совпадение даёт только возможный адрес. Привяжите кнопку
и введённые значения, проверьте видимый результат того же клика и заново
прочитайте состояние из независимого источника. При создании без id
найдите в коллекции уникальное значение из подготовки теста. Для удаления
по id проверьте применимость `ExpectedState.absent(...)`.

Прогон записывает пути с шаблонизированными идентификаторами и ключи тел, значения не
записываются. Ключи запроса и ответа требуют `"capture_policy": {"network_bodies": true}`
для приложения с синтетическими данными
([конфигурация](configuration.md#политика-сбора-evidence)); без этого endpoints всё равно
находятся, а вывод говорит, чего не хватает.

## 3. Подготовьте данные через API

Создавайте предусловия через проектный `SeedAdapter` или `ApiClient` общей сессии.
Воспроизводите предусловие через UI только тогда, когда этот UI-flow сам является
проверяемым утверждением.

Каждая созданная запись должна иметь marker запуска и worker. Безопасная fixture:

- удаляет только записи со своим marker;
- проверяет cleanup вместо подавления ошибок;
- соблюдает порядок зависимостей;
- сообщает об остатках как о сбоях test infrastructure.

На общих окружениях предпочтительны read-only тесты. Для мутаций по возможности
используйте изолированный tenant или ephemeral environment.

## 4. Управляйте намерением, а не реализацией

Тест должен быть коротким и читаемым:

```python
import pytest

from testence.oracle import ExpectedState, RequestExpectation, save_and_verify_state


@pytest.mark.testence(
    plan="specs/widgets-create.md",
    claims=["widgets.create.persisted"],
)
def test_created_widget_is_visible(ex, testence_api, widget_seed):
    widget = widget_seed.valid()

    ex.goto("/widgets", intent="open the widget collection")
    ex.click(CREATE_BUTTON, intent="start creating a widget")
    ex.fill(NAME_FIELD, widget.name, intent="name the widget")
    save_and_verify_state(
        ex,
        SAVE_BUTTON,
        name="created widget",
        request=RequestExpectation("/api/widgets", "POST"),
        read=lambda created: testence_api.get_fresh(f"/api/widgets/{created['id']}"),
        expected=lambda created: ExpectedState.fields(
            "the widget is persisted", {"name": widget.name}, entity_id=created["id"]
        ),
        assertion_id="assert.widget.persisted",
        claim_id="widgets.create.persisted",
    )
    ex.expect_text(ROW_NAME, widget.name, intent="show the created widget")
```

`save_and_verify_state` один раз нажимает Save и читает виджет, id которого вернул
ответ этого сохранения. Чтение по id, выбранному тестом до нажатия, находит только
запись, которая уже была, и даёт `verified`, даже если Save не дошёл до сервера;
`ex.verify_state` доказывает состояние, а не то, какое действие его вызвало.

При `x-testence-persistence` клик связывается с единственной исходной
записью браузерного запроса на её месте в журнале. В срок ожидания
ответа Playwright входят подготовка страницы, доставка и проверка
фильтра. Поздний статус или копия с теми же полями не подтверждают
запись. При тайм-ауте или отмене в журнале остаётся одно неуспешное
ожидание с его длительностью. Даже при успешном отдельном чтении
`ex.verify_state` проверьте ошибку `persistence` в утверждении.
Если `save_and_verify_state` не подтвердил ответ, он останавливается
до выбора сущности для чтения.

Избегайте произвольных sleeps. Ждите значимое состояние: request, response, видимое
значение, количество строк или специфичный сигнал готовности приложения.

Для React/SPA не добавляйте глобальный `networkidle` после каждого действия. Polling и
streams могут расходовать весь timeout, хотя результат уже готов. При использовании
oracle helper объявляйте mutation signal: Testence привяжет completed response к этому
save click и затем прочитает независимый oracle:

```python
save_and_verify(
    ex,
    SAVE_BUTTON,
    name="widget",
    ui_view=read_widget_from_ui,
    api_view=read_widget_from_api,
    expect_request="/api/widgets",
)
```

Для persisted business state связывайте mutation точнее и опрашивайте authoritative
read с обходом HTTP cache. Mutation выполняется один раз; повторяются только GET reads.
`minimum_revision` отвергает stale-значение, случайно совпавшее с UI, а `stability_ms`
обнаруживает commit, который вскоре был откачен:

```python
from testence.oracle import ExpectedState, RequestExpectation, save_and_verify_state

save_and_verify_state(
    ex,
    SAVE_BUTTON,
    name="widget",
    request=RequestExpectation(
        "/api/widgets",
        "POST",
        origin=settings.base_url,
        correlation_id=widget.run_marker,
    ),
    read=lambda: testence_api.get_fresh(f"/api/widgets/{widget.id}"),
    expected=ExpectedState(
        "created widget остаётся сохранённым",
        lambda body: body["name"] == widget.name and body["state"] == "saved",
        entity_id=widget.id,
        correlation_id=widget.run_marker,
        minimum_revision=widget.expected_revision,
        stability_ms=500,
    ),
    assertion_id="assert.widget.persisted",
    claim_id="widgets.create.persisted",
)
```

Request expectation также может указывать GraphQL operation или custom predicate для
network record. Пустой/non-JSON/HTML ответ и 401/403/404/500 от oracle дают
`inconclusive`; валидное stale-состояние, неверная entity/role или rollback дают failed
assertion. Для negative claims используйте отрицательный predicate и `stability_ms` как
observation window. Окно проходит, только если оно наблюдалось в пределах `deadline_ms`
и хотя бы одно совпавшее чтение пришлось между первым и последним, поэтому `stability_ms`
должно быть короче `deadline_ms`; окно, которое дедлайн не вмещает, даёт `ValueError`
до отправки мутации.

После двух совпадений Testence может сократить последнюю паузу
`poll_ms`, чтобы начать контрольное чтение в конце окна. Само чтение
обязательно. Если оно завершится позже `deadline_ms`, окно не будет
подтверждено. Оставьте запас на время ответа и задержки планировщика.
Для окна 180 мс при шаге 40 мс и мгновенных ответах моменты чтения
составят 0, 40, 80, 120, 160 и 180 мс.

Удаление доказывается через `ExpectedState.absent("виджет удалён")`: 404, который не
является HTML-страницей, и пустое JSON-значение (`[]`, `{}`, `null`) становятся
наблюдением, а запись, которая осталась, — failed assertion. 401/403, HTML-страница и
тело не в JSON остаются `inconclusive`, поэтому «не вошли» никогда не сойдёт за «удалено».

Если DELETE возвращает 204, а по тому же адресу доступен GET,
проверьте переход для объекта из подготовки теста. В сценарии
с планом отдельно привяжите проверку видимого результата к требованию UI.

```python
from testence.oracle import ExpectedState, RequestExpectation, delete_and_verify_absence

path = f"/api/shops/{shop_id}/widgets/{entity_id}"
delete_and_verify_absence(
    ex, DELETE_TARGET,
    name="widget",
    request=RequestExpectation(path, "DELETE"),
    api=testence_api,
    read_path=path,
    expected=ExpectedState.absent("widget is gone", entity_id=entity_id),
    assertion_id="a.deleted",
    claim_id="widget.deleted",
)
ex.expect_text(RESULT, "Deleted")
```

До клика помощник запрашивает объект, сверяет ID и его тип.
При расхождении возвращает неопределённый результат без клика.
Затем требуется ровно один подходящий DELETE 204 без подмены.
Отсутствие проверяется новым GET по тому же адресу на том же сервере.
Повторять можно только чтения. Пустой ответ 200 оставляет результат
неопределённым. Явное JSON-значение `null` означает отсутствие.
Для сохранения с непустым JSON используйте `save_and_verify_state`.

Если отзыв сохраняет запись в списке, задайте оба состояния по контракту.
Пример для сервиса с полем `revoked` и ответом GET в виде массива объектов.

```python
from testence.oracle import ExpectedState, RequestExpectation, delete_and_verify_collection_update

path = f"/api/shops/{shop_id}/passes"
delete_and_verify_collection_update(
    ex, confirm_revoke, name="pass",
    request=RequestExpectation(f"{path}/{pass_id}", "DELETE"),
    api=testence_api, read_path=path,
    before=ExpectedState.fields("active", {"revoked": False}, entity_id=pass_id),
    expected=ExpectedState.fields("revoked", {"revoked": True}, entity_id=pass_id),
    claim_id="pass.revoke", assertion_id="pass.revoked",
)
ex.expect_text(pass_status, "Отозвано", claim_id="pass.revoke", assertion_id="pass.status")
```

До клика нужен один объект с заданным ID и совпадающим типом.
Если итоговое состояние уже выполнено, клика не будет. Оба условия
проверяются на начальной записи, поэтому предикаты должны быть чистыми.
После клика повторяются только чтения. Пропущенная строка, дубликат ID
и ответ с обёрткой пагинации не подтверждают отзыв. Изменение прав
участников требует отдельной проверки.

В `oracle suggest --json` смотрите поля `template` и `status`.
Для `review_collection` подтвердите адрес и смысл операции вручную.
Даже точное совпадение GET показывает только маршрут чтения.
Для других ответов 204 и 205 режим `manual` оставляет заготовку пустой.
Выберите независимое чтение и способ проверки перехода состояния.
Значения `expected_fields` и `expected_item` берите из подготовки или плана.

`ex.fill(...)` по умолчанию сохраняет проверки visibility/editability Playwright.
`ex.fill(..., fast=True)` пропускает их, но сохраняет нормальный `input` event; используйте
режим только после readiness assertion, уже доказавшего actionability контрола. Wait
ledger в `test.waits` показывает, уходит ли время на navigation, actionability, response
synchronization, assertions или evidence capture.

### Словарь шагов

Каждый вызов ниже — один шаг в ledger с intent, целью и fingerprint элемента. Проверки
сравнивают точно, если вызов не говорит иного, а состояние, которое не наступило за
таймаут, поднимает `AssertionError`: в отчётах это `failed`, а не `broken`.

| Назначение | Шаги |
|---|---|
| Навигация | `goto(url)`, `navigate(url, hard=False)` |
| Действия | `click`, `fill`, `press(key, target=None)`, `check`, `uncheck`, `hover`, `drag(source, destination)`, `select(target, value)` или `select(target, label=...)`, `focus`, `scroll_into_view`, `upload`, `download`, `popup`, `dialog`, `with frame(...)` |
| Проверки страницы | `expect_text(target, text, exact=True)`, `expect_value`, `expect_count`, `expect_visible`, `expect_hidden`, `expect_enabled`, `expect_disabled`, `expect_checked(checked=True)`, `expect_attribute(target, name, value)`, `expect_url(contains=... \| equals=...)`, `expect_screenshot` |
| Несколько проверок сразу | `with ex.soft("the order summary"):` собирает нарушения в шагах проверки и сообщает о них вместе. Ошибки действий и браузера по-прежнему останавливают тест. |
| Вкладки | `switch_page(index)`, `switch_page(url_contains=...)` (ждёт вкладку, которую открывает приложение), `close_page()` |
| Время | `ex.clock.install(time=None)`, `run_for(ticks)`, `fast_forward(ticks)`, `pause_at(time)`, `resume()`, `set_fixed_time(time)` — вместо ожидания таймера через sleep. `run_for` запускает все таймеры по пути, включая запланированные ими (обратный отсчёт); `fast_forward` перескакивает и запускает каждый наступивший таймер один раз |
| Проверки данных | `verify`, `verify_state` (выше в разделе 4) |
| Всё остальное | `with ex.native("intent") as page:` — страница Playwright, шаг записывается как native (ADR-0027) |

`expect_url(equals="/cart")` разрешает относительный URL относительно `base_url`, как
`goto`. `press("Enter", target=SEARCH)` сначала фокусирует цель, чтобы клавиша попала
туда, куда указывает тест.

Для независимых измерений укажите `collect=True` прямо в блоке
`ex.soft`. Каждое завершённое сравнение сохранит свой результат,
источник и строку вызова. Любое несовпадение приведёт к отказу
в конце блока. Для предусловий оставьте обычный `ex.verify`.
Он прервёт блок при первом несовпадении.

```python
with ex.soft("Мобильная вёрстка"):
    for key, actual in measurements.items():
        ex.verify(key, expected[key], actual, oracle_kind="custom",
                  claim_id=claim, assertion_id=assertions[key], collect=True)
```

Нужны оба идентификатора и источник `api` или `custom`, которые
совпадают с загруженным планом. Отдельный шаг на каждое измерение
не создаётся. Если важно видеть время каждого сравнения, оберните
обычный вызов в `with ex.step(key, check=True):`. Оставьте действия
и чтения за пределами такого шага. Ошибки действия, источника данных
и записи прерывают сбор. Не выполняйте зависимое изменение после
нарушения его предусловия. Привязывайте видимый результат и независимое
чтение по отдельности.

Одного `expect_visible` недостаточно, чтобы подтвердить, что сообщение
появилось в видимой области экрана. Если это важно, измерьте его положение
до прокрутки. Читаемость после прокрутки проверяйте отдельно.

Шаги с неочевидной формой:

| Вызов | Что делает |
|---|---|
| `ex.dialog(BUTTON, accept=True, prompt=None)` | нажимает `BUTTON`, отвечает на открытый им `alert`/`confirm`/`prompt` и возвращает текст диалога; это не контекстный менеджер |
| `ex.download(LINK, "out/report.csv")` | нажимает `LINK`, сохраняет загрузку по указанному пути и возвращает имя файла, предложенное сайтом |
| `ex.upload(INPUT, ["fixtures/a.txt"])` | задаёт файлы поля выбора файла; пути передаются списком |
| `ex.popup(LINK)` | нажимает `LINK` и продолжает в открытой им вкладке; `ex.close_page()` возвращает назад |
| `with ex.frame(Target("css", "iframe#pay")):` | разрешает цели внутри фрейма до конца блока |
| `ex.expect_screenshot(baseline, baseline_digest=..., assertion_id=..., claim_id=...)` | сравнивает viewport с заранее записанным и проверенным эталоном (`testence[visual]`, см. reference `visual-regression` навыка `testence-author`); без эталона проверка inconclusive, но никогда не зелёная |

Открытый shadow DOM не требует особой цели: `Target("css", "my-widget button")`, цели по
роли и тексту проходят сквозь открытые shadow root. Цель `label=`, как `get_by_label` в
Playwright, сравнивается со всем текстом подписи; для `<label>Show <select>…</select></label>`
используйте `Target("role", "combobox", name="Show")` — упавший шаг без совпадений
перечисляет подходящие записи дерева доступности.

### Запрос, который вызывает шаг

Чтобы прочитать ответ на запрос, вызванный действием, не дожидаясь тишины в сети, оберните
действие:

```python
with ex.expect_request("/api/widgets", method="POST") as sent:
    ex.click(SAVE_BUTTON)
assert sent.response.status == 201
created_id = sent.response.json_body()["id"]     # needs capture_policy.network_bodies
```

Журнал сети отмечается до блока, поэтому прежний список или сохранение его не
удовлетворят. Если подходящий запрос не зафиксирован, блок падает.
При обрыве запроса сервер уже мог применить изменение. Прочитайте
состояние заново. Для метода, origin, correlation id или операции GraphQL передайте
`RequestExpectation`. `sent.response.mocked` истинно для ответа от `ex.route`.

Если несколько операций используют один адрес, укажите точное поле
запроса и строковый идентификатор из подготовки теста. Для синтетического
стенда с [захватом тел запросов](configuration.md#политика-сбора-evidence)
имя операции и идентификатор должны совпасть в одном запросе.

```python
from testence.oracle import RequestExpectation

save = RequestExpectation(
    "/graphql", "POST", origin=settings.base_url,
    graphql_operation="SaveWidget",
    correlation_id=widget.run_marker,
    correlation_path="variables.input.runMarker",
)
with ex.expect_request(save) as sent:
    ex.click(SAVE_BUTTON)
```

В Playwright для `graphql_operation` и `correlation_path` нужен JSON запроса.
Для `save_and_verify_state` обязателен JSON ответа даже при заранее заданном
ожидании. Если захват выключен, лимит байтов равен нулю или список типов
содержимого пуст, Testence до действия выдаёт `ValueError` с именем настройки
`capture_policy`. Фреймворк сам не включает захват. Даже при разрешённом
захвате отдельное тело может не попасть в журнал. Без тел по-прежнему
доступны проверки по методу и пути, по метке в URL и специальные проверки
удаления с ответом 204.

Для `correlation_path` подходит и запись `/variables/input/runMarker`.
Совпадение в соседнем поле, ответе или параметре URL не заменяет нужное
поле. Без пути Testence ищет строку в JSON запроса, параметре URL с
единственным значением или JSON ответа. Числа, логические значения и
`null` больше не приводятся к строке. Задайте путь, если метка может
встретиться в других полях.

Повтор ключа, бесконечность, NaN или синтаксическая ошибка в JSON
исключают получение идентификатора из этого тела. Для таких данных
`Response.json` и `NetRecord.json_body()` возвращают `None`. При превышении
лимита тело пропускается целиком. В сценарии сохраните проверку результата
на экране и независимое чтение состояния.

Передайте непустую часть URL и положительный целый таймаут в миллисекундах.
HTTP-метод вместо адреса, пробелы по краям или противоречивые методы
вызовут ошибку до действия. Метка движка должна быть целым числом от нуля
до текущей длины журнала. После сброса возьмите новую метку. Адаптеры
с `network_log()` должны возвращать саму запись `NetRecord` из отмеченного
интервала. Блок отклоняет неполный захват и неподтверждённый структурный
фильтр. Без журнала принадлежность записи интервалу независимо не проверить.

В общий срок ожидания Playwright входят получение ответа и проверка его
принадлежности во время ожидания. Если к моменту проверки сохранения запрос
после клика ещё не завершён, адаптер должен вернуть исходную запись.
Её позиция, метод и адрес должны сохраниться. Повторный запрос с тем же
методом и адресом до конца сверки или обновление статуса после таймаута
не позволяют подтвердить сохранение.

При наличии журнала `save_and_verify(expect_request=...)` требует одну
подходящую запись об изменении. Фоновые GET, HEAD, OPTIONS и TRACE
не подтверждают сохранение. Когда на одном адресе несколько операций,
используйте `save_and_verify_state` с уточнением нужного запроса.
Проверяйте и видимый результат, и сохранённое состояние свежим чтением.

Если из-за лимита Playwright потерял целую запись и совпадения нет,
ожидание в движке вызывает `NetworkCaptureError` из `testence.engine`.
Сохраните эту ошибку и проверьте префикс API и счётчики захвата.
В этом интервале нельзя доказать отсутствие запроса или единственность
записи. При потере только тела можно подсчитать запросы, но проверке
по JSON может не хватить данных.

### Ответы на запросы из теста

Поведение UI на ошибку сервера, пустой список или разорванное соединение трудно получить
на настоящем backend. `ex.route(pattern, ...)` отвечает на подходящие запросы из теста:

```python
ex.route("**/api/widgets", status=500, json={"detail": "boom"})
ex.click(SAVE_BUTTON)
ex.expect_text(ERROR_BANNER, "Could not save")       # the UI's own behaviour

ex.route("**/api/widgets*", json=[])                 # an empty list
ex.route("**/api/widgets", abort=True)               # a dropped connection
```

Каждая подмена записывается (`network.mocked`), а каждый ответ от неё помечается
`mocked` в журнале сети и pack. Подменённый ответ выглядит как ответ сервера, поэтому как
доказательство он отвергается: `save_and_verify_state` и `save_and_verify` падают с
«answered by ex.route or native Playwright», а не принимают его за мутацию.
Сохранность доказывайте на настоящем backend, а тесты с подменой ограничивайте тем,
что UI делает с ответом. `page.route` и `page.context.route`, зарегистрированные после
входа в `ex.native`, тоже наблюдаются: фактические `fulfill`/`abort` записывают
`network.mocked` с `source: native`; `continue_`/`fallback` сами по себе остаются
пропуском запроса. Обработчик может сработать после выхода из блока. Новые страницы
того же context наблюдаются; `unroute` принимает исходный handler, а независимый
`ApiClient.get_fresh` не подменяется. `route.fetch` с последующим `fulfill` всё равно
считается подменённым ответом, даже если fetch дошёл до сервера. HAR replay, service
workers, внешние перехватчики и маршруты, установленные до этого seam, не входят в
этот контракт наблюдения. Нужна capability `browser.network_mock`
([возможности движка](engine-capabilities.md)).

### Вкладка, которая пропускает живые обновления

Приложение с живыми обновлениями присылает изменения других клиентов по WebSocket.
Чтобы увидеть, что UI делает с устаревшими данными (правка строки, которую другой
клиент удалил, перенос в уже несуществующую папку), вкладка теста должна пропустить
эти сообщения, пока сервер продолжает меняться. `ex.ws_gate` задерживает кадры сервера
и не рвёт соединение:

```python
gate = ex.ws_gate("**/socket.io/**")        # before the page connects
ex.goto("/widgets")
gate.go_offline()                             # the tab stops receiving events
other.api.delete(f"/api/folders/{folder_id}") # another client changes the data
ex.click(MOVE_TO_FOLDER)                      # the tab acts on what it still shows
ex.expect_text(TOAST, "The folder no longer exists")
held = gate.go_online()                     # how many events the tab missed
```

Ставьте шлюз до того, как страница откроет сокет: шлюз действует только на сокеты,
открытые после него, а поставленный поверх открытого сокета падает. Он покрывает все
страницы сессии. Кадры клиента проходят всегда. В режиме offline `protocol="socket.io"`
(по умолчанию) задерживает пакеты событий и пропускает ping, pong, подтверждения и
пакеты подключения, поэтому клиент не переподключается; `protocol="raw"` задерживает
все кадры сервера; `drop=` вместо этого принимает предикат над одним кадром.
Задержанные кадры пропадают, как у настоящей вкладки, которая их пропустила.

Шлюз работает только пока тест внутри вызова браузера. Кадр, который сервер прислал,
пока тест ждал свой HTTP-клиент, ещё стоит в очереди, поэтому `go_offline` и
`go_online` сначала делают один round trip в браузер и решают судьбу очереди в том
состоянии, в котором кадры пришли. Для кадров, которые ещё в сети, передайте
`drain_ms`, выбранный по задержке доставки событий в продукте.

Задержанный кадр никогда не попадает в `wait_for_ws`. Каждая смена состояния — шаг и
событие `websocket.gated`, а в конце теста записывается итог со счётчиками. То, что
UI показывает в режиме offline, — его поведение на устаревших данных, а не
доказательство состояния сервера: его читайте независимым оракулом. Сырой
`route_web_socket` внутри `ex.native` тоже наблюдается и записывается с
`source: native`. Socket.IO через long polling, service workers и сокеты, открытые до
шлюза, не входят в этот контракт. Нужна capability `browser.websocket_mock`
([ADR-0035](../en/adr/0035-websocket-gate.md)).

## 5. Докажите, что тест правильно падает

Зелёный тест ещё не доказывает полезность assertion. Перед принятием сценария:

1. запустите его на исправном target;
2. внесите или временно сымитируйте поведение, которое он должен обнаружить;
3. проверьте, что ожидаемый assertion падает по ожидаемой причине;
4. восстановите target и снова получите зелёный тест.

Шаг 2 стоит записать как [негативный контроль](configuration.md#негативные-контроли):
тогда падение — это evidence, а не фраза в отчёте. Объявите контроль в
`testence.json`, примените его в тесте и выполните один прогон с ним:

```python
def test_created_widget_is_persisted(ex, testence_api, testence_control):
    if testence_control is not None and testence_control.name == "drop-save":
        ex.rewrite_response("*/api/widgets", lambda body: {**body, "id": None}, method="POST")
    ...
```

```bash
testence run --control drop-save -- tests_e2e/test_widgets.py -q
testence inspect runs/<run>
```

`inspect` показывает каждый claim, на который нацелен контроль, как `proven`,
`stayed_green` или `wrong_reason`. `ci evaluate --quality-mode proven` проверяет то же
самое против зелёного прогона ([CI](ci.md#требовать-доказательство-что-тесты-умеют-падать)).

Marker проверяется во время pytest collection. Во время выполнения его plan и claims
попадают в каждое событие теста, failure pack и HTML report. При ожидаемом падении
заполните созданный в pack `verdict.template.json`, сохраните как `verdict.json` и
проверьте связь с планом и доказательствами:

```bash
testence verdict validate runs/<run>/<test>/pack/verdict.json \
  --plan specs/widgets-create.md --json
```

Синтетические корпусы в `corpus/` и `bench/corpus/` применяют эту дисциплину к
самому фреймворку.

## 6. Пишите узко, проверяйте широко

Во время authoring запускайте один тест с долгоживущим attached browser:

```bash
python -m testence.dev_browser --profile staging
pytest tests_e2e/test_widgets.py -k created_widget --testence-profile staging-attached
```

Attached runs берут logged-in context launcher'а взаймы и не закрывают его после
завершения. На поддерживаемом real-React профиле это снизило p50 fresh process с
3,21 до 2,02 s; одноразовый старт browser окупается со второго повторного run.

Для тесного authoring loop сохраняйте тёплыми также Python и pytest:

```bash
testence watch --warm -w tests_e2e -w src -- \
  python -m pytest tests_e2e/test_widgets.py -k created_widget \
  --testence-profile staging-attached -q
```

Warm mode принимает только прямые команды `pytest` или `python -m pytest`. На каждой
итерации он создаёт новую pytest session, run id, engine attachment, writer и fixtures,
а перед повторным запуском выгружает импортированные проектные модули из выбранных
`-w` roots. Сам Testence остаётся загруженным, поэтому startup runner'а не оплачивается
снова.

Playwright/CDP engine connection также сохраняется между warm sessions. Изменение
settings заменяет его, а остановка watch закрывает. На поддерживаемом React-профиле это
снизило p50 steady bootstrap до 447 ms, а p50 всего run — до 1,13 s.

Для release и CI validation, а также suites с недокументированным process-global
state в сторонних plugins используйте обычный subprocess mode.

Перед merge несколько раз выполните полный suite на неизменном коде. Сравните:

- стабильность outcome;
- общее и пооперационное время ожидания;
- false-red controls;
- полноту evidence pack;
- успешность cleanup;
- serial и parallel результаты.

Включайте `pytest-xdist` только после появления per-worker namespaces в fixtures и
worker-specific offsets у всех machine-wide ресурсов.

## Типичные причины ошибок

- Presence assertion проходит на skeleton или placeholder rows.
- Устаревшая panel удовлетворяет общему условию «dialog открыт».
- Request успешно обработан сервером, но страница прерывает response.
- UI и API используют разные окна sort, filter или pagination.
- Нестрогое сравнение текста выбирает другой элемент или принимает временное значение.
- Повтор interaction скрывает дефект проглоченного первого клика.
- Silent locator healing перенаправляет тест на неверный control.

Testence записывает доказательства для этих случаев, но тест всё равно обязан
формулировать точное утверждение и осмысленный oracle.
