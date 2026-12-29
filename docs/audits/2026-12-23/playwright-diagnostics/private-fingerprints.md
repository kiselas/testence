# S8-414. Текст формы в отпечатке и время выбора

27 декабря 2026 года. Testence от `eb6ef90d12974abbf4edd7d79cb84c35b853afb3`
в `codex/outcome-scopes`. Windows 11, CPython 3.13.11, Node 22.22.0.
[Шесть архивов](reader-clock.md) Testence от `72b8e5f`, NextDish
`135437be8b459b826ef19cc776fbc177b5686580`, изолированный стенд,
Chromium Headless Shell, Playwright 1.62.0, один воркер. Последний ID
`s8295-chad-pairedcss`. В нём подтверждены 20 из 24 сценариев.
Первые ошибки в нарушенных сценариях — CORE-455 s131, CORE-463 s45,
CORE-458 s82, CORE-464 s142. Планы, claim_id, assertion_id, приложение,
тесты NextDish и CI/CD без изменений.

## Где тратится время

Номера всех 2 450 завершений шагов в каждом журнале совпали с порядком
[замеров Playwright](step-clock.md). Ниже только успешные шаги без детей.
Для каждого из 3 720 отпечатков в журнале присутствует именно пустая
строка в поле text. Старый код мог читать текст и передавать его в Python
перед очисткой. Какой текст фактически передавался, по архиву неизвестно.

| Операция | Шагов | Из них с пустым текстом | Время шагов, с | Чтение отпечатка, с |
| --- | ---: | ---: | ---: | ---: |
| fill | 1 986 | 1 986 | 28,701 | 6,412 |
| select по значению | 984 | 984 | 9,992 | 3,545 |
| select по подписи | 138 | 138 | 1,165 | 0,500 |
| expect_value | 612 | 612 | 10,108 | 1,869 |

В 12,326 с входят целиком 3 300 вызовов input_value, 144 evaluate и
276 evaluate_all. Отдельно 769 evaluate_all у expect_value проверяли
само значение и видимость. Все обращения за свежим отпечатком остаются.
Нельзя вычесть 12,326 с из времени прогона или переносить эту цифру
на тысячу тестов. [После кликов](nested-fingerprint.md) из 3 708 шагов
3 180 вернули отпечаток, только шесть с пустым текстом. Обычным кнопкам
сохраняем текст для диагностики.

В test.waits в каждом архиве есть 23 select_label и отсутствует select.
Суммарно 984 вызова выбора по значению заняли 5,931 с в категории other
внутри этих шагов. Два observe_together в каждом прогоне завершились
с outcomes.ok и conditions.mismatch. Эти 120,050 с учитываем отдельно
от успешных проверок. Не сокращаем таймаут для получения выигрыша.

## Изменение и границы

[DSL](../../../../src/testence/dsl/steps.py) ограничивает режим точной
целью на время вызова и восстанавливает прежнее значение в finally.
Сигнатура адаптера прежняя. Если обёртка создаст новую цель, режим
может не дойти до адаптера. Защитная очистка в DSL сохранена.
[Playwright](../../../../src/testence/engine/playwright_cdp.py)
пропускает чтение textContent при сборе приватного отпечатка в прямом,
[изолированном](../../../../src/testence/engine/outcome_snapshot.py)
и резервном пути. [Таблица](../../../../src/testence/engine/table.py)
проверяет видимые ячейки и возвращает отпечаток той же выборки.
Пропускается только дополнительное чтение общего текста таблицы.

У expect_value без привязки изменены автоматическое название, описание
ожидания и диагностика ошибки самого шага. Сравнение точное, новой
привязки к плану нет. В режиме once возможен новый ключ. Остальные
каналы и ограничения описаны в [схеме](../../../ru/evidence-schema.md).
[Статистика](../../../../src/testence/timing_waits.py) теперь включает
выбор по значению, в том числе во втором браузере. При [коллизии](../select/collision.md)
сохраняем единственный вызов и ошибку неверного ответа.

## Выполнено локально

Ruff по 508 файлам, mypy по 154 файлам и семи изменённым файлам Python,
git diff --check, синтаксис восьми выражений JS. Из них одно с ловушкой
на обращение к тексту таблицы. В [новом модуле](../../../../tests/test_private_fingerprints.py)
22 случая по дереву Python. Это статический подсчёт. На основном ноутбуке
фоновые тесты запрещены. Для этой версии нет результата pytest и измерения
ускорения. Предыдущий полный запуск `r-20261226-192432-415196`
[относится к другой версии](reader-schedule.md).

