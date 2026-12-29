# S8-361. Стоит ли запускать процесс гостя при старте теста

26 декабря 2026 года, Windows 11, Python 3.13.11, Playwright 1.62.0,
Chromium Headless Shell 1234. Testence от `7ad3e70` с изменениями этой
серии, отдельный чистый NextDish `135437be`. Только локальный стенд
ND-058, без CI/CD, внешних сообщений и правок приложения.

## Что считаем

В каждой обычной серии [запуск](loyalty_replay.py) проверяет готовность
двух исходных планов и выполняет `test_loyalty_spend.py` (CORE-297) и
`test_loyalty_reward.py` (CORE-299) одним процессом pytest. Два потока
предназначены для независимых проверок готовности. В каждом новом стенде
свои контейнеры, данные и сборка клиента. Chromium используется повторно
в пределах пары, контексты раздельные. Сохранены вход оператора через UI,
гость с экраном 390×844, два набора cookie, одобрение и проверка истории.
[Измеритель](loyalty_plugin.py) подменяет только контекст гостя в локальном
процессе теста.

* `raw` вызывает исходный контекст без изменения канала.
* `strict` запускает [защищённый канал](loyalty-channel.md) в той же точке.
* `early` запускает тот же интерпретатор в начале `pytest_runtest_protocol`
  этого теста. Номер гостя выбирается в прежней точке. Чтение базы и
  пользовательские действия остаются на своих местах. Чужих данных,
  общего процесса на несколько гостей и переноса Playwright в поток нет.

Метрика подготовки — сумма времени от входа в протокол до запроса гостя,
времени открытия и длительности первого чтения. Последнее происходит позже,
после действий пользователя. Промежуток с этими действиями включён только
в полную длительность. Запуск дочернего процесса входит в один из первых
двух интервалов ровно один раз. Время CLI включает pytest и отчёт,
время стенда включает также Docker, подготовку, сборку, проверки готовности
и удаление томов. Единица всех таблиц — мс. Числа округлены после расчётов.

## Прямой порядок сценариев

| ID после s8361- | Подготовка | CORE-297 | CORE-299 | 11 чтений | Закрытие | CLI | Стенд |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| a-raw | 2072,55 | 1257,40 | 815,15 | 121,59 | 175,37 | 12019,50 | 74031 |
| b2-strict | 2312,22 | 1286,47 | 1025,74 | 137,57 | 373,83 | 13956,52 | 63508 |
| c-early | 1891,18 | 942,32 | 948,86 | 150,83 | 214,79 | 13574,24 | 68284 |
| d-early | 1593,34 | 874,16 | 719,18 | 132,13 | 199,77 | 12019,62 | 61233 |
| e-strict | 2850,27 | 1871,77 | 978,50 | 157,53 | 264,37 | 15418,44 | 61883 |
| f-raw | 2475,49 | 1657,94 | 817,55 | 152,98 | 210,95 | 15374,85 | 66662 |

Для пары сценариев средняя подготовка 2274,02 / 2581,24 / 1742,26
в режиме raw / strict / early. Относительно strict ранний запуск убрал
421 и 1257 мс (в среднем 32,50%). Относительно raw средняя экономия
531,76 мс (23,38%). Первый сценарий сэкономил 549,43 мс, второй потерял
17,67 мс. CLI в среднем быстрее raw на 900 мс (6,57%), но в первом
сравнении проиграл 1555 мс и во втором выиграл 3355 мс.
Поэтому проверяем связь с позицией сценария.

## Проверка погрешностей измерителя

Первый `s8361-b-strict` упал в подготовке обоих тестов до обращения
к гостю. Измеритель не передал второе обязательное именованное значение
`guest_command`. Теперь оба флага передаются явно. Первая серия подмен
`s8361-g-early` и `s8361-h-early` дала точные ожидаемые нарушения и
подтверждение `retire`, но не содержала времени закрытия. Сверка остановилась
на отсутствии поля `done` (`audit361-8.log`). Запись после выхода из
контекста пропускалась при исключении в теле. Теперь последний обработчик
стека сверяет идентичность исключения до и после очистки. Отдельно проверены
все четыре комбинации успеха и ошибки тела и очистки, а также отказ открытия.
Все три неполных журнала сохранены отдельно. Они не входят в замеры.

## Обратный порядок сценариев

В этих четырёх запусках первым идёт CORE-299. Измеритель одинаков
внутри каждой пары. Изменение записи времени очистки сделано между
сериями, поэтому не сравниваем разные порядки как чистый замер влияния
самой перестановки. Сравниваем режимы внутри каждого порядка.

