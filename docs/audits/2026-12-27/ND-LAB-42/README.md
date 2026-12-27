# ND-LAB-42 · К какой попытке относится запрос клиента

27 декабря 2026 года, `codex/nextdish-observation-lab`, база `82c9ad2`,
изменение `b329160`. Windows 11 build 26300, CPython 3.13.11, Playwright
1.62.0, Chromium headless, только локальные синтетические данные.
Продолжение [ND-LAB-41](../ND-LAB-41/README.md). В соседней S8-409
(`dcd1625`) проверяются границы попыток при сравнении нагрузки. Здесь
вопрос касается собственно оценки UI и отображения вызовов в отчёте.

## Воспроизведение

[readback.py](../ND-LAB-41/readback.py) читает два настоящих журнала
`r-20261227-101111-cc3c86` и `r-20261227-101739-dca998`. В попытке
`save[repaired]` два утверждения. `visible/a.visible` на seq 59 видит
Saved, а GET на 61 всё ещё возвращает `stored=false`. На 62 тест сам
записывает состояние, что позволяет пройти `stored/a.stored` на 66.
В `before.log` уже отклоняется исходная подмена. Подмена полей
принадлежности POST после чтения журнала выявляет другой дефект.

- Изменение только `proof_id` оставляло ошибку в результате попытки,
  но внешняя сверка плана уже не находила запись.
- Изменение `attempt_id` порождало третью строку `not_run` в отчёте.
  Успешная попытка `repaired` становилась подтверждённой.
- Если заменить идентификаторы владельца на данные уже завершившегося
  `reference`, обе попытки получали `verified`, список ошибок был пуст.

Исходники JSONL не менялись. Хеши сверены до и после опыта. Это проверка
устойчивости к противоречивым полям в памяти, не обход манифеста.

## Изменение

[RequestOwners](../../../../src/testence/evidence/reconcile.py) отслеживает
открытую попытку каждого воркера. Для `api.request` внутри попытки ключ
группировки берётся у её `test.start`. В проверку по-прежнему передаётся
сам запрос со всеми исходными полями. Это исключает перенос в чужую группу
и сохраняет позицию запроса внутри интервала действия. Такое же правило
используется в [отчёте](../../../../src/testence/export/_model.py) и при
[внешней проверке](../../../../src/testence/ui_policy.py), включая новую
проверку уже загруженного изменяемого отчёта. Между вызовами состояние
не хранится. [Оценка UI](../../../../src/testence/assurance.py)
сопоставляет идентичность клиента с началом попытки. Расхождение
не позволяет использовать даже ответ чтения как подтверждённое
доказательство. Описание на [русском](../../../ru/evidence-schema.md)
и [английском](../../../en/evidence-schema.md).

[Тесты](../../../../tests/test_persistence.py) проверяют обе оценки,
положение вызова в отчёте, неизменность полей, чередование двух воркеров,
допустимую подготовку перед кликом и служебную запись вне теста.
В `red.log` на базе четыре падения и два успешных контроля за 7,17 с.
В `green.log` после привязки 248 тестов прошли за 98,43 с. После
оптимизации и добавления шести проверок полей чтения `candidate.log`
содержит 66 успешных тестов за 18,54 с. В `after.log` для обоих
журналов во всех шести режимах осталось два исполнения `passed`.
Оценка `reference` остаётся `verified`, `repaired` получает `unverified`.
Сохраняется причина `unexpected test API request between click and fresh read`
для `a.stored`. При расхождении полей также указано
`test API request belongs to a different attempt`.

## Стоимость обработки журнала

Первый вариант без ускорения разбора на четырёх успешных сохранениях
замедлил медиану согласования на 10,59% и построения отчёта на 11,02%
(`first.log`). В двух местах повторялась сборка одного и того же ключа.
Теперь `attempt_key` читает четыре поля сразу и объединяет строки без
промежуточного преобразования каждой. Для отсутствующих полей сохранена
резервная привязка. В оценке UI поля для сравнения с началом попытки
извлекаются вместе, опциональный `attempt` проверяется отдельно.
Предварительная серия `fast.log` дала −12,07% и −16,88% соответственно,
при этом полный путь от чтения до решения занял на 6,67% больше времени.
Изменения в логике ожиданий, кешировании ответов или браузерном движке
отсутствуют.

