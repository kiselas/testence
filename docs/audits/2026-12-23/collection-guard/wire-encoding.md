# S8-425. Однократное кодирование UTF-8 для журнала и контрольной суммы

27 декабря 2026 года, codex/outcome-scopes от
`ec33a111552e6dde083a4beb8b950ec7356b9adb`. Windows 11, CPython 3.13.11.
[Два прогона по 1 000 тестов](../playwright-diagnostics/scale.md)
на четырёх воркерах и [шесть архивов NextDish](../playwright-diagnostics/reader-clock.md)
на одном воркере Chromium Headless Shell, Playwright 1.62, Testence 72b8e5f,
приложение 135437be8b459b826ef19cc776fbc177b5686580. Приложение, CI/CD,
релиз и привязки UI-проверок без изменений.

## Где тратится время

В 50 008 из 54 094 событий больших архивов полностью повторяется префикс
метаданных с начала попытки. Это 38 706 192 из 71 210 354 байт. У NextDish
42 402 из 42 894 событий и 31 772 906 из 60 700 087 байт. Как и в
[исследовании маскирования](writer-binding.md), совпадение в архиве не даёт
основания переиспользовать изменяемые параметры будущего события.

[Event](../../../../src/testence/evidence/events.py) сохраняет настройки
компактного JSON между вызовами. Все значения, включая изменяемые коллекции,
кодируются заново. [Writer](../../../../src/testence/evidence/writer.py)
передаёт в бинарный файл и в SHA-256 один и тот же буфер UTF-8 с LF.
Слушатели по-прежнему получают независимые декодированные документы.
Точки flush и fsync сохранены. Обновлены [правила формата](../../../ru/evidence-schema.md).

| Архивы | Только JSON до / после, мс | JSON, LF, UTF-8, запись в память, SHA-256 до / после, мс | Изменение общего участка |
| --- | ---: | ---: | ---: |
| Chromium и Shell | 1 586,59 / 1 525,88 | 1 757,12 / 1 669,96 | −4,96% |
| NextDish y…ad | 1 306,85 / 1 209,19 | 1 730,21 / 1 544,73 | −10,72% |

Медианы четырёх проходов по группе, у общего участка порядок ABBA для
первого варианта и противоположный для второго. Каждая строка уже прошла
маскирование в исходном запуске. Замер включает _append и flush в памяти,
не включает файловую систему, fsync, построение события, блокировку,
повторное маскирование или время браузера. Промежуточный замер без защит
дал −6,4% и −11,0%. В таблице приведён результат с проверками ошибок.
В отдельной оценке дополнительных затрат при отложенной активации
декодирование **всех** контрольных точек контроллера заняло 0,039 мс
для двух параллельных архивов и 20,983 мс для шести NextDish по медиане
13 проходов. Это верхняя оценка количества разбираемых записей. Из архивов
не видно, какие события фактически ожидали активации.

Для каждого файла сверены полные байты, длина и SHA-256. Совпало 96 988
событий в 16 файлах. SHA-256 групп в порядке обхода

- `64eb6660894077b2795bbad2f326f514cfa8eed31233b5eb5a263eccacedf641`
- `dde16c9a85b50bae42e0dc5631f94de7968dcc85adbd2bddcb200da62f28773d`

В последнем большом журнале r-20261225-202943-b3043e остаются 996 успешных
и 4 нарушения. В s8295-chad-pairedcss — 20 и 4 (CORE-455 s131, CORE-463
s45, CORE-458 s82, CORE-464 s142). [Сравнение результатов](typed-order.md)
выполнялось ранее. Нового запуска стенда не было.

## Границы достоверности

Проверка кода и текстовое ревью Claude по фрагментам (партия 27) выявили
риски прежней отложенной записи и частичного сброса. Указанная в ревью
гипотеза о повторной блокировке в манифесте не подтвердилась при чтении
метода. Следующие изменения проверены статически, динамические контроли
пока не выполнены.

