# S8-410. Происхождение событий и стоимость чтения

27 декабря 2026 года. Testence `codex/outcome-scopes` от
`dcd162597490642e1aaf33a28c5d48403524ecfc`, Windows 11, CPython 3.13.11,
ядро reference. [Архивы S8-409](step-pairs.md), включая NextDish
`135437be8b459b826ef19cc776fbc177b5686580`, Testence `72b8e5f`,
Playwright 1.62.0, один воркер Chromium Headless Shell. Нового запуска
браузера, pytest, изменений приложения, CI/CD и публикации нет.

## Что исправлено

В [адаптере](../../../../src/testence/identity.py) запись `/2` могла передать
собственное поле `source_schema`. Если во всех записях передать значение,
отличное от null, [читатель](../../../../src/testence/evidence/reader.py)
считал весь журнал старым, пропуская отсутствие манифеста. Теперь
[разбор записи](../../../../src/testence/evidence/events.py) и чтение файла
отклоняют любое значение этого ключа на верхнем уровне `/2`. Вложенные данные
сохраняются. Поле добавляет адаптер при импорте `/1`. Повторная нормализация
уже прочитанных объектов в памяти разрешена. Это граница файлового формата.
Подлинность произвольных объектов, переданных в памяти, она не удостоверяет.

[Писатель](../../../../src/testence/evidence/writer.py) фиксирует номер
после успешной сериализации. Некорректный тип версии и переполнение при
импорте получают адрес файла и номер записи. Массив или объект в ID
манифеста раньше вызывал TypeError при поиске в множестве. Теперь получаем
manifest_run_id или manifest_project_id. Размер в виде дробного числа
при совпадающем значении ранее проходил сверку, теперь даёт manifest_digest.
[Контракт](../../../ru/evidence-schema.md) требует целого числа.

## Архивы и решения

На старой версии NextDish чтение байтов заняло 22,57 мс, разбор JSON
1 137,43 мс, остальная работа внутри чтения файлов 100,51 мс, проверка
событий 52,43 мс. Всего 1 396,33 мс с сортировкой и проверкой манифестов.
На scale из 1 640,85 мс на разбор пришлось 1 360,80 мс.

Две идеи отброшены после чтения тех же архивов в памяти. На scale текущий
парсер, повторное использование конечного поля test и дополнительное
распознавание заголовка регулярным выражением заняли 1 266,044 / 1 291,186 /
1 290,183 мс. На NextDish соответственно 1 143,543 / 1 150,959 / 1 090,504 мс.
Все результаты совпали с построчным json.loads. Отдельная попытка заменить
нумерацию при разборе на map и вычисление номера при ошибке не дала
устойчивого выигрыша. Оставлена явная нумерация с единицы для каждого файла.

В итоговой версии проверка запоминает последние ID прогона и проекта,
сохраняя все отличающиеся значения для диагностики. Вид события извлекается
один раз. Ниже один обход архивов с чередованием версий по каталогам.
Время в мс. Сравнение SHA-256 сериализованных событий с учётом порядка и
типов отдельно от измерения. В каждой паре слева исходная версия.

| Группа | Каталоги | События | Проверка событий | Чтение целиком |
| --- | ---: | ---: | ---: | ---: |
| NextDish | 6 | 42 894 | 51,32 → 39,99 | 1 184,14 → 1 120,43 |
| scale | 2 | 54 094 | 64,70 → 63,80 | 1 372,69 → 1 496,60 |
| aligned | 2 | 44 | 0,06 → 0,06 | 3,32 → 3,69 |
| mock | 63 | 9 198 | 6,52 → 5,21 | 361,20 → 354,03 |
| native | 63 | 32 886 | 23,20 → 24,11 | 1 024,34 → 1 011,35 |
| Всего | 136 | 139 116 | 145,80 → 133,17 | 3 945,69 → 3 986,10 |

Расхождений и записей ledger.damage нет. SHA-256 для NextDish
`dde16c9a85b50bae42e0dc5631f94de7968dcc85adbd2bddcb200da62f28773d`,
для scale `a23b53dd81a9276f8cd281e696711073266706b5355e014c8118c74e57d9bc1b`.
Разнонаправленные изменения за один проход не подтверждают ускорение
полного чтения или браузерных тестов. Следом найти повторное декодирование
в пределах одного запроса на несколько отчётов. При отсутствии повторов
закрыть гипотезу. Если они есть, сверить результат каждого получателя
и отсутствие мутаций между ними, включая повреждённые записи.

Архив scale `r-20261225-202943-b3043e` сохранил исходные 996 из 1 000
подтверждений на четырёх воркерах. В NextDish `s8295-chad-pairedcss`
20 подтверждений и 4 нарушения на шагах CORE-455 s131, CORE-463 s45,
CORE-458 s82 и CORE-464 s142. Сравнение входных записей не переоценивает
исходы. Последний полный запуск `r-20261226-192432-415196` относится
к [более раннему коду](../playwright-diagnostics/reader-schedule.md).

