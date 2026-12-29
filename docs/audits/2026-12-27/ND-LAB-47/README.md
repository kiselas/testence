# ND-LAB-47 · Чужой воркер у API-запроса внутри попытки

27 декабря 2026 года, `codex/nextdish-observation-lab`. База `eea949a`,
исправление `2f9939f`. Windows 11 build 26300, CPython 3.13.11,
Playwright 1.62.0, локальный Chromium headless и loopback.
Продолжение проверки границ в [ND-LAB-42](../ND-LAB-42/README.md).

## Как получалось ложное подтверждение

В матрице [persistence_proof](../../../../bench/persistence_proof.py)
вариант `client-repair` нажимает Save, видит сообщение, но сохранение
на сервере не произошло. После первой проверки клиент теста сам делает
POST. Следующее чтение подтверждает запись. Исполнение проходит,
но `stored/a.stored` не должно подтверждаться. В неизменённом журнале
отказ уже обеспечивают ND-LAB-41 и ND-LAB-42.

[Контроль](worker.py) разбирает 12 запусков из ND-LAB-43 с четырьмя
воркерами. В `fresh-p0-782f23b`, например, у исправляющего POST
`event_id=gw3:191`. В каждой копии после чтения меняется только поле
`worker` этого запроса на одно из имён трёх других активных воркеров.
Позиция в потоке, номер события, `event_id` и идентификаторы попытки
остаются исходными. Файлы JSONL и манифест не менялись.

На базе во всех 36 копиях `client-repair` становился `verified`.
Внешняя оценка плана не находила ошибок для этой попытки. В проверке
двух одновременных сохранений вызов также попадал в отчёт соседней
попытки и лишал её подтверждения. Отдельно проверено ошибочное
перемещение GET с доказательством чтения.

## Изменение и проверка

[RequestOwners](../../../../src/testence/evidence/reconcile.py)
при несовпадении `proof_id` с открытой попыткой указанного воркера
проверяет другие данные запроса. Для выбора иной активной попытки
нужны согласованные `event_id` вида `worker:seq`, положительный целый
`seq`, совпадающие `proof_id` и `attempt_id`. Поиск идёт в словаре
открытых попыток, без обхода воркеров. На нормальном пути разбор
`event_id` не выполняется. При недостатке данных сохраняется прежняя
группировка. В оценку передаётся сам запрос со всеми исходными полями.
Расхождение `worker` даёт `test API request belongs to a different attempt`,
запись между кликом и чтением по-прежнему даёт
`unexpected test API request between click and fresh read`.

В `before.log` 36 ложных подтверждений, в `after.log` ноль. Для каждой
копии проверены обе выдачи внешней сверки плана и полное равенство
21 другой модели исходным, включая шаги. Это защита от рассогласования
поля после чтения. Она предполагает верные границы попыток и сохранность
остальных идентификаторов. Подделка нескольких согласованных источников,
обход штатного клиента и переписывание файлов здесь не проверялись.
Описание [RU](../../../ru/evidence-schema.md) и [EN](../../../en/evidence-schema.md).

[Тесты](../../../../tests/test_persistence.py) проверяют также внешнюю
оценку уже построенного отчёта после изменения его событий. В первом
`red.log` помощник старого теста сам менял воркер у второго сохранения,
поэтому тест чтения остановился на проверке входных данных. После
сохранения исходных воркеров обе регрессии воспроизвелись на сравнении
модели соседа (`redb.log`, 2 упали, 1 прошёл за 7,98 с). В `green.log`
14 тестов прошли за 6,76 с. После выделения обработки конфликта и
добавления пяти контролей несогласованных полей в `candidate.log`
19 тестов прошли за 7,42 с.

## Четыре воркера и полный цикл

[Измеритель](../ND-LAB-41/pairs.py) запускает по 22 варианта в новом
процессе, включая браузер, сервер, локальную проверку и закрытие. Каждая
из двух серий состоит из шести пар со сменой порядка. [Проверка](cycle.py)
сравнила поведение на `eea949a` (A) и `2f9939f` (B) для всех 24 запусков.
В каждом 22 клика, 44 утверждения, 24 записи на сервере и 61–70 чтений
из-за опроса. Совпали ID, хеши планов и тестов, порядок, методы, статусы и
результаты всех привязок. В каждом запуске 4 подтверждения, 16 без
подтверждения, `lost` остался `violated` и `offline` остался `inconclusive`.
У матрицы ожидаемы pytest 1 и локальная оценка 10. Четыре чистых сценария
проверены отдельно. На копиях новых журналов повторены 70 подмен поля
воркера, все отклонены. Число зависит от количества открытых в момент
POST попыток. Ещё по две проверки на журнал из ND-LAB-42 сохранили
защиту при переносе идентификаторов завершённых попыток.