[review.py](review.py) сравнивает два снимка из git. Восемь пар на архив
со сменой порядка, каждый замер в новом процессе. На каждой стороне
80 повторов на этап для `fresh-valid` и 18 для смешанного запуска.
Согласование и сборка отчёта получают одни и те же события. Сборка
сама включает согласование. План проверяется также на готовой модели.
Полный путь перечитывает файлы с проверкой целостности и создаёт
модель заново. Времена этапов пересекаются. Сверены проекции событий,
модели тестов и результаты сверки плана. В первых двух опытах до
добавления смешанного режима в хеш не входил пустой список ошибок.

Финальные серии `final.log` и `mixed.log`, медианы в мс. Первая
пара столбцов относится к 201 событию и четырём попыткам. Вторая
к 780 событиям и 22 попыткам. Сырые значения в `final/times.json` и
`mixed/times.json`.

| Этап | 4 до | 4 после | 22 до | 22 после |
|---|---:|---:|---:|---:|
| Согласование | 1,252 | 1,147 | 6,168 | 6,497 |
| Модель с согласованием | 1,997 | 2,149 | 10,340 | 10,810 |
| Сверка готовой модели с планом | 0,817 | 0,847 | 4,193 | 4,058 |
| От чтения файлов до решения | 16,316 | 16,570 | 45,922 | 45,633 |

Полный путь изменился на +1,55% и −0,63% соответственно. Создание
модели на обеих финальных выборках подорожало на 0,15 и 0,47 мс.
Устойчивого ускорения от замены сборки ключа не установлено.
Оставлено единое построение ключа для согласования и отчёта.

## Четыре воркера и перенос запроса

[Измеритель ND-LAB-41](../ND-LAB-41/pairs.py) теперь принимает
необязательную пару ревизий. Матрица из 22 вариантов прежняя, включая
`client-repair`. Из двух версий пакета в обеих требуется один и тот же
результат. Шесть пар, порядок меняется после каждой пары. Измерение
начинается перед запуском процесса, включает сервер, pytest, сверку с
планом, проверки доказательств и завершение. Время подготовки снимков
из git не входит. Время в секундах из `pairs.log` и `pairs/times.json`.

| Пара | Порядок | A, `82c9ad2` | B, `b329160` |
|---|---|---:|---:|
| 0 | AB | 12,574 | 13,509 |
| 1 | BA | 12,281 | 12,748 |
| 2 | AB | 12,943 | 12,630 |
| 3 | BA | 13,076 | 12,267 |
| 4 | AB | 11,989 | 13,134 |
| 5 | BA | 12,831 | 13,143 |
| Медиана | | 12,703 | 12,941 |
| Сумма | | 75,694 | 77,431 |

B быстрее дважды из шести. Медиана парных разностей +390 мс, изменение
медианы +1,87%, суммы +2,29%. Это ниже порога 3% для медианы из
[ADR 0040](../../../en/adr/0040-reviewed-persistence.md), однако
ускорения полного прогона нет. Вариант B сохранён ради закрытия дефекта.

[verify.py](verify.py) сверяет все проекции из ND-LAB-41. В `verify.log`
у каждого запуска 44 утверждения, 24 записи на сервере и от 63 до 69
чтений из-за опроса с прежними сроками. Совпали ID, дайджесты, порядок,
методы и результаты. В каждой версии по четыре подтверждённых варианта,
16 неподтверждённых, `lost` остаётся `violated`, `offline` —
`inconclusive`. Включая `other-write`, три специально испорченных
сценария по-прежнему дают pytest 1, локальная оценка качества 10.
Последние журналы `pairs/p5-b329160/runs/fresh-p5-b329160` и
`pairs/p5-82c9ad2/runs/fresh-p5-82c9ad2`, включая `run-gw0.jsonl` …
`run-gw3.jsonl` и `run.jsonl`. Сводки `result.json`, `ci.json`
и `pytest.log` лежат рядом с соответствующим каталогом `runs`.

Для каждой из 12 записей матрицы новый код также проверил две копии
с изменёнными полями владельца POST. Доноры — последняя завершившаяся
попытка этого воркера и завершившаяся попытка другого воркера. Поле
воркера, положение запроса и его ID не меняются. Во всех 24 случаях
`client-repair` получает обе причины отказа. Внешняя проверка двух
одинаковых планов возвращает равные списки ошибок. Прочие 21 модель
на каждой копии полностью совпали с исходными, включая шаги.

