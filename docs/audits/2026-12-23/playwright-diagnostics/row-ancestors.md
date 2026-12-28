# S8-416. Контейнер между маркером и строкой

27 декабря 2026 года. Testence от `becb7fa0fb5db4a6b529d34f806ea5d272a5580d`
в `codex/outcome-scopes`. Windows 11, CPython 3.13.11, Node 22.22.0.
NextDish `135437be8b459b826ef19cc776fbc177b5686580`, без изменения
планов, claim_id, assertion_id, приложения, его тестов и CI/CD.
Продолжение [разбора вложенных строк](nested-fingerprint.md)
и [измерения свежих чтений](fingerprint-timing.md).

## Полевая выборка

[Шесть архивов](reader-clock.md) от `72b8e5f` на изолированном стенде,
Chromium Headless Shell, Playwright 1.62.0, один исполнитель. Последний
ID `s8295-chad-pairedcss`. В нём 20 подтверждённых и четыре нарушенных
сценария. Первые ошибки — CORE-455 s131, CORE-463 s45, CORE-458 s82,
CORE-464 s142. Сверены номера всех 2 450 завершений шагов в каждом
журнале с [измерениями Playwright](step-clock.md).

В 23 из 24 сценариев каждого повтора было три клика по кнопке с одним
именем внутри трёх **разных** строк. Перед каждым кликом предыдущий
завершённый шаг без детей был fill. Между первым и вторым кликом четыре
таких шага, между вторым и третьим пять. В каждой позиции внутри прогона
один и тот же родительский селектор. По этой записи нельзя разделить
влияние позиции, конкретной строки и работы приложения.

| Номер в попытке | Пар | Сумма click, мс | Медиана click, мс | Сумма чтений, мс | Медиана чтения, мс |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 | 138 | 8 859,803 | 65,707 | 2 428,874 | 17,217 |
| 2 | 138 | 5 145,691 | 37,030 | 477,796 | 3,316 |
| 3 | 138 | 5 089,841 | 36,722 | 476,531 | 3,247 |

Все 414 чтений в архиве сделаны через evaluate_all до S8-397.
В каждом случае одно действие и одно чтение без ошибок, получен отпечаток
кнопки. Эти времена не измеряют ни предыдущую замену поиска S8-397,
ни новую. Нельзя считать 3,383 с ожидаемым выигрышем.

## Изменение

В локальном coreBundle.js SHA-256
`3258d1cf334c6afc95f22aa9c292436cb976b391e0437f1359c83b84f0cb9d66`
функция _queryCSS запрашивает совпадения и при обходе теневых деревьев
ищет все потенциальные хосты. В _matchesSimple сам корень области
исключается, _matchesCSS использует matches. Пересечение internal:and
сохраняет порядок правого операнда.

[Поиск](../../../../src/testence/engine/outcome_snapshot.py) ограничен
уже распознанной формой родителя вида
`.row:has(.source span:text-is("Item 1"))`. Для каждого найденного
маркера поднимаемся по цепочке его строгих предков. После первого
подходящего контейнера собираем все элементы выше него. Строгие предки
любого следующего подходящего контейнера уже входят в этот набор.
Сам контейнер не включается на основании собственного совпадения.
Пересечение со всеми строками оставляет исходный порядок Playwright
и все возможные строки. Подпись, роль и имя определяет дочерний локатор.
Убраны отдельный поиск контейнера по документу, промежуточное пересечение
и второй подъём. Число обращений Python к браузеру остаётся тем же.

Переход к хосту разрешён только для ShadowRoot. Свойство документа host
и одноимённые поля форм могут затенять DOM-свойства. Для подъёма
используется геттер родителя из прототипа Node, для проверки контейнера
метод прототипа Element. Сохраняется ссылка на геттер, без сохранения узлов
или результатов. Защита подъёма распространяется и на простые маркеры.
Изменение применяется к диагностике в основной странице. Защитные условия
для версии, явной позиции, трассировки и фреймов сохранены. Действия
используют исходный локатор без нового разрешения, попыток и force.

## Выполнено