| Серия, порядок первой пары | Медиана A, с | Медиана B, с | Сумма A, с | Сумма B, с | Изменение медианы |
|---|---:|---:|---:|---:|---:|
| pairs, AB | 12,041 | 12,816 | 72,123 | 77,539 | +6,44% |
| second, BA | 11,400 | 11,813 | 69,474 | 70,304 | +3,62% |
| Вместе | 11,710 | 11,972 | 141,597 | 147,844 | +2,24% |

В обеих сериях по отдельности превышен порог расследования 3% из
[ADR 0040](../../../en/adr/0040-reviewed-persistence.md). Объединённая
медиана ниже порога, сумма выше на 4,41%. B быстрее лишь в 4 парах из
12, медиана парной разности +343 мс. Все наблюдения сохранены.

В первом блоке `page.rest` подорожал с 28,587 до 36,996 с по сумме
воркеров, во втором с 28,084 до 28,629 с. В трёх парах с наибольшей
разницей полного цикла (0, 2, 3 в `pairs`) на создание страниц потрачено
дополнительно 2,98, 2,28 и 3,28 с по сумме воркеров. В обоих блоках
`browser.worker_start` вырос примерно на 3 с суммарно по воркерам.
Часы контроллера показали прибавку 4,373 и 0,912 с на блок. Интервалы
вложены и перекрываются на воркерах. Эти суммы нельзя вычесть из общего
времени. В первой версии диагностической печати время страниц выводилось
нулевым из-за обращения к пустому `page.create`. В `combined.log`
выведена сумма проверенных 4 первых и 18 следующих страниц каждого
процесса на тех же журналах.

## Сколько стоит чтение

[Сравнение архивов](../ND-LAB-42/review.py) в отдельных процессах,
8 пар со сменой порядка, 80 повторов на журнале из 173 событий
и 18 на журнале из 752. Результаты для исходных журналов побайтно
совпадают по дайджесту событий, моделей и списка нарушений. Медианы в мс.

| Операция | 4 теста A | B | 22 теста A | B |
|---|---:|---:|---:|---:|
| Согласование | 1,274 | 1,285 | 6,193 | 6,530 |
| Построение модели | 2,067 | 2,218 | 10,386 | 10,331 |
| Проверка плана | 0,882 | 0,959 | 3,769 | 3,813 |
| От файлов до решения | 14,337 | 14,520 | 44,921 | 46,084 |

[Группировка](grouping.py) отдельно на одном потоке 752 событий,
31 клиентский запрос, 16 пар по 1 000 проходов внутри процесса.
Каждая привязка вернула один и тот же объект в A и B. Медианы
178,62 и 185,46 мкс на проход. Медиана парной разности +7,66 мкс,
диапазон −31,66…+23,13 мкс. Прибавка при разборе не объясняет
наблюдаемое замедление полного цикла. Точная причина разброса
браузерной части остаётся открытой. Исправление сохранено из-за
воспроизведённого ложного подтверждения, ускорение не установлено.

## Полная регрессия

На `2f9939f` в `full.log` 3142 теста прошли за 1905,78 с, 4 пропуска,
прежнее предупреждение `pytest_plugin.py:768` в
`test_pytest_id_escapes_are_a_known_form`. В `examples.log` за 12,51 с
прошли 5 примеров, 1 пропуск. Сравнение мультимножеств `(test,status)`
событий `test.end` из `runs/<id>/run.jsonl` подтвердило сохранение
всех прежних исходов. Основной набор `r-20261227-124914-3ffc2f`
относительно `r-20261227-114557-3767ad` добавил ровно семь успешных
случаев в `test_persistence.py`. Примеры `r-20261227-132102-24ace6`
полностью совпали с `r-20261227-121602-b09cc9`. На Windows не
запускались два теста файловых ссылок и два теста дерева процессов,
у примеров пропущена демонстрация `test_pack_assembly_demo`.

Ruff проверил форматирование и код (440 файлов), mypy прошёл по 141 файлу.
В `final.log` 14 тестов документации прошли за 0,87 с.

## Следующий опыт

В соседней S8-422 (`2d7ad00`) по 138 тройкам первый поиск занимал
в медиане 33,404 мс, следующие 2,947 и 2,952 мс. В S8-426 (`9976747`)
отдельно проверяются альтернативы CSS. Здесь следующий вопрос — как
на контролируемой странице разделить цену первого разрешения локатора,
ожидание добавления строки и проверку стабильности самого клика.
Начать с повторного чтения `primary` в [ND-LAB-44](../ND-LAB-44/README.md)
командой `uv run --no-sync python -B "$d/../ND-LAB-44/analyze.py" outputs/nd-lab44/primary`.
Затем сравнить немедленную и отложенную вставку на четырёх воркерах,
проверив три доверенных клика, порядок и независимый результат.
Оригинальный стенд NextDish не требуется.

## Воспроизведение

