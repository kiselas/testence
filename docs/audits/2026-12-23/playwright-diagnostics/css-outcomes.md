# S8-426. Выбор исхода в один момент, включая простые CSS-цели

27 декабря 2026 года, codex/outcome-scopes от
`cabf4d898c730b26807c3a66ec9040b6b3ce2aee`. Windows 11, CPython 3.13.11,
Playwright 1.62.0. Изменения в Testence, без публикации или включения в CI.
На основном ноутбуке новые браузеры и pytest не запускались.

## Гонка и изменение

При выборе между saved, error и rejected несколько последовательных
is_visible могли принять saved при постоянном конфликте. Например,
сначала видны saved и rejected. Сразу после чтения error его меняют
местами с rejected. В этот момент отдельный запрос к rejected уже
пропускает конфликт. Обратная ошибка возникает при двух последовательных
экранах с единственным результатом. Та же гонка при проверке до действия
могла разрешить клик при старом результате.

В [адаптере](../../../../src/testence/engine/playwright_cdp.py)
для двух и более подходящих целей используется существующий
[снимок Playwright](../../../../src/testence/engine/outcome_snapshot.py).
Вместо N вызовов is_visible один get_attribute собирает позиции видимых
целей и дубликатов, включая скрытые. Внутренние проверки селектора для
каждой альтернативы остаются. Два имени одного видимого узла конфликтуют.
Проверки до действия и после сигнала независимы. Сигнал не выбирает
победителя. При неоднозначности дополнительная диагностика выполняется
как раньше. Это изменение не сокращает число продуктовых утверждений.

Общий снимок принимает прямые CSS по ограниченной
[грамматике](../../../../src/testence/engine/playwright_wait.py),
например `#saved`, `.receipt .saved`, `span[data-testid="error"]`.
Семантические цепочки допускаются. Если CSS входит в цепочку within,
есть явное nth, префикс движка, некавыченный атрибут или другой сложный
CSS, остаётся прежнее последовательное чтение всего набора с риском
смены экрана. Один снимок тоже не доказывает отсутствие конфликта между
опросами. В отдельной ветке получения отпечатков ограничения драйвера
и проверка исходного селектора сохранены. [Руководство](../../../ru/authoring-loop.md).

## Доступная проверка

- В [архивах NextDish](reader-clock.md) ревизии 135437be8b459b826ef19cc776fbc177b5686580
  от Testence 72b8e5f по 7 149 событий, 740 шагов с прямым CSS, из них
  160 подходят по синтаксису, 21 уникальное значение. Нет стандартных
  шагов наблюдения исхода и записей UI outcome observed. В последнем
  s8295-chad-pairedcss сохранены нарушения CORE-455 s131, CORE-463 s45,
  CORE-458 s82, CORE-464 s142. Ускорение этих прогонов не ожидается.
- В 63 архивных трассах синтетических вложенных фреймов по идентификаторам
  вызовов сверены 126 результатов getAttribute. Везде получены `v0` и
  `v0,v1` по очереди. Это свидетельство для прежних семантических локаторов
  из [S8-73](../../2026-12-19/outcome-scopes/README.md). В pytest-full365
  у test_outcome_probe_cannot_hide0 три отказа шагов, у
  test_outcome_probe_resolves_al0 три успешных шага. Новая ветка CSS
  в этих запусках не участвовала.
- Синтаксические деревья [сценария счёта](../../../../bench/outcome_scale.py)
  в обычном режиме, observe и controls совпадают с исходными за исключением
  выражения outcomes. Сохранились действия, три имени, проверки visible,
  items, tax, total и stored, явные a.* и независимые свежие чтения.
  HTML не менялся. [Замер чтений](../../../../bench/outcome_scopes.py)
  включает прежние четыре формы и три новые. Отдельная проверка mypy
  потребовала указать поля сервера стенда, тип коллекции действий и счётчиков.
- По AST [контролей](../../../../tests/test_outcome_snapshot.py) 48 комбинаций
  вместо 23. Это расчёт параметризации, не результат pytest. В ревью Claude
  по фрагментам (партия 29) отмечен риск ожидания исчезнувшего фрейма.
  До действия используется таймаут движка. Исчезнувший фрейм не должен
  означать пустой экран. Добавлены проверки удаления, замены и дублирования
  фрейма, двух уровней вложенности с трассировкой, скрытых дублей и CSS
  через открытую теневую границу. По полному файлу is_scan_css используется
  в scoped_row, а describe_matches использует describe без такого ограничения.