Ruff по 510 файлам и отдельно по изменённым файлам, mypy по 155 и трём
файлам соответственно, разбор AST Python 3.10, синтаксис семи выражений
JavaScript и git diff --check. [В тестах](../../../../tests/test_nested_row_fingerprint.py)
добавлены 12 случаев по статическому подсчёту. Сверены архивы и код драйвера.
Команды из корня рабочей копии.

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
$files=@('src/testence/engine/outcome_snapshot.py','tests/test_nested_row_fingerprint.py',"$p/nested_fingerprint.py")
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
for f in ['tests/test_nested_row_fingerprint.py']:
    tree=ast.parse(Path(f).read_text(encoding="utf-8"),feature_version=(3,10))
    sizes={a.targets[0].id:len(a.value.elts) for a in tree.body if isinstance(a,ast.Assign) and isinstance(a.value,ast.Tuple) and isinstance(a.targets[0],ast.Name)}
    cases=[math.prod(sizes[d.args[1].id] if isinstance(d.args[1],ast.Name) else len(d.args[1].elts) for d in n.decorator_list if isinstance(d,ast.Call) and getattr(d.func,"attr","")=="parametrize") for n in tree.body if isinstance(n,ast.FunctionDef) and n.name.startswith("test_") and n.name in {'test_container_lookup_uses_one_parent_walk_per_marker','test_container_can_itself_be_a_row_below_a_second_container','test_container_and_row_on_opposite_sides_of_shadow_boundary','test_parent_walk_does_not_follow_named_html_properties','test_ancestor_filter_is_fresh_after_the_click_moves_the_marker'}]
    print(f,cases,sum(cases))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast,subprocess
sys.path.insert(0,str(Path("src").resolve()))
from testence.engine import outcome_snapshot
from testence.engine.playwright_cdp import PlaywrightCdpEngine as E
expressions=[outcome_snapshot.SELECTOR.replace("__CURRENT_FINGERPRINT__",E._CURRENT_FINGERPRINT)]
for f in [p/"nested_fingerprint.py",Path("tests/test_nested_row_fingerprint.py"),Path("src/testence/engine/outcome_snapshot.py")]:
    tree=ast.parse(f.read_text(encoding="utf-8"),feature_version=(3,10))
    for node in ast.walk(tree):
        if not isinstance(node,ast.Constant) or not isinstance(node.value,str): continue
        if "<script>" in node.value and "</script>" in node.value:
            expressions.append("() => {"+node.value.split("<script>")[1].split("</script>")[0]+"}")
        elif "=>" in node.value and ("host_is_container" in node.value or "host.shadowRoot" in node.value or "onHost" in node.value or "document.host" in node.value):
            expressions.append(node.value)
for expression in expressions:
    subprocess.run(["node","--check","-"],input=("("+expression+"\n);").encode(),check=True)
print(len(expressions),"scripts parsed")
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
bundle=Path(".venv/Lib/site-packages/playwright/driver/package/lib/coreBundle.js")
import hashlib
print(hashlib.sha256(bundle.read_bytes()).hexdigest())
src=bundle.read_text(encoding="utf-8").replace("\\n","\n")
for key in ["  _matchesCSS(element, css) {","  _queryCSS(context, css) {","  _matchesParents(element, selector, index, context) {","var hasEngine", 'part.name === "internal:and"','_matchesSimple(element, simple, context) {']:
    idx=src.find(key,920000)
    print(key,idx,src[idx:idx+740] if idx!=-1 else "")
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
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
import ast,statistics
sys.path.insert(0,str(Path("src").resolve()))
from testence.engine.outcome_snapshot import _OWNER
from testence.engine.playwright_wait import scan_css_syntax
slots=collections.defaultdict(list)
per_case=collections.defaultdict(list)
labels=collections.defaultdict(collections.Counter)
seen=collections.defaultdict(set)
transitions=collections.Counter()
ordered=collections.defaultdict(list)
types=collections.Counter()
for tag in tags:
    order=collections.Counter()
    for e,r,s in records(tag):
        target=s.get("target") or ""
        key=(tag,e.get('proof_id'))
        if not e.get("children"): ordered[key].append((e.get("operation") or {}).get("method") or "other")
        if " within=(css=" not in target or not target.endswith(")"): continue
        owner=ast.literal_eval(target.split(" within=(css=",1)[1][:-1])
        part=_OWNER.fullmatch(owner)
        if not part or not part[2] or not scan_css_syntax(owner): continue
        method=(e.get("operation") or {}).get("method")
        types[method]+=1
        if method!="click": continue
        assert e["status"]=="ok" and not e["children"] and e["fingerprint"]["tag"]=="button"
        assert part.groups()[:2]==(".banquet-row",".banquet-source")
        assert part[3].startswith('span:text-is(') and target.startswith("role='button' name=")
        timings=r[-1]
        assert set(timings)=={"click","evaluate_all"}
        assert all(n==1 and not error for n,elapsed,error in timings.values())
        order[e['case_id']]+=1
        pos=order[e['case_id']]
        labels[pos][target.split(" within=(")[0]]+=1
        seen[pos].add((tag,owner))
        per_case[key].append((owner,target, len(ordered[key])))
        transitions[(pos,ordered[key][-2] if len(ordered[key])>1 else None)]+=1
        slots[order[e['case_id']]].append((timings["click"][1]/1e6,timings["evaluate_all"][1]/1e6))
    assert len(order)==23 and set(order.values())=={3}