Артефакты под `outputs/nd-lab47`. Журналы `pairs` и `second` разделены
по каталогам, включая `p{0..5}-{eea949a,2f9939f}/runs/`, последний
`second/p5-2f9939f/runs/fresh-p5-2f9939f`. Для сравнения сохранены
`combined.log`, `review0.log`, `review1.log`, `grouping.log`,
соответствующие `times.json` и `pairs/grouping.json`. Нужен свежий путь
для вывода. Старые 36 копий требуют локальные журналы ND-LAB-43.
Команды воспроизведения исходного дефекта на `eea949a` с добавленными
регрессионными тестами и `worker.py`, под той же блокировкой, что ниже

```powershell
uv run --no-sync python -B "$d/worker.py" outputs/nd-lab43/pairs *> "$z/before.log"
uv run --no-sync pytest -q tests/test_persistence.py -k 'worker_field or isolated_by_worker' -p no:cacheprovider --basetemp="$z/redb" --tb=short *> "$z/redb.log"
```

Итоговые команды из корня рабочей копии

```powershell
$ErrorActionPreference='Stop'
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-27/ND-LAB-47'
$z="$PWD/outputs/nd-lab47"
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
uv run --no-sync ruff format src/testence/evidence/reconcile.py tests/test_persistence.py "$d"
uv run --no-sync pytest -q tests/test_persistence.py -k 'worker_field or foreign_request_metadata or isolated_by_worker or stays_with_active_save or foreign_read' -p no:cacheprovider --basetemp="$z/candidate" --tb=short *> "$z/candidate.log"
$r=$LASTEXITCODE
Get-Content "$z/candidate.log" -Tail 18
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/worker.py" outputs/nd-lab43/pairs *> "$z/after.log"
$r=$LASTEXITCODE
Get-Content "$z/after.log" -Tail 19
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/../ND-LAB-41/pairs.py" "$z/pairs" eea949a 2f9939f *> "$z/pairs.log"
$r=$LASTEXITCODE
Get-Content "$z/pairs.log" -Tail 16
if($r){exit $r}
}
$env:NO_PROXY=$original
Invoke-SerialLab {
uv run --no-sync ruff format "$d"
uv run --no-sync python -B "$d/cycle.py" "$z/pairs" *> "$z/compare.log"
$r=$LASTEXITCODE
Get-Content "$z/compare.log" -Tail 16
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/cycle.py" "$z/review0" "$z/candidate/proof0/valid/runs/fresh-valid" *> "$z/review0.log"
$r=$LASTEXITCODE
Get-Content "$z/review0.log" -Tail 6
if($r){exit $r}
uv run --no-sync python -B "$d/cycle.py" "$z/review1" "$z/pairs/p0-eea949a/runs/fresh-p0-eea949a" *> "$z/review1.log"
$r=$LASTEXITCODE
Get-Content "$z/review1.log" -Tail 6
if($r){exit $r}
}
$env:NO_PROXY='127.0.0.1,localhost'
Invoke-SerialLab {
uv run --no-sync python -B "$d/../ND-LAB-41/pairs.py" "$z/second" 2f9939f eea949a *> "$z/second.log"
$r=$LASTEXITCODE
Get-Content "$z/second.log" -Tail 16
if($r){exit $r}
}
$env:NO_PROXY=$original
Invoke-SerialLab {
uv run --no-sync ruff format "$d"
uv run --no-sync python -B "$d/cycle.py" "$z" *> "$z/combined.log"
$r=$LASTEXITCODE
Get-Content "$z/combined.log" -Tail 22
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/grouping.py" "$z/pairs" *> "$z/grouping.log"
$r=$LASTEXITCODE
Get-Content "$z/grouping.log" -Tail 8
if($r){exit $r}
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
$dirs='src','tests','bench','scripts','examples','docs/audits/2026-12-27/ND-LAB-41/pairs.py','docs/audits/2026-12-27/ND-LAB-47'
uv run --no-sync ruff format --check @dirs
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync ruff check @dirs
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync mypy src scripts
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync pytest -q tests/test_documentation.py -p no:cacheprovider --basetemp="$z/tmp/final" --tb=short *> "$z/final.log"
Get-Content "$z/final.log" -Tail 4
if($LASTEXITCODE){exit $LASTEXITCODE}
}
```

Проверка состава по локальным журналам

```powershell
@"
import json
from pathlib import Path
from collections import Counter
def tests(run):
    with (Path('runs')/run/'run.jsonl').open(encoding='utf-8') as f:
        return Counter((e['test'],e['status']) for e in map(json.loads,f) if e['kind']=='test.end')
for a,b,n in [('r-20261227-114557-3767ad','r-20261227-124914-3ffc2f',7),('r-20261227-121602-b09cc9','r-20261227-132102-24ace6',0)]:
    old,new=map(tests,(a,b))
    print(sum(old.values()),sum(new.values()),'lost',list((old-new).keys())[:4])
    print('add',list(new-old)[:9])
    print('skips',[test for test,status in new if status=='skipped'])
    assert not old-new and sum((new-old).values())==n
    assert all(status=='passed' for test,status in new-old)
"@ | uv run --no-sync python -
```
