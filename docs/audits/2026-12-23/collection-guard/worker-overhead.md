# S8-377. Время вне фаз pytest и завершение воркеров

27 декабря 2026 года, Windows, CPython 3.13.11. Ветка Testence
`codex/outcome-scopes`, база `dedd981`. Архивы NextDish из рабочей копии
`135437be`. Продукт, планы, утверждения UI, CI/CD и релиз без изменений.

## Где ошибка

В отчёте `testence timing --aggregate` сверялись общие количества фаз.
Когда обе записи setup попали в первую попытку, а во второй нет ни одной,
из двух секунд всё ещё можно было вычесть 1 950 мс и получить 50 мс
накладных расходов. Такое число не подтверждено. Похожая проблема возникает,
когда одна попытка длится 1 000 мс, её фазы заняли 1 001 мс, а суммарное время
двух попыток по-прежнему больше суммы всех фаз.

В [агрегате](../../../../src/testence/timing_aggregate.py) проверка использует
уже открытые границы попытки каждого воркера. Сравниваются имя, путь,
координаты проекта, запуска, кейса, варианта, попытки и подтверждения после
согласования событий. Дубликат, искусственная фаза или противоречие
отключают разбиение по порядку у затронутого воркера и общую оценку
`attempt_overhead_ms`. У каждой фазы и самой попытки точность 0,1 мс,
допуск на сумму округлений 0,2 мс. Пропущенная фаза без дубля по-прежнему
имеет ноль наблюдений, доступные замеры сохраняются. Общая оценка также
требует успешного сопоставления границ в `attempt_timing`, в том числе
отсутствия повторного proof_id. Суммы записанных длительностей остаются
доступны для диагностики.

Только последняя реальная отметка завершения на активном воркере нужна
для `finished_before_last_ms`. При её потере вся разница недоступна.
Предыдущая отметка не подставляется. В двух журналах по 27 047 событий
можно ограничить определение воркера в первом проходе десятью границами
и разбор дат в агрегате четырьмя вместо тысячи. Медиана и p95 используют
одну отсортированную копию. Децили сохраняют порядок исполнения.
Это сокращение операций в отчёте. Изменение его времени ещё не измерено.

## Пересчёт исходных журналов

Выполнен отдельно от Testence по локальным JSONL. Проверены 2 144 попытки,
6 432 фазы и привязка всех фаз к началу попытки. Расхождений в полях нет.
Время дано в мс. Вне фаз считается как сумма длительностей попыток минус
setup, call и teardown. В последнем столбце прямой замер failure_capture
для четырёх падений в каждом журнале. Его не нужно добавлять к остатку.

| Архив | Попытки | Вне фаз | При успехе | При падении | Сбор материалов |
|---|---:|---:|---:|---:|---:|
| r-20261225-202752-a55b62 | 1000 | 4247,8 | 3611,4 | 636,4 | 180,9 |
| r-20261225-202943-b3043e | 1000 | 3581,7 | 3141,1 | 440,6 | 160,2 |
| s8295-chy-pairedcss | 24 | 1400,9 | 114,6 | 1286,3 | 1045,3 |
| s8295-chz-pairedcss | 24 | 1222,3 | 117,6 | 1104,7 | 933,1 |
| s8295-chaa-pairedcss | 24 | 1106,8 | 100,9 | 1005,9 | 821,8 |
| s8295-chab-pairedcss | 24 | 1188,1 | 104,6 | 1083,5 | 900,0 |
| s8295-chac-pairedcss | 24 | 1222,9 | 96,9 | 1126,0 | 930,3 |
| s8295-chad-pairedcss | 24 | 1202,8 | 97,0 | 1105,8 | 912,2 |

В шести сериях NextDish это 5 542,7 мс из 7 343,8 мс (75,5%).
В первом и втором синтетических прогонах на четырёх воркерах доли
4,3% и 4,5%. Состав тестов и частота сбоев различаются. Это доли
суммарного времени вне фаз. Экстраполяции на шестичасовой прогон нет.
Последний архив NextDish сохраняет четыре известных несовпадения
[из S8-376](ui-observation.md) на CORE-455 s131, CORE-463 s45, CORE-458 s82
и CORE-464 s142. Повторного запуска приложения не было.

Команды в рабочей копии Testence для пересчёта и статических проверок

