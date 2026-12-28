# S8-415. Стоимость свежего чтения после действия

27 декабря 2026 года. Testence от `4b5c4366600a263310ac8d95851eff7c075b915f`
в `codex/outcome-scopes`. Windows 11, CPython 3.13.11, Node 22.22.0.
NextDish `135437be8b459b826ef19cc776fbc177b5686580`, без изменения
приложения, планов, обязательных результатов, тестов и CI/CD.
Продолжение [анализа кликов и полей](private-fingerprints.md).

## Что измеряет команда timing

[Actions](../../../../src/testence/dsl/steps.py) сохраняет целые
микросекунды вызова element_fingerprint после успешного шага с целью.
Измерение начинается после действия и заканчивается до записи эталона.
При использовании once с сохранённым отпечатком и при встроенном снимке
таблицы отдельного вызова нет. Исключения адаптера по-прежнему доходят
до вызывающего кода. Сохранены свежий поиск, штатные проверки Playwright
и все требования к результатам UI.

[Профилировщик](../../../../src/testence/profiling.py) передаёт пары событий
в [счётчик](../../../../src/testence/timing_fingerprints.py) перед отсечением
медленных шагов. В [timing](../../../../src/testence/timing.py) доступны
обе стороны сравнения. Группы фиксированы, неизвестные методы попадают в
other. Метки тестов, локаторы и содержимое отпечатков в сводку не попадают.
Для порядка при равной сумме используется имя группы. Сумма микросекунд
делится на тысячу в самом конце. Допуск на округление собственного времени
составляет 50 мкс на шаг и на каждого его непосредственного ребёнка. Ещё
одна граница — полное время шага с допуском 50 мкс. Сводка допускает
реальный нулевой замер. При отсутствии замеров время равно null.
Показатель complete относится только к полноте статистики по записям.
Новые поля не подтверждают прохождение сценария. [Справка](../../../ru/reference.md)
и [схема](../../../ru/evidence-schema.md).

## Проверка на старых данных

[Лабораторные записи k и l](fingerprint-cost.md) сняты на Testence
от `b80cfca` с Playwright 1.62.0, один воркер. Последний с отдельным
наблюдателем — `s8295-chl-pairedcss`. У каждого 20 подтверждённых и
четыре нарушенных сценария. Порядок [таймеров](fingerprint_probe.py)
и соответствие шагам проверены до добавления полей в оперативной памяти.
В l есть [отдельные наблюдения](fingerprint_trace.py) пустых ответов.
В k причина отсутствия результата неизвестна. Эти 139 записей оставлены
без таймера в проекции. Сырые журналы не изменялись.

| Наблюдение | Chromium k | Headless Shell l |
| --- | ---: | ---: |
| Шаги с таймером в проекции | 1 781 | 1 920 |
| Вызовы движка, мс | 10 986,171 | 10 298,434 |
| Из них после клика | 530 | 618 |
| Время после клика, мс | 3 936,059 | 3 977,374 |
| Из них пустых ответов | неизвестно | 88 |
| Время пустых ответов после клика, мс | неизвестно | 413,725 |

Для каждого метода и всей выборки совпали число наблюдений и сумма
с независимым подсчётом по записям таймеров. Профиль при limit=1
до и после совпал. В l все 139 пустых ответов заняли 645,848 мс.
На остальные 530 чтений после клика пришлось 3 563,649 мс. Это время
клиентского вызова. Доля работы селектора, ожидания приложения и обмена
с драйвером неизвестна. Следующий кандидат — сравнение стоимости
[поиска в строке](nested-fingerprint.md) на одинаковом изменяемом DOM.
Отсутствие результата после закрытия диалога допустимо. Действие
не повторять, обязательный пользовательский исход проверять отдельно.

В исходных k, l и [ad](reader-clock.md) по 2 450 шагов без оборванных пар,
по 1 920 без отдельного замера. Последний ID `s8295-chad-pairedcss`.
Первые ошибки в ad — CORE-455 s131, CORE-463 s45, CORE-458 s82,
CORE-464 s142. При чтении и сравнении k и l показаны неполные данные.
В [двух синтетических прогонах](scale.md) на четырёх воркерах по
1 000 вариантов, 4 000 шагов, 2 996 без замера, четыре намеренных
нарушения `shop.record / save / visible / a.visible`. ID
`r-20261225-202752-a55b62` и `r-20261225-202943-b3043e`.
Ни в одном из этих пяти исходных архивов не приписана нулевая длительность.

## Проверки и передача

Независимый разбор текста двух файлов Claude выявил нестабильный порядок
равных групп и ошибочную классификацию противоречивых данных без таймера.
Замечания учтены с оговоркой по реальным k и l. В старом формате при
исчезновении цели могли одновременно отсутствовать время, отпечаток
и причина. Такой случай остаётся неизмеренным. Повреждённые типы
и конфликтующие поля исключены из сумм.

