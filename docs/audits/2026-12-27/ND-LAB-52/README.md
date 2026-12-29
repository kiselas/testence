# ND-LAB-52 · Две сборки Chromium на ошибках сохранения

27 декабря 2026 года, `codex/nextdish-observation-lab`, база `74f4c32`.
Windows 11 build 26300, CPython 3.13.11, Playwright 1.62.0, loopback.
Продолжение [ND-LAB-51](../ND-LAB-51/README.md) и
[ND-LAB-47](../ND-LAB-47/README.md).

**Headless Shell завершил все шесть пар раньше. Для каждого варианта
обе сборки дали одинаковые результаты исполнения, оценки доказательств
и причины отказа.** Во всех парах различалась частота опроса. Есть
намеренные ошибки и неподтверждённые проверки. Поэтому штатное сравнение
оставило `wall_change_pct` пустым. Время ниже диагностическое.

## Что проверялось

[Матрица](../../../../bench/persistence_proof.py) очищает родительские
переменные Testence перед pytest. На базе передача `--channel` из первой
команды ниже вместо `pilot` в `before` завершилась кодом 2, `before.log`.
Теперь параметр задаёт `chromium` или `chromium-headless-shell` для
дочернего процесса. Сценарий сверяет настройку движка с переданным
значением. При явном выборе сборки в `result.json` появляется `channel`.
Без параметра сохраняется штатный выбор. Неподдерживаемый вариант
`unknown` отклонён до создания каталога.

[Запуски](matrix.py) чередуют порядок сборок в шести парах. Отдельный
процесс на 22 варианта, четыре воркера, один браузер на воркер и свежий
контекст на попытку. [Наблюдатель](launch.cjs) подтверждает имена файлов
`chrome.exe` и `chrome-headless-shell.exe` на всех 48 запусках браузера.
Трассировки протокола и дополнительных действий нет. Пилот `fresh-pilot`
в статистику не входит.

[Сверка](verify_matrix.py) проверяет файлы плана и теста, идентичность
проекций шагов, методов, исходов, привязок и записей по вариантам,
результаты попыток, локальную оценку качества и отдельную сверку с планом
в двух экземплярах. За 12 запусков получены 264 попытки без повторов,
264 строгих клика Save, 528 привязок `audit/save`
(`visible/a.visible` и `stored/a.stored`), 288 серверных записей.

| Варианты в каждом запуске | Исполнение | Подтверждение |
|---|---|---|
| reference, helper, stable, delayed | 4 passed | 4 verified |
| 15 вариантов из GAPS, включая shortcut и client-repair | 15 passed | 15 unverified |
| other-write | failed | unverified |
| lost | failed | violated |
| offline | failed | inconclusive |

В каждом запуске pytest вернул 1, оценка качества assurance вернула 10.
В `fresh-p5-full` исправляющая запись `client-repair` имеет
`event_id=gw3:186`. После s2 Save и s3 Saved GET вернул stored=false,
тест выполнил POST и только следующий GET вернул true. Причина отказа
`unexpected test API request between click and fresh read` сохранилась.
На копиях журналов также отклонены 24 переноса идентификаторов на
завершённые попытки и 34 переноса поля worker на другие активные
попытки. Сравнение моделей оставшихся 21 попыток не нашло изменений.

## Медианы

| Время | Chromium | Headless Shell |
|---|---:|---:|
| Процесс целиком, с | 11,145 | 8,358 |
| Контроллер, мс | 9 419,05 | 6 586,90 |
| Старт браузера воркера, мс | 1 531,50 | 1 058,30 |
| Первый setup, мс | 2 131,35 | 1 306,65 |
| Первый клик, мс | 239,90 | 84,45 |
| Последующие клики, мс | 79,70 | 75,85 |
| Закрытие браузера воркера, мс | 276,80 | 86,65 |

Медиана парной разницы полного времени 2,956 с, включая запуск стенда,
pytest, локальную оценку и повторное чтение результата матрицей.
Первые клики посчитаны по 24 воркерам каждой сборки, последующие по 108
попыткам каждой. Время воркеров пересекается. Чтений состояния 407 и
418 соответственно. Дедлайны и ожидания стабильности сохранены.
Переносить эти цифры на визуальные сравнения и длинные прогоны нельзя.

В `outputs/nd-lab52` сохранены `pairs.log`, `verify.log`, `pairs/summary.json`,
`pairs/times.json`, `pilot.log`, `unknown.log`, `defaults.log`, `docs.log`.
Последний запуск матрицы `pairs/p5-full/runs/fresh-p5-full`.
Проверки без параметра канала, включая переходы UI, 104 passed за 34,52 с.
Повтор команд проверки с `tmp/notes` и `notes.log` после добавления отчёта
прошёл на 441 файле Ruff и 141 файле mypy, 14 тестов документации прошли.
Следующая проверка — изменить только первое из двух сохранённых событий
опроса `stable` и `delayed` в копии памяти. Предварительно у `fresh-pilot`
подмена пути первого GET на соседний оставила обе попытки подтверждёнными.
Проверить также целые события с разными первым и последним ответами.

## Команды

Запуск из корня ветки с новым `$z`. При проверке кода возврата неверного
канала PowerShell должен позволять чтение `$LASTEXITCODE`.

```powershell
$ErrorActionPreference='Stop'
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-27/ND-LAB-52'
$z="$PWD/outputs/nd-lab52"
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
uv run --no-sync python -B bench/persistence_proof.py --channel chromium-headless-shell --group all --out "$z/pilot" *> "$z/pilot.log"
$r=$LASTEXITCODE
Get-Content "$z/pilot.log" -Tail 4
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync ruff format "$d" bench/persistence_proof.py
uv run --no-sync python -B "$d/matrix.py" "$z/pairs" *> "$z/pairs.log"
$r=$LASTEXITCODE
Get-Content "$z/pairs.log" -Tail 15
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync pytest -q tests/test_persistence.py tests/test_ui_transitions.py -p no:cacheprovider --basetemp="$z/tmp/defaults" --tb=short *> "$z/defaults.log"
$r=$LASTEXITCODE
Get-Content "$z/defaults.log" -Tail 6
if($r){exit $r}
}
$env:NO_PROXY=$original
Invoke-SerialLab {
uv run --no-sync ruff format "$d"
uv run --no-sync python -B "$d/verify_matrix.py" "$z/pairs" *> "$z/verify.log"
$r=$LASTEXITCODE
Get-Content "$z/verify.log" -Tail 17
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B bench/persistence_proof.py --channel unknown --out "$z/unknown" *> "$z/unknown.log"
$r=$LASTEXITCODE
Get-Content "$z/unknown.log" -Tail 3
if($r -ne 2 -or (Test-Path "$z/unknown")){throw "Unknown channel accepted"}
}
Invoke-SerialLab {
$dirs='src','tests','bench','scripts','examples','docs/audits/2026-12-27/ND-LAB-44/series.py','docs/audits/2026-12-27/ND-LAB-48/driver.py','docs/audits/2026-12-27/ND-LAB-48/measure.py','docs/audits/2026-12-27/ND-LAB-52'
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
