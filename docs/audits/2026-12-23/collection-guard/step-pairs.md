# S8-409. Границы шагов и сравнение нагрузки

27 декабря 2026 года, Testence `codex/outcome-scopes` от
`c81e923e22945df60790c1b32201b4ab1ac9d4c2`, Windows 11, CPython 3.13.11.
[Сохранённые синтетические журналы](leaf-checks.md), включая NextDish
`135437be8b459b826ef19cc776fbc177b5686580`, Testence `72b8e5f`,
Playwright 1.62.0, один воркер Chromium Headless Shell. Нового запуска
браузера, pytest, изменений приложения, CI/CD и публикации нет.

## Изменение

[Сравнение времени](../../../../src/testence/timing_workload.py) раньше
искало начало завершённого шага по варианту и ID. Последовательность
«открыть A, открыть B, закрыть A, закрыть B» проходила эту проверку.
Теперь у каждого воркера свой стек открытых шагов с проверкой принадлежности
активной попытке. Открытый ID не может повториться. Запрос API внутри
попытки должен принадлежать ей. Служебные вызовы без теста вне попыток
не участвуют в сравнении. Некорректная запись даёт invalid_operations.

Частое извлечение полей заменено прямым чтением и itemgetter для полных
записей. Для неполных сохраняется различие между пропущенным полем и null.
Старые одиночные архивы aligned не содержат proof_id с обеих сторон.
Дополнительная подпись nesting учитывает номер операции и ненулевую
глубину по стеку в пределах варианта. Два одинаковых порядка завершения
могут различаться положением вызова API или вложенного шага. Если подпись
отсутствует, сравнение не показывает процент. Требуется перечитать оба
журнала. См. [справку](../../../ru/reference.md) и [английскую версию](../../../en/reference.md).

[Оценка доказательств](../../../../src/testence/assurance.py) отклоняет
UI-наблюдения попытки с незакрытым родителем, пересечением, лишним концом
или повтором открытого ID. Граница установлена для всей попытки, поскольку
при нарушении порядка нельзя доверять положению уже закрытого наблюдения.
Независимые результаты API сохраняют собственную оценку. Правила описаны
[на русском](../../../ru/evidence-schema.md) и [на английском](../../../en/evidence-schema.md).

## Результаты чтения

В последнем проходе для каждой группы суммировалось время в мс. Чтение
включает нормализацию и проверку файлов. Согласование использует новую
оценку. Две версии describe получают общие исходные и согласованные события.
Порядок версий меняется через архив. Проверка равенства оценок в отдельном
вызове не входит в эти интервалы.

| Группа | Архивов | Попыток | Чтение | Согласование | Сводка до | Сводка после |
|---|---:|---:|---:|---:|---:|---:|
| NextDish y…ad | 6 | 144 | 1834,236 | 452,121 | 342,588 | 309,374 |
| scale306 full и shell, 4 воркера | 2 | 2000 | 1999,262 | 555,793 | 285,283 | 244,313 |
| aligned | 2 | 4 | 27,143 | 66,328 | 0,726 | 0,710 |
| mock | 63 | 252 | 427,384 | 62,517 | 69,617 | 68,261 |
| native | 63 | 882 | 1295,046 | 214,397 | 248,117 | 236,990 |

Все прежние поля 136 сводок и 3 282 оценки совпали. В каждой группе
одна подпись nesting. Нет ledger.damage и invalid_operations. Последние
архивы `r-20261225-202943-b3043e` и `s8295-chad-pairedcss`. В последнем
NextDish сохранены нарушения CORE-455 s131, CORE-463 s45, CORE-458 s82 и
CORE-464 s142. Уменьшение времени describe на 9,7% и 14,4% в первых двух
группах относится к одному проходу. До добавления nesting на тех же данных
получалось 14,6% и 10,5%, а на mock было на 2 мс медленнее. По этим
замерам нельзя оценить выигрыш за весь прогон. Далее измерить компоненты
чтения и валидации файлов.

