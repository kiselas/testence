# ND-LAB-62 · Проверка ответа на переход к форме заказа

27 декабря 2026 года, ветка `codex/nextdish-observation-lab`, база
`81ccad5`. В соседней сессии `ef60d44` исследуют стек ошибок кликов.
Здесь продолжаем [ND-LAB-61](../ND-LAB-61/README.md).

## Предложение

Статическая страница и реальная форма отдаются разными обработчиками.
Гипотеза — изменение одного байта в форме может пройти статическую пробу,
действие Save и независимое чтение. Включить в `--check-integrity` сверку
уже полученного ответа самой навигации. Требуется фиксировать только
исход сверки и затраты, сохранить исходный тест и все идентификаторы,
один GET формы на заказ, отсутствие повторов и четыре воркера.
Измерить полный процесс и время pytest с этой диагностикой и без неё
в одном канале. Не принимать результат при отсутствии записи о проверке.

## Что теперь проверяется

Запуск [session_scale.py](../../../../bench/session_scale.py) с флагом
`--check-integrity` сначала проверяет две статические страницы. Как и в
ND-LAB-61, ненулевой код этой пробы останавливает запуск до создания
каталога. После успешной пробы в проекте pytest появляется
[фикстура](../../../../bench/session_form.py). Она на время одного
теста оборачивает `Page.goto` в процессе воркера и сохраняет ссылку
на возвращённый Playwright ответ. Исходный метод получает те же аргументы
и вызывается один раз. В движке и тестовом сценарии изменений нет.

Фикстура проверяет ответ после прикладных утверждений и очистки, пока
контекст ещё открыт. Для единственной навигации нужны конечный адрес
`/form` на исходном стенде, главный фрейм, GET, статус 200 и отсутствие
перенаправления и service worker. Единственное чтение `response.body()`
из Playwright добавляет обмен с драйвером. SHA-256 сравнивается с заранее
вычисленной суммой HTML самого обработчика. В `note` попадают статус
`form_integrity` и длительность сверки `form_check_us` без тела ответа.
Время не включает запись в журнал. При отказе фикстура завершает тест
с ошибкой. Возможны `missing`, `multiple`, `navigation`, `unreadable`,
`changed`. Сценарий без флага обходится без этой фикстуры.

Контроллер требует ровно одну успешную запись на каждую пару
`proof_id` и `variant_id` до выдачи `form_checks` в `result.json`.
[Отчёт](../../../../bench/session_scale_report.py) также проверяет
расположение записи между последним GET после удаления и закрытием
контекста. Число проверок вошло в сравниваемые признаки запуска.
Старые результаты без этого поля и без записей читаются по-прежнему.
Смешивать их с новыми проверенными прогонами при обычном сравнении нельзя.
Специальное сравнение ниже допускает только заранее заданную разницу
в этом поле.

Сверка диагностирует уже загруженный документ, когда его скрипты
могли выполниться. Она не устанавливает причину изменения и не
защищает от согласованной перезаписи журнала и результата. Область
применения ограничена синтетической формой с одним переходом.
Исходный канал по умолчанию остаётся `chromium`. Замеры здесь относятся
только к `chromium-headless-shell`, отдельно проверенному в ND-LAB-61.

## Один изменённый байт

Windows 11 build 26300, CPython 3.13.11, Playwright 1.62.0, браузер
151.0.7922.34, четыре воркера xdist. Только 127.0.0.1. Установлены
`TESTENCE_DEBUG_PORT=0` и общая исключительная блокировка. Никаких
запросов к NextDish. [Опыт](change.py) меняет один пробел в отступе
формы на табуляцию только во время отправки. Длина, поведение интерфейса
и исходный эталон остаются прежними.

| Запуск | Сверка | pytest, с | Заказов с двумя успешными утверждениями | verified | Итог |
|---|---|---:|---:|---:|---|
| session-byte-off | нет | 4,295 | 8 | 8 | 0 |
| session-byte-on | да | 4,724 | 4 | 0 | 4 broken, 4 not_run |
| session-fresh | да, без дефекта, новый браузер на заказ | 5,918 | 8 | 8 | 0 |

Обе статические страницы перед `session-byte-on` совпали. В четырёх
начатых заказах прошли `visible/a.visible` и `stored/a.stored`.
На каждом воркере в событии 36 зарегистрировано `changed`, в событии
44 статус `broken`. Отказ на teardown после шага s5 и проверки хранилища
у `test_save[0]`, `[2]`, `[4]`, `[6]`. Штатный `--maxfail=1` остановил
остальные. Сервер получил 4 POST входа, 4 GET формы, 4 POST сохранения,
12 GET состояния и 4 DELETE. Код pytest и локальной оценки 2, внешнего
процесса 1, `result.json` отсутствует. В `session-fresh` совместно
проверены `--offset-ms 0` и новая фикстура, все 8 записей на месте.

