# ND-LAB-72 · Запуск контроллера и четырёх воркеров

28 декабря 2026 года. Windows, Python 3.13.11, Playwright 1.62.0,
Chromium headless shell. Два локальных извлечения `src` из `3981635`,
по 4 запуска, порядок AB BA, каждый с нуля на 32 заказах. Цель —
отделить импорт плагина от интервала в 1043,5 мс между run.start
контроллера и первым run.start воркера в [ND-LAB-71](../ND-LAB-71/README.md).

В `measure.py` ветка base не меняется. В копии probe добавлены отметки
sitecustomize при запуске Python, тела модуля pytest_plugin, настройки,
запуска сессии, передачи настроек узлу, разбора 32 планов и подготовки
collection.end. Запись измерений в отдельные файлы после окончания тестов.
Время этапов получено по системным часам одного хоста, длительность
load_plan по perf_counter_ns. Код плагина в проекте остался прежним.

## Контроли

Оба процесса и дочерний pytest проверяют путь к исходникам. Проверки
целостности статической страницы и всех 256 навигаций включены.
План session.scale, сценарий save. Шаги s1–s6 проверяют форму,
ввод и клик, a.visible и группу summary с heading, count, name, state,
amount под claim listing. Независимый GET проверяет a.stored под claim
stored. В `report.py` сверены все ID, порядок, хеши, 7 исходов на попытку,
ответы API, очистка и отсутствие повторов по правилам ND-LAB-71.
Все 256 заказов verified. Ошибок и пропусков в серии нет. Последний ID
`session-p3-base`. Сырые данные — `outputs/nd-lab72/p*-*/runs/session-*/run-gw*.jsonl`,
`p*-probe/clock-*.json`, `report.log`, `summary.json`.

## Что удалось разделить

Время в мс. Раздельные медианы по четырём контроллерам и 16 воркерам
с отметками. Вложенные интервалы не суммируются.

| Интервал | Контроллер | Воркер |
|---|---:|---:|
| Запуск pytest до sitecustomize | 70,4 | — |
| sitecustomize до тела модуля pytest_plugin | 449,0 | 472,2 |
| От начала тела pytest_plugin до конца | 124,4 | 132,7 |
| Из него импорты Testence | 114,0 | 120,8 |
| От импорта до pytest_configure | 98,4 | 93,2 |
| Сам pytest_configure Testence | 14,0 | 15,0 |
| После него до запуска сессии | 35,9 | 144,3 |
| Создание состояния сессии | 108,9 | 10,6 |
| Обработка коллекции Testence | — | 173,2 |
| Из неё 32 вызова load_plan | — | 32,2 |

От run.start контроллера до передачи настроек gw0 прошло 171,8 мс,
от gw0 до gw3 ещё 483,1 мс. У воркера от sitecustomize до передачи
настроек прошло 89,9 мс и затем до начала тела pytest_plugin 382,6 мс.
Это включает работу Python, xdist и pytest, а также загрузку и компиляцию
файла до первой строки. Стоимость каждой части ещё требует отдельного
замера. Наибольшее измеренное время тела плагина 439,8 мс у контроллера
и 302,9 мс у воркера. Эти числа не объясняют задержки чтения Playwright.

В base от запуска pytest до первого test.start медиана 2393,7 мс,
между контроллером и первым воркером 896,5 мс. Для pytest целиком
7178,2 мс, с локальной проверкой доказательств 7277,6 мс.
Медиана парных разниц probe минус base составила +228,2 мс до первого
test.start, +275,1 мс для pytest и +269,3 мс с проверкой. Разброс разниц
pytest от −368 до +1499 мс. Отметки и начальное состояние копий влияют
на измерение, поэтому менять настройки запуска на этом основании рано.

Дальше стоит выяснить, какие импорты нужны до первого теста, и сравнить
чистые версии без отметок. В соседней ветке уже есть локальное повторное
использование разбора планов (S8-279). При переносе потребуется проверка,
что повторный ключ JSON не может удалить действие. Эта проверка отдельно
описана в ND-LAB-73.

## Команды

Запуск из корня ветки с пустым каталогом вывода.

```powershell
$ErrorActionPreference='Stop'
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-28/ND-LAB-72'
$z="$PWD/outputs/nd-lab72"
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
uv run --no-sync python -B "$d/measure.py" "$z" *> "$z/measure.log"
$r=$LASTEXITCODE
Get-Content "$z/measure.log" -Tail 55
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/report.py" "$z" *> "$z/report.log"
$r=$LASTEXITCODE
Get-Content "$z/report.log" -Tail 55
if($r){exit $r}
}
$env:NO_PROXY=$original
```
