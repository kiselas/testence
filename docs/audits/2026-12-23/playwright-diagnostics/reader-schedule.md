# S8-364. На каком этапе запускать чтение лояльности

26 декабря 2026 года, Windows 11, CPython 3.13.11, pytest 9.1.1,
Playwright 1.62.0, Chromium Headless Shell 1234. Testence от `02ed8ff`.
Изолированный NextDish на `135437be`. Без CI/CD и внешних сообщений.
Продолжение [опыта с перестановкой двух сценариев](loyalty-field.md).
В этой серии во всех режимах одинаковый [канал с проверкой ответов](loyalty-channel.md).

**На одном воркере лучший результат показал ранний старт первого
процесса чтения.** Старт следующего во время предыдущего теста
дополнительно сократил чистое время подготовки, но по полной длительности
на этих данных оказался хуже. Это локальная проверка двух сценариев.
Включать общий механизм подготовки следующего теста пока рано.

## Что именно запущено

[Стенд](late_field.ps1) каждый раз поднимается заново. Исходные планы
и тела тестов CORE-297 и CORE-299 не менялись. В [запуске](loyalty_replay.py)
сохранены проверки готовности, раздельные операторы, программы и гости,
подтверждение через интерфейс, проверки видимого результата и свежие
транзакции чтения. Временный [плагин](loyalty_plugin.py) измеряет три режима.

* `strict` начинает запуск дочернего интерпретатора при обращении к
  фикстуре гостя. Это контроль с тем же протоколом и очисткой.
* `first` на первом тесте каждого воркера начинает запуск при входе в
  протокол теста. Второй и последующие запускаются по запросу.
* `ahead` на первом тесте делает то же самое. Сразу после первого чтения
  начинается загрузка зависимостей для следующего теста. У каждого гостя
  отдельный процесс. До открытия контекста гостя не передаётся номер
  телефона и не начинается обращение к базе. Время подготовки следующего
  процесса входит в длительность предыдущего теста. Одновременно в
  [очереди](reader_stage.py) может быть только один будущий процесс.
  Принадлежность проверяется по самому объекту pytest, а не по его имени.

[Канал](loyalty_channel.py) фиксирует момент первого ожидания номера
в дочернем процессе и возвращает отметку только после штатного
подтверждения отсутствия гостя. Отметка должна попадать между стартом
и получением подтверждения по общим для локальных процессов часам.
Отдельно фиксируется момент возврата фикстуры `testence_engine`.
Время готовности процесса отсчитывается от этого момента. Отрицательная
разница означает, что загрузка завершилась до готовности браузера.

## Один воркер

В таблице миллисекунды. У каждого теста взята сумма подготовки до открытия
гостя включительно и длительности первого чтения. В столбец «Всего»
добавлена синхронная стоимость запуска следующего процесса, если она
пришлась на тело предыдущего теста. Полное время CLI включает браузер,
действия, проверки, все чтения и очистку, время стенда также включает
контейнеры, сборку и проверки готовности. Строки a–c выполнялись со
списанием первым, d–f с наградой первой.

| ID после s8364- | Первый | Второй | Запуск следующего | Всего | CLI | Стенд |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| a-strict | 1275,61 | 814,56 | 0 | 2090,17 | 11923,68 | 58753 |
| b-first | 908,29 | 913,66 | 0 | 1821,95 | 11480,18 | 56954 |
| c-ahead | 1011,01 | 159,72 | 141,67 | 1312,41 | 12902,30 | 58651 |
| d-ahead | 821,88 | 152,37 | 134,75 | 1109,00 | 11981,22 | 58176 |
| e-first | 900,76 | 917,64 | 0 | 1818,41 | 12171,24 | 57601 |
| f-strict | 1675,24 | 895,82 | 0 | 2571,05 | 13145,39 | 58108 |

В среднем у первого сценария готовность процесса чтения отставала от
готовности браузера на 767,24 мс в strict и 29,94 мс в first. Подготовка
первого сценария ускорилась на 38,69%, суммарная подготовка на 21,90%.
Время CLI снизилось с 12534,54 до 11825,71 мс (5,66%), сэкономлены
443 и 974 мс в двух сравнениях. С учётом подготовки и удаления стенда
среднее снизилось с 58430,5 до 57277,5 мс (1,97%).

В ahead второй процесс был готов примерно за 3 с до браузера второго
теста. Выигрыш подготовки относительно strict составил 48,05%. Для CLI
средняя экономия лишь 0,74%, в одной из двух пар замедление на 979 мс.
Данных недостаточно для вывода о причинах разброса.

## Два воркера

