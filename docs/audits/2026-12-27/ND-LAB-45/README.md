# ND-LAB-45 · Стоит ли разносить старт четырёх воркеров

27 декабря 2026 года, `codex/nextdish-observation-lab`. База измерений
`6b3c2ee`, анализ использует [ND-LAB-44](../ND-LAB-44/README.md)
из `2e2f843`. Windows 11 build 26300, CPython 3.13.11, Playwright
1.62.0, локальный Chromium headless. Соседняя S8-421 (`e9a965a`)
проверяет согласованность историй воркеров. Здесь проверяем влияние
момента первого запуска на клики и продолжительность всего прогона.

## Решение

**Оставляем одновременный запуск.** Первый клик стал быстрее в медиане
при разнесении старта, но выгода для всего цикла не повторилась по сумме.
В первом блоке шести пар сэкономили 1,135 с, во втором потеряли 1,054 с.
Изменение общей длительности за 12 пар составило всего −0,076%.
При старте по очереди самое долгое нажатие заняло 749,3 мс
(`p2-175`, gw0 в первом блоке). В последней паре полный процесс вырос
с 8,430 до 10,101 с. Эти наблюдения входят в расчёт.

| Показатель | Без задержки | Шаг 175 мс |
|---|---:|---:|
| Процесс с uv и остановкой сервера, медиана, с | 8,876 | 8,772 |
| Сумма 12 процессов, с | 106,288 | 106,207 |
| От старта pytest до конца локальной оценки, сумма, с | 96,285 | 97,026 |
| Часы контроллера, сумма, с | 82,484 | 82,885 |
| Первые клики ≥300 мс из 48 | 32 | 15 |
| Первые клики p50 / p95 / max, мс | 376,05 / 538,7 / 570,4 | 202,35 / 530,8 / 749,3 |
| Последующие 96 кликов p50 / p95 / max, мс | 43,8 / 156,8 / 170,2 | 44,5 / 161,4 / 167,5 |

Разнесённый старт выиграл 8 из 12 пар по времени процесса (медиана
парной разности −182 мс). На отрезке от запуска pytest до локальной
оценки выиграл 6 из 12, суммарно потратил на 0,77% больше времени.
p95 по ближайшему рангу вверх. Проверки вынесены в [density.py](density.py).

## Условия и следующая гипотеза

[session_scale](../../../../bench/session_scale.py) один раз перед первым
тестом воркера ждёт `index × offset`, то есть 0, 175, 350 и 525 мс в
опытной группе. В контроле все значения нулевые. Независимые процессы
по 12 заказов, в каждой паре меняем порядок, второй блок начинаем с
опытной группы. Нет инструментирования драйвера или страницы. Каждый
прогон содержит четыре запуска браузера, по новому контексту на заказ.
Тест, план, набор вариантов и счётчики операций совпадают во всех 24
прогонах. Подтверждены 288 попыток без повторов и 576 проверок по
`session.scale/save`, включая `visible/a.visible` и `stored/a.stored`.
На процесс 12 настоящих нажатий `Save`, 12 сохранений, 36 свежих чтений,
12 удалений. Локальная оценка успешна в каждом прогоне.

Следующая гипотеза связана с отдельной настройкой `reduced_motion`
после создания страницы. На 144 страницы без задержки пришлось
809,8 мс в `page.emulation`, с задержкой 2045,3 мс. Это сумма времени
воркеров, часть интервалов перекрывается. Проверить на отдельном
кандидате передачу параметра при создании чистого контекста и изменение
всего цикла, включая `page.create`. До принятия установить эквивалентность
для всплывающих окон, переключения media, устройств, подключённых и
постоянных профилей. Сохранить init script, трассировку и проверку
стабильности при клике. В этой итерации продукт не менялся.

## Воспроизведение

Из корня рабочей копии с новым каталогом вывода. Локальные результаты
`outputs/nd-lab45/` и `outputs/nd-lab45/repeat/`, в каждом `pairs.log`,
`times.json`, `summary.json` и каталоги `p{0..5}-{0,175}/`. Имена
запусков в блоках повторяются, журналы разделены каталогами. Последний
`repeat/p5-175/runs/session-p5-175/`. Анализ в `report.log`, проверка
документации в `docs.log`. Ruff проверил код и форматирование
(438 файлов), mypy прошёл по 141 файлу. Все 14 тестов документации
прошли за 0,87 с.

```powershell
$ErrorActionPreference='Stop'
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-27/ND-LAB-45'
$z="$PWD/outputs/nd-lab45"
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
& {
  $times=[ordered]@{'0'=@();'175'=@()}
  foreach($i in 0..5){
    $offsets=if($i%2){'175','0'}else{'0','175'}
    foreach($ms in $offsets){
      $name="p$i-$ms"
      $timer=[Diagnostics.Stopwatch]::StartNew()
      uv run --no-sync python -B bench/session_scale.py --out "$z/$name" --cases 12 --offset-ms $ms *> "$z/$name.log"
      $timer.Stop()
      if($LASTEXITCODE){Get-Content "$z/$name.log" -Tail 10;exit $LASTEXITCODE}
      $times[$ms]+=$timer.Elapsed.TotalSeconds
      $times | ConvertTo-Json | Set-Content -Encoding utf8 "$z/times.json"
      "$name $($timer.Elapsed.TotalSeconds)" | Tee-Object -FilePath "$z/pairs.log" -Append
    }
  }
}
}
Invoke-SerialLab {
$z="$z/repeat"
New-Item -ItemType Directory -Path "$z" | Out-Null
& {
  $times=[ordered]@{'0'=@();'175'=@()}
  foreach($i in 0..5){
    $offsets=if(!($i%2)){'175','0'}else{'0','175'}
    foreach($ms in $offsets){
      $name="p$i-$ms"
      $timer=[Diagnostics.Stopwatch]::StartNew()
      uv run --no-sync python -B bench/session_scale.py --out "$z/$name" --cases 12 --offset-ms $ms *> "$z/$name.log"
      $timer.Stop()
      if($LASTEXITCODE){Get-Content "$z/$name.log" -Tail 10;exit $LASTEXITCODE}
      $times[$ms]+=$timer.Elapsed.TotalSeconds
      $times | ConvertTo-Json | Set-Content -Encoding utf8 "$z/times.json"
      "$name $($timer.Elapsed.TotalSeconds)" | Tee-Object -FilePath "$z/pairs.log" -Append
    }
  }
}
}
$env:NO_PROXY=$original
Invoke-SerialLab {
uv run --no-sync ruff format "$d"
uv run --no-sync python -B "$d/density.py" "$z" *> "$z/report.log"
$r=$LASTEXITCODE
Get-Content "$z/report.log" -Tail 25
if($r){exit $r}
}
Invoke-SerialLab {
$dirs='src','tests','bench','scripts','examples','docs/audits/2026-12-27/ND-LAB-41/pairs.py','docs/audits/2026-12-27/ND-LAB-45'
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