| ID после s8361- | Подготовка | CORE-299 | CORE-297 | 11 чтений | Закрытие | CLI | Стенд |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| i-raw | 2069,85 | 1188,60 | 881,25 | 131,79 | 198,27 | 12675,78 | 59248 |
| j-early | 1707,56 | 851,25 | 856,31 | 125,14 | 226,61 | 11918,08 | 56386 |
| k-early | 1726,67 | 879,62 | 847,05 | 146,24 | 225,05 | 12764,84 | 59224 |
| l-raw | 2160,45 | 1462,08 | 698,37 | 125,74 | 157,48 | 12703,64 | 57647 |

**В четырёх парах с исходным режимом ранний запуск стабильно помогает
первому сценарию.** Экономия 315, 784, 337 и 582 мс. Среднее время
его подготовки снизилось с 1391,50 до 886,84 мс (36,27%). Второй
сценарий в среднем стал медленнее на 39,77 мс (803,08 → 842,85).
Сумма подготовки с первым чтением для двух тестов снизилась с 2194,58
до 1729,69 мс (21,18%). Изменение общей длительности CLI от проигрыша
1555 до выигрыша 3355 мс. Среднее 13193,44 → 12569,19 (4,73%).
В двух парах из четырёх CLI стал медленнее. Выигрыш для всего запуска
пока не подтверждён. Умножать среднее на тысячу тестов нельзя.

Результат согласуется с перекрытием старта браузера и импорта приложения
в дочернем процессе. Вклад других одноразовых фикстур пока не отделён.
Следующий опыт — сравнить один только ранний запуск первого процесса на
воркере с обычным защищённым запуском, включая второй и последующие тесты.
Сначала сравнить время готовности браузера и процесса чтения, затем весь
запуск и нагрузку. Сохранять отдельные процессы чтения и очистку.
Для штатного применения в ядре данных пока недостаточно.

## Полнота

10 обычных запусков, 20 случаев `passed / verified`. В каждом запуске
совпадают 64 обязательных результата с теми же планами, исходными тестами,
политиками, ожидаемыми и фактическими значениями. Из них 19 + 22 UI и
10 + 13 custom. Итого 640 результатов, 110 независимых чтений.
В каждом случае сверены последовательности шагов внутри сценария,
использование нативных операций и порядок самих тестов. На пару
180 начал и завершений шагов, 93 записи операций, 28 `native.used`,
два сопутствующих POST в журнале API и одинаковый состав 22 запросов
через прокси за исключением GET, HEAD и OPTIONS. Ошибок целостности
и нарушений планов UI в обычных запусках нет. Повторы запрещены.