Воспроизведение по синтетическим архивам из корня рабочей копии.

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
def records(tag):
    name="s8295-ch"+tag
    folder=name+"-pairedcss"
    clock=json.loads((z/name/folder/'step-clock.json').read_text())
    with (suite/"runs"/folder/"run.jsonl").open("rb") as stream:
        events=list(map(json.loads,stream))
    starts={(e["proof_id"],e["step"]):e for e in events if e["kind"]=="step.start"}
    ends=[e for e in events if e['kind']=='step.end']
    assert len(ends)==len(clock)==2450
    assert [r[0] for r in clock]==[e['seq'] for e in ends]
    for e,r in zip(ends,clock):
        yield e,r,starts[e["proof_id"],e["step"]]
tags="y z aa ab ac ad".split()
stats=collections.defaultdict(collections.Counter)
slots=collections.defaultdict(set)
for t in tags:
    for e,r,s in records(t):
        op=e.get("operation") or {}
        k=op.get("method")
        if k not in ("select","expect_value","fill","expect_table","click"): continue
        if e.get("status")!="ok" or e.get("children"):continue
        row=stats[(k,op.get("by",""))]
        row["steps"]+=1
        row["ms"]+=e["duration_ms"]
        row["fp"]+=bool(e.get("fingerprint"))
        row["blank"]+=bool(e.get("fingerprint")) and e["fingerprint"]["text"]==""
        slots[k].add((e["case_id"],e["step"]))
        for key,(n,elapsed,error) in r[-1].items():
            row[key]+=n
            row[key+"_ms"]+=elapsed/1e6
            row[key+"_errors"]+=error
for k,row in stats.items():
    print(k,{a:round(b,2) for a,b in row.items() if b})
print({k:len(v) for k,v in slots.items()})
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
sys.path.insert(0,str(Path("src").resolve()))
from testence.evidence import read_run_ledgers
groups=[("nextdish",[suite/'runs'/f's8295-ch{tag}-pairedcss' for tag in "y z aa ab ac ad".split()])]
groups.extend((name,[next((z/'scale306'/name/'runs').iterdir())]) for name in ('0-full','0-shell'))
for folder in groups[0][1]:
    counts=collections.Counter()
    for e in read_run_ledgers(folder):
        if e['kind']=='test.waits':
            for key,v in e["by_op"].items():
                if key in ("select","select_label","observe_together"):
                    counts[key]+=v["n"]
                    if key=="observe_together":
                        counts["ok"]+=v["outcomes"]["ok"]["n"]
                        counts["mismatch"]+=v["conditions"]["mismatch"]["n"]
                        counts["ms"]+=v["conditions"]["mismatch"]["ms"]
    print(folder.name,dict(counts))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import subprocess
sys.path.insert(0,str(Path("src").resolve()))
from testence.engine import outcome_snapshot, table
from testence.engine.playwright_cdp import PlaywrightCdpEngine as E
scripts=[E._FINGERPRINT_FN,E._CURRENT_FINGERPRINT,E._FIRST_FINGERPRINT,E._PRIVATE_FIRST_FINGERPRINT,E._DIRECT_FINGERPRINT,
    outcome_snapshot.SELECTOR.replace("__CURRENT_FINGERPRINT__",E._CURRENT_FINGERPRINT),
    table.SELECTOR.replace("__FINGERPRINT__",E._FINGERPRINT_FN)]
import ast
tree=ast.parse(Path("tests/test_private_fingerprints.py").read_text(encoding="utf-8"))
guard=next(n.value for n in ast.walk(tree) if isinstance(n,ast.Constant) and isinstance(n.value,str) and "__ORIGINAL__" in n.value)
scripts.append(table.SELECTOR.replace("__FINGERPRINT__",guard.replace("__ORIGINAL__",E._FINGERPRINT_FN)))
for value in scripts:
    subprocess.run(["node","--check","-"],input=("("+value.rstrip().removesuffix(";")+"\n);").encode(),check=True)
