# ND-LAB-59 · Где задерживается переход и какой кадр ждёт клик

27 декабря 2026 года, ветка `codex/nextdish-observation-lab`, база
`f9fdea4`. Windows 11 build 26300, CPython 3.13.11, Playwright 1.62.0,
Chromium headless из [ND-LAB-58](../ND-LAB-58/README.md).
Соседняя сессия `b258bda`, S8-448, занимается чтением журнала.
Здесь проверяем, встречается ли длинный `widget_base.cc Shutdown`
при HTTP-навигациях и при ожидании кликабельности.

**На HTTP обе длинные задачи Shutdown пришлись на переход между
страницами.** В пяти медленных чтениях на файловых страницах
такая задача совпала по времени с самим чтением. У двух медленных
кликов с трассировкой задержалось получение первого кадра. Это
отдельный случай, где таймер документа продолжал работать.

Код продукта, лимиты, число воркеров и способ взаимодействия с UI
сохранены. Включать трассировку по умолчанию оснований нет.

## Переходы между одинаковыми страницами

[Запуск](navigation.py) чередует четыре пары свежих процессов.
В каждой ячейке один браузер и одна вкладка, 24 навигации по 3 и
1 000 кнопкам в сбалансированном порядке. В [стенд ND-LAB-57](../ND-LAB-57/trial.py)
добавлен порт loopback. Сервер отдаёт байты тех же файлов с `no-store`.
Проверены порядок 96 GET, статус 200 и итоговые URL. Запрос favicon
получает 204 отдельно. Хеши двух документов в `nav/sha256.json`.

На каждом документе три разных CSS по 22 свежих чтения последней
кнопки, по семь полей в каждом. Совпали все 12 672 результата.
В таблице полное время процесса включает запуск, остановку и разбор
трассы. В остальных столбцах медианы в миллисекундах, в скобках
максимум перехода. `goto` измерен в драйвере, серии чтений в Python.

| Пара и источник | Процесс, с | goto, мс | 66 чтений на 3 | 66 чтений на 1 000 |
|---|---:|---:|---:|---:|
| 0 file | 17,164 | 38,36 (111,17) | 250,23 | 457,89 |
| 0 HTTP | 20,433 | 100,17 (152,29) | 247,59 | 490,30 |
| 1 HTTP | 20,479 | 85,72 (542,08) | 256,51 | 457,57 |
| 1 file | 16,386 | 33,99 (118,22) | 249,10 | 492,85 |
| 2 file | 18,793 | 39,15 (99,26) | 304,33 | 497,61 |
| 2 HTTP | 20,421 | 92,67 (136,39) | 294,69 | 478,04 |
| 3 HTTP | 20,753 | 92,34 (133,80) | 288,62 | 502,15 |
| 3 file | 17,996 | 34,98 (86,91) | 290,05 | 478,13 |

[Разбор](shutdown.py) привязывает временные метки рендерера
к часам Node через начало документа и все интервалы CDP, как в
[ND-LAB-58](../ND-LAB-58/renderer.py). Для покрытия промежутков
между документами требует общее пересечение границ смещения на всём
процессе. Ширина интервала 1,41–1,84 мс с допуском по 0,5 мс.
Учитываем только гарантированное пересечение для всех допустимых
смещений. Ниже все задачи `widget_base.cc Shutdown` от 100 мс
на потоках документов, время в мс. `tdur` отражает время потока.

| Серия | RPC | Метод | RPC Node | Задача | tdur | Пересечение от |
|---|---:|---|---:|---:|---:|---:|
| marked-http-1 | 443 | goto | 542,08 | 423,15 | 0,56 | 421,45 |
| marked-http-1 | 1307 | goto | 512,53 | 410,51 | 0,84 | 408,81 |
| marked-file-1 | 156 | evaluateExpression | 418,01 | 394,53 | 0,12 | 393,12 |
| marked-file-1 | 231 | getAttribute | 239,10 | 215,36 | 0,13 | 213,95 |
| marked-file-1 | 455 | getAttribute | 279,46 | 276,75 | 0,08 | 273,83 |
| marked-file-1 | 574 | getAttribute | 141,21 | 137,66 | 1,14 | 136,25 |
| marked-file-1 | 716 | getAttribute | 187,88 | 176,85 | 0,10 | 174,82 |
| marked-file-1 | 996 | getAttribute | 401,99 | 397,56 | 0,10 | 393,57 |

