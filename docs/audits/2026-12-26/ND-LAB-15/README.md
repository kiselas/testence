# ND-LAB-15 · Ожидание обновления на коротких и больших страницах

26 декабря 2026 года. Ветка `codex/nextdish-observation-lab`, база
`3212b31`, изменение движка и тестов `2a77bf8`. Один воркер на Windows 11,
CPython 3.13.11, Playwright 1.62.0, Chromium 151.0.7922.34 headless.
Все страницы синтетические и локальные. Прогоны браузеров последовательны.
Измерений NextDish и внешних стендов не было.

## Что изменилось

В [ND-LAB-14](../../2026-12-25/ND-LAB-14/README.md) сумма времени на
короткой странице выросла на 1,04% с навигацией, на 1,17% при обновлении.
[Разбор по этапам](stages.md) разделяет эти случаи. У навигации задержка
возникала ещё до входа в проверку, сама проверка ускорилась. На 50 строках
основной проигрыш возник при ожидании `Ready` после клика. В восьми
из 24 случаев последняя проба заняла около 100 мс вместо 35 мс.

После первого окна в 99 мс Playwright 1.62 разрешает паузу в 20 мс
для окна от 100 мс и в 50 мс для окна от 250 мс. В
`src/testence/engine/playwright_cdp.py` для нативного чтения текста строки
ранние окна теперь 99, 240, 245 мс вместо 99, 200, 250 мс.
Первое окно не изменилось. В следующих двух максимальная пауза остаётся
20 мс, затем возвращается прежний интервал. В [пилоте](pilot.py)
проверены все перестановки трёх вариантов, включая изменение только
третьего окна. На 50 строках средний полный цикл улучшился
с 504,27 до 475,31 мс, на 1 000 с 847,80 до 805,24 мс.
Детали и ограничения пилота приведены в [stages.md](stages.md).

Как и в ND-LAB-14, применяется только к распознанному CSS строки
`:has(…:text-is("…"))` на основной странице без `within`, `nth` и
трассировки при остатке бюджета от 500 мс. Общий дедлайн, критическая
ошибка неоднозначности, отрисованность текста и выбор исходного локатора
сохранены. Нет новых обращений за размером страницы, повторов клика
или сохранения данных DOM. Лимит одиночного диагностического чтения
остался 500 мс. В `tests/test_text_wait_budget.py` проверены попадания
на 150, 350, 570, 600 мс и остаток бюджета при накладных расходах.

## Два направления парного опыта

В `outputs/nd-lab15/summary.jsonl` сравнение с исходным расписанием
до ND-LAB-14 (`15, 85, 100, 100, 250`) на том же движке. A и B меняют
порядок размеров и начальную сторону пары. Протокол ND-LAB-14 выполнен
без редактирования скриптов. Граница `cycle` включает навигацию, проверку
и запись доказательства, `follow` дополнительно включает три новых снимка
и полную сверку с `evaluate_all`. Размер для `goto` означает число
отвлекающих строк. Для `refresh` это число строк в проверяемой колонке.
Медиана и p95 в мс, экономия по сумме всего времени без удаления выбросов.

| Цикл | Медиана | p95 | Экономия | Быстрее | Промежуточные тайм-ауты |
|---|---:|---:|---:|---:|---:|
| goto, 1, cycle | 64,21 → 63,47 | 77,03 → 79,45 | −0,15% | 32/72 | 72 → 0 |
| goto, 100, cycle | 80,45 → 76,46 | 96,65 → 88,39 | 6,04% | 56/72 | 72 → 0 |
| goto, 1 000, cycle | 263,54 → 218,86 | 443,48 → 287,36 | 23,68% | 67/72 | 181 → 66 |
| goto, 1, follow | 105,11 → 105,27 | 126,52 → 128,31 | −0,89% | 32/72 | 72 → 0 |
| goto, 100, follow | 126,47 → 122,63 | 164,39 → 140,98 | 5,38% | 52/72 | 72 → 0 |
| goto, 1 000, follow | 389,80 → 339,02 | 575,32 → 443,35 | 16,37% | 65/72 | 181 → 66 |
| refresh, 50 | 469,77 → 457,95 | 508,47 → 505,92 | 1,77% | 18/24 | 97 → 48 |
| refresh, 1 000 | 923,68 → 808,87 | 1 088,13 → 922,04 | 13,04% | 23/24 | 169 → 48 |