Первый прототип сверял сами байты. В `session-pilot` все 8 заказов
прошли за 4,687 с, но поле `session_form` автоматически получило
`<redacted>`. Контроллер отказал с `Missing or invalid form integrity evidence`.
Правила скрытия данных сохранены. С новым именем `form_integrity`
`session-pilot-fixed` прошёл за 4,875 с. Предварительные контроли
`session-change-off` и `session-change-on` заняли 4,743 и 4,510 с,
соответственно 8 подтверждений и 0. Итоговый вариант передаёт фикстуре
только ожидаемую контрольную сумму. Все последующие измерения выполнены
с ним.

## Стоимость проверки

[Четыре пары](paired.py) по 32 заказа на сторону. В каждом новом процессе
по одной статической пробе того же канала, по 8 заказов на каждом из
четырёх воркеров с повторным использованием браузера. Каждый заказ
получает новый контекст. Вариант A запускает автономную пробу и обычный
замер, B использует флаг для обеих проверок. Весь процесс включает
подготовку, пробу, pytest, локальную оценку, проверку отчёта контроллером
и остановку сервера. Независимый разбор журналов производится отдельно.

| Пара | Порядок | A, с | B, с | B − A, мс | Разница pytest, мс |
|---|---|---:|---:|---:|---:|
| p0 | AB | 9,219 | 9,173 | −45,6 | +34,3 |
| p1 | BA | 9,163 | 9,187 | +24,2 | +3,2 |
| p2 | AB | 9,321 | 9,500 | +179,6 | +135,0 |
| p3 | BA | 8,441 | 8,889 | +447,4 | +370,1 |

Медиана парных разностей за процесс +101,9 мс. Внутри pytest +84,7 мс,
от запуска pytest до локальной оценки включительно +76,2 мс. Из 128
сверок медиана 2,7925 мс, p95 3,953 мс, максимум 5,472 мс. Время
воркеров перекрывается, сравнение четырёх пар чувствительно к нагрузке.
Эти данные обосновывают сохранение явного флага. Ускорения не выявлено.

В 8 запусках `session-p{0..3}-{static,form}` совпали тест, план, варианты,
привязки, политика и счётчики. Подтверждены 256 заказов `session.scale/save`
и 512 утверждений. На каждую сторону каждой пары пришлись 32 входа, 32
запроса формы, 32 сохранения, 96 чтений состояния и 32 удаления. Сохранены
проверка Pending, ввод Order, доверенный клик Save, точное сообщение Saved,
независимое чтение заказа и проверка пустоты после очистки. В последнем
парном запуске `session-p3-static` все 32 заказа подтверждены.

[Проверка журналов](verify.py) независимо сверяет контроли с дефектом.
В копии `session-p0-form/run-gw0.jsonl` в памяти удаляли, удваивали
и переносили запись до очистки или за закрытие контекста, меняли
идентификатор доказательства и результат, подменяли клик вызовом post
или убирали первое утверждение. В копии результата отдельно уменьшали
и удаляли счётчик. Все 10 искажений отклонены. Повторный разбор исходных
файлов вернул прежний результат.

## Регрессия и артефакты

Изменения стенда и отчёта в `92553e8`. Ruff format и check прошли,
mypy проверил 141 файл. Целевая серия 73 теста за 2,21 с. Документация
14 тестов за 0,80 с. Полный запуск `r-20261227-174932-20b53e` занял
1 695,86 с, 3 220 тестов прошли. Два пропуска из-за прав на ссылки
Windows и два из-за платформенных ограничений process tree. Одно
предупреждение в `test_pytest_id_escapes_are_a_known_form` об имени
параметра в идентификаторе теста. Примеры `r-20261227-181748-f6c4e4`
за 11,57 с, 5 прошли, пропущен пример с меткой `demo_failure`.

Из корня этой рабочей копии. Артефакты под `outputs/nd-lab62/`.
В `pairs/` лежат `times.json`, `summary.json` и каталоги отдельных
запусков. Под каждым каталогом замера сохранены `pytest.log`, `ci.json`,
`runs/session-<имя>/run-gw*.jsonl` и в случае успеха `result.json`.
Сводки `pairs.log`, `byte-on.log`, `byte-off.log`, `fresh.log`, `verify.log`,
`proof.log`, `docs.log`, `full.log` и `examples.log` лежат в корне серии.
В журнале версий только код и сводка. Повторный запуск требует нового
каталога вывода. В отрицательном контроле ожидается код 1. Число
начавшихся до остановки заказов может меняться.

