# ND-LAB-29 · Смена воркера и свежесть диагностических отпечатков

27 декабря 2026 года, `codex/nextdish-observation-lab`, база `426f90c`.
Windows 11 build 26300, CPython 3.13.11, Playwright 1.62.0, pytest-xdist
3.8.0. Синтетические данные. В соседнем S8-380 на `665b309` проверяется
изоляция материалов попыток. Здесь по [ND-LAB-28](../ND-LAB-28/README.md)
проверена другая часть состояния между запусками — `FingerprintStore`.
Соседняя подготовка значений для маскирования в эту ветку не переносилась.

## Дефект

В исходной ветке у двух воркеров в памяти одна начальная база.
`gw0` записывает обновлённый отпечаток `a`, `gw1` обновляет `b`.
В каждый файл попадал и чужой старый отпечаток. При открытии
отсортированные файлы последовательно замещали все совпадающие ключи.
Результат `old-a` и `new-b` вместо `new-a` и `new-b`, даже при
обратном порядке завершения. Простая запись изменённых ключей
не устраняет второй случай. Между запусками прежний владелец `gw9`
может иметь более старое значение, чем новый владелец `gw0`.

Это память для диагностики и предложений по исправлению локатора.
`once` может повторно использовать её для того же теста, намерения
и цели. Устаревший адрес мог привести к пропуску свежего отпечатка
при возврате к предыдущей цели. На подмену UI-действия или пропуск
самого утверждения этот опыт не указывает.

## Изменение

- `src/testence/fingerprints.py` читает базу и все файлы воркеров.
  При записи воркер оставляет свои наблюдения и ещё актуальные ключи
  своего файла. Старые копии с меньшим номером не имеют приоритета
  и выбывают при следующей записи владельца. Сравнение идёт по ключу
  теста и намерения. Имя воркера, порядок завершения и время файла
  не определяют свежесть.
- `_revision` существует только в файлах воркеров. Старый формат без
  номера имеет нулевую версию поверх базы. Новая запись увеличивает
  видимый номер ключа. Разные значения с одинаковой версией дают
  промах до свежего наблюдения. При этом `get` не подставляет старое
  значение по короткому имени теста. Нелогичный тип номера, включая
  `true`, и отрицательные номера игнорируются.
- Воркер записывает компактный JSON во временный файл в том же
  каталоге и заменяет целевой через `os.replace`. Ошибка замены
  оставляет прежний файл и признак несохранённых изменений.
  Формат общего файла при одиночной записи прежний, без номеров.
  При сборке удаляются только имена файлов, увиденные при открытии
  базы. Скобки в имени базы трактуются буквально.
- Предполагается штатное распределение xdist, один владелец ключа
  за запуск, разные файлы воркеров и отдельная последовательная
  сборка. Схема не синхронизирует две независимые сессии с одинаковыми
  именами воркеров или одновременную замену уже прочитанного файла
  при одиночной сборке. Из противоречивых старых файлов восстановить
  порядок задним числом нельзя. Для перекрывающихся наблюдений
  номер версии не является отметкой времени.

## Стоимость хранилища

[bench.py](bench.py) сравнивает старый модуль и новую реализацию
по 12 пар после прогревочной пары в каждой ячейке. На одном процессе
моделируются два или четыре открытых хранилища. Каждый раз две волны
по 96 записей. Все участники открывают файлы до первой записи на диск.
Меняются порядок сторон и порядок завершения воркеров. Учтены открытие,
запись в память, сохранение файлов, открытие итоговой базы, добавление
одной записи и одиночная сборка. Не учтены подготовка начальных данных,
подсчёт размера и контроль результата. Измеряется последовательная
сумма работы, не длительность параллельного запуска.

При добавлении берутся новые непересекающиеся ID. Итоговый JSON
полностью сверяется с ожидаемыми значениями на обеих сторонах.
При смене владельца два множества пересекаются по 48 ключам,
во второй волне каждый такой ключ перешёл соседнему воркеру.
У старого кода результат повреждён. Сопоставление времени этой
группы дано отдельно. Время в мс, p95 включительный, изменение
суммы без исключения выбросов. Объём — байты файлов воркеров
после второй волны, без базы.