На минимальной странице все 72 проверки нового варианта завершились
в первом окне. Изменённые окна там не выполнялись. В `stages.log`
среднее время самой навигации выросло на 0,38 мс, ожидание сократилось
на 0,52 мс, суммарная разница `cycle` за 72 пары составила +6,87 мс.
Время после навигации с проверкой и отпечатком уменьшилось на 0,70%.
В `refresh` на 50 строках число ожиданий `Ready` от 395 мс сократилось
с трёх до нуля. Суммарный `TaskDuration` вырос на 0,69% при снижении
полного времени. На 1 000 строках `TaskDuration` сократился на 17,95%.
При этом сам этап `Ready` в среднем занял на 6,96 мс больше.
Не все этапы ускорились.

На каждой стороне `pairA` и `pairB` проверены свежие отпечатки `picked`,
все 468 уникальных внутри своего прогона привязок `order/title`
с учётом прогрева сверены по порядку, типу `ui` и исходу. Журналы
`pair{A,B}/repeated/run.jsonl`. В `refresh{A,B}.log` пройдены все
16 контролей. В `report-refresh` выполняется один клик, проверяются
`identity/before`, `state/pending`, `state/ready`, `identity/one-row`,
`state/one-state` и `identity/after`. При обновлении соседа ожидается
ошибка `ready`, при дубликате строки и второго статуса неопределённость
соответственно на `one-row` и `one-state`. В `delay.jsonl` по десять
пар при задержках 0, 10, 20 и 60 мс. На короткой странице медианы
изменились в пределах 0,39 мс, на большой уменьшились во всех четырёх
точках. Все 80 пар сохранили проверку конечного текста.

## Прямое сравнение трёх расписаний

[direct.py](direct.py) чередует все шесть перестановок. Сравнение
исходного ожидания, ND-LAB-14 и ND-LAB-15 проводится в одном браузере.
Исходные интервалы подставляются в том же месте, где определены новые.
У каждого варианта собственные навигация, проверка и свежие снимки.
Все три полных словаря должны совпасть. В `direct/direct/run.jsonl`
подтверждены 333 наблюдения `order/title` с эталонными типом, порядком
и исходом, включая по одной тройке прогрева на форму. Время в мс по сумме
всех измерений после прогрева (`direct/timings.jsonl`, `direct.log`).

| Сценарий | Троек | Исходное | ND-LAB-14 | ND-LAB-15 | Выигрыш к исходному | К ND-LAB-14 |
|---|---:|---:|---:|---:|---:|---:|
| goto, 1, cycle | 108 | 4 746,32 | 4 658,95 | 4 639,01 | 2,26% | 0,43% |
| goto, 1, follow | 108 | 7 649,95 | 7 529,57 | 7 544,12 | 1,38% | −0,19% |
| refresh, 50, шесть задержек | 36 | 18 023,33 | 17 941,80 | 17 597,54 | 2,36% | 1,92% |
| refresh, 1 000, 350 мс | 6 | 4 582,68 | 4 127,52 | 4 025,23 | 12,16% | 2,48% |

В `goto` оба новых расписания завершили все 108 ожиданий в первых
99 мс. Разницу между ними нельзя приписать изменению следующих окон.
По суммарному времени обеих серий на минимальной странице (72 пары
и 108 троек) `cycle` сократился на 1,07% против исходного, `follow`
на 0,26%. Малая разница меняла знак. Приписывать этому изменению
устойчивое ускорение самой навигации оснований нет.

В дополнительном `refresh` изменялся только таймер синтетической замены.
На 50 строках при 350 мс медианы полного цикла составили
458,51 → 483,61 → 443,12 мс. Против ND-LAB-14 сумма снизилась при 260,
350, 400 и 480 мс, выросла при 310 и 550 мс. Лишь шесть троек
на точку. Общая стоимость по `TaskDuration` снизилась на 3,77% против
исходного и выросла на 2,23% против ND-LAB-14. На 1 000 строках
полное время сократилось в шести из шести троек против исходного
и в пяти против ND-LAB-14.

