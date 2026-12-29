# ND-LAB-49 · Завершение локального сервера между тестами

27 декабря 2026 года, `codex/nextdish-observation-lab`. База `06948ae`,
изменение `d368dcd`. Windows 11 build 26300, CPython 3.13.11,
Playwright 1.62.0, локальный Chromium headless, loopback. Продолжение
[ND-LAB-48](../ND-LAB-48/README.md), где время процесса включало
остановку сервера. Соседняя S8-429 (`c042668`) сокращает повторное
построение локаторов. Здесь меняется только жизненный цикл локальной
HTTP-фикстуры.

## Причина и изменение

В стандартном `socketserver.BaseServer.serve_forever` проверка признака
остановки выполняется после возврата селектора. Если HTTP-клиент
завершил работу, следующий запрос не разбудит слушатель. По умолчанию
`shutdown()` тогда может ждать остаток 500 мс. Это ожидание повторяется
на каждой новой фикстуре. Оно не связано со сроком получения ответа.

[LoopbackHTTPServer](../../../../src/testence/loopback.py) передаёт
стандартному циклу интервал 50 мс по умолчанию. Сохраняются явные
позиционные и именованные интервалы. Долгоживущий статический сервер
`python -m testence.loopback` явно оставлен на 500 мс. Не добавлены
фиктивные соединения, запросы, новые потоки или изменение тайм-аутов.
Клиенты внешних приложений не затронуты. Экономия относится к процессам
с локальным сервером, которым управляет Testence или сама фикстура.

## Изолированное измерение

[poll.py](poll.py) на базе сравнивает штатное значение и явные 50 мс
на 12 чередующихся парах. После единственного GET с полным ответом
`hello` клиент выдерживает 0, 40 или 180 мс до закрытия. Остановка —
от вызова `shutdown` до возврата из `join`, в мс.

| Показатель | 500 мс | 50 мс |
|---|---:|---:|
| До получения ответа, медиана | 2,97 | 2,95 |
| Завершение, медиана | 469,74 | 19,43 |
| Завершение, сумма | 5 246,40 | 378,46 |
| От старта потока до выхода, медиана | 513,88 | 62,15 |

Цена — более частая проверка при простое. В отдельной трёхсекундной
пробе один запрос и 6 вызовов `service_actions` в исходном варианте,
один запрос и 49 вызовов в опытном. `thread_time_ns` в обоих случаях
показал ноль при доступном разрешении. Это не доказывает отсутствия
нагрузки. Интервал опроса не является гарантией времени выхода.

[Тесты](../../../../tests/test_loopback.py) проверяют оба способа
передачи интервала и CLI, а также завершение слушателя во время работы
обработчика. После остановки клиент получил весь ответ, обработчик
принял ровно один запрос. До изменения упал только тест значения по
умолчанию, ещё 5 прошли за 2,40 с (`red.log`). После изменения в
`green.log` 35 тестов прошли за 10,46 с, включая повторное использование
соединений, разрыв, отказ, тайм-аут и журнал клиентских запросов.

## Четыре воркера и полный процесс

[Сравнение](cycle.py) берёт из git исходники A (`06948ae`) и B
(`d368dcd`) и одинаковый [session_scale](../../../../bench/session_scale.py).
Десять пар в отдельных процессах, порядок AB/BA меняется. На каждый
процесс 12 изолированных заказов, 4 воркера, реальные браузерные действия.
В обоих вариантах время от вызова Python включает сервер, pytest,
локальную проверку, чтение результатов и выход процесса.

[Разбор](results.py) проверил все 240 вариантов исполнения без повторов,
480 утверждений `session.scale/save`, `visible/a.visible` и
`stored/a.stored`. Каждый запуск содержит 12 входов, 12 открытий формы,
12 доверенных нажатий Save, 12 сохранений, 36 свежих чтений состояния
и 12 удалений. Совпали ID вариантов, план, тест и состав по
`timing.compare`. В каждом процессе pytest и оценка завершились с 0.
Сервер зарегистрировал 84 успешных ответа и 88 завершившихся
обработчиков соединения. Первый пилот `orders/p0-06948ae` остановился
после 12 успешных заказов из-за ошибочного равенства этих двух счётчиков.
Затем хронология стала привязываться к успешной отправке HTTP-ответов.
Сохранены измерения обоих счётчиков, пилот вне пар.

| Время, мс | A, медиана | B, медиана | Медиана B − A по парам | B быстрее |
|---|---:|---:|---:|---:|
| Процесс целиком | 8 797,33 | 8 030,21 | −663,83 | 7/10 |
| От старта pytest до оценки | 7 907,21 | 7 502,91 | −236,03 | 7/10 |
| Последний успешный ответ до вызова shutdown | 992,46 | 998,79 | +2,80 | 5/10 |
| Сам shutdown | 175,58 | 43,17 | −136,78 | 10/10 |
| Весь процесс без shutdown | 8 485,36 | 7 992,99 | −229,29 | 7/10 |

В отличие от изолированной пробы, `shutdown` здесь не включает `join`.
Сумма остановок 2 295,18 → 377,30 мс (−83,56%), диапазоны
10,49–489,46 и 0,45–61,54 мс. Полный процесс суммарно 87,408 → 82,017 с
(−6,17%). Время вне остановки тоже изменилось (−4,08%). Связывать с
исправлением можно сокращение ожидания остановки. Ускорение собственно
Playwright по этому опыту не установлено.

## Повторное создание сервера

[fixtures.py](fixtures.py) выполнил четыре чередующиеся пары
[tests/test_api_keepalive.py](../../../../tests/test_api_keepalive.py)
в отдельных процессах, с проверкой пути импорта снимка Testence.
Все десять тестов прошли в каждом запуске. Медиана времени процесса
снизилась с 5,434 до 1,686 с, выиграны 4/4 пары. В первой паре на
восьми фикстурах завершение занимало 0,50–0,51 с на тест до изменения,
0,05–0,06 с после. Внешний сервер и реальные запросы NextDish здесь
не использовались.

