# S8-417. Почему первый выбор из каталога стоит дороже

27 декабря 2026 года. Testence от `ec7a2d2306cb4d5d96bbf04d359f3d654a3bc1b4`,
ветка `codex/outcome-scopes`. Windows 11, CPython 3.13.11, Node 22.22.0.
NextDish `135437be8b459b826ef19cc776fbc177b5686580`. Рабочий движок,
приложение, планы, привязки и настройки CI/CD сохранены.
Продолжение [наблюдения за тремя строками](row-ancestors.md).

## Вывод для оптимизации

Во всех 138 тройках первый клик был медленнее среднего двух следующих.
Наибольшее расхождение внутри клика возникло между началом вызова драйвера
и первой попыткой действия. Во всех 414 случаях зарегистрированы ровно
одна попытка, один проход проверки состояния и один ввод. Повторных
действий нет. Предварительный поиск локатора мог ожидать появления
элемента. Нельзя приписать всю разницу конкретному селектору.

В [архивах](reader-clock.md) использовались Testence от `72b8e5f`,
Playwright 1.62.0, Chromium Headless Shell, один воркер и синтетические
данные. Сопоставлены [команды драйвера](click_compare.py),
[замеры вызовов](step-clock.md) и [отпечатки](fingerprint_compare.py).
В каждом прогоне сверены 2 450 шагов и 618 кликов движка. Отобраны
23 последовательности по три строки в каждом из шести запусков.
Последний ID `s8295-chad-pairedcss`, 20 подтверждённых и четыре нарушенных
сценария. Первые ошибки — CORE-455 s131, CORE-463 s45, CORE-458 s82,
CORE-464 s142.

Все времена в таблице в мс. Последний столбец — медиана разностей
«первое значение минус среднее двух следующих» внутри попытки.
Остальные три столбца — медианы по номеру. Строки перекрываются.

| Интервал | Первый | Второй | Третий | Парная разность |
| --- | ---: | ---: | ---: | ---: |
| До первой попытки, включая разрешение адреса | 33,404 | 2,947 | 2,952 | +30,522 |
| Проверка видимости, доступности и стабильности | 22,117 | 25,444 | 24,893 | −3,446 |
| Полный click движка | 65,776 | 37,103 | 36,798 | +27,802 |
| Свежее чтение отпечатка движком | 17,312 | 3,394 | 3,331 | +13,781 |
| Весь шаг | 83,673 | 40,917 | 40,688 | +42,283 |

Сумма парных разностей за шесть прогонов для всего шага составила
5 698,856 мс. Для чтения после действия — 1 952,557 мс. В отличие от
S8-416 замеры включают обвязку движка вокруг вызовов Playwright.
Разница между позициями не является оценкой ускорения.

В `tests_e2e/testence/test_banquet_template.py` функция configure_template
сначала заполняет название и добавляет первое блюдо. Дальше между
выборами идут редактирование единицы, категории, правила и полей
количества в уже созданной группе. По журналам все 138 первых вводов
перед кликом были вне строки, все 276 последующих — с областью within.
В `frontend/src/views/banquets/BanquetTemplate.vue` загрузка каталога
запускается при монтировании. Выбор добавляет поля и отключает кнопку.
Журнал net содержит один успешный GET каталога в 132 попытках и пять
в шести. Точное время ответа и появления строки в DOM неизвестно.
Эти данные не доказывают, что причина в сети. Следующий полевой замер
должен сопоставить завершение ответа, появление доступной кнопки и
доверенный ввод в системе часов одного документа. Не добавлять ожидание
готовности перед кликом для улучшения его отдельной метрики.

## Контролируемый опыт

[Стенд](row_order.py) изолирует три фактора. Это позиция действия,
положение выбранной строки в списке и готовность каталога. Для списков
из 10, 100 и 500 строк используются первая, средняя и последняя строки.
Для каждого размера каталог либо уже доступен, либо строится по таймеру
через 30 мс после ввода названия. Задержка относится к синтетической
странице. Бюджет действий в обоих режимах одинаковый. Нет запроса числа
строк, предварительной прокрутки или ожидания перед кликом.