| Начало | Воркеры | Операция | p50 | p95 | Сумма | Объём до → после | Неверных ключей до → после |
|---|---:|---|---:|---:|---:|---:|---:|
| 1 000 | 2 | Добавление | 106,94 → 62,35 | 123,24 → 70,48 | −42,95% | 567700 → 39554 | 0 → 0 |
| 1 000 | 4 | Добавление | 227,43 → 86,39 | 264,50 → 110,02 | −61,20% | 1111208 → 39556 | 0 → 0 |
| 1 000 | 2 | Смена | 97,69 → 52,70 | 116,14 → 71,93 | −42,49% | 495124 → 38154 | 72 → 0 |
| 1 000 | 4 | Смена | 199,55 → 94,44 | 245,09 → 102,90 | −55,92% | 990248 → 38156 | 108 → 0 |
| 0 | 2 | Добавление | 30,47 → 31,02 | 35,49 → 34,72 | +0,82% | 70564 → 38346 | 0 → 0 |
| 0 | 4 | Добавление | 41,70 → 45,83 | 47,46 → 49,79 | +7,63% | 117336 → 38348 | 0 → 0 |
| 0 | 2 | Смена | 27,73 → 30,00 | 31,34 → 33,39 | +8,84% | 58660 → 38154 | 24 → 0 |
| 0 | 4 | Смена | 41,70 → 45,09 | 49,67 → 49,64 | +4,82% | 105432 → 38156 | 36 → 0 |

При 1 000 начальных ключей все 48 пар быстрее. При пустой базе
атомарная замена файлов имеет заметную фиксированную стоимость.
Первый вариант с `managed_paths.atomic_write_bytes` и форматированием
каждого файла замедлил цикл добавления на пустой базе на 73–100%.
На полном наборе ускорил на 26–41%. Окончательный вариант сохраняет
атомарность видимости для читателей. Для этих диагностических файлов
нет отдельного `fsync` или чтения содержимого обратно при каждой
записи. В [cost.py](cost.py) при 48 ключах медиана замены 0,681 мс,
открытия временного файла 0,271 мс, записи и закрытия 0,269 мс.
Первая версия и промежуточный опыт с компактной записью сохранены
только в локальных логах. В таблице итоговый вариант.

## Независимые процессы и реальный браузер

[workers.py](workers.py) воспроизвёл смену владельцев на двух и
четырёх реальных процессах pytest-xdist без браузеров. В каждом запуске
каждый воркер открывает собственное хранилище, синхронизируется с
остальными до записи и после завершения волны. Сравнение на одном
наборе из 1 000 записей. Результаты полностью повторили модель.
На двух процессах число старых значений 72 → 0, объём 495124 → 38154
байта. На четырёх 108 → 0, объём 990248 → 38156 байт. Все ключи и
значения сверены. Серии заняли 1,27 и 1,84 с по отчёту pytest.

[live.py](live.py) выполнил четыре серии по 48 сценариев с Chromium.
Каждый раз один браузер, стороны чередуются, во втором запуске меняются
местами. По два открытых хранилища на сторону для короткой формы и
четыре для большой. Распределение ID циклическое, одинаковое на обеих
сторонах. В начале 1 000 ключей на сторону. В конце по 815 записей
из успешных шагов и одна новая при последовательной сборке. Итоговые
1 816 ключей, цели и весь словарь каждого отпечатка на обеих сторонах
сверены с исходным набором и событиями `step.start` и `step.end`.
Сценарии для сравнения скорости используют разные новые ID, поэтому
обе реализации дают правильное содержимое.

