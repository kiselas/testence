# ND-LAB-61 · Проверка локальных страниц перед замером

27 декабря 2026 года, ветка `codex/nextdish-observation-lab`, база `e1fd6af`.
У соседней сессии `57714c6` работа над чтением журнала. Здесь продолжаем
[ND-LAB-60](../ND-LAB-60/README.md).

## Предложение и критерии приёмки

На синтетических страницах число кнопок и все прикладные проверки совпали,
но в ответе браузера обнаружился дополнительный скрипт. До дорогого прогона
нужен независимый сигнал о пригодности среды для сравнения.

Добавить автономную проверку в bench и явный флаг перед session_scale.
Один новый браузер, два размера документа, по одному прямому чтению и
одной загрузке браузером на размер. Ожидаемые байты известны заранее.
Проверить также сериализованный DOM, число запросов и отказ при ошибке
чтения. Изменение байта с сохранением длины, лишний запрос, скрипт,
перестановка или пропуск пробы не должны давать успешный результат.
В отчёте исключить адреса, тела и тексты исключений. Не включать проверку
в таймер pytest и не менять поведение существующих запусков без флага.
Положительная проверка окружения не засчитывается как выполнение заказа.

## Разные ответы в Chromium и Headless Shell

Windows 11 build 26300, CPython 3.13.11, Playwright 1.62.0, оба браузера
151.0.7922.34. В [bench/loopback_integrity.py](../../../../bench/loopback_integrity.py)
один новый браузер на проверку и отдельный контекст на размер.
Локальный HTTP/1.0, `no-store`, адрес 127.0.0.1. Обе исходные страницы
без скриптов. Маршрутизатор пропускает одну навигацию GET по точному
адресу документа. JavaScript страницы и service workers отключены
только в этой статической диагностике. Прогоны прикладных сценариев
используют штатную конфигурацию. Проверка не подключается к пользовательской
сессии. [RU](../../../ru/benchmark/loopback-integrity.md) и
[EN](../../../en/benchmark/loopback-integrity.md) описывают коды выхода.

| Канал | Кнопки | Ожидалось байт | Прямой GET | Браузер | Тегов script | DOM совпал |
|---|---:|---:|---:|---:|---:|---|
| chromium | 3 | 257 | 257 | 474 | 1 | нет |
| chromium | 1 000 | 39 036 | 39 036 | 39 253 | 1 | нет |
| chromium-headless-shell | 3 | 257 | 257 | 257 | 0 | да |
| chromium-headless-shell | 1 000 | 39 036 | 39 036 | 39 036 | 0 | да |

Совпали все прямые чтения. Во всех пробах на документ ровно два GET,
одна разрешённая навигация, ноль заблокированных запросов. Число
кнопок на месте даже при расхождении. В отличие от ND-LAB-60
JavaScript здесь отключён, HTML другой и тег в первом канале
зафиксирован без дополнительной загрузки. Установить причину изменения
или определить инициатора из отчёта нельзя.

[Отдельная калибровка](calibrate.py) не обращается за HTML по сети.
Проверены оба размера в обоих каналах. Сериализация исходного документа
совпала, замена Item 1 на Item X сохранила число кнопок и обнаружена при
сравнении DOM. Добавленный запрос картинки к тому же локальному серверу
был заблокирован до обработчика. Эта калибровка проверяет измеритель.
Она не даёт положительного вердикта HTTP.

**Ограничение сравнения каналов.** В [ND-LAB-54](../ND-LAB-54/README.md)
проверялись исходная фикстура и доказательства выполнения. У нас нет
байтов, которые получили оба браузера в каждом из тех заказов. Разницу
времени можно относить к полным конфигурациям на этой машине. Отделить
влияние изменения HTTP от движка браузера по тем данным нельзя.
Переключения канала по результату диагностики в коде нет.

## Встраивание в session_scale

Новый флаг [--check-integrity](../../../../bench/session_scale.py)
явно запускает проверку в том же канале до создания каталога и старта
pytest. Без флага вызова нет. Отдельная команда для Chromium и запуск
на 12 заказов с флагом оба завершились кодом 2. Сбой обнаружен на
первой странице и подтверждён на второй, `outputs/nd-lab61/gated`
отсутствует. Ни один заказ не засчитан. Headless Shell проверен как
отдельный явно выбранный канал. Его отдельная проверка и проверки
перед каждой из трёх серий завершились кодом 0.

Все серии на четырёх воркерах. Время pytest без предварительной
диагностики, проверки результатов и подготовки сервера. Это разные
объёмы работы, сравнения скорости между ними нет.

