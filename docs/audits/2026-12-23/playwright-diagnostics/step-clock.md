# S8-335 и S8-339. Сколько времени занимают действия внутри шага

26 декабря 2026 года. Testence от `800d59c`, ветка `codex/outcome-scopes`.
NextDish `135437be`, профиль pairedcss на изолированном Docker-стенде.
Windows 11, Python 3.13.11, Playwright 1.62.0, Chromium Headless Shell,
один исполнитель, две проверки готовности параллельно. В CI/CD NextDish
ничего не добавляли. Продолжение [анализа вложенности](step-budget.md).

## Результат

Повторили 24 сценария банкетов. В обоих запусках подтвердились
20 сценариев, нарушены те же четыре. Первые неуспешные шаги в порядке
журнала — CORE-455 s131, CORE-463 s45, CORE-458 s82, CORE-464 s142.
Сверка с модулем `s8295-i-pairedcss` сохранила все 1 063 значения,
исходы и источники, порядок 1 783 операций, 408 событий oracle и статусы
сценариев. У [сверки модуля](channel_module.py) код 0. У самого pytest
код 1. Эксперимент не исправляет ошибки приложения.

| Время на хосте, с | u, S8-335 | v, S8-339 |
| --- | ---: | ---: |
| Команда pytest | 203,704 | 200,119 |
| Сессия по журналу | 202,691 | 199,185 |
| Все шаги без повторного счёта | 150,588 | 148,834 |
| Только собственное время 140 составных шагов | 30,576 | 29,828 |
| Из него 93 чтения через Manager | 6,356 | 6,287 |
| 13 запусков дополнительных браузеров | 1,440 | 1,261 |
| 13 закрытий | 0,492 | 0,500 |
| 16 новых страниц внутри составных шагов | 1,049 | 0,987 |
| 14 снимков приглашений | 1,019 | 1,019 |
| Не распределено в составных шагах | 13,750 | 7,374 |

В v добавили более детальные счётчики. Время синхронного получения
результата события Playwright в составных шагах составило 4,866 с
за 164 обращения к `EventInfo.value`. Это время ожидания на стороне
клиента. Запись 2 809 событий внутри этих шагов заняла 0,842 с.
В `other` осталось 146 вызовов Playwright на 0,595 с. Эта группа
учтена отдельно от нераспределённого времени. Разницу u и v нельзя
использовать как оценку ускорения.

Для v учли также вызовы вне шагов в период работы наблюдателя.
Ещё 57 вызовов `Manager._query` заняли 10,588 с, всего 150 на 16,876 с.
Ещё 63 вызова `ApiClient.request` заняли 1,388 с, всего 68 на 1,589 с.
Это границы методов на хосте, в том числе обмен с дочерним процессом.
Прямые обращения к базе в обход Manager здесь не видны. Нельзя
считать эти цифры временем SQL или складывать их с полной длительностью
этапов setup и call. Следующий опыт должен отделить первое чтение
на каждом из 24 наборов данных от последующих. Сохранять отдельное
соединение и свежее чтение для каждой проверки.

## Что делать с ожиданиями

* CORE-443 s48 и s52, `first` и `both`, заняли в v 18,378 с внутри
  `wait_for`. Обе проверки прошли. В [независимом опыте](presence.md)
  99,22% ожидания пришлось на время до сообщения со списком участников.
  Этот инструмент не наблюдает само сообщение. Тайм-ауты сохраняем.
* CORE-463 s45 и s92, две группы `expect_together`, заняли 20,018 с
  в v. Из 18,971 с всех вызовов `wait_for_timeout` на эти две ошибки
  пришлось 17,805 с. Ещё 2,174 с заняли 395 обращений `get_attribute`
  в этих шагах. Пропуск проверок или раннее завершение по первому
  отсутствию элемента исказит результат.
* В 14 шагах выдачи приглашения, например CORE-465 s39, снятие QR
  уже выделено. Вне известных операций осталось 4,663 с в u и 4,361 с
  в v. В эту величину входит запуск отдельного декодера. Измерить
  его на тех же изображениях и проверить изоляцию последовательных ответов.
* В CORE-453 s44 на собственное время приходится 1,440 с в v.
  Осталось объяснить 0,830 с после вычитания четырёх чтений базы,
  работы браузера и записи событий. В CORE-458 s74 и CORE-465 s44
  после детализации осталось лишь 3,35 и 15,04 мс соответственно.

## Отдельная проверка диагностики

`fingerprint_compare.py` возвращает 1 для обоих сравнений с o.
В каждом случае изменились 68 идентификаторов с UUIDv4 и три текста
в событиях 870, 960, 2187. В v также потерян один отпечаток, CORE-465
s182, событие 4835. Успешный клик «Сохранить» занял 29,479 мс внутри
Playwright, последующее чтение 106,034 мс. В журнале стоит `empty`,
не сохранено предыдущее значение. Подтверждены отдельные UI-проверки
`edit.saved`, `edit.name1`, `edit.name2` и проверки `edited`, `final`
той же попытки. В u пустых результатов 139, в v их 140. Удаление
кнопки в этом запуске не доказано. Для проверки причины понадобится
[наблюдатель за узлом](click-boundary.md) на новом адресе. Разбор
стоимости чтений приведён [отдельно](input-budget.md).

## Границы и проверка метода

[Наблюдатель](step_clock.py) устанавливается только [локальным
плагином](bundle_plugin.py). Из времени между возвратом записи
`step.start` и началом записи `step.end` вычитается полный интервал
каждого прямого потомка. Вызов внутри другого наблюдаемого метода
принадлежит внешнему методу. Запись границ дочернего шага относится
к родителю. Учитываются счётчики, наносекунды и число исключений.
Исключение отдельного вызова при ожидании ещё не означает провал шага.
Нет записи параметров, ссылок, cookie, ответов или новых запросов
в браузер. Используются внутренние интерфейсы конкретной версии
Playwright. Границы синхронного потока нельзя переносить на xdist
без отдельного контроля перемежающихся событий и обрыва исполнителя.