| Группы, серия | Объём до → после, байт | Запись воркеров, мс | Сборка, мс | Открытие, 24 сценария, запись и сборка, мс |
|---|---:|---:|---:|---:|
| 2, 0 | 710649 → 185372 | 27,92 → 9,90 | 29,40 → 19,56 | 16161,64 → 15691,88 |
| 100, 0 | 1205787 → 185388 | 24,13 → 10,29 | 30,61 → 17,98 | 27326,95 → 26390,26 |
| 100, 1 | 1205787 → 185388 | 32,64 → 13,36 | 42,89 → 24,43 | 27459,18 → 26105,74 |
| 2, 1 | 710649 → 185372 | 18,72 → 10,54 | 24,95 → 17,36 | 17454,67 → 15435,49 |

В последней колонке сумма отдельных измерений, включая прогрев
и намеренные дефекты. Не включены старт браузера и контроль лабораторных
данных. В каждом процессе на каждой стороне 20 обычных измеренных
сохранений от создания клиента и навигации до завершения независимой
проверки. Без учёта открытия и закрытия хранилищ в этих интервалах
получились следующие результаты.

| Группы | Пар | p50, мс | p95, мс | Изменение суммы | Быстрее |
|---|---:|---:|---:|---:|---:|
| 2 | 40 | 518,46 → 522,78 | 1003,15 → 916,75 | −8,82% | 23/40 |
| 100 | 40 | 870,01 → 851,21 | 1802,82 → 1798,22 | −4,34% | 23/40 |

**Эти проценты не доказывают ускорения браузера.** Измеримый эффект
хранилища сосредоточен на границах запуска. В самих сценариях задержки
сотни миллисекунд встречались на переходе, чтении и подтверждении
сохранения. В частности, все четыре задержки в блоке просмотров
дольше 300 мс пришлись на исходную сторону. Сравнение не исключает
влияния нагрузки на результаты. Выбросы сохранены.

В 192 сценариях сверены 19 952 события, 6 328 привязок,
`unit/updated`, `preview.0`…`preview.29`, `saved`, `persisted`,
ID и строки вызовов. Проверены доверенный ввод, клик `s34` и отправка,
единственный POST всех значений, видимый результат на `s35` и
независимое чтение без кеширования. Для `wrong-ui` ожидался отказ
на `s35` без чтения. Для `neighbor` отказ `persisted` при верном
видимом подтверждении. Все предусмотренные дефекты найдены.
В каждом журнале отклонены 13 изменений из ND-LAB-22 и семь
из ND-LAB-26, среди них пропуск клика и подмена UI на API.

## Проверки кода

Первые шесть новых проверок выявили дефекты на `426f90c` (`red.log`).
После первой правки они прошли (`green.log`), профильный набор
дал 107 успешных проверок (`focused.log`). В итоговом варианте
`20b569a` изменены `src/testence/fingerprints.py`,
`tests/test_fingerprint_shards.py` и `tests/test_fingerprint_reuse.py`.
110 профильных проверок прошли за 12,04 с (`final-focused.log`).
Браузерный тест `once` выполнил все пять шагов в каждом из четырёх
проходов, число отдельных запросов отпечатка 5, 1, 0, 1. Проверены
переход `gw1 → gw0 → gw1`, сохранение той же цели и возврат к исходной
цели. Отдельно проверены отказ замены файла, старые записи, секреты,
противоречие одной версии, скобки в имени и появление нового воркера
после открытия одиночного хранилища. Ruff проверил 438 файлов,
mypy прошёл на 141 файле.

## Воспроизведение

PowerShell 7 в корне отдельной рабочей копии. Для нового опыта нужен
новый каталог. В `outputs/nd-lab29` находятся журналы, наборы
`final-empty` и `final-thousand` с `pairs.jsonl` и итоговыми JSON,
`workers2` и `workers4` с результатами отдельных процессов. Последний
браузерный run ID `source`, серия `live2-1`, пути
`live2-1/saves/source/run.jsonl` и `live2-1/saves/cycles.jsonl`.
Суффикс серии задаёт `arm` оригинала. Строки `store` после номера
серии содержат индекс версии, 0 для исходной, 1 для новой.
В `save` первым всегда идёт оригинал. Модуль для сравнения извлекается
из локальной ревизии без изменения ветки, ожидаемый blob
`97e5fbefec2d1709c4b510b57e8f7e064c416fca`.