Расчёт сводных чисел из сохранённых журналов

```powershell
@"
import json
from pathlib import Path
from statistics import median
b=Path("outputs/nd-lab15")
rows=[json.loads(line) for line in (b/"direct/timings.jsonl").read_text().splitlines() if json.loads(line).get("i",0)>=0]
for size in (1,50,1000):
 g=[r for r in rows if r["size"]==size]
 for k in (("cycle","follow") if size==1 else ("ms","task")):
    t=[sum(r["arms"][arm][k] for r in g) for arm in range(3)]
    print(size,k,len(g),[round(x,2) for x in t],[round(100*(1-t[2]/x),3) for x in t[:2]],[sum(r["arms"][i][k]>r["arms"][2][k] for r in g) for i in (0,1)])
    if size==1:
        print([sum(len(r['arms'][i]['windows'])>1 for r in g) for i in range(3)])
        q=next(x for l in (b/"summary.jsonl").read_text().splitlines() if (x:=json.loads(l))["case"]=="goto/1" and x["metric"]==k)
        print('pooled',100*(1-(q["total"][1]+t[2])/(q["total"][0]+t[0])))
"@ | uv run --no-sync python -
```

## Редкие задержки одиночных снимков

В [первых четырёх сериях](tail.md) зарегистрирован один выброс 167,0165 мс
на 25 920 чтений. Он случился в исходном `steady.py` без измерения фаз.
Предыдущие 471–474 мс не повторились. Поскольку состав инструментов
мог влиять на измерение, [boundary.py](boundary.py) дополнительно
запускает тот же `steady.py` с отметками входа в отправку транспорта
Python и получения сообщения. Без изменения селектора и дополнительных
запросов в браузер. В `pyB` включён также наблюдатель драйвера
из ND-LAB-14, обращены порядок размеров и первая сторона в паре.
Для установления совпадения со сборкой мусора записаны время начала,
окончания и поколение через `gc.callbacks`. Сборка не отключалась
и принудительно не запускалась.

В `pyA` и `pyB` ещё 19 440 измерений. По 9 792 ID в каждой серии,
включая по четыре пары прогрева на девяти документах. В `pyB.json`
для каждого ID одна завершённая команда CDP. Все исходные проверки
словарей и сравнение с `evaluate_all` сохранены. Разметка и файлы
`steady.jsonl`, `protocol.json`, `phases.jsonl` находятся в
`$z/pyA` и `$z/pyB`. Время в мс.

| Серия | ID | Строк | Полное время | Начало GC от входа в отправку | GC поколения 2 | Канал Python ↔ Node |
|---|---:|---:|---:|---:|---:|---:|
| pyA | 3875 | 50 | 10,292 | 0,020 | 7,546 | — |
| pyA | 9225 | 1 000 | 23,124 | 0,027 | 16,546 | — |
| pyB | 3875 | 50 | 10,466 | 0,023 | 7,472 | 8,007 |
| pyB | 9225 | 1 | 15,400 | 0,024 | 12,676 | 13,106 |

В обеих сериях максимальное время пришлось на ID 9225. При развороте
документов изменились размер и вариант чтения, положение полной сборки
мусора осталось тем же. В `pyB` на ID 9225 ожидание CDP составило
1,294 мс, работа драйвера 0,511 мс. Почти весь остаток между отправкой
и доставкой ответа в Python совпал со сборкой мусора. В этот остаток
также входят сериализация и планирование. Складывать GC с ним нельзя.
Наблюдение относится только к этим двум сериям. В старых больших выбросах
границы фаз неизвестны. В сумме за текущие шесть серий одно чтение из
45 360 заняло больше 100 мс. Оснований менять тайм-ауты или политику GC нет.

