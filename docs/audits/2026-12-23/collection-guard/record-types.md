# S8-411. Ошибки типов до сортировки журнала

27 декабря 2026 года, Windows 11, CPython 3.13.11, reference, ветка
`codex/outcome-scopes`, исходная версия `b9b935af56380ae7f35762c7ffeb1f45d892de4f`.
Среда, каталоги, старые запуски и версии NextDish и Chromium описаны
в [S8-410](reader-provenance.md). Изменений NextDish, CI/CD и релиза нет.

## Ревью и решения

Claude проверил снимок [адаптера](../../../../src/testence/identity.py),
[читателя](../../../../src/testence/evidence/reader.py) и
[сценариев](../../../../tests/test_reader_provenance.py) из b9b935a.
Файлы при получении ревью совпали со снимком. Проверка была текстовой.
При разборе замечаний по исходникам подтверждены два дефекта.

1. В записи `/2` значение `seq` вроде массива или строки могло вызвать
   исключение при сортировке или расчёте номера для ledger.damage. Теперь
   читатель требует целое число в исходной записи. Отклоняет bool, null,
   пропущенный ключ и дробное число до сортировки. LedgerIntegrityError
   содержит файл и номер записи. Для последовательного чтения остаётся
   отдельная проверка порядка и непрерывности номеров.
2. Числовой ID мог совпадать со строкой в манифесте, вложенный объект
   попадал в сообщение о смешанных ID. Требуем непустые строки для
   project_id, run_id и event_id на диске и используем их без преобразований.
   Сохраняем совместимость адаптера частичных данных в памяти.

Для файла без полных записей предположение о версии `/2` недоказуемо.
Сохраняем empty_ledger или torn_tail без вымышленной версии. Дополнительно
исправлен обнаруженный при проверке случай из одних пробелов и переводов
строк. Такой файл раньше не порождал никакой диагностики. Если в нём
также есть незавершённый хвост, должны сохраниться оба кода.

## Что удалось проверить

Сравнение с b9b935a на [архивах S8-410](reader-provenance.md) дало
одинаковые контрольные суммы всех групп, 136 каталогов, 139 116 событий
и ноль ledger.damage. Время чтения в мс по группам до и после изменения
составило 1 301,08 → 1 223,79 для NextDish, 1 700,45 → 1 478,33 для scale,
6,06 → 5,18 для aligned, 296,64 → 298,19 для mock, 879,15 → 871,20 для native.
Общее время 4 183,38 → 3 876,69 мс. Разовый обход показывает совместимость
с архивами. Разброс между обходами S8-410 и S8-411 исключает вывод о
стабильном выигрыше. Последний NextDish `s8295-chad-pairedcss` сохранил
исходные нарушения CORE-455 s131, CORE-463 s45, CORE-458 s82, CORE-464 s142.

Ruff прошёл по 505 файлам, mypy по 154 и отдельно по трём изменённым файлам.
AST насчитал 68 сценариев, из них 37 новых. Нового запуска pytest
и браузера нет из-за ограничений фоновых работ. Проверка дефектов на
повреждённых записях и регрессия остаются открытыми.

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
$files=@('src/testence/identity.py','src/testence/evidence/reader.py','tests/test_reader_provenance.py')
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
    path="b9b935a:src/testence/"+name+".py"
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
```

## Следующий последовательный запуск

Сохранить номера запусков, первый сбой и время в каталоге s411
под outputs/s8155-20261221. Затем проверить повторные чтения в отчётах
по плану S8-410.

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
$out="$z/s411-$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    & $tv -B -m pytest -q --testence-headless @files --basetemp="$out/controls" --tb=short *> "$out/controls.log"
    if($LASTEXITCODE){throw 'controls'}
    & $tv -B -m pytest -q --testence-headless tests/test_evidence.py tests/test_event_adapter.py tests/test_negative_proof.py tests/test_evidence_durability.py tests/test_ledger_pool.py tests/test_identity.py tests/test_metrics.py tests/test_assurance_scope.py tests/test_attempt_aliases.py tests/test_reconcile_variants.py tests/test_run_projection.py tests/test_documentation.py tests/test_release_corpus.py --basetemp="$out/regression" --tb=short *> "$out/regression.log"
    if($LASTEXITCODE){throw 'regression'}
} finally {
    $lock.Dispose()
}
```