- Ruff по 514 файлам и mypy по 155 и отдельно шести изменённым файлам
  прошли. Последний полный [pytest](reader-schedule.md) до правок —
  r-20261226-192432-415196. Время CSS-пути и поведение текущей сборки в
  браузере остаются непроверенными.

## Выполненные команды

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
from testence.evidence import read_serial_ledger
from testence.engine.playwright_wait import _SIMPLE_CSS,_driver_version
import ast
print(_driver_version)
for tag in "y z aa ab ac ad".split():
    root=suite/"runs"/f"s8295-ch{tag}-pairedcss"
    rows=list(read_serial_ledger(root))
    stats=collections.Counter()
    css=set()
    for e in rows:
        if e["kind"]=="note" and e.get("text")=="UI outcome observed":stats["observed"]+=1
        if e["kind"]=="step.start":
            if e.get("intent")=="observe the action's UI outcome":stats["started"]+=1
            target=e.get("target") or ""
            if target.startswith("css=") and " within=(" not in target and " nth=" not in target:
                stats["direct"]+=1
                value=ast.literal_eval(target[4:])
                if _SIMPLE_CSS.fullmatch(value):
                    css.add(value)
                    stats["simple"]+=1
    print(tag,len(rows),stats,len(css))
base=z/"pytest-full365"
for folder in sorted(base.glob("test_outcome_probe_*0")):
    for path in folder.rglob("run.jsonl"):
        rows=[json.loads(line) for line in path.read_bytes().splitlines()]
        print(folder.name,len(rows),collections.Counter((e["kind"],e.get("status")) for e in rows if e.get("intent")=="observe the action's UI outcome" or e["kind"]=="step.end"))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
from zipfile import ZipFile
from collections import Counter
cases=Counter()
for file in sorted(z.glob("pytest-full*/test_trace_nested_frame_keeps_0/trace.zip")):
    if 'pytest-full155'<=file.parents[1].name<='pytest-full365':
        with ZipFile(file) as trace:
            rows=[json.loads(line) for line in trace.read("trace.trace").splitlines()]
        ids=[r["callId"] for r in rows if r["type"]=="before" and r["method"]=="getAttribute" and r["params"].get("name")=="data-scan"]
        values=[r["result"]["value"] for r in rows if r["type"]=="after" and r["callId"] in ids]
        assert len(set(ids))==len(ids)==2 and values==["v0","v0,v1"]
        cases["archives"]+=1
        cases["scans"]+=len(ids)
print(cases)
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast,hashlib
sys.path.insert(0,str(Path("bench").resolve()))
import outcome_scale as bench
for mode in ("plain","observe","controls"):
    form,test=bench.FORM,bench.TEST
    if mode!="plain":
        form,test=bench.outcome_timeline.instrument(form,test,mode=="controls")
    result,css=bench.scope_invoice(form,test,"css")
    assert result==form
    def split(src):
        tree=ast.parse(src)
        (group,)=[s for s in ast.walk(tree) if isinstance(s,ast.Assign) and isinstance(s.targets[0],ast.Name) and s.targets[0].id=="outcomes"]
        value=group.value
        group.value=ast.Constant(None)
        return ast.dump(tree),value
    before,old=split(test)
    after,new=split(css)
    assert before==after and ast.dump(old.keys[0])==ast.dump(new.keys[0])
    assert [v.value for v in old.keys]==[v.value for v in new.keys]==["ok","invalid","failed"]
    assert len(new.values)==3 and all(ast.unparse(v.func)=="Target" and v.args[0].value=="css" for v in new.values)
    print(mode,hashlib.sha256(after.encode()).hexdigest(),ast.unparse(new))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast,subprocess