```powershell
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$env:NO_PROXY='127.0.0.1,localhost'
$ErrorActionPreference='Stop'
$d='docs/audits/2026-12-27/ND-LAB-29'
$z="$PWD/outputs/nd-lab29"
New-Item -ItemType Directory -Path "$z/tmp" | Out-Null
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
git show 426f90c:src/testence/fingerprints.py | Set-Content -Encoding utf8NoBOM "$z/base.py"
git rev-parse 426f90c:src/testence/fingerprints.py
git hash-object --path=src/testence/fingerprints.py "$z/base.py"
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

# Исходная реализация 426f90c, до правки.
@"
from pathlib import Path
from testence.fingerprints import FingerprintStore
path=Path("outputs/nd-lab29/baseline/fingerprints.json")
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
# Отдельный отрицательный запуск на исходном коде с первыми шестью тестами.
Invoke-SerialLab {
    uv run --no-sync pytest -q tests/test_fingerprint_shards.py -p no:cacheprovider --basetemp="$z/red" --tb=short *> "$z/red.log"
    Get-Content "$z/red.log" -Tail 10
    if($LASTEXITCODE){exit $LASTEXITCODE}
}
```

В итоговой рабочей копии выполнить подготовку, включая извлечение
`base.py`. Команды для итоговой версии приведены ниже. На промежуточных
версиях запускались те же `bench.py` с аргументами `thousand 1000 12`,
`empty 0 8`, `compact-empty 0 12` и `compact-thousand 1000 12`
(лог по имени набора). `green` повторял `red` после первой правки,
в `focused` до трёх новых случаев тот же список файлов, что
в `final-focused`.