```powershell
@"
import json
from pathlib import Path
for name in ("pyA","pyB"):
    root=Path("outputs/nd-lab15",name)
    rows=[json.loads(line) for line in (root/"phases.jsonl").read_text().splitlines()]
    data=json.loads((root/"protocol.json").read_text())
    stamps={i:(a,b) for i,a,b in data["stamps"]}
    assert len(stamps)==9792 and len(rows)==9720
    events=data["gc"]
    for first,last in zip(events,events[1:]):
        if first[1:]!=["start",2]: continue
        assert last[1:]==["stop",2]
        for r in rows:
            a,b=stamps[r["id"]]
            if a<=first[0]<=last[0]<=b:
                print(name,r["id"],(first[0]-a)/1e6,(last[0]-first[0])/1e6,r["wall"],r.get("pipe"))
"@ | uv run --no-sync python -
```

## Воспроизведение

`$z` обозначает локальный игнорируемый каталог `outputs/nd-lab15`.
При повторе выбрать неиспользуемый путь. Команды запускаются из данной
рабочей копии. Для краткости в основном блоке опущены перенаправления
в одноимённые `.log`. При занятой блокировке повторяется только захват.
Переменные перехвата Node из [tail.md](tail.md) задаются в отдельном
процессе и не переносятся в следующие серии.

```powershell
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-26/ND-LAB-15'
$m='docs/audits/2026-12-25/ND-LAB-14'
$z="$PWD/outputs/nd-lab15"
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
New-Item -ItemType Directory -Force $env:TEMP | Out-Null
function Invoke-SerialLab([scriptblock]$body) {
    $path='D:/Projects/testence-s873/outputs/s8155-20261221/serial-lab.lock'
    $lock=[IO.File]::Open($path,'OpenOrCreate','ReadWrite','None')
    try { & $body } finally { $lock.Dispose() }
}
$dirs='src','tests','bench','scripts','examples',$d
uv run --no-sync ruff format --check @dirs
uv run --no-sync ruff check @dirs
uv run --no-sync mypy src scripts
uv run --no-sync python "$d/stages.py" outputs/nd-lab14/checked
Invoke-SerialLab { uv run --no-sync python "$d/pilot.py" "$z/pilot.jsonl" }
uv run --no-sync python "$d/stages.py" "$z/pilot.jsonl"
Invoke-SerialLab {
    uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/focused" --tb=short tests/test_text_wait_budget.py tests/test_playwright_wait.py tests/test_fingerprint_reuse.py tests/test_fingerprint_roles.py tests/test_outcome_snapshot.py tests/test_failure_diagnostics.py tests/test_role_detachment.py
}
Invoke-SerialLab {
    uv run --no-sync python "$m/delay.py" "$z/delay.jsonl" --pairs 10
    if ($LASTEXITCODE) { throw 'delay' }
    foreach ($name in ('pairA','pairB','refreshA','refreshB')) {
        $options=@()
        $out="$z/$name"
        if ($name.StartsWith('refresh')) { $options+='--refresh'; $out+='.jsonl' }
        if ($name.EndsWith('B')) { $options+='--reverse' }
        uv run --no-sync python "$m/waits.py" "$out" --pairs 12 @options
        if ($LASTEXITCODE) { throw $name }
    }
}
uv run --no-sync python "$m/report.py" "$z" > "$z/summary.jsonl"
uv run --no-sync python -B "$d/stages.py" "$z" > "$z/stages.log"
Invoke-SerialLab { uv run --no-sync python -B "$d/direct.py" "$z/direct" }
Invoke-SerialLab {
    uv run --no-sync python -B "$d/boundary.py" "$z/pyA" --pairs 540
    uv run --no-sync python -B "$d/boundary.py" "$z/pyB" --pairs 540 --driver
}
Invoke-SerialLab {
    uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/full" --tb=short --durations=12
    uv run --no-sync pytest examples -q --testence-headless -p no:cacheprovider --basetemp="$z/examples" --tb=short
}
```

Сверка инвентаря с ND-LAB-14 после прогонов