- Одиночный суррогат приводил к ошибке UTF-8 после назначения номера или
  уже при активации очереди. Теперь кодирование выполняется до фиксации seq.
- До активации оставались ссылки на Event и payload. Через них можно было
  изменить выборку либо итог failed в будущем манифесте, сохранив прежнюю
  строку. В очереди остаются только вид события и готовые байты. Контроллер
  разбирает свои контрольные точки из них после синхронизации.
- После неполной записи, ошибки записи, flush или fsync сохранённая сумма
  могла отстать от файла. Этот writer отказывает в продолжении и выдаче
  контрольной точки. Он не откатывает уже записанные байты. При открытии
  файла с оборванной последней строкой добавление запрещено. Прежняя
  диагностика чтения сохраняется. Одновременная работа нескольких writer
  с одним файлом остаётся за пределами контракта.

[25 новых случаев](../../../../tests/test_wire_encoding.py) охватывают
порядок полей, конкуренцию, ошибку кодировщика, повторное открытие, оба
режима, короткую запись, отказы ввода-вывода и мутацию манифеста. Ruff
прошёл по 514 файлам, mypy по 155 и отдельно трём изменённым файлам.
Последний полный [pytest](../playwright-diagnostics/reader-schedule.md)
r-20261226-192432-415196 предшествует этим изменениям.

## Воспроизведение анализа

Команды из рабочей копии S8-425. Сравнение использует исходники ec33a11 из Git.
Читаются только сохранённые синтетические данные. Для анализа используется
временный поток в памяти.