## Статическая проверка и команды

По AST добавлено [40 проверок сравнения](../../../../tests/test_timing_workload.py)
и [12 проверок доказательств](../../../../tests/test_assurance_scope.py).
Ruff прошёл на 504 файлах. После уточнения типов polling и двух тестовых
словарей mypy прошёл на 154 файлах src и scripts и отдельно на четырёх
изменённых модулях. Дополнительная выборка из 42 модулей даёт статус 1,
127 замечаний в 21 файле, как ранее. Сводка в `$z/review409.txt`.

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
from testence.evidence.reconcile import reconcile_events
from collections import Counter
import time
base=z/'pytest-full365'/'test_reports_change_for_matchi0'
for label,folders in [
  ('nextdish',[suite/'runs'/f's8295-ch{tag}-pairedcss' for tag in "y z aa ab ac ad".split()]),
  ('scale',[next((z/'scale306'/name/'runs').iterdir()) for name in ('0-full','0-shell')]),
  ('aligned',[base/'first',base/'second'])]:
    stats=Counter()
    for folder in folders:
        active={}
        for e in reconcile_events(read_raw_run(folder)):
            worker=e.get('worker')
            kind=e['kind']
            if kind=='test.start':active[worker]=e
            if kind=='test.end':active.pop(worker,None)
            if kind not in ('step.start','step.end','api.request','oracle','test.waits','assertion'):continue
            stats[kind]+=1
            if worker not in active:stats['outside',kind]+=1
            else:
                start=active[worker]
                for key in ('project_id','case_id','variant_id','attempt_id','proof_id','nodeid','test'):
                    if key not in e:stats['missing',key,kind]+=1
                    if start.get(key)!=e.get(key):stats['diff',key,kind]+=1
                    elif not isinstance(e.get(key,''),str):stats['bad',key,kind]+=1
    print(label,dict(stats))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import types,subprocess,time
from collections import Counter
sys.path.insert(0,str(Path("src").resolve()))
from testence import assurance,timing_workload
from testence.evidence.reconcile import reconcile_events
from testence.metrics import read_raw_run
def old(name):
    mod=types.ModuleType("testence.previous_"+name)
    data=subprocess.check_output(["git","show","c81e923:src/testence/"+name+".py"])
    exec(compile(data,name+".py","exec"),mod.__dict__)
    return mod
baseline=old("assurance")
reports=[old('timing_workload').describe,timing_workload.describe]
def review(events,end):
    previous=baseline.evaluate_attempt(events,end)
    current=assurance.evaluate_attempt(events,end)
    stats['attempts']+=1
    stats['assurance_delta']+=previous!=current
    return current
