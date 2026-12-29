# ND-LAB-58 · Ошибка чтения отпечатка после успешного действия

27 декабря 2026 года, ветка `codex/nextdish-observation-lab`. База
`f1ed718`, изменение ядра `798e1c0`. Windows 11 build 26300, CPython
3.13.11, Playwright 1.62.0, Chromium 151.0.7922.34 headless.
Локальные страницы и loopback. У соседней сессии S8-443 и S8-444
инвентаризация экранов. Здесь рассматриваем один шаг и его диагностику.

В [ND-LAB-57](../ND-LAB-57/README.md) две из 10 560 попыток
чтения отпечатка вернули пустой результат при наличии кнопки.
Тайм-аут, отсутствие цели и некорректный снимок выглядели в журнале
одинаково. Новое поле `step.end.fingerprint_issue` отличает сбой
чтения от обычного пустого результата. Оно не влияет на статус
действия, обязательность проверки или вердикт по сохранению.

## Что изменилось

- `src/testence/engine/protocol.py` определяет `FingerprintIssue`.
  При ошибке этот пустой словарь хранит причину как отдельный атрибут.
  Сравнение с `{}`, логическое значение и JSON остаются прежними.
  Точный тип на пути ошибки теперь подкласс `dict`. Нет общего
  изменяемого признака «последняя ошибка» в движке.
- `src/testence/engine/playwright_cdp.py` сохраняет код `timeout` при
  исключении тайм-аута Playwright, `read-error` при другом исключении
  и `invalid` для некорректной структуры или несовпадающего testid.
  При отсутствии результата или отсоединённом узле возвращается
  обычный пустой словарь без заключения о причинах.
- `src/testence/dsl/steps.py` добавляет код только в запись завершения
  текущего шага. Содержимое отклонённого снимка и исключения не пишется.
  Диагностика не повторяется. Предыдущий эталон остаётся в хранилище.
  На пути `once` с сохранённым отпечатком действует прежняя отметка
  `fingerprint_kept`. Схема описана на [русском](../../../ru/evidence-schema.md)
  и [английском](../../../en/evidence-schema.md).

[Тесты](../../../../tests/test_fingerprint_reuse.py) на исходной версии
воспроизвели три ошибки на s2. При каждом искусственном дефекте причина
была пустой. После правки проверены один доверенный клик, сохранность
эталона, отсутствие постороннего текста в журнале, отдельное утверждение
`order/visible` и отсутствие переноса причины на следующий шаг. Отдельно
проверены несовпадающий testid и последующее исчезновение элемента.

[Живой контроль](live.py) задерживает только второй диагностический
запрос на 700 мс в изолированном движке. Лимит чтения 500 мс не меняется.
Один настоящий клик Save меняет ID кнопки. Предыдущий отпечаток `ready`
сохраняется. В обоих случаях у s2 статус `ok`, операция вернулась и
записана причина `timeout`. Длительности шагов с самим кликом 728,7 и
850,2 мс. По два диагностических обращения к кнопке на документ,
включая начальное чтение. В `live/right/run.jsonl` проверка
`visible/a.visible` читает Saved на s3 и проходит. В
`live/wrong/run.jsonl` на странице Rejected, то же утверждение падает
с исходным ожиданием Saved. Код выхода обвязки 0 означает совпадение
с обоими заданными исходами.

## Где ждал браузер

[Измеритель](tasks.py) добавляет `PerformanceObserver` для `longtask`
к наблюдателю ND-LAB-57. Учитываются записи, полученные через callback
и `takeRecords` перед отключением. Команды CDP сопоставляются с ID
вызова Playwright и с четырьмя метками изолированного движка. Замер
выполнен до изменения ядра. Во всех 3 960 чтениях после 60 навигаций
отпечаток совпал с ожидаемым. Восемь вызовов заняли от 100 мс.
Медианы 66 чтений на одном документе 209,56 мс на трёх кнопках
и 385,68 мс на тысяче.