```powershell
Invoke-SerialLab {
    uv run --no-sync python -B "$d/cost.py" "$z/cost" *> "$z/cost.log"
    Get-Content "$z/cost.log"
    if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
    uv run --no-sync pytest -q tests/test_fingerprint_shards.py tests/test_fingerprints.py tests/test_fingerprint_baselines.py tests/test_fingerprint_reuse.py tests/test_parallel_evidence.py -p no:cacheprovider --basetemp="$z/final-focused" --tb=short *> "$z/final-focused.log"
    Get-Content "$z/final-focused.log" -Tail 10
    if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
    uv run --no-sync python -B "$d/bench.py" "$z" final-empty 0 12 *> "$z/final-empty.log"
    Get-Content "$z/final-empty.log" -Tail 10
    if($LASTEXITCODE){exit $LASTEXITCODE}
    uv run --no-sync python -B "$d/bench.py" "$z" final-thousand 1000 12 *> "$z/final-thousand.log"
    Get-Content "$z/final-thousand.log" -Tail 10
    if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
    foreach($pair in '2-0','100-0','100-1','2-1'){
        $size,$reverse=$pair.Split('-')
        uv run --no-sync python -B "$d/live.py" "$z" $size $reverse *> "$z/live$pair.log"
        Get-Content "$z/live$pair.log" -Tail 6
        if($LASTEXITCODE){exit $LASTEXITCODE}
    }
}
Invoke-SerialLab {
    $env:LAB29_OUTPUT="$z"
    $env:PYTEST_DISABLE_PLUGIN_AUTOLOAD="1"
    foreach($n in 2,4){
        uv run --no-sync pytest -q -p xdist.plugin -p no:cacheprovider --noconftest -n $n --dist=each "$d/workers.py" --basetemp="$z/xd$n" --tb=short *> "$z/xd$n.log"
        Get-Content "$z/xd$n.log" -Tail 10
        if($LASTEXITCODE){exit $LASTEXITCODE}
        Get-Content "$z/workers$n/*.txt"
    }
}
@"
import json
from pathlib import Path
from statistics import median,quantiles
base=Path("outputs/nd-lab29")
for size in (2,100):
    pairs=[]
    for rev in (0,1):
        p=base/f"live{size}-{rev}"
        rows=[json.loads(line) for line in (p/"saves/cycles.jsonl").read_text().splitlines()]
        by_arm=[[r for r in rows if r["variant"]==i and r["fault"]=="ok" and r["i"]>=0] for i in (0,1)]
        assert len(rows)==48 and all(len(arm)==20 for arm in by_arm)
        pairs.extend(zip(*by_arm,strict=True))
        log=(base/f"live{size}-{rev}.log").read_text(encoding="utf-8").splitlines()
        for line in log:
            if line.startswith("store "): print(line)
    x,y=[[r[k]["cycle"] for r in pairs] for k in (0,1)]
    assert len(pairs)==40
    print(size,[[round(n,3) for n in (median(t),quantiles(t,n=20,method="inclusive")[-1],sum(t))] for t in (x,y)],100*(sum(y)/sum(x)-1),sum(b<a for a,b in zip(x,y,strict=True)))
for name in ("final-empty","final-thousand"):
    for row in (base/name/"pairs.jsonl").read_text().splitlines():
        p=json.loads(row)
        if p["moved"]:continue
        dirname=f'{p["i"]}-{p["workers"]}-0-'
        assert (base/name/(dirname+"old")/"fp.json").read_bytes()==(base/name/(dirname+"new")/"fp.json").read_bytes()
    print(name,"byte equality checked")
import json
from pathlib import Path
from collections import Counter
for size in (2,100):
    for rev in (0,1):
        p=Path("outputs/nd-lab29")/f"live{size}-{rev}"/"saves"
        cases={r["case"]:r["variant"] for line in (p/"cycles.jsonl").read_text().splitlines() if (r:=json.loads(line))["fault"]=="ok" and r["i"]>=0}
        slow=Counter()
        for line in (p/"source/run.jsonl").read_text(encoding="utf-8").splitlines():
            e=json.loads(line)
            if e["test"] in cases and e["kind"]=="step.end" and e["duration_ms"]>=300:
                slow[(e["step"],cases[e["test"]])]+=1
                if 4<=int(e["step"][1:])<=33: print(size,rev,e["test"],e["step"],e["duration_ms"])
        print(size,rev,slow)
import json
from pathlib import Path
from datetime import datetime
from itertools import groupby
for rev in (0,1):
    p=Path("outputs/nd-lab29")/f"live2-{rev}"/"saves"
    cases={r["case"]:r["variant"] for line in (p/"cycles.jsonl").read_text().splitlines() if (r:=json.loads(line))["fault"]=="ok" and r["i"]>=0}
    data=[json.loads(line) for line in (p/"source/run.jsonl").read_text(encoding="utf-8").splitlines()]
    for case,group in groupby(data,lambda e:e["test"]):
        if case not in cases:continue
        steps={(e["step"],e["kind"]):e for e in group if e["kind"] in ("step.start","step.end")}
        for (s,k),e in steps.items():
            if k!="step.end" or e["duration_ms"]<300:continue
            def timestamp(key,kind="step.start"):
                return datetime.fromisoformat(steps[key,kind]["ts"])
            print(rev,case,s,cases[case],e["duration_ms"],timestamp(s).isoformat(),
                  [round((timestamp(s)-timestamp(t)).total_seconds()*1000) for t in ("s1","s2","s4")])
"@ | uv run --no-sync python -
```

Для обычной регрессии новая оболочка с обычной автозагрузкой
плагинов и исходным `NO_PROXY`. Задать в ней прежние `$z`,
`TEMP`, `TMP`, `TESTENCE_DEBUG_PORT`, `PYTHONUTF8` и `Invoke-SerialLab`.
Не использовать уже занятый `--basetemp`.

```powershell
$dirs='src','tests','bench','scripts','examples','docs/audits/2026-12-27/ND-LAB-29'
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
    uv run --no-sync pytest -q tests/test_documentation.py -p no:cacheprovider --basetemp=outputs/nd-lab29/tmp/docs --tb=short *> outputs/nd-lab29/docs.log
}
```

