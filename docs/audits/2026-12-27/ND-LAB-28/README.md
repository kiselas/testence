# ND-LAB-28 · Цена и срок ответа Playwright при проверке текста

27 декабря 2026 года, `codex/nextdish-observation-lab`, база `fd8ff12`.
Windows 11 build 26300, CPython 3.13.11, Playwright 1.62.0, один воркер,
Chromium headless. Синтетическая форма на 127.0.0.1 и локальные документы.
[ND-LAB-27](../ND-LAB-27/README.md) показал три обращения к Chromium
на одно ожидание уже готового текста. В соседнем S8-375 на
`codex/outcome-scopes` (`665df0a`, `playwright-diagnostics/text-polls.md`)
из 475 шагов 101 устойчиво требовал нескольких команд, но все 996
проверок после другой проверки прошли с одной командой. Соседняя
гипотеза касается окон опроса. Здесь меняется сама команда на готовых
данных без изменения окон в Testence.

## Граница применимости

**В движке оставлено штатное ожидание.** Для `expect(locator).to_be_visible`
удалось сократить обмен с браузером. У проверки есть два ограничения.

1. В [pilot.py](pilot.py) на одном и том же локаторе `text_collection`
   готовый и отложенный текст, открытый shadow root и заменённый iframe
   дали успех в обеих версиях. Закрытая страница дала `TargetClosedError`.
   Постоянный и временный дубликаты вызвали ошибку строгого поиска сразу,
   до удаления второго совпадения через 180 мс. Но публичный `expect`
   возвращает `AssertionError` и при дубликате, и при отсутствии текста,
   и при скрытой надписи внутри видимого блока. У исходного пути это
   соответственно `Error` и два `TimeoutError`. Превращать произвольный
   `AssertionError` во временный отказ опасно. Следующее окно могло бы
   скрыть исчезнувший дубликат.
2. [pause.py](pause.py) вносит 240 мс занятого времени в изолированный
   селектор на синтетической странице. На окне 70 мс штатный вызов
   дважды завершился тайм-аутом за 73,08 и 85,45 мс. Нативный `expect`
   дважды вернул успех за 244,22 и 244,50 мс. В установленном драйвере
   `coreBundle.js` первая проверка внутри `Frame.expect` выполняется
   с `noAbort` и `nullProgress`. Проверка только типа ошибки или поля
   `timedOut` не отсекает поздний успешный ответ.

В пилоте на 40 парах одиночных проверок после двух прогревочных пар
медиана 3,654 → 3,006 мс, сумма 156,603 → 128,111 мс. На каждом
`waitForSelector` зарегистрированы два `Runtime.callFunctionOn`
и один `Runtime.releaseObject`, на каждом `expect` один
`Runtime.callFunctionOn`. Измеритель ND-LAB-25 сопоставляет
пересекающиеся интервалы, без передачи содержания команд в отчёт.

[boundary.py](boundary.py) внёс паузу 680 мс в сам `expect_text`
при общем лимите 500 мс. Штатный механизм вернул отказ за 502,0 мс
с окнами 15, 85, 100, 100 и 171 мс. Вариант `expect` на первом окне
15 мс дождался позднего ответа. Общий контроль Testence зарегистрировал
отказ за 685,6 мс с причиной `late rendered text`. В обоих случаях
журнал ожиданий содержит `ok=false`. Это различает опоздание отдельной
команды и вердикт шага. Если браузер перестанет отвечать, проверка
времени после возврата сама по себе не ограничит длительность вызова.

## Полный цикл на готовых данных

[ready.py](ready.py) подставил `expect` только в проверки 30
предварительных просмотров после `unit/updated`. Их значения синхронно
обновлены на вводе. При ошибке вариант не повторяет проверку.
Другие шаги, включая подтверждение сохранения, используют обычный путь.
Одинаковая версия записи доказательств, каждый раз новый отпечаток.
В обоих вариантах оставлена общая проверка срока `expect_text`.
Порядок процессов `2-0`, `100-0`, `100-1`, `2-1`. Последняя цифра
задаёт `arm` оригинала. В каждом процессе четыре прогрева, 20 пар
и четыре сценария с дефектом. Стороны чередуются с одинаковым
представительством по позициям четвёрок. Время в мс, p95 включительный.
Суммы включают все выбросы. Полный цикл начинается перед созданием
клиента и заканчивается после независимой проверки состояния.
Запуск браузера, закрытие клиента и последующая сверка журнала вне
интервала. Контроль `short` по ND-LAB-25 в пары не входит.

