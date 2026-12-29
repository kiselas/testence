# S8-344. Готовность файла порта Chromium на Windows

26 декабря 2026 года. Testence от `800d59c`, NextDish на `135437be`.
Windows 11, Python 3.13.11, Playwright 1.62.0, Chromium Headless Shell,
профиль pairedcss. Один исполнитель и два процесса проверки готовности.
Работа в изолированном синтетическом окружении. [Наблюдатель](port_ready.py)
включается только в [экспериментальном плагине](bundle_plugin.py).
Код приложения, тесты NextDish, общее ядро и CI/CD не менялись в S8-344.

## Два случая отказа

В [S8-307](channel-module.md) и [S8-342](qr-session.md) на CORE-446
s44 появилась одна ошибка при запуске дополнительного браузера.
В `s8295-chw-pairedcss` событие 1794 зафиксировало PermissionError
при чтении DevToolsActivePort через 113,2 мс от начала шага.
Тест оборвался до действий гостя. Из 1 063 обязательных результатов
не получены 36, все относятся к CORE-446. Из общих с v 1 027 результатов
сменился только исход `banquets.ru.core-446.cleanup`. Завершающая
проверка после прерывания тоже обнаружила расхождение.
Ошибок целостности журнала нет. Сравнение модуля и отпечатков отклонено.
Записи в `$suite/runs/s8295-chw-pairedcss/run.jsonl`, причина отказа
сверки в `$z/compare342-w.log` и `$z/fingerprints342-w.log`.

В `stand/banquet_tab.py` проверка существования файла и чтение
выполняются отдельно. Файл может уже существовать, но быть недоступным.
Точная причина отказа Windows по этому сообщению неизвестна.

## Проверка готовности

Ожидаем публикации одной полной строки порта в пределах исходных
15 с, с прежним интервалом до 25 мс. Не принимаем незавершённое
число без перевода строки, ноль или выход за пределы 65535.
Проверяем, жив ли процесс, включая момент после чтения. Отсутствие
файла или отказ в доступе оставляют ожидание открытым. По истечении
срока последняя ошибка доступа сохраняется как причина исключения.
Другие ошибки ввода-вывода передаются сразу. Выдаётся только адрес
на 127.0.0.1. Нет повторного подключения по CDP, запуска процесса,
входа гостя или действия в интерфейсе.

Восемь проверок с управляемыми часами охватывают отсутствующий,
временно или постоянно недоступный и частично записанный файл,
невалидные номера, истечение срока во время чтения, остановку
процесса до готовности и сразу после чтения, другую ошибку ОС.
В полевом опыте для каждого гостевого профиля первый доступ
при обнаружении файла искусственно завершается PermissionError.
Следующие чтения обращаются к настоящему файлу. В отдельный
`port-ready.json` записываются признаки инъекции и успешного
завершения, счётчик фактических отказов ОС и время в миллисекундах.

## Результат

В `s8295-chx-pairedcss` на свежем стенде все три искусственных отказа
обработаны до подключения. Время готовности 132,769, 131,522 и
131,431 мс. Дополнительных отказов ОС не было. CORE-446 s44 завершён
успешно, событие 1964. Сценарий получил verified. Сверка 24 планов
вернула 0, на месте 1 063 значения, 408 событий oracle, 2 450 шагов.
Команда pytest заняла 194,683 с, код 1. Остались четыре нарушения
CORE-455, CORE-463, CORE-458, CORE-464. Ошибок целостности нет.
Отдельное сравнение отпечатков с o вернуло 1 из-за 68 UUID и
трёх текстов с отличиями. Дополнительных исчезновений не обнаружено.
См. `$suite/runs/s8295-chx-pairedcss/run.jsonl`, `$z/compare344-x.log`,
`$z/fingerprints344-x.log`, `$z/steps344-x.log` и
`$z/s8295-chx/s8295-chx-pairedcss/port-ready.json`.

Это контроль на инъекции. Он не устанавливает причину исходного отказа
и не доказывает устранение всех сбоев ОС. Перед переносом в обвязку
приложения проверить новый процесс с настоящей временной блокировкой
файла Windows и отдельный сценарий с постоянным отказом. На обоих
контролировать завершение процесса и отсутствие действий до готовности.

Финальные проверки серии — 585 файлов Ruff, 149 исходных файлов mypy.
В [общей регрессии](../collection-guard/small-rules.md) проверено ядро.
После неё добавлен только лабораторный режим и обновлены документы.
Все 19 проверок документации и времени прошли за 0,42 с.
Команды Ruff и mypy приведены в общей регрессии, последний лог
mypy сохранён в `$z/mypy344.log`.

## Воспроизведение

В блоке сверки w выводятся только счётчики и адреса утверждений.
Чтобы повторить x, нужен отдельный свободный тег и новые каталоги.
Стенд в `late_field.ps1` требует чистую рабочую копию на указанном
коммите. В поле одновременно проверяются оба способа [чтения QR](qr-session.md).