| ID запуска | Браузер | Заказы по воркерам | Утверждений | Время pytest, с |
|---|---|---|---:|---:|
| session-shell-orders | один на воркер | 3, 3, 3, 3 | 24 | 7,394 |
| session-shell-fresh | новый на заказ | 1, 1, 1, 1 | 8 | 4,588 |
| session-shell-trusted | один на воркер | 6, 6, 6, 6 | 48 | 6,359 |

Для всех 40 заказов `session.scale/save` приняты `visible/a.visible`
и `stored/a.stored`. Каждый раз проверяется исходный Pending, выполняются
ввод Order и клик Save, сверяется точный текст Saved, затем состояние
по отдельному GET и пустота после очистки. У штатной формы уже было
условие `event.isTrusted`. Действия, план, фикстура и их порядок
не менялись.

## Регрессия отчёта

Первый разбор `session-shell-orders` в `inspect_run` остановился на
строке 36 исходного [session_scale_report.py](../../../../bench/session_scale_report.py).
Агрегат содержал 12 открытий страниц и 12 закрытий контекстов.
Проверка требовала 16. Начиная с [ND-LAB-43](../ND-LAB-43/README.md),
`6721275`, старт владельца браузера не создаёт пустую страницу на
каждом воркере.

Теперь отчёт проверяет одну последовательность создания контекста,
страницы и закрытия на заказ. Дополнительные служебные страницы
допустимы только при явной полной последовательности без теста у
каждого из четырёх владельцев. Суммарные счётчики должны соответствовать
событиям. Смешанная схема не проходит. Старый вариант счётчиков проверен
синтетически, совместимость с произвольными старыми версиями формата
журнала не установлена.

До сравнения времени отчёт связывает шаги и чтения одного proof_id,
проверяет вызов штатных методов Playwright, отсутствие ослаблений,
строгий порядок и содержание запросов к состоянию. Экспорт с отключёнными
assert запрещён. Это специализированная проверка фиксированного
сценария по журналу. Она не доказывает отсутствие сетевого вызова,
который не оставил следа в этом журнале.

[На копиях](tamper.py) первого заказа gw0 последней серии отклонены
12 дефектов. Убраны клик и видимое утверждение по отдельности,
подставлены POST, другой движок, force, ранний GET, дополнительная
запись, чужой заказ, повтор ID, UI вместо API, неполная очистка и
лишний служебный контекст одного воркера. Нумерация событий после
изменения восстанавливалась. Исходный журнал побайтно сохранён,
повторный разбор совпал, `session_timeline.analyze` подтвердил 24 заказа.

## Регрессия и артефакты

Новые тесты [диагностики](../../../../tests/test_loopback_integrity.py)
и [отчёта](../../../../tests/test_session_scale_report.py) вместе с
проверками сервера и временной шкалы дали 57 успешных тестов за 2,07 с.
Ранее набор сервера и диагностики дал 30 за 1,78 с. Ruff format и lint
прошли, mypy проверил 141 файл, 14 тестов документации прошли за 0,79 с.

Локальные данные в `outputs/nd-lab61`. Отдельные отчёты `live.log` и
`shell.log`, остановленный запуск `gated.log`, калибровка `calibration.log`,
копии в памяти проверены в `tamper.log`. Последний запуск
`shell-trusted/runs/session-shell-trusted`, итоги в
`shell-trusted/result.json` и `shell-trusted/ci.json`. Это локальная
оценка доказательств, без удалённого CI.

Полный pytest на содержимом `0b050e8` и `4cd1d09` дал 3 204 успеха,
4 пропуска, одно предупреждение за 1 790,77 с.
`outputs/nd-lab61/full.log` и `runs/r-20261227-170750-e96c45`.
В Windows недоступны две проверки ссылок с WinError 1314 и две
проверки процессов для других платформ. Предупреждение о параметре
`secret` в ID в `test_pytest_id_escapes_are_a_known_form`.
Примеры прошли за 10,93 с, 5 успешных и пропуск демонстрации
`demo_failure`. Журнал `runs/r-20261227-173743-564c0c`,
`outputs/nd-lab61/examples.log`.

## Следующая гипотеза

К завершению сессии соседняя ветка изучает геометрию коллекций
(`590c887`) и стоимость стека на кликах (`ef60d44`). Здесь следующий
вопрос — может ли статическая проба пройти при изменённой форме заказа.
Зафиксировать полученные байты именно навигации теста после штатных
проверок без дополнительного GET и сохранить только признаки совпадения.
Проверить подмену той же длины и цену такой диагностики на четырёх
воркерах в одном явно выбранном канале. Не делать вывод о разнице
реализаций браузеров по одной машине.