| Группы и участок | p50 | p95 | Изменение суммы | Быстрее |
|---|---:|---:|---:|---:|
| 2, 30 ожиданий | 139,13 → 116,95 | 164,65 → 143,93 | −16,00% | 36/40 |
| 2, 30 проверок целиком | 282,61 → 262,57 | 324,19 → 318,53 | −6,63% | 30/40 |
| 2, полный цикл | 524,13 → 514,46 | 836,41 → 953,39 | +1,89% | 24/40 |
| 100, 30 ожиданий | 186,74 → 153,25 | 241,18 → 182,63 | −18,42% | 39/40 |
| 100, 30 проверок целиком | 341,78 → 305,25 | 426,49 → 405,57 | −10,43% | 35/40 |
| 100, полный цикл | 927,16 → 884,70 | 1687,58 → 1643,31 | −4,64% | 23/40 |

Суммы полных циклов в отдельных процессах изменились на −4,93%,
−6,24%, −3,01% и +8,70% в порядке запуска. В каждом из 4 800
измеренных просмотров потребовался один вызов на уровне Python.
На большой форме по одному вызову каждой стороны заняло больше
15 мс вместе с передачей и возвратом в Python. Среди 5 600 измеренных
шагов порог 300 мс пересекли 30 ожиданий `s35`, пять переходов `s1`
и клик `s34` за 453,3 мс у `2-0/ok-1-9-1`. На участке предварительных
просмотров таких пауз не встретилось. Вклад длительных операций
нельзя приписывать выбору другой команды проверки текста.

На 192 сценариях сверены 19 952 события, 6 328 привязок,
все семь полей у 5 760 отпечатков просмотра. Проверки `unit/updated`,
`preview.0`…`preview.29`, `saved`, `persisted` выполнялись в прежнем
порядке. Сверены идентификаторы попыток, доверенный ввод, клик `s34`,
отправка формы, один POST всех значений и один независимый GET
с `no-cache` после видимого результата. В `wrong-ui` ожидался отказ
на `s35` без чтения. В `neighbor` отказ `persisted` при верном
подтверждении. Все предусмотренные дефекты найдены. На копиях каждого
журнала отклонены 13 изменений из ND-LAB-22 и семь из ND-LAB-26,
включая пропуск клика и подмену UI на API. Это оценка потенциальной
выгоды, в поставляемом коде замены ожидания текста нет.

## Исправление `expect_settled`

Смежная проверка стабильности геометрии не имела такого же контроля
срока, как `expect_text`. [late.py](late.py) запускает настоящий
`Actions.expect_settled` на неподвижной панели 160 × 40.
Синтетическая страница возвращает фактическую геометрию, во втором
и третьем документах занимает поток на 320 мс во время второго
чтения. Лимит шага 220 мс. Проверяются размер, число измерений
и время второй операции, журнал ожиданий и конец шага `s1`
для каждого теста. Это проверка механизма ожидания. У этого шага
нет самостоятельной привязки к утверждению о состоянии данных.

| Сценарий | Время ожидания до → после, мс | `step.end` до → после | Чтений после истечения таймера |
|---|---:|---|---:|
| `case-0` | 91,0 → 108,1 | ok → ok | 3 → 2 |
| `case-1` | 373,2 → 381,1 | ok → fail | 3 → 2 |
| `case-2` | 375,0 → 370,4 | ok → fail | 3 → 2 |
| `case-3` | 59,2 → 57,2 | ok → ok | 3 → 2 |