Две стороны отличаются способом получения отпечатка кнопки. База
использует нативный локатор с evaluate_all. Вторая сторона использует
один подъём от маркера. Обе стороны вызывают тот же строгий клик.
Проверяются ID заменённой кнопки, видимый точный текст Added с номером
из набора, отключение выбранных кнопок, ввод в созданные поля и адресаты
всех доверенных событий. Проверка связана с claim_id `row` и assertion_id
`added-<номер>`. Сравниваются записи assertion и результат ui_steps.
Это изолированный контроль DSL без заявления о приёмке приложения.

На каждый размер и режим готовности предусмотрены прогревочная пара
и 12 измеряемых пар. Все шесть перестановок выполняются по два раза
с противоположным порядком сторон. В каждой ячейке «маркер × позиция»
по четыре наблюдения на сторону. Прогрев входит в проверку правильности.
Медианы действия, чтения, шага и цикла с контролем и вводом учитываются
отдельно. Итоговое время включает ввод названия и все три цикла, без
построения исходной страницы и последующего чтения журнала.
В браузере измеряются времена появления каталога относительно ввода
и первого события клика относительно появления каталога.

Для каждой стороны обязательны три отрицательных контроля. При дубле
ожидается строгая ошибка до ввода. При старом тексте и результате чужой
строки требуется ошибка видимой проверки после единственного клика.
Неправильный тип сбоя или пропущенный дефект останавливает опыт.

## Выполнено

Выполнена повторная сверка архивов. Прошли Ruff по стенду и 510 файлам
проекта, mypy по 155 файлам и отдельно по стенду, синтаксис Python 3.10,
node --check и git diff --check. Фоновые тесты на основном ноутбуке
исключены. Нет новых результатов pytest, запусков стенда и оценки ускорения.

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
def records(root,events):
    clock=json.loads((root/'step-clock.json').read_text())
    starts={(e["proof_id"],e["step"]):e for e in events if e["kind"]=="step.start"}
    ends=[e for e in events if e['kind']=='step.end']
    assert len(ends)==len(clock)==2450
    assert [r[0] for r in clock]==[e['seq'] for e in ends]
    for e,r in zip(ends,clock):
        yield e,r,starts[e["proof_id"],e["step"]]
tags="y z aa ab ac ad".split()
import ast,statistics
from contextlib import redirect_stdout
import io
sys.path.insert(0,str(Path("src").resolve()))
from testence.evidence import read_serial_ledger
from click_compare import receipts
from fingerprint_compare import steps,validate
from testence.engine.outcome_snapshot import _OWNER
from testence.engine.playwright_wait import scan_css_syntax
slots=collections.defaultdict(list)

calls=collections.Counter()
fields=collections.Counter()
triples=collections.defaultdict(list)
for tag in tags:
    name="s8295-ch"+tag
    folder=name+"-pairedcss"
    root=z/name/folder
    events=list(read_serial_ledger(suite/"runs"/folder))
    with redirect_stdout(io.StringIO()):
        phases,clicks=receipts(root,events)
    assert len(phases)==len(clicks)==618
    by_seq={e['seq']:item for e,item in zip(clicks,phases,strict=True)}
    measured=json.loads((root/"fingerprints-cost.json").read_bytes())
    assert measured["unmatched"]==0
    fp={}
    for (event,targeted), row in zip(steps(events),measured["rows"],strict=True):
        validate(row,event,targeted)
        fp[event['seq']]=row
    net={e["proof_id"]:e["reads"] for e in events if e["kind"]=="net"}
    assert len(net)==24
    order=collections.Counter()
    prev={}
    for e,r,s in records(root,events):
        target=s.get("target") or ""
        key=e["proof_id"]
        previous=prev.get(key)
        if not e.get('children'): prev[key]=(e,r,s)
        if " within=(css=" not in target or not target.endswith(")"): continue
        owner=ast.literal_eval(target.split(" within=(css=",1)[1][:-1])
        part=_OWNER.fullmatch(owner)
        if not part or not part[2] or not scan_css_syntax(owner): continue
        assert e["operation"]["method"]=="click" and not e["children"] and e["status"]=="ok"
        assert part.groups()[:2]==(".banquet-row",".banquet-source")
        assert part[3].startswith('span:text-is(') and target.startswith("role='button' name=")
        costs,marks=by_seq[e['seq']]
        assert set(r[-1])=={"click","evaluate_all"} and all(n==1 and not err for n,_,err in r[-1].values())
        assert previous[0]["operation"]["method"]=="fill" and previous[0]["status"]=="ok"
        assert e["fingerprint"]["tag"]=="button"
        read=fp[e["seq"]]
        assert read["present"] and read["read"]>=r[-1]["evaluate_all"][1] and read["scoped"]
        assert costs.total()>=r[-1]["click"][1] and costs.total()+read["ns"]<=r[1]+51000
        order[key]+=1
        pos=order[key]
        assert marks==dict.fromkeys(('attempt','begin','check','done','end','input','ready','settled'),1)
        if pos==1:
            calls[sum(v["n"] for v in net[key] if v["method"]=="GET" and v["status"]==200 and v["path"].endswith("/catalog"))]+=1
        assert ("within=" in previous[2]["target"])==(pos!=1)
        fields[pos,"within=" in previous[2]["target"]]+=1
        slots[pos].append(dict(**costs,click=costs.total(),read=read['read'],before=previous[1][1],fill=previous[1][-1]["fill"][1],postfill=fp[previous[0]["seq"]]["read"],step=r[1]))
        triples[tag,key].append(slots[pos][-1])
    assert len(order)==23 and set(order.values())=={3}