```powershell
$ErrorActionPreference='Stop'
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-27/ND-LAB-62'
$z="$PWD/outputs/nd-lab62"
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
$files='bench/session_form.py','bench/session_scale.py','bench/session_scale_report.py','tests/test_session_form.py','tests/test_session_scale_report.py',$d
uv run --no-sync ruff format @files
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync ruff check @files --fix
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/paired.py" "$z/pairs" *> "$z/pairs.log"
$r=$LASTEXITCODE
Get-Content "$z/pairs.log" -Tail 15
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/change.py" "$z/byte-off" off *> "$z/byte-off.log"
$r=$LASTEXITCODE
Get-Content "$z/byte-off.log" -Tail 15
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/change.py" "$z/byte-on" on *> "$z/byte-on.log"
$r=$LASTEXITCODE
Get-Content "$z/byte-on.log" -Tail 15
if($r -ne 1 -or (Test-Path "$z/byte-on/result.json")){throw 'unexpected byte-on result'}
}
Invoke-SerialLab {
uv run --no-sync python -B bench/session_scale.py --out "$z/fresh" --cases 8 --check-integrity --channel chromium-headless-shell --fresh-process --offset-ms 0 *> "$z/fresh.log"
$r=$LASTEXITCODE
Get-Content "$z/fresh.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
@"
from pathlib import Path
from bench.session_scale_report import inspect_run
print(inspect_run(Path(r'$z/fresh'),8,reuse=False,channel='chromium-headless-shell')[0])
"@ | uv run --no-sync python -B -
if($LASTEXITCODE){exit $LASTEXITCODE}
}
$env:NO_PROXY=$original
Invoke-SerialLab {
uv run --no-sync python -B "$d/verify.py" "$z" *> "$z/verify.log"
$r=$LASTEXITCODE
Get-Content "$z/verify.log" -Tail 15
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync pytest -q tests/test_loopback_integrity.py tests/test_loopback.py tests/test_session_form.py tests/test_session_scale_report.py tests/test_session_timeline.py -p no:cacheprovider --basetemp="$z/tmp/proof" --tb=short *> "$z/proof.log"
$r=$LASTEXITCODE
Get-Content "$z/proof.log" -Tail 16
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
uv run --no-sync pytest -q tests/test_documentation.py -p no:cacheprovider --basetemp="$z/tmp/docs" --tb=short *> "$z/docs.log"
Get-Content "$z/docs.log" -Tail 4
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
Invoke-SerialLab {
$dirs='src','tests','bench','scripts','examples',$d
uv run --no-sync ruff format --check @dirs
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync ruff check @dirs
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync mypy src scripts
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync pytest -q tests/test_documentation.py -p no:cacheprovider --basetemp="$z/tmp/final-docs" --tb=short *> "$z/final-docs.log"
Get-Content "$z/final-docs.log" -Tail 4
if($LASTEXITCODE){exit $LASTEXITCODE}
}
```

Исторические команды прототипа с теми же переменными окружения и
блокировкой. На текущей версии диагностические поля уже исправлены.
Ошибки пилота можно проверить в исходных артефактах.

```powershell
Invoke-SerialLab {
uv run --no-sync python -B bench/session_scale.py --out "$z/pilot" --cases 8 --check-integrity --channel chromium-headless-shell --offset-ms 0 *> "$z/pilot.log"
}
Invoke-SerialLab {
uv run --no-sync python -B bench/session_scale.py --out "$z/pilot-fixed" --cases 8 --check-integrity --channel chromium-headless-shell --offset-ms 0 *> "$z/pilot-fixed.log"
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/change.py" "$z/change-off" off *> "$z/change-off.log"
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/change.py" "$z/change-on" on *> "$z/change-on.log"
}
```

## Следующая гипотеза

В ходе этой серии у соседней сессии появилась S8-455. Новое расписание
вычитает длительность чтения видимого поля из паузы перед следующим.
В архивах нет прямой оценки полного цикла. Сравнить `c9379a5` и
`0cac060` на одной синтетической форме с заранее заданной задержкой
обновления и четырьмя воркерами. Посчитать все свежие чтения на заказ.
Сокращение одной паузы может привести к лишнему чтению до обновления.
Проверить также скрытое и заменённое поле, сохранение исходного бюджета
и обоих независимых результатов. Для проверки измерителя перед новой
серией можно повторно разобрать сохранённые результаты без браузера.

```powershell
Invoke-SerialLab {
    uv run --no-sync python -B "$d/paired.py" "$z/pairs" report
    if($LASTEXITCODE){exit $LASTEXITCODE}
    uv run --no-sync python -B "$d/verify.py" "$z"
    if($LASTEXITCODE){exit $LASTEXITCODE}
}
```