## Регрессия

`full.log` и `runs/r-20261227-133646-c5c694/run.jsonl` на `d368dcd`.
3144 теста прошли за 1682,71 с, 4 пропуска, прежнее предупреждение
`pytest_plugin.py:768` в `test_pytest_id_escapes_are_a_known_form`.
`examples.log` и `runs/r-20261227-140450-d421c0/run.jsonl`, 5 прошли,
1 пропуск за 11,92 с. Сверены мультимножества `(test,status)` у
`test.end` с ND-LAB-47. У всех 3146 прежних тестов и шести примеров
статусы совпали. Добавились две успешные проверки `test_loopback.py`.
Пропущены две проверки файловых ссылок, две проверки дерева процессов
и демонстрация `test_pack_assembly_demo`. Полные прогоны разных
итераций не образуют чередующуюся пару для оценки экономии.

Ruff проверил форматирование и код (441 файл), mypy прошёл по 141 файлу.
В `final.log` 14 тестов документации прошли за 0,88 с.

## Следующая гипотеза

В примерах `test_ui_and_api_agree_on_the_user` зарегистрирован клик
489 мс. По [ND-LAB-48](../ND-LAB-48/README.md) на готовом каталоге
первая проверка состояния на воркере заняла 402,63 мс в медиане.
В [ND-LAB-31](../ND-LAB-31/README.md) длинные разрывы таймера после
навигации совпали с задачей `Shutdown` из `widget_base.cc` на одном
воркере. Отдельно проверить, совпадает ли пропуск кадров первой страницы
на четырёх воркерах с остановкой обычного таймера или только с задержкой
`requestAnimationFrame`. Сравнить влияние наблюдателя и полный цикл,
не меняя график ожидания текста, который отдельно исследует S8-432
(`304afe4`). Для исходных квитанций из ND-LAB-48 повторить
`uv run --no-sync python -B "$d/../ND-LAB-48/measure.py" outputs/nd-lab48/traced outputs/nd-lab48/stock`
под общей блокировкой.

## Воспроизведение

Корень рабочей копии. В `outputs/nd-lab49/` находятся `before.json`,
`red.log`, `green.log`, `live.log`, `compare.log`, `fixtures.log` и
`final.log`. Последний заказ — `live/orders/p9-06948ae/runs/session-p9-06948ae`.
В `live/orders` файлы `times.json` и `summary.json`, внутри каждого
каталога запуска `result.json` и `stop.json`. Вывод модуля HTTP-клиента
сохранён в `live/fixtures/`.

Для первого измерения использован исходный `src` на `06948ae` с добавленными
`poll.py` и тестами. Выполнено с теми же переменными, под блокировкой
из следующего блока. Сначала с исходным `NO_PROXY`, для pytest с
`127.0.0.1,localhost`. Второй вызов ожидаемо красный.

```powershell
uv run --no-sync python -B "$d/poll.py" "$z/before.json" *> "$z/before.log"
uv run --no-sync pytest -q tests/test_loopback.py -p no:cacheprovider --basetemp="$z/red" --tb=short --durations=6 *> "$z/red.log"
```

Итоговые команды на исправленной версии со свежим каталогом вывода

```powershell
$ErrorActionPreference='Stop'
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-27/ND-LAB-49'
$z="$PWD/outputs/nd-lab49"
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
uv run --no-sync pytest -q tests/test_loopback.py tests/test_api_keepalive.py tests/test_api_request_evidence.py -p no:cacheprovider --basetemp="$z/green" --tb=short --durations=6 *> "$z/green.log"
$r=$LASTEXITCODE
Get-Content "$z/green.log" -Tail 17
if($r){exit $r}
}
Invoke-SerialLab {
New-Item -ItemType Directory -Path "$z/live" | Out-Null
uv run --no-sync ruff format "$d"
uv run --no-sync python -B "$d/cycle.py" "$z/live" *> "$z/live.log"
$r=$LASTEXITCODE
Get-Content "$z/live.log" -Tail 21
if($r){exit $r}
}
$env:NO_PROXY=$original
Invoke-SerialLab {
uv run --no-sync ruff format "$d"
uv run --no-sync python -B "$d/results.py" "$z/live/orders" *> "$z/compare.log"
$r=$LASTEXITCODE
Get-Content "$z/compare.log" -Tail 8
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/fixtures.py" "$z/live" *> "$z/fixtures.log"
$r=$LASTEXITCODE
Get-Content "$z/fixtures.log" -Tail 10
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
$dirs='src','tests','bench','scripts','examples','docs/audits/2026-12-27/ND-LAB-44/series.py','docs/audits/2026-12-27/ND-LAB-49'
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

Сверка локальных журналов

```powershell
@"
import json
from pathlib import Path
from collections import Counter
def tests(run):
    with (Path('runs')/run/'run.jsonl').open(encoding='utf-8') as f:
        return Counter((e['test'],e['status']) for e in map(json.loads,f) if e['kind']=='test.end')
for a,b,n in [('r-20261227-124914-3ffc2f','r-20261227-133646-c5c694',2),('r-20261227-132102-24ace6','r-20261227-140450-d421c0',0)]:
    old,new=map(tests,(a,b))
    print(sum(old.values()),sum(new.values()),'lost',list((old-new).keys())[:4])
    print('add',list(new-old)[:9])
    print('skips',[test for test,status in new if status=='skipped'])
    assert not old-new and sum((new-old).values())==n
    assert all(status=='passed' for test,status in new-old)
"@ | uv run --no-sync python -
```