Границы вывода — сохранённый порядок событий, достоверный воркер и
нормальные границы попыток на нём. Искажение самого воркера, подмена
границ, произвольные неучтённые HTTP-клиенты и изменение данных через
GET не исследовались. Проверка манифеста остаётся необходимой.

## Где тратится время Playwright

[phases.py](phases.py) разделяет фазы движка по 12 журналам. `phases.log`
даёт исходную агрегацию, `split.log` дополнительно разделяет страницы
владельца и тестов. p95 по ближайшему рангу. Времена разных воркеров
пересекаются. Создание страницы входит в настройку контекста. Складывать
показатели как время прогона нельзя.

| Операция | Число | Медиана, мс | p95, мс | Сумма, с |
|---|---:|---:|---:|---:|
| Создание страницы владельца | 48 | 620,65 | 725,7 | 29,782 |
| Создание страницы теста | 264 | 343,85 | 667,0 | 99,742 |
| Создание контекста | 312 | 26,8 | 47,2 | 8,722 |
| Переход на форму | 264 | 115,25 | 236,6 | 34,201 |
| Клик | 264 | 92,0 | 137,7 | 24,997 |
| Проверка сообщения | 264 | 26,1 | 86,8 | 9,455 |

В каждом запуске до 22 страниц тестов на соответствующих воркерах
созданы четыре страницы владельцев. В `fresh-p0-b329160` на gw0
событие 10 фиксирует 667 мс на первую страницу. Событие 17
фиксирует ещё 447,3 мс на страницу первой попытки `other-write`.
Фикстура [владельца](../../../../src/testence/pytest_plugin.py)
вызывает `owner.start()`, затем для каждого теста `owner.sibling()`.
[Playwright](../../../../src/testence/engine/playwright_cdp.py)
в обоих случаях конфигурирует отдельную страницу. Сумма создания
страниц тестов у B на 4,717 с выше, чем у A. Эта вариация вне
чтения доказательств мешает приписывать разницу полного времени
согласованию журналов.

Следующая гипотеза ND-LAB-43 — в режиме повторного использования
браузера запускать у владельца только драйвер и процесс. Измерить
перенос затрат в первую попытку и закрытие, сохранив отдельный
контекст, перехват событий и ограничения каждого теста, второй
пользовательский сеанс, трассировки, видео и перезапуск после
дедлайна. Начать с `uv run --no-sync pytest -q tests/test_browser_reuse.py`
под общей блокировкой. Сравнить полное время на тех же четырёх воркерах.
Медиана 620,65 мс пока показывает стоимость операции, экономия не доказана.

## Регрессия и команды

Полный набор в новом процессе на `b329160`, `full.log` и
`runs/r-20261227-105927-c1a473/run.jsonl`. Прошли 3134 теста за
1796,97 с. Прежнее предупреждение `pytest_plugin.py:768` в контроле
`test_pytest_id_escapes_are_a_known_form`. В `examples.log` и
`runs/r-20261227-112927-3cbcad/run.jsonl` прошли пять примеров за
11,72 с. Четыре пропуска основного набора и один пропуск примеров
сверены по `test.end` с `r-20261227-093958-ac07f5` и
`r-20261227-101052-39312e` из ND-LAB-40. Это две проверки файловых
ссылок, две проверки дерева процессов и `test_pack_assembly_demo`.
Ruff format и Ruff check прошли на 440 файлах, mypy на 141 файле.
В `docs.log` 14 проверок документации прошли за 1,85 с.

Артефакты под `outputs/nd-lab42`. Для нового прогона нужен пустой путь
`$z` и синтетические журналы ND-LAB-40 и ND-LAB-41. До исправления
[повторное чтение](../ND-LAB-41/readback.py) писало `before.log`,
после него `after.log`. Предварительные команды на соответствующих
этапах вместо `candidate` и `final`, внутри такой же блокировки.