| RPC | Кнопок | Время Python, мс | Самая длинная команда CDP | Её время, мс | Разрыв таймера документа в RPC, мс |
|---:|---:|---:|---|---:|---:|
| 1008 | 1 000 | 318,09 | querySelectorAll | 316,91 | 315,26 |
| 1282 | 1 000 | 356,76 | querySelectorAll | 354,55 | 353,10 |
| 1645 | 3 | 500,42 | Runtime.evaluate | 480,56 | 475,50 |
| 1908 | 1 000 | 452,88 | querySelectorAll | 451,57 | 450,21 |
| 2337 | 3 | 290,11 | querySelectorAll | 289,05 | 287,68 |
| 2497 | 3 | 407,09 | Runtime.evaluate | 386,59 | 386,60 |
| 3065 | 3 | 498,57 | Runtime.evaluate | 490,13 | 484,60 |
| 4138 | 1 000 | 270,90 | querySelectorAll | 268,83 | 264,97 |

Три `Runtime.evaluate` с длинной паузой относятся к первому чтению
после навигации. Следующий `querySelectorAll` у них занял 3,37–4,77 мс.
В пяти других случаях до входа в изолированный селектор прошло минимум
259,44–448,29 мс. Время в таблице включает доставку и ожидание.
У RPC 1645 длительность измерения в Python превысила 500 мс, при этом
вернулся корректный снимок. Причина `timeout` в журнале определяется
исключением Playwright, а не сравнением суммарного времени с порогом.

На обеих страницах наблюдатель заметил контрольные задачи на 120 мс
в очереди документа. Обе паузы той же длительности внутри изолированного
селектора не дали записи `longtask`. Для всех восьми естественных пауз
таких записей также нет. Из одного этого наблюдения нельзя исключить
занятость потока.

## Какая задача занимала поток рендерера

[Chromium Tracing](renderer.py) работает в отдельной серии на `798e1c0`.
Две метки User Timing на каждый документ задают процесс, поток и
привязку к `performance.now()`. Расхождение длительностей двух шкал
должно быть меньше 1 мс. Данные выдаются в конце. На диск записываются
только метки, идентификаторы, числовые времена и типы событий от 5 мс
на выбранных потоках. В последней серии дополнительно сохраняются
проверенные по допустимым символам имена исходного файла C++ и функции,
без пути и остальных аргументов. Вложенные интервалы не суммируются.

Первый запуск `spin-trace` прервался до `Tracing.start`, а попытка
выполнить `Tracing.end` скрыла исходное исключение. В журнале драйвера
есть только `Tracing.end`, список документов пуст. После обёртки
обработчика завершения и добавления проверки начала записи контроль
`spin-record` обнаружил задачи по 121–123 мс в обоих документах.
В `queue-trace` обнаружены `TimerFire` и `FunctionCall` с длительностью
около 120 мс. Все контрольные проверки отпечатков пройдены.
В `marked-trace` среди 1 320 чтений две паузы. У перекрывающих их
`ThreadControllerImpl::RunTask` время 346,98 и 358,78 мс, из них по
счётчику `tdur` 1,06 и 0,14 мс. Имена источников этих двух задач
в исходной версии измерителя не сохранялись.

В `queue-kind` оба искусственных таймера привязаны к `dom_timer.cc DOMTimer`.
На отдельном чтении в этой калибровке обнаружена задача
`widget_base.cc Shutdown` на 140,78 мс. Следующая серия `marked-kind`
не содержит искусственных задержек. На 24 навигациях выполнены
1 584 чтения с точным совпадением ожидаемых полей. Во всех четырёх
длинных чтениях окно RPC пересеклось с `widget_base.cc Shutdown` на
том же потоке рендерера. Это все записанные на выбранных потоках
задачи от 100 мс. Длительности в мс.

| RPC | Кнопок | Индекс чтения с нуля | Время Python | Пересечение | Задача целиком | Время потока tdur |
|---:|---:|---:|---:|---:|---:|---:|
| 622 | 3 | 31 | 321,34 | 315,46 | 315,84 | 1,04 |
| 787 | 1 000 | 52 | 364,63 | 354,80 | 355,46 | 0,79 |
| 1003 | 1 000 | 52 | 404,08 | 397,70 | 402,31 | 0,77 |
| 1183 | 3 | 16 | 321,00 | 316,57 | 319,56 | 1,18 |

Это локализует паузу в пределах задачи, но не показывает, чего ожидал
поток и к какому виджету относится завершение. Нельзя переносить
вывод на другие страницы или на паузы без записи источника задачи.
Не использовались флаги отключения изоляции или ожиданий.
Следующая гипотеза — сравнить одинаковые документы через `file:`
и HTTP loopback при том же порядке навигаций, а затем проверить
наличие этой задачи на реальных действиях локального стенда
с четырьмя воркерами. Не менять навигацию в штатном тесте.