## Регрессия на 20b569a

Все 14 тестов документации прошли за 0,58 с (`docs.log`).

- `full.log`, `runs/r-20261226-222249-ee631d/run.jsonl`. Прошли
  3 094 теста, четыре прежних пропуска, 1 653,76 с. Одно прежнее
  предупреждение `pytest_plugin.py:768` в проверке синтетического
  параметра `test_pytest_id_escapes_are_a_known_form`.
- `examples.log`, `runs/r-20261226-225025-319bc7/run.jsonl`.
  Прошли пять примеров, прежний пропуск `test_pack_assembly_demo`,
  11,31 с.
- Сохранены все 3 088 исходов предыдущего основного запуска и шесть
  исходов примеров. Добавлены только девять успешных проверок
  `test_fingerprint_shards.py` и одна `test_fingerprint_reuse.py`.
  Непредусмотренных падений нет.

```powershell
@"
from collections import Counter
import json
from pathlib import Path
def outcomes(run):
    with (Path("runs")/run/"run.jsonl").open(encoding="utf-8") as file:
        return Counter((e["test"], e["status"]) for line in file if (e:=json.loads(line))["kind"]=="test.end")
for a,b,n in [("r-20261226-214121-d9b94d","r-20261226-222249-ee631d",10),("r-20261226-220840-9c1f5b","r-20261226-225025-319bc7",0)]:
    old,new=map(outcomes,(a,b))
    print(a,b,old.total(),new.total(),Counter((case.split("::")[0],status) for case,status in (new-old).elements()))
    assert not old-new and (new-old).total()==n
    print("skips", [test for test,status in new if status=="skipped"])
    for case,status in (new-old).elements():
        assert case.startswith(("tests/test_fingerprint_shards.py::","tests/test_fingerprint_reuse.py::")) and status=="passed"
"@ | uv run --no-sync python -
```

## Следующая гипотеза

Среди 5 600 измеренных шагов только четыре предварительных просмотра
дольше 300 мс. Все четыре были на старой версии хранилища и на короткой
форме. Время от начала `s2` до начала шага по `ts`, точность 1 мс.
Таймер начинается перед вводом, не в обработчике события на странице.

| Серия и случай | Шаг | От `s2`, мс | Длительность, мс |
|---|---|---:|---:|
| live2-0, ok-1-4-0 | s32 | 422 | 401,9 |
| live2-1, ok-0-1-1 | s29 | 349 | 463,8 |
| live2-1, ok-0-4-1 | s32 | 348 | 474,0 |
| live2-1, ok-0-9-1 | s29 | 345 | 513,2 |

В `live2-1` у `ok-0-0-0` также был клик за 448,6 мс через
371 мс после старта ввода. Проверить, связаны ли паузы со временем
от ввода или перехода, а не с номером обращения. Изменять задержку
начала серии только в измерительном сценарии. Сохранить все 30
наблюдений, ввод, клик, отправку и независимое чтение. В отдельной
серии с большим числом проверок добавить новые привязки, не сокращая
контрольную последовательность. Разделить время транспорта и страницы
по [ND-LAB-25](../../2026-12-26/ND-LAB-25/README.md).
Контроль в новом каталоге с блокировкой из раздела воспроизведения

```powershell
$z="$PWD/outputs/nd-lab30"
New-Item -ItemType Directory -Path "$z/tmp" | Out-Null
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$env:TESTENCE_DEBUG_PORT='0'
$env:NO_PROXY='127.0.0.1,localhost'
git show 87ff79b:src/testence/evidence/sanitize.py | Set-Content -Encoding utf8NoBOM "$z/old_sanitize.py"
Invoke-SerialLab {
    uv run --no-sync python -B docs/audits/2026-12-26/ND-LAB-25/beats.py "$z" beat2Wire 2 *> "$z/beat2Wire.log"
}
```
