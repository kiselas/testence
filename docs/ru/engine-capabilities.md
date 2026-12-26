# Возможности engine и строгие действия

Проверьте выбранный backend до collection:

```bash
testence capabilities --project . --json
```

Команда выдаёт `testence/engine-capabilities/1`. Scenario в PlanSpec может потребовать
capabilities, например `browser.dom`, `browser.frames` или `browser.files`; если backend
не объявляет их все, collection завершается ошибкой до исполнения.

Playwright backend R1 объявляет lifecycle, session, navigation, DOM и open shadow DOM,
network/WebSocket, screenshot, accessibility, JavaScript, keyboard/focus/scroll,
frames, popups и вкладки, upload/download, dialogs, поддельные таймеры
(`browser.clock`, `ex.clock`), эмуляция контекста (`browser.emulation`), записываемая подмена запросов
(`browser.network_mock`, `ex.route`), записываемый шлюз WebSocket
(`browser.websocket_mock`, `ex.ws_gate`) и `browser.native` (`ex.native`). DSL использует strict locators: несколько
совпадений дают failure, пока автор явно не укажет `Target(..., nth=N)`. `fast=True` —
явное ослабление actionability. Оно записывается в `step.start` и переводит иначе
verified attempt в `unverified` для review.

Если для подготовки сценария нужна новая страница с сервера, используйте
`ex.goto(url)`. Он сразу загрузит документ. Выбирайте `ex.open(route, intent=None)`
(`browser.navigation`), когда подходит клиентский переход и допустима полная
загрузка. Если проверяете ссылку или кнопку, нажмите на неё и проверьте
результат на экране.

Когда на странице внутри `base_url` уже есть содержимое, для перехода
внутри той же базы `open` добавляет адрес в историю и отправляет событие
`popstate`. Любое замеченное за 500 мс изменение DOM может дать результат
`navigate`. При этом сохраняется состояние смонтированных компонентов.
Без изменений движок загружает документ (`goto`). При первом открытии,
пустой странице или переходе за пределы базы сразу выполняется `goto`.
Результат также попадает в поле `navigation` события `step.end`.

Например, на прежнем экране могут обновиться часы. Всегда проверяйте видимое
значение, характерное для нужной страницы, например номер счёта из данных
теста. Адрес и результат `navigate` сами по себе не подтверждают открытие
счёта. При поиске задержек проверьте, следует ли за `open(navigate)` в
`engine.wait_ledger()` загрузка `goto` в том же шаге. Отдельная запись `goto` возможна
и при прямой загрузке без ожидания роутера.

После загрузки документа движок проверяет, отрисовало ли приложение хоть что-то
(`wait_until_rendered`). Под DSL проверка ждёт следующего шага: шаг с target её
пропускает, потому что ожидание собственного элемента — более сильный сигнал готовности
(`wait_until_rendered(skipped)` в журнале ожиданий); шаг без target (проверка URL,
скриншот, oracle, `ex.native`) сначала выполняет её; проверка, которая осталась к концу
теста, выполняется тогда. Движок, вызванный напрямую без DSL, проверяет сразу после
`goto`, как раньше, а прямой вызов движка после отложенной проверки (вне шага DSL)
сначала выполняет её.

`ex.reset_storage(keys, intent=None, *, session=False)` (`session`) удаляет названные
ключи `localStorage` (или `sessionStorage`) и возвращает, сколько из них было задано;
при `page_reuse: module` очищает то, что предыдущий тест оставил на общей вкладке.

`ex.expect_settled(target, intent=None, *, timeout_ms=None)` (`browser.dom`) ждёт,
пока `getBoundingClientRect` цели не совпадёт в двух кадрах `requestAnimationFrame`
подряд и прямоугольник не окажется целиком внутри viewport. Применяйте перед замером
всего, что выезжает с анимацией: выдвижная панель видима с первого кадра, поэтому её
ширина после `expect_visible` — ширина переходного состояния. Кадры считаются в
странице за один round trip; ожидание — запись `expect_settled` в журнале ожиданий.
Элемент, который не останавливается или остаётся вне viewport, падает как assertion с
последним прямоугольником в сообщении.

Внутри `with ex.frame(...)` locator actions, `eval_js` и `wait_for_predicate_js`
используют один активный iframe. После выхода восстанавливается предыдущий page или
вложенный frame scope. Операции с session и network остаются page-level.

Adapter может реализовать `CapabilityProvider`, `LifecycleEngine` и `EvidenceEngine`
без импорта Playwright. Platform-neutral fake проверяет lifecycle, evidence и export,
а browser action возвращает `UnsupportedCapability` с operation, required capability
и available set. Старые custom engines сохраняют прежний composite interface как путь
миграции, но не считаются conformant до объявления capabilities.

## Читалки

Читалка возвращает тесту то, что показывает страница, одним записанным шагом с
описанием совпадений цели при падении. Она строга, как клик: цель, совпавшая с двумя
элементами, падает и называет оба. Шаг пишет, сколько прочитано (`read` в его
`step.end`: знаки, элементы, размер рамки), но не само значение, и оставляет страницу
пригодной для передачи следующему тесту при `page_reuse: module`; `ex.native` этого не
делает.