```powershell
Set-Location D:/Projects/testence-s873
$z="$PWD/outputs/s8155-20261221"
$tv="$PWD/.venv/Scripts/python.exe"
$d='docs/audits/2026-12-23/collection-guard'
$p='docs/audits/2026-12-23/playwright-diagnostics'
$suite='D:/Projects/ai_rest_gid_nd058/tests_e2e/testence'
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
from testence.evidence import read_serial_ledger
from testence.export import LoadedRun
from collections import Counter
observed={}
for tag in "vw":
 path=suite/f"runs/s8295-ch{tag}-pairedcss"
 events=list(read_serial_ledger(path))
 run=LoadedRun.from_directory(path)
 scores=Counter((t.status,t.assurance) for t in run.tests)
 print(tag,run.run_status,len(run.integrity_errors),scores)
 observed[tag]={(e["case_id"],e["assertion_id"]):e["outcome"] for e in events if e["kind"]=="assertion"}
 assert len(observed[tag])==sum(e["kind"]=="assertion" for e in events)
 assert sum(k.endswith(".invitation") and v=="passed" for (case,k),v in observed[tag].items())==14
 if tag=="w":
  (broken,)=[e for e in events if e["seq"]==1794]
  assert broken["case_id"]=="banquets.ru.core-446" and broken["step"]=="s44"
  assert "PermissionError" in broken["error"] and "DevToolsActivePort" in broken["error"]
  print("failed step ms",broken["duration_ms"])
assert observed["w"].keys() <= observed["v"].keys()
print("missing",Counter(k[0] for k in observed["v"].keys()-observed["w"].keys()))
print("changed",[k for k in observed["w"] if observed["w"][k]!=observed["v"][k]])

'@ | & $tv - $suite $z $p
uv run --no-sync ruff format "$p/port_ready.py" "$p/bundle_plugin.py"
uv run --no-sync ruff check --no-fix "$p/port_ready.py" "$p/bundle_plugin.py"
& $tv -B "$p/port_ready.py"
uv run --no-sync pytest -q tests/test_documentation.py tests/test_reference_and_timing.py -p no:cacheprovider --basetemp="$z/pytest-doc344" --tb=short *> "$z/doc344.log"
$env:S8344_PORT='1'
$env:S8342_QR='1'
$env:S8339_DETAIL='1'
$env:S8335_CLOCK='1'
$env:S8307_CHANNEL='1'
$env:S8301_CHANNELS='1'
$env:S8310_CLICK='1'
$env:S8315_FINGERPRINT='1'
$env:S8316_SCAN='1'
foreach($tag in 'x'){
 $base=if($tag -eq 'p'){'n'}else{'o'}
 $arm=if($tag -eq 'p'){'full'}else{'shell'}
 $env:S8305_ARM="$arm-port"
 $env:TESTENCE_BROWSER_CHANNEL=if($arm -eq 'shell'){'chromium-headless-shell'}else{'chromium'}
 Get-Date -Format o
 pwsh -NoProfile -File "$p/late_field.ps1" -Replay -ModuleMode pairedcss -ReadinessWorkers 2 -Suite $suite -RunnerPython $tv -Out "$z/s8295-ch$tag" *> "$z/field344-$tag.log"
 $rc=$LASTEXITCODE
 if($rc -ne 1 -or !(Test-Path "$z/s8295-ch$tag/completed.json") -or (Get-Content "$z/s8295-ch$tag/completed.json" -Raw |ConvertFrom-Json).pairedcss -ne 1){throw "inspect $tag exit $rc"}
 & $tv -u "$p/channel_module.py" $suite $z "${arm}:$tag" *> "$z/compare344-$tag.log"
 $cc=$LASTEXITCODE
 & $tv -u "$p/fingerprint_compare.py" $suite $z $base $tag *> "$z/fingerprints344-$tag.log"
 $fc=$LASTEXITCODE
 Write-Output "tag=$tag replay=$rc comparison=$cc fingerprints=$fc"
 Get-Date -Format o
 if($cc -or $fc -gt 1){throw 'inspect comparison'}
}
& $tv -u "$p/qr_session.py" --report "$z/s8295-chx/s8295-chx-pairedcss/qr-cost.json" *> "$z/qr344-x.log"
$rc=$LASTEXITCODE;Get-Content "$z/qr344-x.log" -Tail 6
if($rc){throw "qr receipts"}
& $tv -u "$p/step_clock_check.py" $suite $z x *> "$z/steps344-x.log"
$rc=$LASTEXITCODE;Get-Content "$z/steps344-x.log" -Tail 7
if($rc){throw "clock x"}
& $tv -B "$p/port_ready.py" "$z/s8295-chx/s8295-chx-pairedcss/port-ready.json"
if($LASTEXITCODE){throw "port check"}
```