path="tests/test_outcome_snapshot.py"
for source in (subprocess.check_output(["git","show","cabf4d8:"+path]),Path(path).read_bytes()):
    tests=0
    for func in ast.parse(source).body:
        if not isinstance(func,ast.FunctionDef):continue
        if func.name=="scoped":
            size=len(ast.literal_eval(func.decorator_list[0].keywords[0].value))
        if not func.name.startswith("test_"):continue
        n=size if any(a.arg=="scoped" for a in func.args.args) else 1
        for d in func.decorator_list:
            if isinstance(d,ast.Call) and d.func.attr=="parametrize":n*=len(d.args[1].elts)
        tests+=n
    print(size,tests)
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@('src/testence/engine/playwright_cdp.py','src/testence/engine/playwright_wait.py','src/testence/engine/outcome_snapshot.py','tests/test_outcome_snapshot.py','bench/outcome_scale.py','bench/outcome_scopes.py')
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

## Ближайшая живая проверка на разрешённом стенде

Запустить в свежей оболочке, не параллелить серии. При первом расхождении
сохранить номер варианта, шаг и журнал из `$out`. Для отрицательных
контролей ожидаются четыре inconclusive при конфликте, четыре violated
при ошибке налога или потере записи. Ориентиры S8-74 — s11, s15 и
a.stored.2. Здоровый контроль должен подтвердить 20 записей. Сравнить
p50 и p95 чтений, подтверждение после сигнала в timeline.json и полное
время по четырём парам. Проверить локаторы на поддерживаемых установках
1.49.0, 1.62.0 и 1.66.1 отдельно до вывода о совместимости.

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
$out="$z/s426-$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
$prev=$env:PYTHONPATH
try {
    $base="cabf4d898c730b26807c3a66ec9040b6b3ce2aee"
    git archive --format=zip --output="$out/base.zip" $base src
    if($LASTEXITCODE){throw 'baseline'}
    Expand-Archive -LiteralPath "$out/base.zip" -DestinationPath "$out/base"
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q --testence-headless tests/test_outcome_snapshot.py tests/test_debug_cycle.py tests/test_playwright_wait.py tests/test_expect_text.py tests/test_failure_diagnostics.py tests/test_nested_row_fingerprint.py tests/test_documentation.py tests/test_release_corpus.py --basetemp="$out/pytest" --tb=short *> "$out/pytest.log"
    if($LASTEXITCODE){throw 'outcome controls'}
    foreach($mode in "conflict","tax","lost"){
        & $tv -B bench/outcome_scale.py --out "$out/css-$mode" --source src --scope css --cases 4 --steps 4 --mode $mode --fast-feedback *> "$out/$mode.log"
        if($LASTEXITCODE){throw $mode}
    }
    & $tv -B bench/outcome_scale.py --out "$out/css-controls" --source src --scope css --cases 4 --steps 5 --timeline controls *> "$out/controls.log"
    if($LASTEXITCODE){throw 'timeline controls'}
    $i=0
    foreach($arm in "base","new","new","base","new","base","base","new"){
        $i++
        $source=if($arm -eq "base"){"$out/base/src"}else{"$fw/src"}
        $env:PYTHONPATH=$source
        $result="$out/scopes-$i-$arm.json"
        & $tv -B bench/outcome_scopes.py > $result
        if($LASTEXITCODE){throw "scopes $i"}
        $doc=Get-Content $result -Raw|ConvertFrom-Json
        if((Resolve-Path $doc.source).Path -ne (Resolve-Path "$source/testence/__init__.py").Path){throw 'unexpected source'}
        foreach($key in 'plain','mixed','within','frame','css','css-mixed','css-frame'){
            if($doc.results.$key.samples_ms.Count -ne 120){throw "samples $key"}
        }
        $env:PYTHONPATH="$fw/src"
        & $tv -B bench/outcome_scale.py --out "$out/css-$i-$arm" --source $source --scope css --cases 8 --steps 24 --fast-feedback --timeline observe *> "$out/css-$i-$arm.log"
        if($LASTEXITCODE){throw "invoice $i"}
        $r=Get-Content "$out/css-$i-$arm/result.json" -Raw|ConvertFrom-Json
        if($r.assurance.verified -ne 8 -or $r.writes -ne 192 -or $r.completed -ne 192){throw "scope $i"}
        if($i -eq 1){$ref=$r}
        foreach($key in "plan","test","assertions","variants","fingerprints"){
            if(!$r.$key -or $r.$key -ne $ref.$key){throw "mismatch $i $key"}
        }
    }
} finally {
    $env:PYTHONPATH=$prev
    $lock.Dispose()
}
```