```powershell
Set-Location D:/Projects/testence-s873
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
sys.path.insert(0,str(Path("src").resolve()))
from testence.evidence.events import Event
from testence.kernels.reference import _binding_prefix
import hashlib,statistics,time
groups=[
    [next((z/"scale306"/mode/"runs").iterdir()) for mode in ("0-full","0-shell")],
    [suite/"runs"/f"s8295-ch{tag}-pairedcss" for tag in "y z aa ab ac ad".split()]
]
def restore(doc):
    # Reconstruct the sanitized payload in wire order, keeping early run_id and project_id.
    data={}
    for k,v in doc.items():
        if k=="v":break
        data[k]=v
    return Event(kind=doc["kind"],run=doc["run"],project_id=doc["project_id"],worker=doc["worker"],
                 test=doc.get("test"),payload=data,seq=doc["seq"],ts=doc["ts"])
for group in groups:
    counts=collections.Counter()
    errors=collections.Counter()
    h=hashlib.sha256()
    for folder in group:
        for path in sorted(folder.glob("run*.jsonl")):
            prefix=None
            data=path.read_bytes()
            h.update(data)
            counts["bytes"]+=len(data)
            for raw in data.splitlines(keepends=True):
                doc=json.loads(raw)
                counts["events"]+=1
                if doc["kind"]=="test.start":
                    counts["begins"]+=1
                    binding=_binding_prefix(doc)
                    prefix=binding[0] if binding else None
                elif prefix and raw.startswith(prefix):
                    counts["reuse"]+=1
                    counts["saved_bytes"]+=len(prefix)-2
                if doc["kind"]=="test.end":prefix=None
                event=restore(doc)
                if (event.to_json()+"\n").encode()!=raw:
                    errors[(event.kind,tuple(doc.keys())[-10:])]+=1
    print(counts,errors.most_common(3),h.hexdigest(),flush=True)
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
sys.path.insert(0,str(Path("src").resolve()))
from testence.evidence.events import Event
from testence.kernels.reference import _binding_prefix
import hashlib,statistics,time
groups=[
    [next((z/"scale306"/mode/"runs").iterdir()) for mode in ("0-full","0-shell")],
    [suite/"runs"/f"s8295-ch{tag}-pairedcss" for tag in "y z aa ab ac ad".split()]
]
def restore(doc):
    # Reconstruct the sanitized payload in wire order, keeping early run_id and project_id.
    data={}
    for k,v in doc.items():
        if k=="v":break
        data[k]=v
    return Event(kind=doc["kind"],run=doc["run"],project_id=doc["project_id"],worker=doc["worker"],
                 test=doc.get("test"),payload=data,seq=doc["seq"],ts=doc["ts"])
import types,subprocess
prior=types.ModuleType("testence.evidence._before425")
sys.modules[prior.__name__]=prior
source=subprocess.check_output(["git","show","ec33a11:src/testence/evidence/events.py"])
exec(compile(source,"events_ec33a11.py","exec"),prior.__dict__)
methods=(prior.Event.to_json,Event.to_json)
for group in groups:
    counts=collections.Counter()
    timings=[[],[]]
    h=hashlib.sha256()
    for folder in group:
        for path in sorted(folder.glob("run*.jsonl")):
            data=path.read_bytes()
            rows=[restore(json.loads(line)) for line in data.splitlines()]
            counts["events"]+=len(rows)
            for fn in methods:
                assert b"".join((fn(e)+"\n").encode() for e in rows)==data
            h.update(data)
            for turn in range(4):
                if len(timings[0])==turn:
                    for m in timings:m.append(0)
                for i in ((0,1) if (turn+counts["files"])%2==0 else (1,0)):
                    fn=methods[i]
                    start=time.perf_counter_ns()
                    for row in rows:
                        fn(row)
                    timings[i][turn]+=time.perf_counter_ns()-start
            counts["files"]+=1
    print(counts,h.hexdigest(),flush=True)
    for t in timings:print([round(n/1e6,2) for n in t],round(statistics.median(t)/1e6,2),flush=True)
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
sys.path.insert(0,str(Path("src").resolve()))
from testence.evidence.events import Event
from testence.kernels.reference import _binding_prefix
import hashlib,statistics,time
groups=[
    [next((z/"scale306"/mode/"runs").iterdir()) for mode in ("0-full","0-shell")],
    [suite/"runs"/f"s8295-ch{tag}-pairedcss" for tag in "y z aa ab ac ad".split()]
]
def restore(doc):
    # Reconstruct the sanitized payload in wire order, keeping early run_id and project_id.
    data={}
    for k,v in doc.items():
        if k=="v":break
        data[k]=v
    return Event(kind=doc["kind"],run=doc["run"],project_id=doc["project_id"],worker=doc["worker"],
                 test=doc.get("test"),payload=data,seq=doc["seq"],ts=doc["ts"])
import types,subprocess
prior=types.ModuleType("testence.evidence._before425")
sys.modules[prior.__name__]=prior
source=subprocess.check_output(["git","show","ec33a11:src/testence/evidence/events.py"])
exec(compile(source,"events_ec33a11.py","exec"),prior.__dict__)
methods=(prior.Event.to_json,Event.to_json)
import io
from testence.evidence import writer
old=types.ModuleType("testence.evidence._old425")
sys.modules[old.__name__]=old
source=subprocess.check_output(["git","show","ec33a11:src/testence/evidence/writer.py"])
exec(compile(source,"writer_ec33a11.py","exec"),old.__dict__)
for group in groups:
    totals=[[0]*4 for i in range(2)]
    count=size=0
    for folder in group:
        for path in sorted(folder.glob("run*.jsonl")):
            data=path.read_bytes()
            lines=[restore(json.loads(line)) for line in data.splitlines()]
            expected=hashlib.sha256(data).digest()
            for turn in range(4):
                for i in ((0,1) if turn in (0,3) else (1,0)):
                    cls=(old,writer)[i].EvidenceWriter
                    w=object.__new__(cls)
                    stream=io.BytesIO()
                    w._fh=stream if i else io.TextIOWrapper(stream,encoding="utf-8",newline="\n")
                    w._ledger_sha=hashlib.sha256()
                    w._ledger_bytes=0
                    w._write_failed=False
                    append=w._append
                    encode=methods[i]
                    t=time.perf_counter_ns()
                    if i:
                        for line in lines:
                            w._require_intact_ledger()
                            append((encode(line)+"\n").encode("utf-8"),sync=False)
                    else:
                        for line in lines:
                            append(encode(line)+"\n",sync=False)
                    totals[i][turn]+=time.perf_counter_ns()-t
                    assert stream.getvalue()==data
                    assert w._ledger_bytes==len(data) and w._ledger_sha.digest()==expected
                    w._fh.close()
            count+=len(lines)
            size+=len(data)
    print(count,size,flush=True)
    for row in totals:
        print([round(t/1e6,2) for t in row],round(statistics.median(row)/1e6,2),flush=True)
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
sys.path.insert(0,str(Path("src").resolve()))
from testence.evidence.events import Event
from testence.kernels.reference import _binding_prefix
import hashlib,statistics,time
groups=[
    [next((z/"scale306"/mode/"runs").iterdir()) for mode in ("0-full","0-shell")],
    [suite/"runs"/f"s8295-ch{tag}-pairedcss" for tag in "y z aa ab ac ad".split()]
]
def restore(doc):
    # Reconstruct the sanitized payload in wire order, keeping early run_id and project_id.
    data={}
    for k,v in doc.items():
        if k=="v":break
        data[k]=v
    return Event(kind=doc["kind"],run=doc["run"],project_id=doc["project_id"],worker=doc["worker"],
                 test=doc.get("test"),payload=data,seq=doc["seq"],ts=doc["ts"])
from testence.evidence.writer import _MANIFEST_CHECKPOINTS
for group in groups:
    counts=collections.Counter()
    times=[]
    lines=[]
    for folder in group:
        for line in (folder/"run.jsonl").read_bytes().splitlines(keepends=True):
            record=json.loads(line)
            if record["kind"] not in _MANIFEST_CHECKPOINTS:continue
            counts[record["kind"]]+=1
            assert (restore(record).to_json()+"\n").encode()==line
            lines.append(line)
    for i in range(13):
        t=time.perf_counter_ns()
        for line in lines:record=json.loads(line)
        times.append((time.perf_counter_ns()-t)/1e6)
    print(counts,sum(map(len,lines)),round(statistics.median(times),4))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@('src/testence/evidence/events.py','src/testence/evidence/writer.py','tests/test_wire_encoding.py')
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
```