```powershell
$ErrorActionPreference='Stop'
$fw='D:/Projects/testence-s873'
$z="$fw/outputs/s8155-20261221"
$tv="$fw/.venv/Scripts/python.exe"
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-23/collection-guard'
$nd="D:/Projects/ai_rest_gid_nd058"
$suite="$nd/tests_e2e/testence"
$p='docs/audits/2026-12-23/playwright-diagnostics'
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
from collections import Counter
for root in [next((z/'scale306'/k/'runs').iterdir()) for k in ('0-full','0-shell')] + [suite/'runs'/('s8295-ch'+s+'-pairedcss') for s in ('y','z','aa','ab','ac','ad')]:
    tally=Counter(); costs=Counter(); caps=Counter(); types=Counter(); active={}; n=0; mismatches=0; workers=set(); ends=0
    fields='test nodeid project_id run_id run case_id variant_id attempt_id proof_id'.split()
    for path in sorted(root.glob('run*.jsonl')):
        for e in map(json.loads,path.open(encoding='utf-8')):
            k=e['kind']; n+=1
            if k in ('run.start','run.end'): ends+=1
            if k not in ('test.start','test.phase','test.end'): continue
            w=e.get('worker'); workers.add(w)
            coords=tuple(e.get(f) for f in fields)
            if k=='test.start': active[w]=(coords,{})
            before, phases=active[w]
            if coords!=before or not all(isinstance(v,str) for v in coords): mismatches+=1
            if k=='test.phase':
                if e['phase'] in phases: mismatches+=1
                phases[e['phase']]=e['duration_ms']
            if k=='test.end':
                active.pop(w)
                if set(phases)!={'setup','call','teardown'}: mismatches+=1
                extra=e['duration_ms']-sum(phases.values())
                key=e['status']
                tally[key]+=1; costs[key]+=extra
                cap=e.get('failure_capture',{})
                caps[key]+=cap.get('duration_ms',0)
                types[cap.get('status')]+=1
    print(root.name,n,ends,len(workers),mismatches,dict(tally),dict(types),[round(x,1) for x in (sum(costs.values()),costs['passed'],costs['failed'],caps['failed'])])
'@ | & $tv - $suite $z $p
$files=@('src/testence/timing_aggregate.py','tests/test_timing_aggregate.py')
& .venv/Scripts/ruff.exe format --no-cache @files
& .venv/Scripts/ruff.exe check --no-cache @files
& .venv/Scripts/ruff.exe format --check --no-cache @files
git diff --check
Get-Date -Format o
```

## Ближайшая проверка

[Регрессии](../../../../tests/test_timing_aggregate.py) добавляют 19 случаев
и контроль числа разборов дат на 1 000 попыток. Ожидается совпадение всех
полей и типов на исходных данных. Проверить и стоимость чтения, и агрегацию
в памяти. Сравнение использует [парный замер](attempt_projection.py)
со сменой порядка и проверкой каждого результата за пределами таймера.
Актуальная и прежняя версии агрегата используют один и тот же reader.
Не принимать сокращение числа операций за доказательство ускорения.
При замедлении отделить расходы сверки идентификаторов от сортировки
и обработки дат. Сверку границ сохранить.

Выполнить после первого блока в разрешённой среде. На основном ноутбуке
фоновые прогоны исключены. Ни pytest, ни сравнение версий не выполнялись.
Новые артефакты должны попасть в отдельный каталог `$out`.

```powershell
$out="$z/s377-$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $tests=@(Get-ChildItem -File tests/test*timing*.py | ForEach-Object { $_.FullName })
    if(-not $tests.Count){throw 'missing timing suite'}
    & $tv -m pytest -q @tests --basetemp="$out/timing" --tb=short *> "$out/timing.log"
    if($LASTEXITCODE){throw 'timing regression'}
    @'
from pathlib import Path
from functools import partial
import sys
sys.path.insert(0,sys.argv[1])
from attempt_projection import prior, compare, measure
from testence import timing_aggregate as new
from testence.evidence import read_run_ledgers
if not __debug__: raise RuntimeError('Assertions required')
old=prior('timing_aggregate','dedd9816c3d37f27aff0f179ab5382f2890a8354')
series,archive=map(Path,sys.argv[2:])
for root,n,w,expected in [
    (series/'0-full/runs/r-20261225-202752-a55b62',1000,4,4247.8),
    (series/'0-shell/runs/r-20261225-202943-b3043e',1000,4,3581.7),
    *[(archive/f's8295-ch{suffix}-pairedcss',24,1,ms)
      for suffix,ms in zip(('y','z','aa','ab','ac','ad'),
                           (1400.9,1222.3,1106.8,1188.1,1222.9,1202.8),strict=True)]
]:
    rows=read_run_ledgers(root)
    assert len(rows)==(27047 if n==1000 else 7149)
    print(root.name,len(rows),flush=True)
    reference=old.aggregate(rows)
    assert reference['attempts']==n and len(reference['workers'])==w
    assert not reference['issues'] and reference['attempt_overhead_ms']==expected
    def check(result):
        compare(reference,result,'timing')
    check(new.aggregate(rows))
    print('all aggregate fields match',flush=True)
    if n==1000 or expected==1202.8:
        measure('aggregate',[partial(m.aggregate,rows) for m in (old,new)],10,check)
        measure('include_reader',[partial(m.load_aggregate,root) for m in (old,new)],8,check)
'@ | & $tv -B -u - $d "$z/scale306" "$suite/runs" *> "$out/timing-ab.log"
    if($LASTEXITCODE){throw 'aggregate parity'}
} finally {
    $lock.Dispose()
}
```

Далее выполнить [проверки CONTRIBUTING](../../../../CONTRIBUTING.md).
Последняя полная регрессия до правок описана в
[S8-365](../playwright-diagnostics/reader-schedule.md). Следующая гипотеза
для NextDish — разделить время сохранения контекста, снимка, истории и
подсказки локатора, проверить полноту каждого пакета при тех же четырёх
падениях. Для почти зелёной тысячи сначала исследовать 3,14–3,61 с
вне фаз успешных попыток, включая затраты на запись событий.