Прежде обработчик второго кадра принимал неподвижную панель
даже после истечения лимита. Занятый поток не давал вовремя
сработать таймеру. После завершения обещания отложенный обработчик
ещё раз вызывал `getBoundingClientRect`. Число чтений в таблице
накопительное. В обоих успешных контролях в момент возврата было
по два чтения. Позже на исходной версии добавлялось ещё одно.
Показана экономия одного обращения за геометрией, по четырём случаям
нельзя оценить ускорение полного цикла приложения.

В `b79be2a` поиск локатора, ожидание видимости, повторное разрешение
локатора и кадры используют общий срок. При исчерпании бюджета
следующее обращение не начинается. Скрипт проверяет время после
измерения и отменяет таймер. Python отбрасывает запоздалый успешный
ответ с учётом транспорта. Успех требует логического `true` и
целого числа кадров от двух. При перекрытии срока занятым браузером
ответ всё ещё может прийти позже. Случаи `case-1` и `case-2`
в `drawer-fixed/drawer/run.jsonl` завершились с причиной
`the last frame arrived too late`. Повторов действия не добавляли.

На базе девять новых проверок выявили дефекты (`red.log`).
Первый вариант тестов использовал виртуальные моменты 10/40/100 мс
и дополнительно ждал 550 мс в браузере для подсчёта измерений.
Для точного сравнения на границе взяты 125/375/500 мс, которые
представляются в секундах без округления. Проверены 500 и 501 мс,
исчерпание времени до видимости и до измерения, повреждённые ответы.
169 профильных тестов прошли за 52,09 с (`focused.log`). Профилировщик
отметил фиксированное ожидание в тесте. В итоговой версии он следит
за созданием и снятием единственного таймера без дополнительной паузы.
Все девять проверок прошли за 1,95 с (`green.log`).
Отдельная браузерная сверка `late.py` по-прежнему проверяет итог
после реального срока. Ruff проверил 439 файлов, mypy прошёл на 141.

## Воспроизведение

PowerShell 7, корень отдельной рабочей копии. Для повтора нужен
новый каталог результатов. Скрипты аудита запускаются на двух версиях
кода в отдельных рабочих копиях. В первой `src` и `tests` соответствуют
`fd8ff12`, во второй `b79be2a`. В обеих доступны скрипты аудита.
Папки замеров можно разделить по версиям, времена и вердикты
сопоставляются по ID сценариев. В исходном опыте переход между
версиями выполнен в одной рабочей копии внесением исправления.
Для повторения проверки до правки взять в первой копии только
обновлённый файл `tests/test_expect_settled.py`. Отличия первого
варианта тестов указаны выше. Не переносить старый `src` в рабочую ветку.

В `outputs/nd-lab28` сводка `report.log`, `pilot.log`,
`probe.json`, `pause.log` и `boundary.log`. Последний run ID
сохранения `source`, серия `2-1`, `2-1/source/run.jsonl` и
`2-1/cycles.jsonl`. Сравнение панели `drawer-base/drawer/run.jsonl`
и `drawer-fixed/drawer/run.jsonl`, run ID `drawer`. В отчёте сравнения
сначала оригинал, затем кандидат. В `*-1.log` оригинал на второй стороне.