## Ближайшая проверка на разрешённом стенде

После контролей сравнить на диске одинаковые прогоны с durability test
и step по отдельности. Сверить номера, байты и хеши записей с манифестом,
а также восстановление событий после ошибок. Не отключать синхронизацию ради
результата. При первом несовпадении сохранить журнал и остановить серию.

```powershell
Set-Location D:/Projects/testence-s873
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
$files=@('tests/test_wire_encoding.py','tests/test_evidence_scale.py','tests/test_startup_cost.py','tests/test_reader_snapshot.py','tests/test_redaction.py','tests/test_redaction_policy.py','tests/test_parallel_evidence.py','tests/test_reruns.py','tests/test_pack.py','tests/test_inventory.py')
$out="$z/s425-$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    & $tv -B -m pytest -q --testence-headless @files --basetemp="$out/controls" --tb=short *> "$out/controls.log"
    if($LASTEXITCODE){throw 'controls'}
    & $tv -B -m pytest -q --testence-headless tests/test_reference_and_timing.py tests/test_repeated_steps.py tests/test_profiling.py tests/test_attempt_artifacts.py tests/test_ui_policy.py tests/test_timing_aggregate.py tests/test_timing_browser.py tests/test_step_operation.py tests/test_reconcile_variants.py tests/test_run_projection.py tests/test_proof_binding.py tests/test_owned_ledger.py tests/test_collection_counts.py tests/test_evidence.py tests/test_documentation.py tests/test_release_corpus.py --basetemp="$out/regression" --tb=short *> "$out/regression.log"
    if($LASTEXITCODE){throw 'regression'}
} finally {
    $lock.Dispose()
}
```