print(len(scripts),"scripts parsed")
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast,math
for f in ['tests/test_private_fingerprints.py']:
    tree=ast.parse(Path(f).read_text(encoding="utf-8"),feature_version=(3,10))
    sizes={a.targets[0].id:len(a.value.elts) for a in tree.body if isinstance(a,ast.Assign) and isinstance(a.value,ast.Tuple) and isinstance(a.targets[0],ast.Name)}
    cases=[math.prod(sizes[d.args[1].id] if isinstance(d.args[1],ast.Name) else len(d.args[1].elts) for d in n.decorator_list if isinstance(d,ast.Call) and getattr(d.func,"attr","")=="parametrize") for n in tree.body if isinstance(n,ast.FunctionDef) and n.name.startswith("test_")]
    print(f,cases,sum(cases))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@('src/testence/engine/_fingerprint.py','src/testence/engine/outcome_snapshot.py','src/testence/engine/table.py','src/testence/engine/playwright_cdp.py','src/testence/dsl/steps.py','src/testence/timing_waits.py','tests/test_private_fingerprints.py')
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

## Следующий запуск в разрешённой интерактивной сессии

Выполнить последовательно. Требуются прежние исходы по отсутствию,
неоднозначности, несовпадению и изменению DOM, сохранение точного
значения, отсутствие текста уже в ответе движка и один обработчик
изменения при выборе. При расхождении сохранить первый сбой и журнал
в новом каталоге s414. При успехе сопоставить шесть пар на каждом
размере и локаторе. Колонки в fingerprint.log — число вариантов, вид
локатора, номер пары, приватный режим, байты компактного JSON результата,
медиана и p95 в мс. Байты не учитывают транспорт. Первые пять чтений
каждой серии служат прогревом. Отдельно потребуется замер полного
прогона с прежними проверками и без одновременных тяжёлых нагрузок.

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
$files=@('tests/test_private_fingerprints.py','tests/test_ui_select.py','tests/test_diagnostic_preview.py','tests/test_fingerprint_diagnostics.py')
$out="$z/s414-$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    & $tv -B -m pytest -q --testence-headless @files --basetemp="$out/controls" --tb=short *> "$out/controls.log"
    if($LASTEXITCODE){throw 'controls'}
    & $tv -B -m pytest -q --testence-headless tests/test_fingerprint_reuse.py tests/test_nested_row_fingerprint.py tests/test_role_detachment.py tests/test_attribute_wait.py tests/test_ui_table.py tests/test_dsl_readers.py tests/test_secondary_waits.py tests/test_timing_aggregate.py tests/test_timing_browser.py tests/test_step_operation.py tests/test_documentation.py tests/test_release_corpus.py --basetemp="$out/regression" --tb=short *> "$out/regression.log"
    if($LASTEXITCODE){throw 'regression'}
@'
import json, statistics, time
from testence.engine import Target
from testence.engine._fingerprint import private_target
from testence.engine.playwright_cdp import PlaywrightCdpEngine
e = PlaywrightCdpEngine(headed=False,debug_port=0)
try:
    e.start()
    for count in (1, 2000):
        e.native_page().set_content('<select id="slot" aria-label="Slot">'+
            ''.join(f'<option value="{i}">Synthetic option {i}</option>' for i in range(count))+'</select>')
        for target in (Target("css","#slot"), Target("role","combobox",name="Slot")):
            ref=e.element_fingerprint(target)
            assert ref["id"]=="slot" and ref["text"].startswith("Synthetic option 0")
            for rep in range(6):
                for private in ([True,False] if rep%2 else [False,True]):
                    expected={**ref,"text":""} if private else ref
                    ms=[]
                    for i in range(55):
                        start=time.perf_counter_ns()
                        if private:
                            token=private_target.set(target)
                            try:
                                raw=e.element_fingerprint(target)
                            finally:
                                private_target.reset(token)
                        else:
                            raw=e.element_fingerprint(target)
                        elapsed=(time.perf_counter_ns()-start)/1e6
                        assert raw==expected
                        if i>=5: ms.append(elapsed)
                    size=len(json.dumps(raw,separators=(",",":")).encode())
                    print(count,target.kind,rep,private,size,statistics.median(ms),sorted(ms)[47])
finally:
    e.stop()
'@ | & $tv -B - *> "$out/fingerprint.log"
    if($LASTEXITCODE){throw 'paired reads'}
} finally {
    $lock.Dispose()
}
```