## Полные прогоны

[Сравнение](paired.py) использует два снимка `git archive` и шесть пар
отдельных процессов в переменном порядке. В каждом 22 варианта
`bench/persistence_proof.py`, Chromium, четыре воркера. Сохранены
все намеренные ошибки, реальный клик Save и отдельные `visible/a.visible`,
`stored/a.stored`. Каждый запуск дал ожидаемые коды pytest 1 и assurance 10.
В каждой версии на запуск 4 verified, 16 unverified, 1 violated и
1 inconclusive. Сверены 48 списков сбора по 22 теста, 264 пары начала
и конца, 264 отпечатка Save, полные привязки и причины всех вердиктов.
Неожиданных `fingerprint_issue` нет. Во всех двенадцати запусках
исправляющий POST тестового клиента в `client-repair` препятствует
подтверждению `a.stored`. Все 36 переносов записи на другого активного
воркера в копиях журналов выявлены.

| Измерение, с | f1ed718 | 798e1c0 |
|---|---:|---:|
| Медиана процесса | 10,442 | 10,074 |
| Сумма шести процессов | 61,946 | 61,326 |

Медиана парных разностей нового и исходного времени +0,023 с. По три
победы с каждой стороны. Различия нагрузки во всех шести парах относятся
к числу опросов (`polling`). Для этих намеренно непроходящих наборов
`timing compare` не вычисляет процент ускорения. Оснований говорить
об ускорении или устойчивой регрессии нет.

## Регрессия и артефакты

В `outputs/nd-lab58` сохранены `red.log`, `focus.log`, `green.log`,
`live.log`, `docs.log`, `docfinal.log`, `full.log` и `examples.log`.
Первый набор после исправления дал 128 прошедших тестов за 32,79 с.
В финальном целевом запуске прошли четыре новых проверки за 2,38 с.
В `pairs.log`, `review.log` и `pairs/times.json` — результаты матрицы,
последний полный запуск `pairs/p5-base/runs/fresh-p5-base`. Для
проверки тайм-аута отдельно см. `live/right` и `live/wrong`.
У экспериментов с таймерами журналы `spin.log`, `queue.log`, `marked.log`
и соответствующие `*-review.log`. У Chromium Tracing — `trace-spin.log`
с ошибкой запуска, `spin-record.log`, `trace-queue.log`, `trace-marked.log`,
`kind-queue.log` и `kind-marked.log`. В `samples` лежат исходные
`*.jsonl` и `*-{python,node,pulse,analysis,spans}.json`. Последний
измеренный набор `samples/marked-kind.jsonl`. Повторный запуск
скриптов на этих же именах разбирает ранее записанные данные.

Полный pytest на `798e1c0` за 1 724,28 с дал 3 163 прошедших теста,
четыре пропуска и одно предупреждение. В Windows недоступно создание
ссылок для двух тестов, ещё два проверяют особенности таблицы процессов
POSIX и повторного использования PID. Предупреждение плагина о параметре
`secret` в ID получено в `test_pytest_id_escapes_are_a_known_form`.
Примеры за 11,81 с дали пять успехов и один пропуск демонстрации
`demo_failure`. После прогона менялась только обвязка аудита.

Итоговые Ruff format и Ruff check прошли на 440 файлах, mypy на
141 файле. Все 14 тестов документации прошли за 0,89 с (`docend.log`).
Первоначальный и промежуточный наборы отдельно запускались под
той же блокировкой с командами

```powershell
uv run --no-sync pytest -q tests/test_fingerprint_reuse.py -k failed_fingerprint_is_reported -p no:cacheprovider --basetemp="$z/red" --tb=short *> "$z/red.log"
uv run --no-sync pytest -q tests/test_fingerprint_reuse.py tests/test_fingerprint_roles.py tests/test_dsl_readers.py -p no:cacheprovider --basetemp="$z/focus" --tb=short *> "$z/focus.log"
```

Команды из корня ветки с новым `$z`. Для двух снимков потребуются оба локальных коммита. Исходный запуск с тремя ошибками проводился на `f1ed718` с добавленными тестами, до изменения ядра.