У RPC 231 задержка случилась при первом `Runtime.evaluate` (229,78 мс).
Сама команда `querySelectorAll` заняла 6,23 мс. В других четырёх случаях
до входа в селектор прошло минимум 138,32–393,20 мс. Для пяти чтений
разница времени Python и Node 0,45–1,03 мс. Максимум времени поиска
внутри селектора 3,50 мс. На HTTP максимум полного чтения 47,59 мс.

Все восемь случаев пришлись на одну пару процессов. По ней нельзя
заключить, что протокол определяет место задержки, что задержки
исчезли или что известно, чего именно ждал поток. Один только
замер поиска после навигации пропускает часть затрат.

## Полный заказ на четырёх воркерах

[Серия](checkout.py) использует 100 кнопок, по 12 заказов в процессе,
новый контекст на заказ, по браузеру на воркер. В обоих вариантах
работают измерители Python, Node, CDP и таймер документа с периодом 8 мс.
В варианте trace [фикстура](action_trace.py) дополнительно включает
Chromium Tracing перед заказом, завершает после очистки и чтения часов.
Сохраняются только отобранные интервалы, имена задач, номера потоков
и метки документов. Вызовов rAF из измерителя нет.

| Пара | Контроль, с | Трассировка, с | Разница, с |
|---|---:|---:|---:|
| 0 | 10,830 | 12,651 | +1,821 |
| 1 | 12,449 | 12,924 | +0,474 |
| 2 | 11,023 | 11,209 | +0,186 |
| 3 | 11,603 | 11,482 | −0,121 |

Медиана парных разниц полного процесса +0,330 с. Знак меняется.
Максимумы 240 чтений отпечатков в каждой группе 32,71 и 14,48 мс.
Среди 192 `checkElementStates` в каждой группе от 100 мс заняли
8 и 2 соответственно. Максимумы 227,48 и 123,26 мс. На таких выборках
нельзя считать снижение количества задержек эффектом трассировки.

[Сверка](verify.py) требует две последовательные пары
`RequestAnimationFrame` и `FireAnimationFrame` на клик и единое
допустимое смещение часов для всех четырёх команд на документе.
Каталог не заказывает собственных кадров. Все 384 пары согласованы.
Оба длинных ожидания в `session-p0-trace-marked`, первый клик s5,
RPC 22. Значения в мс.

| Воркер, заказ | Проверка | Первый кадр | Пересечение с проверкой от | Второй кадр | Разрыв таймера |
|---|---:|---:|---:|---:|---:|
| gw0, 0 | 123,26 | 114,56 | 114,56 | 3,35 | 9,20 |
| gw2, 4 | 103,15 | 94,14 | 93,63 | 5,76 | 8,90 |

Нет записанной задачи с гарантированным пересечением от 5 мс в этих
двух окнах. Согласуется с [ND-LAB-50](../ND-LAB-50/README.md).
В рамках этого опыта не удалось повторить 470 мс на клике.
Контроль не содержит трассы кадров, поэтому переносить вывод на его
восемь задержек нельзя.

## Проверки и передача

Проверены все 96 вариантов `session.scale/save`, 384 клика без force,
480 диагностических чтений, отсутствие `fingerprint_issue` и повторных
попыток. Проверки `selection/a.selection` (12,54,93),
`visible/a.visible` (Pending → Saved) и `stored/a.stored` (свежий GET
после UI) сохранены. Сверены фактические команды мыши, POST страницы,
очистка и пустое состояние, хеши плана, теста, вариантов и сопоставимость
нагрузки. У 32 воркеров подтверждены запуск и завершение.