[Лабораторная проверка](step_clock_lab.py) проверяет два браузера,
клик и видимое изменение, `start/ready`, три успешных шага и отказ
во вложенном чтении с ошибкой родителя. Оба опыта прошли.
[Сверка](step_clock_check.py) отклоняет семь искажений записей
и сопоставляет по 2 450 шагов с каждым журналом. Медиана абсолютного
отклонения от длительности в журнале 0,0247 и 0,0254 мс,
максимум 0,1140 и 0,1397 мс. Сумма по составным шагам в самом журнале
30,594 и 29,845 с. Часть разницы даёт округление длительности детей.

## Воспроизведение

Сохранённые журналы находятся в `$suite/runs/s8295-ch{u,v}-pairedcss/run.jsonl`,
измерения в `$z/s8295-ch{u,v}/s8295-ch{u,v}-pairedcss/step-clock.json`,
второй опыт добавляет `outside-clock.json`. Для офлайн-сверки достаточно
первого блока. В лабораторных каталогах также есть `steps/run.jsonl`.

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
& $tv -u "$p/step_clock_check.py" $suite $z u v *> "$z/steps339.log"
```

Команды запуска. Для нового опыта нужны свободные каталоги и новые
буквы вместо u и v, сверка конкретной потери 4835 привязана к v.
Второй лабораторный запуск дополнительно проверяет события, запись
журнала и вызов проверки Playwright. Для воспроизведения раннего профиля
без детальных счётчиков не задавать `S8339_DETAIL`. Между опытами
закрывали процесс PowerShell.

```powershell
& $tv -u "$p/step_clock_lab.py" "$z/clock335" *> "$z/clock335.log"
$env:S8335_CLOCK='1'
$env:S8307_CHANNEL='1'
$env:S8301_CHANNELS='1'
$env:S8310_CLICK='1'
$env:S8315_FINGERPRINT='1'
$env:S8316_SCAN='1'
foreach($tag in 'u'){
 $base=if($tag -eq 'p'){'n'}else{'o'}
 $arm=if($tag -eq 'p'){'full'}else{'shell'}
 $env:S8305_ARM="$arm-port"
 $env:TESTENCE_BROWSER_CHANNEL=if($arm -eq 'shell'){'chromium-headless-shell'}else{'chromium'}
 Get-Date -Format o
 pwsh -NoProfile -File "$p/late_field.ps1" -Replay -ModuleMode pairedcss -ReadinessWorkers 2 -Suite $suite -RunnerPython $tv -Out "$z/s8295-ch$tag" *> "$z/field335-$tag.log"
 $rc=$LASTEXITCODE
 if($rc -ne 1 -or !(Test-Path "$z/s8295-ch$tag/completed.json") -or (Get-Content "$z/s8295-ch$tag/completed.json" -Raw |ConvertFrom-Json).pairedcss -ne 1){throw "inspect $tag exit $rc"}
 & $tv -u "$p/channel_module.py" $suite $z "${arm}:$tag" *> "$z/compare335-$tag.log"
 $cc=$LASTEXITCODE
 & $tv -u "$p/fingerprint_compare.py" $suite $z $base $tag *> "$z/fingerprints335-$tag.log"
 $fc=$LASTEXITCODE
 Write-Output "tag=$tag replay=$rc comparison=$cc fingerprints=$fc"
 Get-Date -Format o
 if($cc -or $fc -gt 1){throw 'inspect comparison'}
}
```

После повторной установки переменных из первого блока

```powershell
& $tv -u "$p/step_clock_lab.py" "$z/clock339" *> "$z/clock339.log"
$env:S8339_DETAIL='1'
$env:S8335_CLOCK='1'
$env:S8307_CHANNEL='1'
$env:S8301_CHANNELS='1'
$env:S8310_CLICK='1'
$env:S8315_FINGERPRINT='1'
$env:S8316_SCAN='1'
foreach($tag in 'v'){
 $base=if($tag -eq 'p'){'n'}else{'o'}
 $arm=if($tag -eq 'p'){'full'}else{'shell'}
 $env:S8305_ARM="$arm-port"
 $env:TESTENCE_BROWSER_CHANNEL=if($arm -eq 'shell'){'chromium-headless-shell'}else{'chromium'}
 Get-Date -Format o
 pwsh -NoProfile -File "$p/late_field.ps1" -Replay -ModuleMode pairedcss -ReadinessWorkers 2 -Suite $suite -RunnerPython $tv -Out "$z/s8295-ch$tag" *> "$z/field339-$tag.log"
 $rc=$LASTEXITCODE
 if($rc -ne 1 -or !(Test-Path "$z/s8295-ch$tag/completed.json") -or (Get-Content "$z/s8295-ch$tag/completed.json" -Raw |ConvertFrom-Json).pairedcss -ne 1){throw "inspect $tag exit $rc"}
 & $tv -u "$p/channel_module.py" $suite $z "${arm}:$tag" *> "$z/compare339-$tag.log"
 $cc=$LASTEXITCODE
 & $tv -u "$p/fingerprint_compare.py" $suite $z $base $tag *> "$z/fingerprints339-$tag.log"
 $fc=$LASTEXITCODE
 Write-Output "tag=$tag replay=$rc comparison=$cc fingerprints=$fc"
 Get-Date -Format o
 if($cc -or $fc -gt 1){throw 'inspect comparison'}
}
```
