# S8-424. Чего не хватает для сравнения

27 декабря 2026 года, codex/outcome-scopes от
`dcf176fbe6837827f1c56cbc123e675fa962df5f`. Windows 11, CPython 3.13.11.
[Те же 136 каталогов](typed-order.md) с 139 116 событиями. Без изменений
приложения, планов, claim/assertion, CI/CD и настроек обязательных проверок.

## Повторное чтение

Оба архива `pytest-full365/test_reports_change_for_matchi0/{first,second}`
не содержат несколько обязательных полей. Первым раньше возникал KeyError
для collection_errors. Теперь [сравнение](../../../../src/testence/variant_comparison.py)
сообщает названия полей из фиксированных списков схемы и проверенный
идентификатор воркера. Если повреждены оба итога, дополнительный поиск
collection.end выполняется при обработке ошибки run.end. Проверки типа и
значения существующих полей, комплектности и порядка сохранены.

Проверены оба направления с полным `s8295-chad-pairedcss` и неполным
архивом на CLI inspect --compare-all и --compare-variants. В четырёх случаях
код 2, пустой stdout, отсутствует путь из запроса. Для текущей стороны
фрагмент диагностики в stderr имеет вид

```text
current: controller run.end missing fields: collection_errors, deselected, reruns / collection.end missing fields: cases, deselected
```

Сопоставление с dcf176f подтвердило прежние 8 принятых результатов и 128
отказов. В шести полных NextDish и двух больших архивах сверены содержимое
и порядок результатов _validated. У 126 прочих отказов совпал текст.
Изменение диагностики допущено только для двух названных старых архивов.
Для ветки с несколькими воркерами, одиночного отсутствующего поля и
полей-приманок подготовлены [16 случаев](../../../../tests/test_combined_comparison.py).
Прогоны pytest и браузеров ещё не выполнялись, последний полный
[прогон до правок](../playwright-diagnostics/reader-schedule.md) —
r-20261226-192432-415196. Серия из четырёх вызовов CLI заняла около 1,8 с. Ruff прошёл по 513
файлам, mypy по 155 и двум изменённым файлам после уточнения типа Counter.

Далее измерить стоимость повторения полей привязки при записи журналов.
Сохранить побайтовое соответствие сериализации, защиту чувствительных
значений, изоляцию изменяемых полей и порядок доказательств.

## Выполнено в рабочей копии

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
from testence import variant_comparison as vc
roots=[suite/"runs"/"s8295-chad-pairedcss", *[next((z/"scale306"/mode/"runs").iterdir()) for mode in ("0-full","0-shell")]]
import contextlib,io
from testence.cli import main
base=z/"pytest-full365"/"test_reports_change_for_matchi0"
for side,name in (("current","first"),("baseline","second")):
    good=roots[0]
    bad=base/name
    a,b=(bad,good) if side=="baseline" else (good,bad)
    for option in ("--compare-all","--compare-variants"):
        stdout,stderr=io.StringIO(),io.StringIO()
        with contextlib.redirect_stdout(stdout),contextlib.redirect_stderr(stderr):
            rc=main(["inspect",str(b),option,str(a),"--json"])
        msg=stderr.getvalue().strip()
        print(side,option,rc,len(stdout.getvalue()),msg if "missing fields" in msg else "other")
        assert rc==2 and stdout.getvalue()==""
        assert side+": controller run.end missing fields: collection_errors, deselected, reruns / collection.end missing fields: cases, deselected" in msg
        assert str(base) not in msg
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
sys.path.insert(0,str(Path("src").resolve()))
from testence import variant_comparison as vc
roots=[suite/"runs"/"s8295-chad-pairedcss", *[next((z/"scale306"/mode/"runs").iterdir()) for mode in ("0-full","0-shell")]]
import types,subprocess,time,statistics,gc,hashlib
from testence.evidence import reader
def old(name,path):
    source=subprocess.check_output(["git","show","dcf176f:src/testence/"+path+".py"])
    module=types.ModuleType(name)
    sys.modules[name]=module
    exec(compile(source,path+".py","exec"),module.__dict__)
    return module
prior=old("testence.evidence._prior423","evidence/reader")
before=old("testence._prior423","variant_comparison")
before.order_run_events=prior.order_run_events
before.read_pytest_shards=prior.read_pytest_shards
def mock_runs(pattern):
    for f in sorted(z.glob('pytest-full*/'+pattern+'/*/runs/*/run.jsonl')):
        if any(s.endswith('current') for s in f.parts):continue
        if 'pytest-full155'<=f.parents[4].name<='pytest-full365':
            yield f.parent
base=z/'pytest-full365'/'test_reports_change_for_matchi0'
total=collections.Counter()
hashes=hashlib.sha256()
for label,folders in [
  ('nextdish',[suite/'runs'/f's8295-ch{tag}-pairedcss' for tag in "y z aa ab ac ad".split()]),
  ('scale', roots[1:]),
  ('aligned',[base/'first',base/'second']),
  ('mock',mock_runs('test_mocking_in_a_real*')),
  ('native',mock_runs('test_native_mocking_in_a_real*'))]:
    counts=collections.Counter()
    for folder in folders:
        values=[]
        for engine in (before,vc):
            try:
                with engine._checking("sample"):
                    events=engine.read_pytest_shards(folder)
                    n=len(events)
                    stock,merged=engine._validated(events,chronological=True)
                payload=[stock.project,stock.each,list(stock.outcomes.items()),merged]
                digest=hashlib.sha256(json.dumps(payload,separators=(",",":"),allow_nan=False).encode()).hexdigest()
                values.append(("ok",n,len(merged),digest))
                del events,stock,merged,payload
            except engine.ComparisonError as exc:
                values.append(("rejected",n,str(exc)))
        if label=="aligned":
            assert values[0][0]==values[1][0]=="rejected"
            assert "missing fields" in values[1][-1]
        else:
            assert values[0]==values[1],(label,folder.name)
        hashes.update(json.dumps(values[0]).encode())
        counts[values[0][0]]+=1
        counts["events"]+=n
    print(label,dict(counts),flush=True)
    total+=counts
print(dict(total),hashes.hexdigest())
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@('src/testence/variant_comparison.py','tests/test_combined_comparison.py')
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

## Команды для разрешённого интерактивного запуска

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
$files=@('tests/test_comparison_merge.py','tests/test_combined_comparison.py','tests/test_variant_comparison.py','tests/test_comparison.py')
$out="$z/s424-$([guid]::NewGuid().ToString('N'))"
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