Настоящий pytest-xdist с `-n 2 --dist=loadfile --max-worker-restart=0`.
Один сценарий на воркер, раздельные учётные записи и программы
в одном локальном приложении. Одновременно не более двух запросов кода
на свежий стенд. Расписание большого набора с окнами OTP здесь не включалось.
Проверены пересечение интервалов выполнения и привязка тестов к разным
воркерам. Порядок в таблице задан при сборе. Воркер, первым закончивший
исполнение, не обязан оказаться первым в этом списке.

| ID после s8364- | Первый в списке | Второй | Сумма подготовки | CLI | Стенд |
| --- | ---: | ---: | ---: | ---: | ---: |
| i-strict | 1624,82 | 1615,64 | 3240,46 | 10372,68 | 54857 |
| j-first | 1008,51 | 1029,06 | 2037,57 | 10044,32 | 52821 |
| k-first | 1074,44 | 1065,90 | 2140,34 | 10234,02 | 54365 |
| l-strict | 1546,22 | 1542,29 | 3088,51 | 10049,37 | 52746 |

В i/j первым указан CORE-297, в k/l — CORE-299. В обоих порядках
оба процесса чтения успели подготовиться за 70–81 мс до возврата
браузерной фикстуры в first, против ожидания ещё 744–795 мс в strict.
Сумма подготовки на двух воркерах снизилась с 3164,48 до 2088,95 мс
(33,99%). Эти интервалы пересекаются. По часам CLI среднее время изменилось
с 10211,02 до 10139,17 мс (0,70%). В одном сравнении выиграли 328 мс,
во втором потеряли 185 мс. Систематический выигрыш полного параллельного
запуска не подтверждён.

## Контроли точности и отмены

[Аудит](loyalty_audit.py) на 10 обычных запусках подтвердил 20 исходов
`passed / verified` и совпадение всех 640 обязательных результатов.
В каждом запуске 41 проверка UI и 23 custom, 11 независимых чтений,
180 шагов, 93 записи операций, 28 нативных вызовов. Совпали логика
и порядок шагов внутри каждого сценария, значения, ожидаемые результаты,
источники, политики, планы, 22 запроса через прокси за исключением GET,
HEAD и OPTIONS. При двух воркерах проверены целостность файлов,
последовательности внутри каждого из трёх журналов и исходы по каждому
воркеру. Дополнительно сравнение вариантов и утверждений через
`compare_all` показало совпадение с исходным последовательным запуском.
Порядок завершения независимых воркеров не используется как признак ошибки.

`s8364-g-first` и `s8364-h-first` по очереди внесли объявленные
подмены `spend-amount` и `reward-again`. Первое расхождение только
на `loyalty.ru.core-297.guest.amount`, второе только на
`loyalty.ru.core-299.guest.active`. Оба запуска завершены с кодом 1,
`failed / violated`. Из 29 и 35 результатов нарушено ровно по одному,
сохранены 5 и 6 чтений и подтверждения очистки. Время CLI 16783 и
6917 мс. `evaluate_negative_proof` подтвердил обе подмены для каждого
обычного запуска. Сами подмены запущены последовательно. Включение
обоих дефектов одновременно в двух процессах не проверялось.

* [Проверка канала](loyalty_faults.py) прошла 45 опытов и 11 контролей
  формата за 16,49 с. После тайм-аута нет поздних записей.
* [Проверка передачи процесса](reader_stage_probe.py) прошла 6 опытов
  за 2,35 с. При совпадении имени и несовпадении объекта теста получить
  канал нельзя. Проверены отмена, ошибка при создании, авария, отсутствие
  отметки готовности, время из будущего и чтение изменённого значения.
* [Шесть запусков pytest](reader_setup_probe.py) за 8,66 с с имитаторами
  гостя и фикстур проверяют исходы в JUnit. Ошибка старта относится
  к подготовке своего теста. Предыдущий тест сохраняет свой исход.
  Если первый тест упал до чтения, второй запускается со своим процессом.
  Если первый упал после предварительной загрузки и pytest остановлен
  через `-x`, ожидающий ресурс закрывается без открытия гостя.
  В этих шести опытах нет приложения и браузера.
* На двенадцати предыдущих журналах S8-361 повторная проверка также
  прошла. См. `$z/audit361-recheck364.log`.

Далее проверить управляемый ранний запуск в более длинной серии на
одном воркере и на двух с раздельными данными. Измерить разброс полного
времени, стоимость CPU и время простоя процесса. До этого сохраняем
режимы только в лаборатории. Если подготовка следующего теста нужна,
начинать её ближе к завершению текущего и отдельно проверить отмену
при потере воркера. Данные двух тестов не позволяют оценить эффект
для шестичасового набора.

