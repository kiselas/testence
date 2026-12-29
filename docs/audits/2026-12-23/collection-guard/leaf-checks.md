# S8-408. Действие внутри проверки UI

27 декабря 2026 года. Testence `codex/outcome-scopes` от
`a022e920ce369c9be6df2aa5f83f4c5485b9a880`, Windows 11, CPython 3.13.11.
Те же [136 сохранённых синтетических прогонов](assertion-fields.md).
NextDish `135437be8b459b826ef19cc776fbc177b5686580` на Testence
`72b8e5f`, Playwright 1.62.0, один воркер Chromium Headless Shell.
CI/CD, приложение и условия приёмки без изменений. Запуска pytest,
новых браузерных прогонов и публикации нет.

## Изменение

Раньше пара step.start и step.end внутри одиночной проверки могла
исчезнуть со стека до закрытия родителя. Оставалось одно прямое
наблюдение, и даже клик внутри проверки не мешал принять его за результат.
[При оценке](../../../../src/testence/assurance.py) теперь сравниваются
позиции начала проверяемого и последнего начатого шагов. Повторный step ID
не скрывает вложенность. При активной схеме нужен целочисленный children=0.
Для одиночных проверок без схемы счётчик может отсутствовать.
Внешние шаги сценария и соседние клики разрешены. Сохранена диагностика
записи API, даже если она пришлась на дочерний шаг без утверждений.
Изменение задокументировано [на русском](../../../ru/evidence-schema.md)
и [на английском](../../../en/evidence-schema.md).

После извлечения шага без собственных утверждений из стека заканчиваем его
обработку. Порядок шагов и счётчик запросов сохраняются. По шести журналам
NextDish таких шагов 9 432 из 14 700, на двух прогонах по 1 000 тестов
с четырьмя воркерами 6 000 из 8 000. Из 3 882 привязанных проверок NextDish
2 784 имели родителя. Дочерних шагов и нарушений children у них не было,
как и у 2 000 проверок текста в больших прогонах.

## Что удалось проверить на сохранённых данных

На 136 архивах совпали словари оценок 3 282 попыток с S8-407, включая
причины и число подтверждённых утверждений. У всех 8 382 утверждений
совпали результаты проверки полей. Среди шагов этих попыток не обнаружено
повторных ID, незакрытых шагов и несовпадающих концов. Шесть журналов
NextDish дали 120 verified и 24 violated. В последнем
`s8295-chad-pairedcss` сохранены CORE-455 s131, CORE-463 s45, CORE-458 s82
и CORE-464 s142. Последний большой архив `r-20261225-202943-b3043e`.

В отдельном чтении менялись валидатор полей в reader и функция оценки
в reconcile. Остальной код отчёта одинаков. Измерение от чтения до
`timing.load(include_workload=True)`, текстового представления и кодирования
JSON, без вывода на диск. Один проход с чередованием версий, сумма мс
по группе. В каждой ячейке прошедшее время и время процессора.

| Архивы | S8-406 | S8-407 | S8-408 |
|---|---:|---:|---:|
| NextDish y…ad | 2361,56 / 2312,50 | 2400,37 / 2312,50 | 2347,70 / 2343,75 |
| scale306 full и shell | 3846,22 / 3625,00 | 3690,69 / 3671,88 | 3409,33 / 3328,12 |

Хеши JSON и текстового отчёта совпали для всех трёх вариантов по каждому
из восьми прогонов. SHA-256 по последовательности хешей для NextDish
`b074dae64d70f7d85c134d0c53d27f17a219359fe4500185229a0723f6cdcb8e`,
для scale306 `c06340bba671074f92e7b5845d35b4d2515eba916e985d213c48364799a14541`.
На отдельных архивах порядок по скорости менялся. Вложенная оценка
попыток на scale306 отдельно заняла 142,13 и 141,13 мс для последних
двух версий. Приписывать ей разницу во времени всего отчёта нельзя.
Следом разделить чтение и построение workload на обеих группах.

## Осталось воспроизвести на изменённых данных