## Команды чтения архивов и статического контроля

Первая команда Python измеряла этапы на dcd1625 до правок. Вторая извлекает
исходный парсер из Git для разовых вариантов в памяти. Остальные команды
относятся к рабочей копии S8-410. Ruff прошёл по 505 файлам, mypy по
154 файлам и отдельно по пяти изменённым файлам. Подсчёт AST даёт
[31 новый контроль](../../../../tests/test_reader_provenance.py).
Отдельный кэш mypy сохранён вне репозитория Git.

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
import time
from testence.evidence import reader
def wrap(mod,name):
    f=getattr(mod,name)
    def measured(*a,**kw):
        t=time.perf_counter_ns()
        try:return f(*a,**kw)
        finally:ns[name]+=time.perf_counter_ns()-t
    setattr(mod,name,measured)
for name in ['_read_shard','_parse_complete_prefix','_event_issues','_manifest_issues','order_run_events']:
    wrap(reader,name)
wrap(Path,"read_bytes")
wrap(reader.kernels,"parse_ledger")
print(reader.kernels.backend.name)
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
    ns=collections.Counter()
    count=bad=0
    for folder in folders:
        t=time.perf_counter_ns()
        rows=reader.read_run_ledgers(folder)
        ns["total"]+=time.perf_counter_ns()-t
        count+=len(rows)
        bad+=sum(r["kind"]=="ledger.damage" for r in rows)
        del rows
    ns["adapt+hash+other"]=ns["_read_shard"]-ns["read_bytes"]-ns["_parse_complete_prefix"]
    print(label,count,bad,{k:round(v/1e6,2) for k,v in ns.items()})
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import types,subprocess,hashlib,time
src=subprocess.check_output(["git","show","dcd1625:src/testence/kernels/reference.py"]).decode().replace("\r\n","\n")
def build(text):
    mod=types.ModuleType("testence.kernels.archive")
    exec(compile(text,"reference.py","exec"),mod.__dict__)
    return mod.parse_ledger
def make(body,merge,header=""):
    return src.replace("def parse_ledger",header+"\ndef parse_ledger").replace("    binding = None\n    # Match","    binding = None\n    suffix = None\n    # Match").replace('        if reuse:\n            record = b\'{"\' + data[start + len(reuse[0]) : stop]',body).replace('        if isinstance(event, dict):\n            if event.get("kind") == "test.start":',merge+"""
        if isinstance(event, dict):
            if event.get("kind") == "test.start":""").replace('                binding = _binding_prefix(event) if stop - start <= 65536 else None','''                binding = _binding_prefix(event) if stop - start <= 65536 else None
                test = event.get("test")
                suffix = b',"test":' + json.dumps(test,ensure_ascii=False).encode("utf-8","surrogatepass") + b'}' if binding and isinstance(test,str) else None''')
body1='''        if reuse:
            left = start + len(reuse[0])
            short = suffix and data.endswith(suffix,left,stop)
            record = b'{"' + data[left:stop-len(suffix)] + b"}" if short else b'{"' + data[left:stop]'''
merge1='''        if reuse and short:
            event["test"]=test'''
header=r'''_TAIL=re.compile(rb',"v":"testence/2","run":"([a-zA-Z0-9._-]{1,100})","worker":"([a-zA-Z0-9._-]{1,64})","event_id":"([a-zA-Z0-9._:-]{1,96})","seq":(0|[1-9][0-9]{0,15}),"ts":"([0-9T:.+Z-]{1,40})","kind":"([a-z.0-9_]{1,48})"\Z')
'''
body2='''        if reuse:
            left = start + len(reuse[0])
            tail = None
            if suffix and data.endswith(suffix,left,stop):
                right=stop-len(suffix)
                tail=_TAIL.search(data,max(left,right-512),right)
            record = b'{"' + data[left:tail.start()] + b"}" if tail else b'{"' + data[left:stop]'''
merge2='''        if reuse and tail:
            run,worker,eid,seq,ts,kind=map(bytes.decode,tail.groups())
            event["v"]="testence/2"
            event["run"]=share(run,run)
            event["worker"]=share(worker,worker)
            event["event_id"]=eid
            event["seq"]=int(seq)
            event["ts"]=share(ts,ts)
            event["kind"]=share(kind,kind)
            event["test"]=test'''