Подготовлены [38 случаев расчёта](../../../../tests/test_timing_fingerprints.py)
и [один новый браузерный случай](../../../../tests/test_private_fingerprints.py)
на замену кнопки и однократное доверенное нажатие. Подсчёт по AST.
Проверены Ruff по 510 файлам, mypy по 155 файлам и шести изменённым файлам
Python, синтаксис скрипта замены кнопки и git diff --check. Выполнены
следующие команды в корне рабочей копии.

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
$files=@('src/testence/dsl/steps.py','src/testence/profiling.py','src/testence/timing.py','src/testence/timing_fingerprints.py','tests/test_timing_fingerprints.py','tests/test_private_fingerprints.py')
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
for f in ['tests/test_timing_fingerprints.py','tests/test_private_fingerprints.py']:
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
sys.path.insert(0,str(Path("src").resolve()))
from testence.evidence import read_serial_ledger
from fingerprint_compare import steps,validate
from testence.profiling import summarize
from testence.timing_fingerprints import FingerprintReads
from fingerprint_trace import verify
for tag in "kl":
    base="s8295-ch"+tag
    name=base+"-pairedcss"
    folder=suite/"runs"/name
    data=json.loads((z/base/name/"fingerprints-cost.json").read_bytes())
    events=list(read_serial_ledger(folder))
    pairs=steps(events)
    assert not data['unmatched']
    for (event,targeted), row in zip(pairs,data["rows"],strict=True):
        validate(row,event,targeted)
    first=FingerprintReads()
    initial=summarize(events,fingerprints=first,limit=1)
    print(tag,'original',first.result(complete=True))
    states={}
    if tag=="l":
        verify(z/base/name,events)
        states=dict(json.loads((z/base/name/"scan-results.json").read_bytes()))
    expected=collections.defaultdict(list)
    for (event,targeted), row in zip(pairs,data["rows"],strict=True):
        if not row["read"]: continue
        if not row["present"]:
            if states.get(event["seq"])!="empty": continue
            event["fingerprint_status"]="empty"
        key=(event.get("operation") or {}).get("method") or "other"
        us=row["read"]//1000
        event["fingerprint_read_us"]=us
        expected[key].append((us,int(not row["present"])))
    reads=FingerprintReads()
    result=summarize(events,fingerprints=reads,limit=1)
    assert result==initial
    report=reads.result(complete=not result['unpaired_or_invalid'])
    print(tag,{k:v for k,v in report.items() if k!='by_method'},report['by_method']['click'])
    for method,samples in expected.items():
        assert report['by_method'][method]==dict(n=len(samples),ms=sum(t[0] for t in samples)/1000,
            empty=sum(t[1] for t in samples),empty_ms=sum(t[0] for t in samples if t[1])/1000,errors=0,error_ms=0)
    assert report['n']==sum(map(len,expected.values()))
    assert report['ms']==sum(t[0] for g in expected.values() for t in g)/1000
    assert report['unmeasured']==(139 if tag=='k' else 0) and report['invalid']==0
    assert report['complete']==(tag=='l')
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
sys.path.insert(0,str(Path("src").resolve()))
from testence import timing
docs=[]
for tag in ("k","l","ad"):
    folder=suite/"runs"/f"s8295-ch{tag}-pairedcss"
    doc=timing.load(folder,profile_limit=1)
    docs.append(doc)
    print(tag,doc['tests'],doc['profile']['steps'],doc['profile']['unpaired_or_invalid'],doc['fingerprint_reads'])
    print([s for s in timing.render(doc,top=1).splitlines() if 'fingerprint' in s])
comparison=timing.compare(*docs[:2])
print([s for s in timing.render(comparison,top=1).splitlines() if 'fingerprint' in s])
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
sys.path.insert(0,str(Path("src").resolve()))
from testence import timing
for channel in ("0-full","0-shell"):
    folder=next((z/"scale306"/channel/"runs").iterdir())
    run=timing.load(folder,profile_limit=1)
    print(folder.name,run["tests"],run["wall_ms"],run["profile"]["steps"],run["fingerprint_reads"])
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast,subprocess
tree=ast.parse(Path("tests/test_private_fingerprints.py").read_text(encoding="utf-8"))
script=next(n.value for n in ast.walk(tree) if isinstance(n,ast.Constant) and isinstance(n.value,str) and "window.clicks =" in n.value)
subprocess.run(["node","--check","-"],input=script.split("<script>")[1].split("</script>")[0].encode(),check=True)
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
```

Нового pytest или запуска браузера нет. На основном ноутбуке фоновые
тесты запрещены. Сверка архивов проверяет расчёт, но не запись в новом
прогоне. Следующая команда для интерактивного запуска сохраняет журналы
в новом каталоге s415. При ошибке разобрать первый сбой до продолжения.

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
$files=@('tests/test_timing_fingerprints.py','tests/test_fingerprint_diagnostics.py','tests/test_private_fingerprints.py','tests/test_fingerprint_reuse.py')
$out="$z/s415-$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    & $tv -B -m pytest -q --testence-headless @files --basetemp="$out/controls" --tb=short *> "$out/controls.log"
    if($LASTEXITCODE){throw 'controls'}
    & $tv -B -m pytest -q --testence-headless tests/test_reference_and_timing.py tests/test_repeated_steps.py tests/test_profiling.py tests/test_ui_table.py tests/test_timing_aggregate.py tests/test_timing_browser.py tests/test_step_operation.py tests/test_evidence.py tests/test_documentation.py tests/test_release_corpus.py --basetemp="$out/regression" --tb=short *> "$out/regression.log"
    if($LASTEXITCODE){throw 'regression'}
} finally {
    $lock.Dispose()
}
```

Затем повторить [масштабный опыт](scale.md) последовательно на родителе
и этой версии в разных каталогах с одинаковой сборкой Chromium, чередуя
порядок пар. Сохранить время команды, байты журналов, статусы всех
вариантов и обязательные видимые проверки. Для этой версии ожидаются
1 000 замеров после клика, 1 996 после успешных проверок текста и
отсутствие замеров на четырёх неудачных шагах. Проверить группировку
по фактическим привязкам. Влияние нового таймера на длительность
и объём журнала ещё не измерено.