| Читалка | Возвращает | Ждёт |
|---|---|---|
| `ex.text(target)` | видимый текст одного элемента | элемента |
| `ex.texts(target, minimum=1)` | тексты всех совпадений в порядке документа | `minimum` совпадений; `0` читает, что есть |
| `ex.count(target)` | сколько элементов совпадает сейчас | нет (ждать число — `expect_count`) |
| `ex.is_visible(target)` | виден ли один элемент сейчас | нет |
| `ex.attribute(target, name)` | атрибут или `None` | элемента |
| `ex.box(target, settled=False)` | `Box` (`x`, `y`, `width`, `height`, `right`, `bottom`, `center`) | видимого элемента; `settled=True` — ещё и остановки |
| `ex.boxes(target, minimum=1)` | рамки всех видимых совпадений | `minimum` совпадений |
| `ex.url()` | адрес текущей страницы | нет |
| `ex.storage_item(key, session=False)` | одно значение `localStorage` (`sessionStorage`) или `None` | нет |
| `ex.read_js(intent, function, arg=None, target=None)` | результат функции JavaScript; с `target` — `function(element, arg)` на его единственном элементе | элемента, если есть цель |

`read_js` — для того, чего не выражает ни одна читалка: вычисленный стиль, значение,
которое продукт держит в глобальной переменной. Функция только читает: всё, что меняет
страницу, — действие или `ex.native`, потому что страница, изменённая читалкой, всё равно
будет передана дальше. Координаты — CSS-пиксели окна страницы, те же, что у указателя.

Для `ex.texts` положительный минимум относится к возвращённому списку.
Готовый список Playwright читает за одно обращение. Если строк мало,
движок ждёт нужную строку в пределах оставшегося времени и читает
список заново. Если строк снова меньше минимума, шаг завершается ошибкой.
При нулевом минимуме сохраняется одно немедленное чтение. В число
совпадений входят строки с пустым текстом.

## Действия сверх клика и ввода

| Действие | Что делает |
|---|---|
| `ex.double_click(target)`, `ex.right_click(target)` | двойной клик (открыть узел схемы, сбросить столбец); правый клик (контекстное меню) |
| `ex.click(target, modifiers=["Control"])` | клик с зажатыми клавишами: `Alt`, `Control`, `ControlOrMeta`, `Meta`, `Shift` |
| `ex.drag_by(target, dx, dy=0, steps=8)` | нажать в центре, сдвинуть на смещение за `steps` движений, отпустить: край панели, граница столбца, ползунок |
| `ex.drag(source, destination, html5=True, handle=None)` | события HTML5 drag-and-drop с кадром между ними и одним `DataTransfer`, после mousedown на `handle`: строки вне окна, `draggable`, который включает ручка |
| `ex.type(target, text, delay_ms=0)` | клавиша за клавишей с позиции курсора: редакторы, маски, поля, которые реагируют на каждую клавишу |
| `ex.set_viewport(width, height)`, `ex.viewport()` | размер окна этой страницы (`browser.emulation`); прочитать его |
| `ex.reload()` | загрузить текущий документ заново; ждёт отрисовки, как `goto` |
| `ex.set_storage({...}, session=False)` | ключи `localStorage` (`sessionStorage`); до первой навигации — для каждого документа |
| `ex.new_page(url=None)` | вторая вкладка той же учётки, становится текущей и выходит вперёд: другой клиент того же пользователя. Назад — `ex.switch_page(0)` или `ex.close_page()` |

Набранный текст и значения storage в журнал не попадают. Страница, у которой поменяли
окно или открыли вкладку `ex.new_page`, не передаётся следующему тесту при
`page_reuse: module`. `ex.switch_page` выводит вкладку вперёд: фоновая вкладка может не
дорисоваться.

## Прямой Playwright: `ex.native`

Если DSL не выражает взаимодействие, `ex.native` передаёт `Page` Playwright внутри одного
записанного шага:

```python
with ex.native("расписаться на панели подписи") as page:
    box = page.locator("canvas#signature").bounding_box()
    page.mouse.move(box["x"] + 10, box["y"] + 10)
    page.mouse.down()
    page.mouse.move(box["x"] + 120, box["y"] + 40, steps=8)
    page.mouse.up()
ex.expect_enabled(Target("role", "button", name="Submit"))
```

Шаг несёт intent, длительность и возможное падение, как любой другой, а событие ledger
`native.used` отмечает, что действия внутри не записывались по одному. Падение внутри
даёт обычный pack; healing не предлагается, потому что цель не проходила через DSL.
Блок работает в странице, а не в активном `ex.frame`; для фреймов внутри используйте
`page.frame_locator(...)`. Движок без capability `browser.native` отказывает до запуска
блока ([ADR-0027](adr/0027-native-escape-hatch.md)).