readers=[build(src),build(make(body1,merge1)),build(make(body2,merge2,header))]
def digest(rows):
    h=hashlib.sha256()
    for row in rows:
        h.update(json.dumps(row,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode()+b"\n")
    return h.digest()
for folders in ([next((z/"scale306"/name/"runs").iterdir()) for name in ("0-full","0-shell")],
                [suite/"runs"/f"s8295-ch{tag}-pairedcss" for tag in "y z aa ab ac ad".split()]):
    ns=[0]*3
    total=shard=0
    group=hashlib.sha256()
    for folder in folders:
        for path in sorted(folder.glob("run*.jsonl")):
            data=path.read_bytes()
            expected=digest(json.loads(line) for line in data.split(b"\n") if line.strip())
            group.update(expected)
            for i in range(3):
                j=(i+shard)%3
                t=time.perf_counter_ns()
                rows=readers[j](data)
                ns[j]+=time.perf_counter_ns()-t
                count=len(rows)
                if digest(rows)!=expected: raise ValueError(path.name)
                del rows
            if count>100: shard+=1
            total+=count
    print(total,shard,[round(t/1e6,3) for t in ns],group.hexdigest())
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import hashlib,subprocess,types,time
sys.path.insert(0,str(Path('src').resolve()))
from testence.evidence import reader
def before(name):
    key="testence."+name.replace("/",".")+"_before"
    mod=sys.modules[key]=types.ModuleType(key)
    path="dcd1625:src/testence/"+name+".py"
    exec(compile(subprocess.check_output(["git","show",path]),path,"exec"),mod.__dict__)
    return mod
old=before("evidence/reader")
old._adapt_parsed_event=before("identity")._adapt_parsed_event
def wrap(mod,name):
    f=getattr(mod,name)
    def measured(*a,**kw):
        t=time.perf_counter_ns()
        try:return f(*a,**kw)
        finally:ns[name]+=time.perf_counter_ns()-t
    setattr(mod,name,measured)
for mod in old,reader:
    for name in "_read_shard _parse_complete_prefix _event_issues".split():
        wrap(mod,name)
print(reader.__file__,reader.kernels.backend.name)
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
    times=[collections.Counter(),collections.Counter()]
    hashes=[hashlib.sha256(),hashlib.sha256()]
    count=bad=0
    for i,folder in enumerate(folders,1):
        for j in (i%2,1-i%2):
            ns=times[j]
            t=time.perf_counter_ns()
            rows=(old,reader)[j].read_run_ledgers(folder)
            ns["all"]+=time.perf_counter_ns()-t
            if j:
                count+=len(rows)
                bad+=sum(r["kind"]=="ledger.damage" for r in rows)
            for row in rows:
                hashes[j].update(json.dumps(row,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()+b'\n')
            del rows
        assert hashes[0].digest()==hashes[1].digest()
    print(label,i,count,bad,hashes[1].hexdigest(),[[round(v/1e6,2) for v in (a["_read_shard"]-a["_parse_complete_prefix"],a["_event_issues"],a["all"])] for a in times])
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@('src/testence/identity.py','src/testence/evidence/events.py','src/testence/evidence/reader.py','src/testence/evidence/writer.py','tests/test_reader_provenance.py')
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
import ast,math
for f in ['tests/test_reader_provenance.py']:
    tree=ast.parse(Path(f).read_text(encoding="utf-8"),feature_version=(3,10))
    sizes={a.targets[0].id:len(a.value.elts) for a in tree.body if isinstance(a,ast.Assign) and isinstance(a.value,ast.Tuple) and isinstance(a.targets[0],ast.Name)}
    cases=[math.prod(sizes[d.args[1].id] if isinstance(d.args[1],ast.Name) else len(d.args[1].elts) for d in n.decorator_list if isinstance(d,ast.Call) and getattr(d.func,"attr","")=="parametrize") for n in tree.body if isinstance(n,ast.FunctionDef) and n.name.startswith("test_")]
    print(f,cases,sum(cases))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
```

## Следующий запуск

Фоновые тесты на основном ноутбуке ограничены. Открыта проверка
отрицательных примеров, включая номер записи воркера, смешанные версии
и продолжение записи после отклонения поля. Первая команда запускает их
вместе с проверками снимка и последовательного журнала. После успеха
запустить регрессию. Сохранить коды выхода, идентификаторы и первый
сбой в каталоге s410 под outputs/s8155-20261221.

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
$files=@('tests/test_reader_provenance.py','tests/test_reader_snapshot.py','tests/test_serial_ledger.py')
$out="$z/s410-$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    & $tv -B -m pytest -q --testence-headless @files --basetemp="$out/controls" --tb=short *> "$out/controls.log"
    if($LASTEXITCODE){throw 'controls'}
    & $tv -B -m pytest -q --testence-headless tests/test_evidence.py tests/test_ledger_pool.py tests/test_identity.py tests/test_metrics.py tests/test_assurance_scope.py tests/test_attempt_aliases.py tests/test_reconcile_variants.py tests/test_run_projection.py tests/test_documentation.py tests/test_release_corpus.py --basetemp="$out/regression" --tb=short *> "$out/regression.log"
    if($LASTEXITCODE){throw 'regression'}
} finally {
    $lock.Dispose()
}
```