assert len(triples)==138
print("calls",calls,"labels",fields)
for metric in ("seek","states","read","click","step"):
    diffs=[a[metric]-(b[metric]+c[metric])/2 for a,b,c in triples.values()]
    print(metric,len(diffs),sum(d>0 for d in diffs),round(statistics.median(diffs)/1e6,3),round(sum(diffs)/1e6,3))
for pos,samples in slots.items():
    print(pos,len(samples),[(k,round(sum(v)/1e6,2),round(statistics.median(v)/1e6,3)) for k in samples[0] for v in [[s[k] for s in samples]]])
print("total extra ns first vs mean of next two")
for metric in ("pre","input","point","host","finish","signals","before","fill","postfill"):
    diffs=[a[metric]-(b[metric]+c[metric])/2 for a,b,c in triples.values()]
    print(metric,sum(diffs))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast,subprocess
file=p/"row_order.py"
tree=ast.parse(file.read_text(encoding="utf-8"),feature_version=(3,10))
app=next(n.value for n in ast.walk(tree) if isinstance(n,ast.Constant) and isinstance(n.value,str) and "<script>" in n.value)
script=app.split("<script>")[1].split("</script>")[0]
assert script.count("CONFIG")==1
subprocess.run(["node","--check","-"],input=script.replace("CONFIG",'[10,30,""]').encode(),check=True)
print("Python and JS syntax OK")
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("$p/row_order.py")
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

## Следующий запуск

Команды для интерактивного запуска из корня рабочей копии. В каталоге
s417 сохранить журналы controls, regression, forward, reverse. Для каждой
стороны порядка в отдельной папке будут samples.json и steps/run.jsonl.
При первом сбое сохранить исходное состояние без повтора действия.
После двух порядков сравнить полное время пар и разброс по позициям
в каждом размере, особенно на коротком списке.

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
$out="$z/s417-$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    & $tv -B -m pytest -q --testence-headless @files --basetemp="$out/controls" --tb=short *> "$out/controls.log"
    if($LASTEXITCODE){throw 'controls'}
    & $tv -B -m pytest -q --testence-headless tests/test_role_detachment.py tests/test_fingerprint_diagnostics.py tests/test_playwright_wait.py tests/test_diagnostic_preview.py tests/test_ui_select.py tests/test_ui_table.py tests/test_step_operation.py tests/test_documentation.py tests/test_release_corpus.py --basetemp="$out/regression" --tb=short *> "$out/regression.log"
    if($LASTEXITCODE){throw 'regression'}
    $env:PYTHONPATH="$fw/src;$fw"
    & $tv -B -u "$p/row_order.py" "$out/forward" *> "$out/forward.log"
    if($LASTEXITCODE){throw 'forward'}
    & $tv -B -u "$p/row_order.py" "$out/reverse" --reverse *> "$out/reverse.log"
    if($LASTEXITCODE){throw 'reverse'}
} finally {
    $lock.Dispose()
}
```