На копиях обеих первых серий отвергнуты по 15 повреждений из
[ND-LAB-57](../ND-LAB-57/check_orders.py), включая пропуск, необязательную
проверку и замену Save на POST. На каждой трассируемой серии отвергнуты
ещё пять вариантов с пропавшими метками, чужим потоком, неверной
длительностью, удалённым и опоздавшим кадром. Это проверки анализатора
аудита. После записи добавлена защита от двойного учёта события кадра
от 5 мс, которое уже сохраняет общий сборщик. Синтетически проверены
4 999 и 5 000 мкс. На записанных данных таких дубликатов не было.
Повторный анализ ND-LAB-58 восстановил все четыре прежних пересечения.

Последний запуск `session-p3-control-marked`. Локальные файлы
`outputs/nd-lab59/nav/{summary,tasks}.json`, `nav/marked-*.log`,
`orders/summary.json`, `orders/p*-*-marked/{runs,*.clocks,*.spans.json}`,
`final-frames.log`. Последний файл описывает повторный разбор тех же
попыток. Только синтетика. Сценариев с отказом в основной серии нет.

Следующая гипотеза — проверить на тех же HTTP-документах, какой вклад
в `goto` дают ожидание ответа loopback и время до события load.
Сопоставить время сервера, Network и Page с `Shutdown`. Для проверки
сохранности текущей базы повторить `shutdown.py` и `verify.py` ниже
по имеющимся данным, для новой серии нужен свободный каталог вывода.

Ruff format и lint прошли на 443 файлах в проверяемых каталогах
с учётом скриптов аудита, mypy на 141 файле. Все 14 тестов документации
прошли за 0,79 с. Полный pytest и examples после ND-LAB-58 повторно
не запускались, изменения только в скриптах измерений и их документации.

## Команды

Для отдельного повторного анализа `marked-kind` нужны файлы ND-LAB-58.
Основные серии от них независимы. Команды приведены для итоговых скриптов.

```powershell
$ErrorActionPreference='Stop'
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-27/ND-LAB-59'
$z="$PWD/outputs/nd-lab59"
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
uv run --no-sync python -B "$d/../ND-LAB-58/renderer.py" outputs/nd-lab58/samples marked-kind 12 *> "$z/recheck.log"
if($LASTEXITCODE){Get-Content "$z/recheck.log" -Tail 10;exit $LASTEXITCODE}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/navigation.py" "$z/nav" *> "$z/nav.log"
$r=$LASTEXITCODE
Get-Content "$z/nav.log" -Tail 15
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/checkout.py" "$z/orders" *> "$z/orders.log"
$r=$LASTEXITCODE
Get-Content "$z/orders.log" -Tail 15
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/shutdown.py" "$z/nav" *> "$z/shutdown.log"
$r=$LASTEXITCODE
Get-Content "$z/shutdown.log" -Tail 18
if($r){exit $r}
}
Invoke-SerialLab {
$env:LAB59_TOOLS=(Resolve-Path "$d/../ND-LAB-58").Path
$env:LAB59_HOME=(Resolve-Path $d).Path
@"
import os,sys
sys.path.insert(0,os.environ['LAB59_HOME'])
from action_trace import ActionTrace
t=ActionTrace()
t.collect(dict(value=[dict(pid=1,tid=2,ph='X',ts=1000,dur=duration,name='FireAnimationFrame') for duration in (4999,5000)]))
assert len(t.events)==2 and [e[3] for e in sorted(t.events)]==[4.999,5]
"@ | uv run --no-sync python -B -
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/verify.py" "$z/orders" *> "$z/final-frames.log"
$r=$LASTEXITCODE
Get-Content "$z/final-frames.log" -Tail 15
if($r){exit $r}
}
$env:NO_PROXY=$original
Invoke-SerialLab {
$dirs='src','tests','bench','scripts','examples',"$d/../ND-LAB-57/trial.py","$d/../ND-LAB-58/renderer.py",$d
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