[37 новых случаев](../../../../tests/test_ui_observations.py) проверяют
повтор ID, шесть вариантов одиночных проверок, клики до и после наблюдения,
статусы, пустые дочерние шаги, запись API и изоляцию воркеров.
[Ещё два](../../../../tests/test_ui_policy.py) используют журнал браузерного
теста сохранения. Вставить клик непосредственно перед или после наблюдения
внутри a.visible. Ожидается unverified, отдельная причина по a.visible и
сохранение a.stored как единственного результата из двух. Числа получены
по AST. Проверить отдельно разрывы границ шагов, в том числе закрытие
родителя вместо текущего шага. Этот набор не подтверждает корректность
повреждённых журналов до запуска. Вызовы вне записи DSL остаются за
пределами проверки.

## Выполнено из рабочей копии

Ruff прошёл на 504 файлах, mypy на 154 файлах src и scripts и отдельно на
трёх изменённых модулях. Уточнён тип records браузерного стенда. Расширенный
срез из 42 модулей вернул статус 1, 127 замечаний в 21 файле вместо 128 в
22. Сводка в `$z/review408.txt`.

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
from testence.metrics import read_raw_run
from testence.assurance import UI_CHECKS
for label,folders in [
  ('nextdish',[suite/'runs'/f's8295-ch{tag}-pairedcss' for tag in "y z aa ab ac ad".split()]),
  ('scale',[next((z/'scale306'/name/'runs').iterdir()) for name in ('0-full','0-shell')])]:
    c,types=collections.Counter(),collections.Counter()
    for folder in folders:
        stacks=collections.defaultdict(list)
        for e in read_raw_run(folder):
            k=e['kind']
            if k not in ('step.start','step.end','assertion'):continue
            stack=stacks[e['worker'],e.get('proof_id'),e.get('test')]
            if k=='step.start':
                if stack:stack[-1][1]+=1
                stack.append([e['step'],0,0])
            elif k=='assertion':
                if stack:stack[-1][2]+=1
            else:
                step,n,a=stack.pop()
                if step!=e['step']:raise ValueError(k)
                c['steps']+=1
                if not a:c['no-direct-assertion']+=1
                m=e.get('operation',{}).get('method')
                if m in UI_CHECKS or m=='expect_together':
                    types[m]+=1
                    c['bound']+=1
                    c['nested']+=int(n>0)
                    c['wrapper']+=int(len(stack)>0)
                    c['bad-children']+=int(type(e.get('children')) is not int or e['children']!=0)
        if any(stacks.values()):raise ValueError('open')
    print(label,c,types)
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import hashlib,subprocess,types,time
sys.path.insert(0,str(Path("src").resolve()))
from testence import assurance,timing
from testence.evidence import reader,reconcile
def at(rev):
    mod=types.ModuleType("testence.a"+rev)
    data=subprocess.check_output(["git","show",rev+":src/testence/assurance.py"])
    exec(compile(data,"assurance-"+rev+".py","exec"),mod.__dict__)
    return mod