## Как повторить

Стенд требует установленных локальных зависимостей ND-058, изолированной
рабочей копии без `.env`, локальных образов и свободных портов.
Использовать новые метки вместо уже занятых. Очередь общая с другими
измерениями. При повторении не запускать тяжёлые серии одновременно.
Выход 1 для контрольного дефекта допустим только с точной проверкой
[содержимого журнала](loyalty_audit.py). Не использовать Python с `-O`.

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
$env:TESTENCE_BROWSER_CHANNEL='chromium-headless-shell'
function Invoke-LoyaltyTrial([string]$Tag,[string]$Mode,[switch]$Reverse,[string]$Control,[int]$Workers=1) {
    $out="$z/s8364-$Tag"
    if(Test-Path $out){throw 'Use a fresh name'}
    $extra=@()
    if($Reverse){$extra+='-Reverse'}
    if($Control){$extra+=@('-LoyaltyControl',$Control)}
    pwsh -NoProfile -File "$p/late_field.ps1" -Replay -Loyalty $Mode -LoyaltyWorkers $Workers @extra -Suite $suite -RunnerPython $tv -Out $out *> "$z/field364-$Tag.log"
    if($LASTEXITCODE -ne [int][bool]$Control -or !(Test-Path "$out/completed.json")){throw "field $Tag"}
}
Get-Date -Format o
& $tv -B "$p/reader_stage_probe.py" *> "$z/probe364b.log"
$rc=$LASTEXITCODE;Get-Content "$z/probe364b.log" -Tail 10;Get-Date -Format o;if($rc){throw $rc}
Get-Date -Format o
& $tv -B "$p/reader_setup_probe.py" *> "$z/setup364.log"
$rc=$LASTEXITCODE;Get-Content "$z/setup364.log" -Tail 10;Get-Date -Format o;if($rc){throw $rc}
$deadline=(Get-Date).AddMinutes(55);$lock=$null;while(!$lock -and (Get-Date) -lt $deadline){try{$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")}catch [IO.IOException]{Start-Sleep -Milliseconds 550}};if(!$lock){throw "busy"};try{
Get-Date -Format o
& $tv -B "$p/loyalty_faults.py" *> "$z/fault364.log"
$rc=$LASTEXITCODE;Get-Content "$z/fault364.log" -Tail 16;Get-Date -Format o;if($rc){throw $rc}
Invoke-LoyaltyTrial a strict
Invoke-LoyaltyTrial b first
Invoke-LoyaltyTrial c ahead
Invoke-LoyaltyTrial d ahead -Reverse
Invoke-LoyaltyTrial e first -Reverse
Invoke-LoyaltyTrial f strict -Reverse
Invoke-LoyaltyTrial g first -Control spend-amount
Invoke-LoyaltyTrial h first -Control reward-again
Invoke-LoyaltyTrial i strict -Workers 2
Invoke-LoyaltyTrial j first -Workers 2
Invoke-LoyaltyTrial k first -Reverse -Workers 2
Invoke-LoyaltyTrial l strict -Reverse -Workers 2
}finally{$lock.Dispose()}
& $tv -B "$p/loyalty_audit.py" $suite $z --series s8364 a b c d e f g h i j k l *> "$z/audit364-all.log"
$rc=$LASTEXITCODE;Get-Content "$z/audit364-all.log" -Tail 14;if($rc){throw $rc}
```

Журналы Testence в `$suite/runs/s8364-<метка>-<режим>`. Сводки
`completed.json`, `timing.json`, `spend.json`, `reward.json`,
`stand-ms.txt`, планы и результаты подготовки в `$z/s8364-<метка>`.
Локальные данные остаются вне Git. Файлы [сценария стенда](late_field.ps1)
и [протокола](loyalty_channel.py) относятся только к лаборатории.

Сводка по сохранённым данным. Для каждой строки выводятся подготовка
первого и второго теста, затраты на запуск следующего процесса, сумма,
отставание читателей от браузера, длительность двух фикстур браузера,
время закрытия обоих читателей, CLI и стенд.

```powershell
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
from statistics import mean
from collections import defaultdict
groups=defaultdict(list)
for tag in "a b c d e f i j k l".split():
 root=z/f"s8364-{tag}"
 def read(k):return json.loads((root/(k+".json")).read_text())
 meta=read('completed')
 order=['reward','spend'] if meta['reverse'] else ['spend','reward']
 a,b=map(read,order)
 def prep(r): return r['before_ns']+r['open_ns']+r['reads_ns'][0]
 def gap(r):return r['ready_at']-r['engine_at']
 hand=a.get('stage_ns',0)
 line=[prep(a),prep(b),hand,prep(a)+prep(b)+hand,gap(a),gap(b),a['engine_ns'],b['engine_ns'],a['close_ns']+b['close_ns'],read('timing')['ns']]
 row=[t/1e6 for t in line]+[float((root/'stand-ms.txt').read_text(encoding="utf-8-sig"))]
 key=str(meta['workers'])+meta['mode']
 groups[key].append(row)
 print(tag,key,*[round(x,2) for x in row])
for key,rows in groups.items():
 print(key,'avg',*[round(mean(col),2) for col in zip(*rows,strict=True)])
'@ | & $tv - $suite $z $p
```

## Регрессия Testence для S8-362–365

База `02ed8ff`, ветка `codex/outcome-scopes`. Изменения ядра и повторяемые
проверки описаны в [чтении журналов](../collection-guard/envelope-cost.md)
и [обрывах повторов](../collection-guard/retry-workers.md). Лабораторные
изменения описаны выше и в [очистке гостевого профиля](guest-cleanup.md).
Изменения документов включают обе версии дорожной карты и описания
схемы доказательств, журнал, очередь и руководство для разработчиков.

* Полная серия 22:24:31–22:48:43 UTC+3. В `runs/r-20261226-192432-415196`
  3821 прошёл, 3 падения, 4 пропуска, одно ожидаемое предупреждение
  проверки параметра в имени теста. 1450,69 с. Пропущены две проверки
  символьных ссылок и две платформенные проверки PID и дерева процессов.
  Все три сбоя в `tests/test_release_corpus.py` из-за изменения эталонного
  файла `defect.wrong-identity`. Первый сбой на сверке SHA-256 в
  `test_frozen_r1_registry_has_exact_required_strata_and_holdout`.
  Две последующие ошибки в проверках CLI и приёмочных подтверждений
  вызваны тем же несоответствием.
* После переноса четырёх случаев без изменения их условий в отдельный
  модуль исходный файл совпадает с базой и реестром. Досрочная
  перепроверка всех трёх ошибок и соседних сценариев на исправленном
  дереве в `$z/unit365final.log` дала 60 успехов. Первый журнал
  остаётся неуспешным. Состав и контрольные суммы R1 не менялись.
* Примеры `runs/r-20261226-194844-110f87` — 5 прошли и 1 пропуск
  демонстрации намеренной ошибки за 7,72 с. У обоих журналов ноль
  ошибок целостности, `unverified` для прошедших и `inconclusive` для
  остальных. Проверки Ruff прошли, формат 623 файлов, mypy 149 файлов.
* Следующая проверка — повторить всю регрессию после переноса модуля
  на доступной для прогона машине. Задать свежие имена каталогов
  и файлов вместо уже использованных. Подготовка окружения показана
  выше. Первая команда полной серии вернула 1. Отдельные подтверждения
  не заменяют итоговый полный запуск.

```powershell
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/pytest-full365" --tb=short *> "$z/full365.log"
uv run --no-sync pytest examples -q --testence-headless -p no:cacheprovider --basetemp="$z/pytest-examples365" --tb=short *> "$z/examples365.log"
uv run --no-sync pytest -q tests/test_serial_ledger.py tests/test_reader_snapshot.py tests/test_identity.py tests/test_event_adapter.py tests/test_release_corpus.py -p no:cacheprovider --basetemp="$z/pytest-unit365final" --tb=short *> "$z/unit365final.log"
uv run --no-sync ruff format --check src tests bench scripts examples "$d/combined_cli.py" "$d/comparison_scale.py" "$d/compare_proof_cost.py" "$d/review_actions.py" "$d/each_coverage.py" "$d/each_probe.py" "$d/retry_probe.py" "$d/attempt_projection.py" "$d/loopback_cost.py" "$d/small_rules.py" "$d/scenario_filled.py" "$d/scenario_scale.py" "$d/attempt_batch.py" "$d/envelope_cost.py" "$d/retry_workers.py" $p
uv run --no-sync ruff check --no-fix src tests bench scripts examples "$d/combined_cli.py" "$d/comparison_scale.py" "$d/compare_proof_cost.py" "$d/review_actions.py" "$d/each_coverage.py" "$d/each_probe.py" "$d/retry_probe.py" "$d/attempt_projection.py" "$d/loopback_cost.py" "$d/small_rules.py" "$d/scenario_filled.py" "$d/scenario_scale.py" "$d/attempt_batch.py" "$d/envelope_cost.py" "$d/retry_workers.py" $p
uv run --no-sync mypy --cache-dir "$z/mypy-cache332" --show-traceback src scripts *> "$z/mypy365.log"
```
