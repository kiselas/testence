# S8-367. Кому принадлежит остаток очереди после сбоя

26 декабря 2026 года. Ветка `codex/outcome-scopes`, база
`bf2ac070bf5f3b44366f7978088ad3638eac6a7e`. Windows 11, CPython 3.13.11,
pytest 9.1.1, pytest-xdist 3.8.0. Синтетические проверки, без изменений
NextDish, UI-планов или CI/CD.

**Статус проверки.** Реализация и статическая проверка исходников готовы.
На основном ноутбуке фоновые запуски тестов исключены. Ни pytest,
ни тест с реальной аварией, ни замер задержки новой версии пока не выполнялись.
Сведения о двух сохранённых запусках и их расположении есть в
[S8-366](worker-replacement.md). В `r-20261226-192407-df791b` сверены
идентификаторы и порядок двух коллекций. В нём не было замены. В
`r-20261226-193912-c8f05c` замена была только при общей очереди.
Последняя полная регрессия до S8-366 и три ошибки реестра разобраны
[в S8-365](../playwright-diagnostics/reader-schedule.md). Исправление
реестра проверили на 60 тестах. Полная серия после него остаётся открытой.

## Передача и сверка

* [Наблюдатель](../../../../src/testence/_xdist_handoff.py) загружается
  из [плагина](../../../../src/testence/pytest_plugin.py) только при аварии
  на контроллере. Поддержан точный класс EachScheduling версии 3.8.0.
  В установленном `xdist/dsession.py` вызов `pytest_handlecrashitem`
  следует за `remove_node`, а `pytest_testnodedown` следующего узла
  предшествует его удалению. Между этими точками `scheduler/each.py`
  переносит список оставшихся индексов из `_removed2pending` в
  `node2pending`. Сохраняем ссылку и две границы непрерывного остатка.
  При завершении замены проверяем тождество списка, даже если он опустел.
  Не меняем порядок, исходы или данные планировщика. Обработчика на каждом
  отчёте pytest для этого в ядре нет.
* Новый процесс отмечает полную коллекцию. Контроллер независимо записывает
  [worker.handoff](../../../../src/testence/evidence/events.py) без имён
  тестов, параметров и содержимого очереди. [Чтение журнала](../../../../src/testence/evidence/reader.py)
  отмечает события контроллера в файлах воркеров как повреждение.
  [Описание формата](../../../ru/evidence-schema.md) есть также
  [на английском](../../../en/evidence-schema.md).
* [Сверка](../../../../src/testence/evidence/reconcile.py) требует полное
  число исходных воркеров, аварийное сообщение и последующую передачу
  контроллера, отметку получателя, одинаковый состав и порядок коллекций,
  верное подтверждение открытой попытки перед границей. Переносится
  только количество требуемых копий соответствующих вариантов. История
  прерванного повтора остаётся на исходном воркере. Цепочка принимается
  целиком. При ошибке исходные списки остаются полными. В
  [проверке UI](../../../../src/testence/ui_policy.py) причина видна
  как `each_handoff`. Копия другого воркера не доказывает результат замены.

Синтетическое продолжение gw0 → gw2 → gw3 проверяет контракт чтения.
Для фактической второй замены в 3.8.0 остаётся риск отсутствия записи
для gw2 в `node2collection`. Поддержка второй замены на живом xdist
не установлена. Для иной версии или нестандартного планировщика
совпадение имён и времени не служит основанием для переноса.

## Что должно опровергнуть реализацию

1. [17 проверок наблюдателя и хуков](../../../../tests/test_parked_queue.py).
   В параллельной работе Claude предложил тесты по снимку одного нового
   модуля. При разборе исправлена модель передачи, чтобы разные узлы
   последовательно владели очередью. Уточнена граница для `True` вместо
   индекса 1. Добавлен случай двух одновременных замен с завершением
   в обратном порядке. Внешний исполнитель не выполнял тесты.
2. [31 проверка отчёта](../../../../tests/test_each_handoff.py).
   Проверяются повторное чтение, перестановка журналов, два перехода,
   одинаковые варианты, потеря копии, ошибочная граница, пропавший
   исходный воркер, чужой идентификатор подтверждения, запись контроллера
   в файле воркера и отказ от всей повреждённой цепочки.
3. [Три проверки на одном запуске](worker_handoff.py) из S8-366 сверяют
   запись контроллера с наблюдением при первом отчёте замены и сырыми
   попытками. Для массива индексов `[1, 2]` ожидаются 5 успехов,
   1 предыдущий неуспех, 1 обрыв, 0 пропусков и `incomplete_retry`.
   Удалять по одной попытке gw2 в памяти. Ожидается только соответствующий
   пропуск gw2. При расхождении сначала проверить `live/each-replacement0/handoff.json`,
   `collection.end` нового процесса и `worker.handoff` контроллера.
4. [Сравнение времени](attempt_projection.py) на двух наборах по 1 000
   вариантов из S8-306. Метрика `projection` изолирует построение отчёта.
   В `from_directory` обе версии модели используют установленный модуль
   чтения. Для новой метрики `ledger_and_projection` каждая сторона
   использует свою версию чтения и модели. Сравнить медианы, число побед
   в парах и разброс. Обязательны равенство исходных событий, всех полей
   отчёта, 996 успехов и 4 отказов на каждый набор. Сопоставление с
   `bf2ac07` покажет стоимость переноса, а с `5b0ff28` суммарное изменение
   двух серий. Эти числа не заменяют измерение скорости браузерных тестов.

## Выполненная статическая проверка

```powershell
$d='docs/audits/2026-12-23/collection-guard'
$files=@('src/testence/_xdist_handoff.py','src/testence/evidence/reconcile.py','src/testence/evidence/reader.py','src/testence/evidence/events.py','src/testence/pytest_plugin.py','src/testence/ui_policy.py','tests/test_parked_queue.py','tests/test_each_handoff.py',"$d/worker_handoff.py","$d/attempt_projection.py")
& .venv/Scripts/ruff.exe check --no-cache @files
& .venv/Scripts/ruff.exe format --no-cache --check @files
git diff --check
```

## Следующий запуск в разрешённом окружении

```powershell
$ErrorActionPreference='Stop'
Set-Location D:/Projects/testence-s873
$d='docs/audits/2026-12-23/collection-guard'
$z="$PWD/outputs/s8155-20261221"
$tv="$PWD/.venv/Scripts/python.exe"
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$out="$z/s367-$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    & $tv -m pytest -q tests/test_parked_queue.py tests/test_each_handoff.py tests/test_worker_replacement.py tests/test_retry_workers.py tests/test_each_evidence.py tests/test_reconcile_variants.py tests/test_reader_snapshot.py tests/test_plugin_opt_in.py tests/test_ui_policy.py tests/test_release_corpus.py --basetemp="$out/unit" --tb=short *> "$out/unit.log"
    if($LASTEXITCODE){throw 'unit'}
    & $tv -m pytest -q -s "$d/worker_handoff.py" --basetemp="$out/live" --tb=short *> "$out/live.log"
    if($LASTEXITCODE){throw 'handoff'}
    foreach($base in 'bf2ac07','5b0ff28'){
        & $tv -B -u "$d/attempt_projection.py" "$z/scale306" --base $base *> "$out/compare-$base.log"
        if($LASTEXITCODE){throw 'projection'}
    }
} finally {
    $lock.Dispose()
}
```

Далее выполнить полные проверки из [CONTRIBUTING](../../../../CONTRIBUTING.md)
и повторить длинную серию из [S8-363](retry-workers.md). До этого
изменение остаётся кандидатом.