versions=[at('7358135'),at('a022e92'),assurance]
def read(folder,mod):
    reader.assertion_errors=mod.assertion_errors
    reconcile.evaluate_attempt=mod.evaluate_attempt
    t=time.perf_counter_ns()
    cpu=time.process_time_ns()
    report=timing.load(folder,include_workload=True)
    view=timing.render(report)
    encoded=json.dumps(report,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode()
    elapsed=(time.perf_counter_ns()-t)/1e6
    proc=(time.process_time_ns()-cpu)/1e6
    return hashlib.sha256(encoded+b'\n'+view.encode()).digest(),elapsed,proc
try:
    for label,folders in [
      ('nextdish',[suite/'runs'/f's8295-ch{tag}-pairedcss' for tag in "y z aa ab ac ad".split()]),
      ('scale',[next((z/'scale306'/name/'runs').iterdir()) for name in ('0-full','0-shell')])]:
        total=[0.0]*3
        cpu=[0.0]*3
        h=hashlib.sha256()
        for i,folder in enumerate(folders):
            hashes=set()
            order=[(i+j)%3 for j in range(3)] if label=='nextdish' else ([0,1,2] if not i else [2,1,0])
            ms=[0]*3
            for j in order:
                digest,elapsed,proc=read(folder,versions[j])
                hashes.add(digest)
                total[j]+=elapsed
                ms[j]=round(elapsed,2)
                cpu[j]+=proc
            if len(hashes)!=1:raise ValueError((label,i,"report changed"))
            h.update(digest)
            print(folder.name,ms,flush=True)
        print(label,[round(v,2) for v in total],[round(v,2) for v in cpu],h.hexdigest(),flush=True)
finally:
    reader.assertion_errors=assurance.assertion_errors
    reconcile.evaluate_attempt=assurance.evaluate_attempt
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import subprocess,types,time
from collections import Counter
sys.path.insert(0,str(Path("src").resolve()))
from testence import assurance
from testence.evidence.reconcile import reconcile_events
from testence.metrics import read_raw_run
old=types.ModuleType("testence.previous")
source=subprocess.check_output(["git","show","a022e92:src/testence/assurance.py"])
exec(compile(source,"assurance-a022e92.py","exec"),old.__dict__)
before,after=old.evaluate_attempt,assurance.evaluate_attempt
def compare(events,end):
    versions=(before,after) if c['attempts']%2==0 else (after,before)
    opening=[]
    started=set()
    for e in events:
        s=e.get('step')
        if e['kind']=='step.start':
            if s in started:c['reused']+=1
            if s in opening:c['nested_id']+=1
            opening.append(s)
            started.add(s)
        if e['kind']=='step.end' and (not opening or opening.pop()!=s):
            c['orphan_or_crossed']+=1
    if opening:c['unclosed']+=1
    results=[]
    for fn in versions:
        t=time.perf_counter_ns()
        value=fn(events,end)
        ns[fn]+=time.perf_counter_ns()-t
        results.append(value)
    c['attempts']+=1
    c['changed']+=results[0]!=results[1]
    c[results[0]['assurance']]+=1
    c['required']+=results[0]['required_assertions']
    c['observed']+=results[0]['observed_required_assertions']
    return results[0]
replay=types.FunctionType(reconcile_events.__code__,dict(reconcile_events.__globals__,evaluate_attempt=compare))
def mock_runs(pattern):
    for f in sorted(z.glob('pytest-full*/'+pattern+'/*/runs/*/run.jsonl')):
        if any(s.endswith('current') for s in f.parts):continue
        if 'pytest-full155'<=f.parents[4].name<='pytest-full365':
            yield f.parent
base=z/'pytest-full365'/'test_reports_change_for_matchi0'
for label,folders in [
  ('nextdish',[suite/'runs'/f's8295-ch{tag}-pairedcss' for tag in "y z aa ab ac ad".split()]),
  ('scale',[next((z/'scale306'/name/'runs').iterdir()) for name in ('0-full','0-shell')]),
  ('aligned',[base/'first',base/'second']),
  ('mock',mock_runs('test_mocking_in_a_real*')),
  ('native',mock_runs('test_native_mocking_in_a_real*'))]:
    c,ns=Counter(),Counter()
    for folder in folders:
        events=read_raw_run(folder)
        c['runs']+=1
        for e in events:
            if e['kind']=='ledger.damage':c['damage']+=1
            if e['kind']=='assertion':
                c['checks']+=1
                c['fields_changed']+=old.assertion_errors(e)!=assurance.assertion_errors(e)
        replay(events)
    print(label,dict(c),[round(ns[fn]/1e6,2) for fn in (before,after)])
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@('src/testence/assurance.py','tests/test_ui_observations.py','tests/test_ui_policy.py')
& .venv/Scripts/ruff.exe format --no-cache @files
if($LASTEXITCODE){throw 'format'}
& .venv/Scripts/ruff.exe check --no-cache @files
if($LASTEXITCODE){throw 'ruff'}
git diff --check
if($LASTEXITCODE){throw 'diff'}
& .venv/Scripts/ruff.exe format --check --no-cache src tests bench scripts examples
if($LASTEXITCODE){throw 'format all'}
& .venv/Scripts/ruff.exe check --no-cache src tests bench scripts examples
if($LASTEXITCODE){throw 'lint all'}
& .venv/Scripts/mypy.exe --cache-dir "$z/mypy381-fc898120cdaf4547a9f8fc8e71d0fa15" src scripts
if($LASTEXITCODE){throw 'mypy'}
git diff --check
if($LASTEXITCODE){throw 'diff'}
& .venv/Scripts/mypy.exe --cache-dir "$z/mypy381-fc898120cdaf4547a9f8fc8e71d0fa15" --follow-imports=silent --check-untyped-defs @files
if($LASTEXITCODE){throw 'mypy changed'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast,math,subprocess
for f in ['tests/test_ui_observations.py','tests/test_ui_policy.py']:
    old=ast.parse(subprocess.check_output(['git','show','a022e92:'+f]))
    known={n.name for n in old.body if isinstance(n,ast.FunctionDef)}
    tree=ast.parse(Path(f).read_text(encoding="utf-8"),feature_version=(3,10))
    sizes={a.targets[0].id:len(a.value.elts) for a in tree.body if isinstance(a,ast.Assign) and isinstance(a.value,ast.Tuple) and isinstance(a.targets[0],ast.Name)}
    cases=[math.prod(sizes[d.args[1].id] if isinstance(d.args[1],ast.Name) else len(d.args[1].elts) for d in n.decorator_list if isinstance(d,ast.Call) and getattr(d.func,"attr","")=="parametrize") for n in tree.body if isinstance(n,ast.FunctionDef) and n.name.startswith("test_") and n.name not in known]
    print(f,cases,sum(cases))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$changed = @(git diff --name-only 5b0ff28 b80b844 -- "tests/*.py")
$report="$z/review408.txt"
$changed.Count
& .venv/Scripts/mypy.exe --cache-dir "$z/mypy381-fc898120cdaf4547a9f8fc8e71d0fa15" --follow-imports=silent --check-untyped-defs --no-error-summary --no-pretty --show-error-codes @changed | Set-Content -Encoding utf8 -LiteralPath $report
$messages=Get-Content $report |Where-Object {$_ -match 'error:'}
$messages.Count
$messages |Group-Object {($_ -split '\[')[-1]} |Sort-Object Count -Descending | Select-Object -First 16 Count,Name
$messages |Where-Object {$_ -match 'call-arg|name-defined|import-not-found|used-before-def|overload|syntax|unbound|return-value|has-type|func-returns-value'}|Select-Object -First 21
if($LASTEXITCODE -ne 1){throw "unexpected mypy exit $LASTEXITCODE"}
($messages |Group-Object {($_ -split ':')[0]}).Count
```

## Последовательный запуск на разрешённом устройстве

Сохранить controls.log и regression.log в новом каталоге s408 и указать
первое расхождение, если оно есть. [Предыдущий полный прогон](../playwright-diagnostics/reader-schedule.md)
относится к другой версии.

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
$files=@('tests/test_ui_observations.py','tests/test_ui_policy.py')
$out="$z/s408-$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    & $tv -B -m pytest -q --testence-headless @files --basetemp="$out/controls" --tb=short *> "$out/controls.log"
    if($LASTEXITCODE){throw 'controls'}
    & $tv -B -m pytest -q --testence-headless tests/test_assurance.py tests/test_assurance_inventory.py tests/test_ui_assertions.py tests/test_assurance_scope.py tests/test_ui_action_windows.py tests/test_ui_attempt_writes.py tests/test_ui_contexts.py tests/test_ui_together.py tests/test_evidence.py tests/test_run_projection.py tests/test_documentation.py tests/test_release_corpus.py --basetemp="$out/regression" --tb=short *> "$out/regression.log"
    if($LASTEXITCODE){throw 'regression'}
} finally {
    $lock.Dispose()
}
```
