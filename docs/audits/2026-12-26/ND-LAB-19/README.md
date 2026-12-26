# ND-LAB-19 · Когда становится доступен первый байт POST

26 декабря 2026 года, `codex/nextdish-observation-lab`. Продолжение
[ND-LAB-17](../ND-LAB-17/README.md) на Windows 11 build 26300,
CPython 3.13.11, Playwright 1.62, Chromium headless, один воркер,
синтетический HTTP на 127.0.0.1. Исходные серии `control` и `peek`
на `f610649`. Дополнительная серия `units` на `e057cae`. Правки
второй ревизии затрагивают выбор запроса `save_and_verify_state`,
который в этой форме не используется. Прежняя схема с `Actions.click`,
`expect_text` и независимым `verify_state` сохранена.

## Первый байт

Сравнили три серии по 52 сценария, включая по два прогрева каждого
размера. Сохранены порядок, подпись, выбор первой, средней и последней
позиции, обе области поиска из [ND-LAB-16](../ND-LAB-16/README.md).
Все три журнала прошли сверку `check_timings`. Обязательны
`unit/updated`, `unit/saved`, `unit/persisted` с исходными типами,
шагами и порядком. Проверены доверенные события ввода, клика и отправки,
единственный POST со всеми значениями, отдельный GET без кеша и
совпадение всех сохранённых полей. По каждой позиции трёх серий
совпали также размер формы, номер пары, сторона, порядок и длина POST.

[Первый зонд](first_byte.py) берёт отметку непосредственно перед
`recv(1, MSG_PEEK)` и после возврата. Байт остаётся в сокете.
Для каждого POST проверено, что зонд видит `P`, а штатный парсер
по-прежнему получает `POST ` в начале строки. Время `peek` включает
ожидание планировщика на стороне получателя. Время `rest` начинается
при возврате зонда и заканчивается перед разбором строки запроса.

| Серия / группы | response ≥ 500 мс из 24 | Цикл p50, мс | p95 inclusive, мс | Сумма, мс |
| --- | ---: | ---: | ---: | ---: |
| control / 2 | 0 | 185,73 | 215,16 | 4366,56 |
| peek / 2 | 0 | 167,57 | 189,93 | 4030,47 |
| control / 100 | 6 | 394,40 | 1778,39 | 17040,32 |
| peek / 100 | 6 | 346,33 | 1754,60 | 16979,20 |
| units / 2 | 0 | 152,48 | 166,13 | 3614,34 |
| units / 100 | 0 | 192,59 | 228,01 | 4723,72 |

И с зондом, и без него совпали все шесть длинных позиций. Это вторые
проходы в парах 0, 2, 4, 6, 8, 10. У шести длинных POST в `peek`
ожидание первого байта заняло 972,551–1462,403 мс с медианой
1404,255 мс. Остаток первой строки занял 0,026–0,134 мс с медианой
0,043 мс. Время отправки со стороны Chromium составило 0,048–0,075 мс.
Таймеры Chromium и сервера имеют разные точки отсчёта. Нельзя
вычислять время доставки вычитанием отметок между процессами.
Опыт исключает длительное дочитывание уже начавшейся строки в этих
шести случаях. Точка задержки внутри стека передачи данных пока неизвестна.

## Контроль состава страницы

[controls.py](controls.py) удаляет из синтетической разметки по шесть
безымянных соседних элементов на группу, оставляя ровно один ввод
единицы в каждой группе. Длина HTML сохранена комментарием.
У этих полей нет имени для отправки и их значения не входят в POST
даже на исходной странице. Все сто отправляемых значений сверяются.
Максимум `peek` на ста группах составил 4,495 мс, максимум
`response` 28,6 мс. Меняются также геометрия, работа браузера и
интервалы между запросами. Объём передаваемого документа и POST
по отдельности не объясняют различие. Это контроль гипотезы.
Исключать соседние элементы при проверке продукта нельзя.

## Воспроизведение

Первый запуск остановился до открытия браузера из-за неверной подстановки
пути `ND-LAB-19/sender.py` в оболочке. Сохранён `wrong-path.log`.
После исправления ссылки на ND-LAB-17 все три запуска завершились.
Блокировка запрашивалась перед каждой группой, при занятости повторялся
только захват с интервалом 4 с. Для нового опыта нужен свежий `$z`.

```powershell
$env:TESTENCE_DEBUG_PORT='0'
$env:NO_PROXY='127.0.0.1,localhost'
$d='docs/audits/2026-12-26/ND-LAB-19'
$z="$PWD/outputs/nd-lab19"
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
New-Item -ItemType Directory -Force $env:TEMP | Out-Null
$path='D:/Projects/testence-s873/outputs/s8155-20261221/serial-lab.lock'
$lock=[IO.File]::Open($path,'OpenOrCreate','ReadWrite','None')
try {
    uv run --no-sync python -B "$d/../ND-LAB-17/sender.py" "$z/control" *> "$z/control.log"
    if ($LASTEXITCODE) {throw "control"}
    uv run --no-sync python -B "$d/first_byte.py" "$z/peek" *> "$z/peek.log"
} finally { $lock.Dispose() }
$lock=[IO.File]::Open($path,'OpenOrCreate','ReadWrite','None')
try { uv run --no-sync python -B "$d/controls.py" "$z/units" *> "$z/units.log" }
finally { $lock.Dispose() }
@"
import json
from pathlib import Path
from statistics import median,quantiles
base=None
for mode in ("control","peek","units"):
    path=Path("outputs/nd-lab19")/mode/("sender.jsonl" if mode=="control" else "first.jsonl")
    rows=[json.loads(line) for line in path.read_text().splitlines()]
    assert len(rows)==52
    shape=[tuple(r[k] for k in ("n","i","arm","first","length")) for r in rows]
    if base is not None:assert base==shape
    base=shape
    for n in (2,100):
        batch=[r for r in rows if r["n"]==n and r["i"]>=0]
        times=[r["cycle"] for r in batch]
        slow=[r for r in batch if r["response"]>=500]
        print(mode,n,len(slow),[(r["i"],r["arm"]) for r in slow],
            *[round(t,2) for t in (median(times),quantiles(times,n=20,method="inclusive")[-1],sum(times))])
        if mode!="control":
            for k in ("before","peek","rest","response","send"):
                values=[r[k] for r in slow or batch]
                print(k, *[round(t,3) for t in (min(values),median(values),max(values))])
"@ | uv run --no-sync python -
```

Журналы под `outputs/nd-lab19/{control,peek,units}`, включая
`forms/run.jsonl`, `sender.jsonl` и в двух сериях с зондом `first.jsonl`.
Последний run ID `forms` в `units/forms/run.jsonl`. Следующий контроль
должен оставить 700 видимых элементов и их позиции. Отдельно менять
только связь 600 безымянных полей с отправляемой формой. Проверить
возврат пауз на прежней разметке по обе стороны эксперимента.
Контрольная команда после настройки выше

```powershell
$lock=[IO.File]::Open($path,'OpenOrCreate','ReadWrite','None')
try { uv run --no-sync python -B "$d/first_byte.py" "$z/next" }
finally { $lock.Dispose() }
```