print(types)
for pos,samples in slots.items():
    print(pos,len(samples),[(round(sum(v),3),round(statistics.median(v),3)) for v in zip(*samples)])

print("unique label distributions",[(pos,sorted(counter.values()),len(seen[pos])) for pos,counter in labels.items()])
print("prev",transitions)
print("distinct owners and targets per case",collections.Counter((len(set(a for a,_,_ in items)),len(set(b for _,b,_ in items))) for items in per_case.values()))
print("steps between clicks",collections.Counter((items[1][2]-items[0][2]-1,items[2][2]-items[1][2]-1) for items in per_case.values()).most_common(8))
print("label intersection counts",[(a,b,len(set(labels[a]) & set(labels[b]))) for a,b in [(1,2),(2,3),(1,3)]])
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
```

## Следующий контроль

В этой ревизии нет нового запуска pytest и Chromium. Фоновые тесты
на основном ноутбуке запрещены. В интерактивной сессии проверить
точный порядок и ID, перенос маркера, двойную роль контейнера и строки,
скрытые и соседние маркеры, открытые теневые деревья, именованные поля
и удаление. При неоднозначности не должно быть ни одного события ввода.
При ошибке остановиться на первом сбое и открыть журнал в каталоге s416.

[Парный опыт](nested_fingerprint.py) по умолчанию сравнивает нативный
evaluate_all с новым поиском. В режиме --container базовая сторона
использует прежнюю схему с отдельным поиском контейнера и тем же
защищённым подъёмом, что у кандидата. Сравнение изолирует смену плана
поиска. Порядок сторон меняется. На каждый размер 10, 100, 500 и состояние
списка приходится одна прогревочная и 20 измеряемых пар в каждом запуске.
Ожидается равенство с нативным отпечатком и единственное доверенное
событие при клике. Времена чтения и действия с чтением оценить отдельно.
Положительная экономия в одной группе не гарантирует ускорения прогона.
Дальше поменять порядок трёх маркеров и проверить эффект первого изменения.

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
$files=@('tests/test_nested_row_fingerprint.py','tests/test_fingerprint_reuse.py','tests/test_private_fingerprints.py','tests/test_timing_fingerprints.py')
$out="$z/s416-$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    & $tv -B -m pytest -q --testence-headless @files --basetemp="$out/controls" --tb=short *> "$out/controls.log"
    if($LASTEXITCODE){throw 'controls'}
    & $tv -B -m pytest -q --testence-headless tests/test_role_detachment.py tests/test_fingerprint_diagnostics.py tests/test_playwright_wait.py tests/test_diagnostic_preview.py tests/test_ui_select.py tests/test_ui_table.py tests/test_step_operation.py tests/test_documentation.py tests/test_release_corpus.py --basetemp="$out/regression" --tb=short *> "$out/regression.log"
    if($LASTEXITCODE){throw 'regression'}
    $env:PYTHONPATH="$fw/src;$fw"
    foreach ($pair in @("native","container")) {
        foreach ($order in @("forward","reverse")) {
            $options=@()
            if ($pair -eq "container") { $options+='--container' }
            if ($order -eq "reverse") { $options+='--reverse' }
            & $tv -B -u "$p/nested_fingerprint.py" "$out/$pair-$order" @options *> "$out/$pair-$order.log"
            if ($LASTEXITCODE) {throw "$pair-$order"}
        }
    }
} finally {
    $lock.Dispose()
}
```
