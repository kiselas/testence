# ND-LAB-06 · CORE-284 / S8-192–193

## Proposal

A reviewed UI plan can require sending a file and still accept the same
state after an API write and a click. Extend ordered UI actions with an
opt-in `upload` bound to a specific picker after a successful UI observation.
Keep existing plans compatible. Require a single nonempty selection in
the same browser context. Reject clears, duplicate selections, failed
dispatches and stale evidence. Record no filenames or bytes on the
operation. Preserve the independent fresh content and visible checks.

Acceptance on a local synthetic page requires five real submissions, rejection
of all five single omissions and 40 span mutations, and rejection of an API
substitution with passing UI and independent reads. Exercise failed and
cleared pickers and reviewed plan validation. See the [original experiment](../../2026-12-21/learner-cycle/practice.md).

## Проверка на локальных данных

23 декабря 2026 года, ветка `codex/nextdish-observation-lab`, родитель
`87a795b`, окружение и функция `Invoke-SerialLab` из [ND-LAB-05](../ND-LAB-05/README.md).
Изменены `src/testence/dsl/steps.py`, `src/testence/ui_policy.py`,
`src/testence/contracts/schemas/evidence.schema.json`, руководства
`docs/{en,ru}/{ui-quality,evidence-schema}.md`, тесты
`tests/test_{ui_upload,ui_transitions,step_operation}.py`.

План `files`, проект `shop`, сценарий `submit`. Для требования `upload`
проверяются состояние Ready (`a.0`) и пять разных видимых подтверждений
Stored 1…5 (`a.1`…`a.5`). Для `download` обязательны `bytes.1`…`bytes.5`.
Каждый свежий GET отдельно сравнивается с исходными ASCII-данными.
Сервер отдаёт тело при наличии синтетического заголовка читателя и
`Pragma: no-cache`. Это не проверка полномочий реального пользователя.
UI и API имеют разные ID. Нечётные отправки требуют строгого перехода,
чётные — `actions_after`. Каждый раз граница задаётся предыдущим
результатом. Для обычной загрузки пустой список остаётся очисткой поля.

В новом правиле требуются непустой выбор, успешный вызов встроенного
движка, согласованные начало и конец без дочерних шагов, точная цель,
контекст браузера и отсутствие ослаблений. Повторный выбор или очистка
того же поля в окне нарушают правило. В журнале метаданных нет имён
файлов или байтов. В случае ошибки метода остаётся тип исключения
вместо исходного сообщения, которое может раскрывать путь. Внешние трассы,
снимки, явные названия шагов и локаторы требуют отдельной проверки.

### Обнаруженный дефект

В раннем варианте проверка действия принимала подмену, если до клика
сохранение уже выполнил API-клиент теста. Браузер отправлял выбранный
файл и получал 409 за повтор, но неисправный UI подтверждал успех по GET.
В `$z/mix/file-form0/runs/r-20261223-114306-2fbebf/run.jsonl` обе
подмены пропущены при первоначальном ревью. Тест
`test_api_write_between_real_selection_and_click` ожидал две ошибки,
получил пустой список. Повторная оценка того же журнала после исправления
показала ошибки для `a.2` и `a.3`.

Теперь все строгие `transition_from` и окна с `upload` отклоняют
зарегистрированные `api.request` кроме GET, HEAD и OPTIONS с конца
предыдущей проверки до завершения результата. Это изменение поведения
для планов с промежуточным POST, даже если операция предназначена для
чтения. POST приложения из браузера под это правило не попадает.
Обычные правила `actions_after` без загрузки сохраняют прежнюю семантику.
Вызовы стороннего клиента, запросы вне окна, побочные эффекты GET,
другой локатор того же поля и изменения доверенного журнала не исключены.
Нельзя заключить из одного выбора, что нужный файл дошёл до сервера.
Для доказательства записи по сетевому пути есть отдельный контракт
[проверки сохранения](../../../en/ui-quality.md#prove-a-save).

### Результаты

Журналы под `$z/ut3/file-form0/runs/<run_id>/run.jsonl`. Во всех
четырёх случаях pytest внутри стенда вернул 0 и прошли 11 проверок.
Проверка защищённого плана выполнена локально через `evaluate_ci`
без запуска CI/CD. Результат с ошибками даёт код качества 10.

| Режим | Run ID | Результат ревью |
|---|---|---|
| api | r-20261223-114811-fab136 | В окне a.2 перед кликом s6 отсутствует upload |
| clear | r-20261223-114814-dee95a | Выбор s6 и очистка s7 в окне a.2 |
| mixed | r-20261223-114817-831a51 | POST клиента между s6 и s7, s9 и s10, отклонены a.2 и a.3 |
| browser | r-20261223-114822-f5a5ca | Пять загрузок, подтверждений и скачиваний, код 0 |

Удаления пяти пар и 18 изменений на каждую пару обнаружены, включая
40 подмен по исходной методике S8-193. Проверены также подмена логического
значения единицей, контекст, источник, класс движка и дочерние шаги.
На реальном Chromium отсутствующий локальный файл дал `raised`, статус
`fail`, без имени файла в журнале. Отказы по capability и при поиске
метода дают `not_called`.

[boundaries.py](boundaries.py) проверяет все 47 позиций между
наблюдениями, включая шаг результата. Для каждой позиции разрешены
три метода чтения, отклонены POST, PUT, PATCH, DELETE и неопределённый
метод. Итог 141 разрешён, 235 отклонены с точным ID. Обнаружены
11 из 11 отдельных удалений обязательных наблюдений, включая пять API.
Проверка целого корректного журнала из 83 событий в памяти 500 раз
заняла 0,202 мс по медиане и 0,271 мс по p95 на один вызов.
Загрузка модели и чтение файла вне таймера. Копии событий не записывались
обратно в журнал.

```powershell
# Первая серия без смешанной подмены, 6 прошли за 10,14 с
Invoke-SerialLab { uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/ut" --tb=short tests/test_ui_upload.py *> "$z/ut.log" }
# Добавлен контроль до исправления, 1 отказ за 5,57 с
Invoke-SerialLab { uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/mix" --tb=short tests/test_ui_upload.py -k api_write *> "$z/mix.log" }
# После исправления 128 за 42,64 с
Invoke-SerialLab { uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/ut2" --tb=short tests/test_ui_upload.py tests/test_step_operation.py tests/test_ui_transitions.py tests/test_ui_action_windows.py tests/test_ui_policy.py *> "$z/ut2.log" }
# После расширения проверок 236 за 50,78 с
Invoke-SerialLab { uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/ut3" --tb=short tests/test_ui_upload.py tests/test_step_operation.py tests/test_ui_transitions.py tests/test_ui_action_windows.py tests/test_ui_policy.py tests/test_fingerprint_reuse.py tests/test_fingerprint_roles.py tests/test_outcome_snapshot.py tests/test_role_detachment.py *> "$z/ut3.log" }
uv run --no-sync python docs/audits/2026-12-23/ND-LAB-06/boundaries.py "$z/ut3/file-form0/runs/r-20261223-114822-f5a5ca" | Tee-Object "$z/boundaries.log"
```

Следующий воспроизводимый шаг — последняя серия с новым `--basetemp`
и запуск `boundaries.py` на свежем журнале варианта browser. Для
реального продукта остаются открыты авторизация скачивания и
независимое подтверждение происхождения байтов. NextDish не менялся.