reviewed=types.FunctionType(reconcile_events.__code__,dict(reconcile_events.__globals__,evaluate_attempt=review))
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
    stats=Counter()
    nesting=set()
    for i,folder in enumerate(folders):
        t=time.perf_counter_ns()
        raw=read_raw_run(folder)
        stats['read']+=time.perf_counter_ns()-t
        stats['folders']+=1
        stats['damage']+=sum(e.get('kind')=='ledger.damage' for e in raw)
        t=time.perf_counter_ns()
        events=reconcile_events(raw)
        stats['reconcile']+=time.perf_counter_ns()-t
        pair=[None,None]
        for j in (i%2,1-i%2):
            t=time.perf_counter_ns()
            pair[j]=reports[j](raw,events)
            stats[['before','after'][j]]+=time.perf_counter_ns()-t
        nesting.add(pair[1].pop('nesting'))
        if pair[0]!=pair[1]:
            stats['workload_delta']+=1
            if stats['workload_delta']==1:
                print(label,'changed keys',[k for k in pair[0] if pair[0][k]!=pair[1][k]],pair[0]['issues'],pair[1]['issues'])
        stats['invalid_operations']+=int("invalid_operations" in pair[1]['issues'])
        reviewed(raw)
    for k in ('read','reconcile','before','after'):
        stats[k]=round(stats[k]/1e6,3)
    print(label,dict(stats),'nesting signatures',len(nesting),flush=True)
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@('src/testence/assurance.py','src/testence/timing_workload.py','tests/test_assurance_scope.py','tests/test_timing_workload.py')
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
for f in ['tests/test_timing_workload.py','tests/test_assurance_scope.py']:
    old=ast.parse(subprocess.check_output(['git','show','c81e923:'+f]))
    known={n.name for n in old.body if isinstance(n,ast.FunctionDef)}
    tree=ast.parse(Path(f).read_text(encoding="utf-8"),feature_version=(3,10))
    sizes={a.targets[0].id:len(a.value.elts) for a in tree.body if isinstance(a,ast.Assign) and isinstance(a.value,ast.Tuple) and isinstance(a.targets[0],ast.Name)}
    cases=[math.prod(sizes[d.args[1].id] if isinstance(d.args[1],ast.Name) else len(d.args[1].elts) for d in n.decorator_list if isinstance(d,ast.Call) and getattr(d.func,"attr","")=="parametrize") for n in tree.body if isinstance(n,ast.FunctionDef) and n.name.startswith("test_") and n.name not in known]
    print(f,cases,sum(cases))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$changed = @(git diff --name-only 5b0ff28 b80b844 -- "tests/*.py")
$report="$z/review409.txt"
$changed.Count
& .venv/Scripts/mypy.exe --cache-dir "$z/mypy381-fc898120cdaf4547a9f8fc8e71d0fa15" --follow-imports=silent --check-untyped-defs --no-error-summary --no-pretty --show-error-codes @changed | Set-Content -Encoding utf8 -LiteralPath $report
$messages=Get-Content $report |Where-Object {$_ -match 'error:'}
$messages.Count
$messages |Group-Object {($_ -split '\[')[-1]} |Sort-Object Count -Descending | Select-Object -First 16 Count,Name
$messages |Where-Object {$_ -match 'call-arg|name-defined|import-not-found|used-before-def|overload|syntax|unbound|return-value|has-type|func-returns-value'}|Select-Object -First 21
if($LASTEXITCODE -ne 1){throw "unexpected mypy exit $LASTEXITCODE"}
($messages |Group-Object {($_ -split ':')[0]}).Count
```

## Ожидает выполнения на разрешённом устройстве

Проверить синтетические повреждения и правильное чередование двух воркеров.
Для повреждения не должно быть процента, для изменения только глубины
должно быть различие nesting, для некорректного родителя проверки Dish
и Shop не засчитываются, остаётся одна независимая проверка API.
Сохранить controls.log, regression.log и первую ошибку в новом каталоге s409.
[Предыдущая полная регрессия](../playwright-diagnostics/reader-schedule.md)
относится к другой ревизии.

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
$files=@('tests/test_timing_workload.py','tests/test_assurance_scope.py')
$out="$z/s409-$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    & $tv -B -m pytest -q --testence-headless @files --basetemp="$out/controls" --tb=short *> "$out/controls.log"
    if($LASTEXITCODE){throw 'controls'}
    & $tv -B -m pytest -q --testence-headless tests/test_assurance.py tests/test_assurance_inventory.py tests/test_ui_assertions.py tests/test_ui_observations.py tests/test_ui_interrupted_writes.py tests/test_ui_transitions.py tests/test_ui_select.py tests/test_ui_policy.py tests/test_timing_network.py tests/test_ui_action_windows.py tests/test_ui_attempt_writes.py tests/test_ui_contexts.py tests/test_ui_together.py tests/test_evidence.py tests/test_run_projection.py tests/test_documentation.py tests/test_release_corpus.py --basetemp="$out/regression" --tb=short *> "$out/regression.log"
    if($LASTEXITCODE){throw 'regression'}
} finally {
    $lock.Dispose()
}
```