```powershell
uv run --no-sync pytest -q tests/test_persistence.py -k 'stays_with_active or isolated_by_worker' -p no:cacheprovider --basetemp="$z/red" --tb=short --durations=3 *> "$z/red.log"
uv run --no-sync pytest -q tests/test_persistence.py tests/test_ui_action_windows.py tests/test_ui_transitions.py tests/test_ui_together.py tests/test_assurance.py tests/test_api_request_evidence.py -p no:cacheprovider --basetemp="$z/green" --tb=short --durations=3 *> "$z/green.log"
uv run --no-sync python -B "$d/review.py" "$z/first" current "$z/green/proof0/valid/runs/fresh-valid" *> "$z/first.log"
uv run --no-sync python -B "$d/review.py" "$z/fast" current "$z/green/proof0/valid/runs/fresh-valid" *> "$z/fast.log"
```

Итоговые команды приведены ниже. Внешний стенд и CI не используются.

```powershell
$ErrorActionPreference='Stop'
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-27/ND-LAB-42'
$z="$PWD/outputs/nd-lab42"
New-Item -ItemType Directory -Path "$z/tmp" | Out-Null
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
function Invoke-SerialLab([scriptblock]$body) {
    $path='D:/Projects/testence-s873/outputs/s8155-20261221/serial-lab.lock'
    $until=(Get-Date).AddMinutes(100)
    while($true){
        try {
            $lock=[IO.File]::Open($path,'OpenOrCreate','ReadWrite','None')
            break
        } catch [IO.IOException] {
            if ((Get-Date) -ge $until) {throw}
            Start-Sleep -Seconds 4
        }
    }
    try { & $body } finally { $lock.Dispose() }
}
$original=$env:NO_PROXY

Invoke-SerialLab {
uv run --no-sync ruff format --check src tests bench scripts examples
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync ruff check src tests bench scripts examples
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync mypy src scripts
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync python -B "$d/../ND-LAB-41/readback.py" outputs/nd-lab40/repair outputs/nd-lab41/repair *> "$z/after.log"
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync pytest -q tests/test_persistence.py -p no:cacheprovider --basetemp="$z/candidate" --tb=short --durations=3 *> "$z/candidate.log"
$r=$LASTEXITCODE
Get-Content "$z/candidate.log" -Tail 18
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/full" --tb=short --durations=12 *> "$z/full.log"
$r=$LASTEXITCODE
Get-Content "$z/full.log" -Tail 18
if($r){exit $r}
uv run --no-sync pytest examples -q --testence-headless -p no:cacheprovider --basetemp="$z/examples" --tb=short *> "$z/examples.log"
Get-Content "$z/examples.log" -Tail 6
if($LASTEXITCODE){exit $LASTEXITCODE}
}
$env:NO_PROXY='127.0.0.1,localhost'
Invoke-SerialLab {
uv run --no-sync python -B "$d/../ND-LAB-41/pairs.py" "$z/pairs" 82c9ad2 b329160 *> "$z/pairs.log"
$r=$LASTEXITCODE
Get-Content "$z/pairs.log" -Tail 16
if($r){exit $r}
}
$env:NO_PROXY=$original
Invoke-SerialLab {
uv run --no-sync python -B "$d/verify.py" "$z/pairs" *> "$z/verify.log"
$r=$LASTEXITCODE
Get-Content "$z/verify.log" -Tail 16
if($r){exit $r}
uv run --no-sync python -B "$d/phases.py" "$z/pairs" *> "$z/split.log"
$r=$LASTEXITCODE
Get-Content "$z/split.log" -Tail 30
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/review.py" "$z/final" b329160 "$z/green/proof0/valid/runs/fresh-valid" *> "$z/final.log"
$r=$LASTEXITCODE
Get-Content "$z/final.log" -Tail 10
if($r){exit $r}
uv run --no-sync python -B "$d/review.py" "$z/mixed" b329160 "$z/pairs/p0-b329160/runs/fresh-p0-b329160" *> "$z/mixed.log"
$r=$LASTEXITCODE
Get-Content "$z/mixed.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
$dirs='src','tests','bench','scripts','examples','docs/audits/2026-12-27/ND-LAB-41/pairs.py','docs/audits/2026-12-27/ND-LAB-42'
uv run --no-sync ruff format --check @dirs
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync ruff check @dirs
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync mypy src scripts
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync pytest -q tests/test_documentation.py -p no:cacheprovider --basetemp="$z/tmp/docs" --tb=short *> "$z/docs.log"
Get-Content "$z/docs.log" -Tail 4
if($LASTEXITCODE){exit $LASTEXITCODE}
}
```