## Воспроизведение

Для нового запуска укажите свободный каталог. Ниже записаны независимые
опыты. В строках `Write-Output` код отдельного процесса показан явно,
чтобы виден был и отказ среды. В исходных командах каждый такой блок
завершался `exit $r` в отдельном PowerShell. При расхождении в другом
окружении каталог соответствующей серии не появится. Не выполняйте
анализ несуществующих результатов. Для имеющихся артефактов следующая
проверка — `uv run --no-sync python -B "$d/tamper.py" "$z/shell-trusted"`
после задания переменных.

```powershell
$ErrorActionPreference='Stop'
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-27/ND-LAB-61'
$z="$PWD/outputs/nd-lab61"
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
uv run --no-sync python -B bench/loopback_integrity.py *> "$z/live.log"
$r=$LASTEXITCODE
Get-Content "$z/live.log" -Tail 4
Write-Output "exit $r"
}
Invoke-SerialLab {
uv run --no-sync python -B bench/session_scale.py --out "$z/gated" --cases 12 --check-integrity *> "$z/gated.log"
$r=$LASTEXITCODE
Get-Content "$z/gated.log" -Tail 4
if($r -and (Test-Path "$z/gated")){throw "output created after failed check"}
Write-Output "exit $r"
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/calibrate.py"  *> "$z/calibration.log"
$r=$LASTEXITCODE
Get-Content "$z/calibration.log" -Tail 15
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B bench/loopback_integrity.py --channel chromium-headless-shell *> "$z/shell.log"
$r=$LASTEXITCODE
Get-Content "$z/shell.log" -Tail 4
Write-Output "exit $r"
}
Invoke-SerialLab {
uv run --no-sync python -B bench/session_scale.py --out "$z/shell-orders" --cases 12 --check-integrity --channel chromium-headless-shell *> "$z/shell-orders.log"
$r=$LASTEXITCODE
Get-Content "$z/shell-orders.log" -Tail 4
if($r -and (Test-Path "$z/shell-orders")){throw "output created after failed check"}
Write-Output "exit $r"
}
Invoke-SerialLab {
uv run --no-sync python -B bench/session_scale.py --out "$z/shell-fresh" --cases 4 --fresh-process --check-integrity --channel chromium-headless-shell *> "$z/shell-fresh.log"
$r=$LASTEXITCODE
Get-Content "$z/shell-fresh.log" -Tail 4
if($r -and (Test-Path "$z/shell-fresh")){throw "output created after failed check"}
Write-Output "exit $r"
}
Invoke-SerialLab {
uv run --no-sync python -B bench/session_scale.py --out "$z/shell-trusted" --cases 24 --check-integrity --channel chromium-headless-shell *> "$z/shell-trusted.log"
$r=$LASTEXITCODE
Get-Content "$z/shell-trusted.log" -Tail 4
if($r -and (Test-Path "$z/shell-trusted")){throw "output created after failed check"}
Write-Output "exit $r"
}
$env:NO_PROXY=$original
Invoke-SerialLab {
uv run --no-sync pytest -q tests/test_loopback_integrity.py tests/test_loopback.py -p no:cacheprovider --basetemp="$z/tmp/focus" --tb=short *> "$z/focus.log"
$r=$LASTEXITCODE
Get-Content "$z/focus.log" -Tail 16
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync pytest -q tests/test_loopback_integrity.py tests/test_loopback.py tests/test_session_scale_report.py tests/test_session_timeline.py -p no:cacheprovider --basetemp="$z/tmp/proof" --tb=short *> "$z/proof.log"
$r=$LASTEXITCODE
Get-Content "$z/proof.log" -Tail 16
if($r){exit $r}
}
Invoke-SerialLab {
@"
from pathlib import Path
from bench.session_scale_report import inspect_run
for label,n,reuse in [('shell-fresh',4,False),('shell-orders',12,True),('shell-trusted',24,True)]:
    identity, report=inspect_run(Path(r'$z')/label,n,reuse=reuse,channel='chromium-headless-shell')
    print(label,identity['assertions'],identity['verified_variants'],identity['counts'],report['worker_attempts'])
    assert identity['assertions']==2*n and identity['verified_variants']==n
"@ | uv run --no-sync python -B -
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
$env:TESTENCE_DEBUG_PORT='0'
uv run --no-sync ruff format "$d/tamper.py"
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync ruff check "$d/tamper.py" --fix
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync python -B "$d/tamper.py" "$z/shell-trusted" *> "$z/tamper.log"
$r=$LASTEXITCODE
Get-Content "$z/tamper.log" -Tail 15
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