```powershell
@"
from pathlib import Path
import json
from collections import Counter
def tests(r):
 d=Path("runs",r,"run.jsonl")
 return Counter((e["test"],e["status"]) for line in d.read_text(encoding="utf-8").splitlines() if (e:=json.loads(line))["kind"]=="test.end")
for old,path in zip(("r-20261225-113621-1d9488","r-20261225-115853-55e278"),sorted(Path("runs").glob("*/run.jsonl"))[-2:]):
 new=path.parent.name
 a,b=tests(old),tests(new)
 print(old,new,a.total(),b.total(),(a-b).total(),(b-a).total(),Counter(name.split("::")[0] for name,_ in b-a))
 for case,status in b:
    if status!="passed":print(status,case)
 assert not a-b
"@ | uv run --no-sync python -
```

## Проверки и прерванная регрессия

Ruff format, Ruff check и mypy (`src scripts`, 139 файлов) прошли.
В `focused.log` 248 passed за 62,18 с,
`runs/r-20261226-095000-1bd4ee/run.jsonl`.

Первый запуск `runs/r-20261226-102847-7a26e2/run.jsonl` на `2a77bf8`
прервался. В `full.log` последняя полная строка прогресса 81%.
В журнале завершены 2 491 passed, 4 skipped, 1 failed.
`tests/test_trace_video.py::test_retain_on_failure_keeps_the_failed_tests_trace_and_video_only`
в фазе `call` получил `subprocess.TimeoutExpired` через 300 003,3 мс.
Вложенный синтетический прогон
`$z/full/test_retain_on_failure_keeps_t0/runs/r-20261226-104641-a3f835/run.jsonl`
зарегистрировал ожидаемый отрицательный сценарий `test_recorded.py::test_fails`,
затем успешные `trace.stop` и `context.close`. После этого нет `test.end`.
В сценарии используется обычный `h1` с трассировкой, изменённый код
ожидания строк в нём не выбирается. Последний начатый внешний тест
`test_on_keeps_a_trace_for_a_passing_test_too` не завершён.
После недоступности машины и её перезагрузки исходный процесс уже
не работал. Причина зависания дочернего процесса по журналу не установлена.
Первый запуск остаётся незавершённым с ошибкой. Для независимой проверки
в свежих процессах, с неизменными тайм-аутами и новыми каталогами

```powershell
Invoke-SerialLab {
    uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/trace" --tb=short tests/test_trace_video.py
    uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/full2" --tb=short --durations=12
    uv run --no-sync pytest examples -q --testence-headless -p no:cacheprovider --basetemp="$z/examples2" --tb=short
}
```

## Итог после восстановления

Отдельно все четыре проверки `tests/test_trace_video.py` прошли за
22,95 с (`trace.log`). В новом полном прогоне те же четыре теста
также прошли. При запуске оставался тот же код `2a77bf8`, в ходе
регрессии добавлен только аудит `8fcd5c2`. Windows 11 build 26300,
CPython 3.13.11, pytest 9.1.1.

* `runs/r-20261226-120449-304f31/run.jsonl` и `full2.log` —
  3 017 passed, 4 skipped, 1 warning за 1 325,29 с. Сохранилось
  предупреждение `pytest_plugin.py:768` о параметре `secret` в ID
  `tests/test_secret_outside_values.py::test_pytest_id_escapes_are_a_known_form`.
* `runs/r-20261226-122655-b85b8a/run.jsonl` и `examples2.log` —
  5 passed, 1 skipped за 6,08 с.
* Сравнение мультимножеств `(test, status)` с ND-LAB-14 сохранило
  все прежние 3 017 и 6 записей. Добавились четыре passed из
  `tests/test_text_wait_budget.py`. Успешный прогон не устанавливает
  причину предыдущего `TimeoutExpired`.

Следующая проверка — повторить снятие границ протокола при другой
нагрузке. Для любого чтения свыше 100 мс сопоставить ID из
`phases.jsonl` с интервалами GC в `protocol.json`, длительностью
работы драйвера и ожидания CDP. При наличии только внешнего времени
оставлять причину неизвестной. Из корня рабочей копии с подготовкой
и блокировкой из раздела воспроизведения

```powershell
Invoke-SerialLab { uv run --no-sync python -B "$d/boundary.py" "$z/next" --pairs 540 --driver }
```