```powershell
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$env:NO_PROXY='127.0.0.1,localhost'
$ErrorActionPreference='Stop'
$d='docs/audits/2026-12-27/ND-LAB-28'
$z="$PWD/outputs/nd-lab28"
New-Item -ItemType Directory -Path "$z/tmp" | Out-Null
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
git show 87ff79b:src/testence/evidence/sanitize.py | Set-Content -Encoding utf8NoBOM "$z/old_sanitize.py"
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

# fd8ff12
Invoke-SerialLab {
    uv run --no-sync python -B "docs/audits/2026-12-26/ND-LAB-25/capture.py" "$z" short 2 *> "$z/short.log"
    Get-Content "$z/short.log" -Tail 6
    if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
    uv run --no-sync python -B "$d/pilot.py" "$z" *> "$z/pilot.log"
    Get-Content "$z/pilot.log" -Tail 30
    if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
    uv run --no-sync python -B "$d/pause.py" *> "$z/pause.log"
    Get-Content "$z/pause.log" -Tail 30
    if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
    foreach($pair in '2-0','100-0','100-1','2-1'){
        $size,$reverse=$pair.Split('-')
        uv run --no-sync python -B "$d/ready.py" "$z" $size $reverse *> "$z/$pair.log"
        Get-Content "$z/$pair.log" -Tail 6
        if($LASTEXITCODE){exit $LASTEXITCODE}
    }
    uv run --no-sync python -B "$d/ready.py" "$z" *> "$z/report.log"
    if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
    uv run --no-sync python -B "$d/boundary.py" *> "$z/boundary.log"
    Get-Content "$z/boundary.log" -Tail 30
    if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
    uv run --no-sync python -B "$d/late.py" "$z/drawer-base" baseline *> "$z/drawer-base.log"
    Get-Content "$z/drawer-base.log" -Tail 16
    if($LASTEXITCODE){exit $LASTEXITCODE}
}
@"
from pathlib import Path
import json
from collections import Counter
for d in ("2-0","100-0","100-1","2-1"):
    path=Path("outputs/nd-lab28")/d
    data={r["case"]:r for line in (path/"cycles.jsonl").read_text().splitlines() if (r:=json.loads(line))["fault"]=="ok" and r["i"]>=0}
    steps=[]
    for line in (path/"source/run.jsonl").read_text(encoding="utf-8").splitlines():
        e=json.loads(line)
        if e["kind"]=="step.end" and e["test"] in data and e["duration_ms"]>=300:
            r=data[e["test"]]
            steps.append((e["step"],r["variant"]))
            if e["step"]!="s35":
                print(d,r["case"],r["variant"],e["step"],e["duration_ms"],r["cycle"])
    print(d,Counter(steps),max((r["wait"],r["case"]) for r in data.values()))
"@ | uv run --no-sync python -
# Отдельный отрицательный запуск на исходном коде с новыми тестами.
Invoke-SerialLab {
    uv run --no-sync pytest -q tests/test_expect_settled.py -k "shares_one_deadline or requires_two_confirmed_frames or releases_success_timer" -p no:cacheprovider --basetemp="$z/red" --tb=short *> "$z/red.log"
    Get-Content "$z/red.log" -Tail 14
    if($LASTEXITCODE){exit $LASTEXITCODE}
}
```

Для версии с правкой выполнить ту же подготовку переменных,
каталога и функции блокировки. Полная регрессия в свежей оболочке
с исходным системным `NO_PROXY`. Для неё достаточно задать `$z`,
`TEMP`, `TMP`, `PYTHONUTF8`, `TESTENCE_DEBUG_PORT` и функцию блокировки.

```powershell
# b79be2a
Invoke-SerialLab {
    uv run --no-sync python -B "$d/late.py" "$z/drawer-fixed" fixed *> "$z/drawer-fixed.log"
    Get-Content "$z/drawer-fixed.log" -Tail 16
    if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
    uv run --no-sync pytest -q tests/test_collection_text.py tests/test_expect_text.py tests/test_text_wait_budget.py tests/test_unique_text.py tests/test_playwright_wait.py tests/test_expect_settled.py -p no:cacheprovider --basetemp="$z/focused" --tb=short *> "$z/focused.log"
    Get-Content "$z/focused.log" -Tail 10
    if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
    uv run --no-sync pytest -q tests/test_expect_settled.py -k "shares_one_deadline or requires_two_confirmed_frames or releases_success_timer" -p no:cacheprovider --basetemp="$z/green" --tb=short *> "$z/green.log"
    Get-Content "$z/green.log" -Tail 14
    if($LASTEXITCODE){exit $LASTEXITCODE}
}
$dirs='src','tests','bench','scripts','examples','docs/audits/2026-12-27/ND-LAB-28'
uv run --no-sync ruff format --check @dirs
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync ruff check @dirs
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync mypy src scripts
Invoke-SerialLab {
    uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/full" --tb=short --durations=12 *> "$z/full.log"
    $r=$LASTEXITCODE
    Get-Content "$z/full.log" -Tail 18
    uv run --no-sync pytest examples -q --testence-headless -p no:cacheprovider --basetemp="$z/examples" --tb=short *> "$z/examples.log"
    Get-Content "$z/examples.log" -Tail 6
    if ($r -or $LASTEXITCODE){exit 1}
}
Invoke-SerialLab {
    uv run --no-sync pytest -q tests/test_documentation.py -p no:cacheprovider --basetemp=outputs/nd-lab28/tmp/docs --tb=short *> outputs/nd-lab28/docs.log
}
```