В `s8361-g2-early` подмена `spend-amount` нарушила только
`loyalty.ru.core-297.guest.amount` (29 результатов, 5 чтений, CLI
18268 мс, стенд 67527 мс). В `s8361-h2-early` подмена `reward-again`
нарушила только `loyalty.ru.core-299.guest.active` (35 результатов,
6 чтений, CLI 8408 мс, стенд 54784 мс). Оба сценария получили
`failed / violated`, оба гостя закрыты. Для каждого из десяти обычных
запусков `evaluate_negative_proof` подтвердил два целевых нарушения.
Это управляемые подмены для проверки самих тестов.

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
function Invoke-LoyaltyTrial([string]$Tag,[string]$Mode,[switch]$Reverse,[string]$Control) {
    $out="$z/s8361-$Tag"
    if(Test-Path $out){throw 'Use a fresh name'}
    $extra=@()
    if($Reverse){$extra+='-Reverse'}
    if($Control){$extra+=@('-LoyaltyControl',$Control)}
    pwsh -NoProfile -File "$p/late_field.ps1" -Replay -Loyalty $Mode @extra -Suite $suite -RunnerPython $tv -Out $out *> "$z/field361-$Tag.log"
    if($LASTEXITCODE -ne [int][bool]$Control -or !(Test-Path "$out/completed.json")){throw "field $Tag"}
}
$deadline=(Get-Date).AddMinutes(55);$lock=$null;while(!$lock -and (Get-Date) -lt $deadline){try{$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")}catch [IO.IOException]{Start-Sleep -Milliseconds 550}};if(!$lock){throw "busy"};try{
Invoke-LoyaltyTrial a raw
Invoke-LoyaltyTrial b2 strict
Invoke-LoyaltyTrial c early
Invoke-LoyaltyTrial d early
Invoke-LoyaltyTrial e strict
Invoke-LoyaltyTrial f raw
Invoke-LoyaltyTrial g2 early -Control spend-amount
Invoke-LoyaltyTrial h2 early -Control reward-again
Invoke-LoyaltyTrial i raw -Reverse
Invoke-LoyaltyTrial j early -Reverse
Invoke-LoyaltyTrial k early -Reverse
Invoke-LoyaltyTrial l raw -Reverse
}finally{$lock.Dispose()}
& $tv -B "$p/loyalty_audit.py" $suite $z a b2 c d e f g2 h2 i j k l *> "$z/audit361-all.log"
$rc=$LASTEXITCODE;Get-Content "$z/audit361-all.log" -Tail 14;if($rc){throw $rc}
```

Журналы Testence в `$suite/runs/s8361-<метка>-<режим>`. Сводки
`completed.json`, `timing.json`, `spend.json`, `reward.json`,
`stand-ms.txt`, планы и результаты подготовки в `$z/s8361-<метка>`.
Локальные данные остаются вне Git. Файлы [сценария стенда](late_field.ps1)
и [протокола](loyalty_channel.py) относятся только к лаборатории.

Сводка по позиции в паре на сохранённых запусках.

```powershell
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
from statistics import mean
pairs=collections.defaultdict(list)
for tag in "acdfijkl":
 root=z/f"s8361-{tag}"
 def read(k): return json.loads((root/(k+".json")).read_text())
 meta=read('completed')
 def start(kind):
  r=read(kind)
  return (r["before_ns"]+r["open_ns"]+r["reads_ns"][0])/1e6
 order=("reward","spend") if meta.get("reverse") else ("spend","reward")
 x,y=map(start,order)
 pairs[meta["mode"]].append([x,y,x+y,read("timing")["ns"]/1e6])
for raw,early in zip(zip(*pairs["raw"]),zip(*pairs["early"]),strict=True):
 a,b=mean(raw),mean(early)
 print(*(round(v,3) for v in (a,b,a-b,(1-b/a)*100)), [round(x-y,1) for x,y in zip(raw,early,strict=True)])
'@ | & $tv - $suite $z $p
```

## Регрессия Testence для S8-358–361

База `7ad3e70`, pytest 9.1.1. Окно полной регрессии и примеров
21:24:11–21:48:00 UTC+3. Все тяжёлые серии запускались по очереди.
Изменение ядра ограничено [локальным сервером](../../../../src/testence/loopback.py),
его применением в [фикстуре](../../../../tests/test_browser_reuse.py)
и [проверками сервера](../../../../tests/test_loopback.py).
Отдельные отчёты содержат [четыре сравниваемых прогона модуля](../collection-guard/fixture-wake.md)
и [ошибку очистки гостевого браузера](guest-lifetime.md).
Изменения обвязки лояльности и гостевого Chromium действуют только в опытах.

* `runs/r-20261226-182412-55b84a` — 3798 прошли, 4 пропуска, 1419,58 с.
  Недоступны ссылки на файл и каталог, два теста таблицы процессов
  и повторного использования PID не применяются на Windows. Одно
  ожидаемое предупреждение об имени параметра в тесте защиты секретов.
* `runs/r-20261226-184753-75fff6` — 5 прошли, пропущена включаемая
  отдельно демонстрация ошибки `test_pack_assembly_demo`, 7,40 с.
  В этих двух журналах по нулю ошибок целостности, уровни подтверждения
  `unverified` для прошедших и `inconclusive` для пропущенных.
* Ruff проверил формат 612 файлов и правила, mypy проверил 149 исходных
  файлов. Дополнительно 19 проверок документации и времени прошли за 0,84 с.
  Файлы результатов и команды ниже. Для новых запусков менять имена
  временных каталогов и журналов. Параметры каталога и переменные
  окружения задаются в новом процессе PowerShell.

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
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/pytest-full361" --tb=short *> "$z/full361.log"
uv run --no-sync pytest examples -q --testence-headless -p no:cacheprovider --basetemp="$z/pytest-examples361" --tb=short *> "$z/examples361.log"
uv run --no-sync ruff format --check src tests bench scripts examples "$d/combined_cli.py" "$d/comparison_scale.py" "$d/compare_proof_cost.py" "$d/review_actions.py" "$d/each_coverage.py" "$d/each_probe.py" "$d/retry_probe.py" "$d/attempt_projection.py" "$d/loopback_cost.py" "$d/small_rules.py" "$d/scenario_filled.py" "$d/scenario_scale.py" "$d/attempt_batch.py" $p
uv run --no-sync ruff check --no-fix src tests bench scripts examples "$d/combined_cli.py" "$d/comparison_scale.py" "$d/compare_proof_cost.py" "$d/review_actions.py" "$d/each_coverage.py" "$d/each_probe.py" "$d/retry_probe.py" "$d/attempt_projection.py" "$d/loopback_cost.py" "$d/small_rules.py" "$d/scenario_filled.py" "$d/scenario_scale.py" "$d/attempt_batch.py" $p
uv run --no-sync mypy --cache-dir "$z/mypy-cache332" --show-traceback src scripts *> "$z/mypy361.log"
uv run --no-sync pytest -q tests/test_documentation.py tests/test_reference_and_timing.py -p no:cacheprovider --basetemp="$z/pytest-doc361" --tb=short *> "$z/doc361.log"
```

Для продолжения сначала повторить `loyalty_audit.py` из раздела выше
на сохранённых журналах. Потом проверить отдельный режим раннего старта
для первого теста. Прежде чем переносить обработку ошибок очистки,
проверить неустранимую блокировку профиля и удержание исходной ошибки.