```powershell
$ErrorActionPreference='Stop'
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-27/ND-LAB-58'
$z="$PWD/outputs/nd-lab58"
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

$env:NO_PROXY='127.0.0.1,localhost'
Invoke-SerialLab {
uv run --no-sync ruff format "$d"
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync ruff check "$d" --fix
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/tasks.py" "$z/samples" spin 1 *> "$z/spin.log"
$r=$LASTEXITCODE
Get-Content "$z/spin.log" -Tail 15
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/tasks.py" "$z/samples" queue 1 *> "$z/queue.log"
$r=$LASTEXITCODE
Get-Content "$z/queue.log" -Tail 15
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/tasks.py" "$z/samples" marked 30 *> "$z/marked.log"
$r=$LASTEXITCODE
Get-Content "$z/marked.log" -Tail 15
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/live.py" "$z/live" *> "$z/live.log"
$r=$LASTEXITCODE
Get-Content "$z/live.log" -Tail 15
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/paired.py" "$z/pairs" *> "$z/pairs.log"
$r=$LASTEXITCODE
Get-Content "$z/pairs.log" -Tail 15
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/paired.py" "$z/pairs" review *> "$z/review.log"
$r=$LASTEXITCODE
Get-Content "$z/review.log" -Tail 15
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/renderer.py" "$z/samples" spin-record 1 *> "$z/spin-record.log"
$r=$LASTEXITCODE
Get-Content "$z/spin-record.log" -Tail 15
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/renderer.py" "$z/samples" queue-trace 1 *> "$z/trace-queue.log"
$r=$LASTEXITCODE
Get-Content "$z/trace-queue.log" -Tail 15
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/renderer.py" "$z/samples" marked-trace 10 *> "$z/trace-marked.log"
$r=$LASTEXITCODE
Get-Content "$z/trace-marked.log" -Tail 15
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/renderer.py" "$z/samples" queue-kind 1 *> "$z/kind-queue.log"
$r=$LASTEXITCODE
Get-Content "$z/kind-queue.log" -Tail 15
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/renderer.py" "$z/samples" marked-kind 12 *> "$z/kind-marked.log"
$r=$LASTEXITCODE
Get-Content "$z/kind-marked.log" -Tail 15
if($r){exit $r}
}
$env:NO_PROXY=$original
Invoke-SerialLab {
$edits="src/testence/dsl/steps.py","src/testence/engine/protocol.py","src/testence/engine/playwright_cdp.py","tests/test_fingerprint_reuse.py"
uv run --no-sync ruff format @edits
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync ruff check @edits
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync pytest -q tests/test_fingerprint_reuse.py -k 'failed_fingerprint_is_reported or rejected_testid_diagnostic' -p no:cacheprovider --basetemp="$z/green" --tb=short *> "$z/green.log"
$r=$LASTEXITCODE
Get-Content "$z/green.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/tasks.py" "$z/samples" spin 1 *> "$z/spin-review.log"
$r=$LASTEXITCODE
Get-Content "$z/spin-review.log" -Tail 15
if($r){exit $r}
uv run --no-sync python -B "$d/tasks.py" "$z/samples" queue 1 *> "$z/queue-review.log"
$r=$LASTEXITCODE
Get-Content "$z/queue-review.log" -Tail 15
if($r){exit $r}
uv run --no-sync python -B "$d/tasks.py" "$z/samples" marked 30 *> "$z/marked-review.log"
$r=$LASTEXITCODE
Get-Content "$z/marked-review.log" -Tail 15
if($r){exit $r}
}
Invoke-SerialLab {
$dirs='src','tests','bench','scripts','examples',$d
uv run --no-sync ruff format --check @dirs
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync ruff check @dirs
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync mypy src scripts
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync pytest -q tests/test_documentation.py -p no:cacheprovider --basetemp="$z/tmp/docend" --tb=short *> "$z/docend.log"
Get-Content "$z/docend.log" -Tail 4
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/full" --tb=short -rs --durations=12 *> "$z/full.log"
$r=$LASTEXITCODE
Get-Content "$z/full.log" -Tail 18
if($r){exit $r}
uv run --no-sync pytest examples -q --testence-headless -p no:cacheprovider --basetemp="$z/examples" --tb=short -rs *> "$z/examples.log"
Get-Content "$z/examples.log" -Tail 6
if($LASTEXITCODE){exit $LASTEXITCODE}
}
```