## Регрессия на b79be2a

Все 14 тестов документации прошли за 0,65 с (`docs.log`).

- `full.log`, `runs/r-20261226-214121-d9b94d/run.jsonl`. 3 084 прошли,
  четыре прежних пропуска, одно прежнее предупреждение `pytest_plugin.py:768`
  о параметре в ID синтетического теста `test_pytest_id_escapes_are_a_known_form`.
  1 636,53 с.
- `examples.log`, `runs/r-20261226-220840-9c1f5b/run.jsonl`. Прошли
  пять примеров, прежний пропуск `test_pack_assembly_demo`. 11,34 с.
- Относительно [ND-LAB-24](../../2026-12-26/ND-LAB-24/README.md)
  сохранились все 3 079 прежних исходов и шесть исходов примеров.
  Добавлены только девять успешных проверок `test_expect_settled.py`.
  Непредусмотренных падений нет.

```powershell
@"
from collections import Counter
import json
from pathlib import Path
def outcomes(run):
    with (Path("runs")/run/"run.jsonl").open(encoding="utf-8") as file:
        return Counter((e["test"], e["status"]) for line in file if (e:=json.loads(line))["kind"]=="test.end")
for a,b,n in [("r-20261226-203245-512df1","r-20261226-214121-d9b94d",9),("r-20261226-205404-95209d","r-20261226-220840-9c1f5b",0)]:
    old,new=map(outcomes,(a,b))
    print(a,b,old.total(),new.total(),Counter((case.split("::")[0],status) for case,status in (new-old).elements()))
    assert not old-new and (new-old).total()==n
    print("skips", [test for test,status in new if status=="skipped"])
    for case,status in (new-old).elements():
        assert case.startswith("tests/test_expect_settled.py::") and status=="passed"
"@ | uv run --no-sync python -
```

## Следующая гипотеза

К концу регрессии в соседней ветке появился S8-380 (`665b309`)
про изоляцию материалов вариантов, повторов и воркеров. В этой ветке
отдельно проверена память диагностических отпечатков. Два экземпляра
`FingerprintStore` читают одну базу и обновляют разные тесты. Каждый
записывает в свой файл и чужое старое значение. При следующем открытии
для `a` получено `old-a` вместо `new-a`, для `b` получено `new-b`.
Все три файла по 166 байт. Это устаревшие диагностические данные.
Потеря утверждения UI или смена вердикта этим опытом не установлены.

Следующий опыт — измерить объём записи и время завершения на двух
и четырёх моделируемых воркерах при заполненной базе, смене владельца
теста между запусками и последующей одиночной сборке. Сохранить
нетронутые старые ключи и поведение `once`. Не запускать одновременно
несколько браузеров. Минимальный контроль на `b79be2a` в новом каталоге

```powershell
@"
from pathlib import Path
from testence.fingerprints import FingerprintStore
path=Path("outputs/nd-lab28/shards/fingerprints.json")
assert not path.parent.exists()
def edit(store,key,text):
    store.record(key,"save","button",{"text":text})
base=FingerprintStore(path,worker="")
edit(base,"a","old-a")
edit(base,"b","old-b")
base.flush()
left,right=[FingerprintStore(path,worker=w) for w in ("gw0","gw1")]
edit(left,"a","new-a")
edit(right,"b","new-b")
left.flush()
right.flush()
latest=FingerprintStore(path,worker="")
print([latest.get(key,"save") for key in ("a","b")])
print([(p.name,p.stat().st_size) for p in sorted(path.parent.glob("*.json"))])
"@ | uv run --no-sync python -
```
