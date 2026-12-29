# S8-397. Отпечаток кнопки в строке с вложенным маркером

27 декабря 2026 года. Testence от `20847a9c7e90a850922cd7c7b41dcf0a20eb345a`,
ветка `codex/outcome-scopes`. Windows 11, CPython 3.13.11. NextDish
`135437be8b459b826ef19cc776fbc177b5686580`. Шесть [архивов](reader-clock.md)
на изолированном стенде с синтетическими данными, Chromium Headless Shell,
Playwright 1.62.0, один воркер. Последний ID `s8295-chad-pairedcss`.
Планы, приложение, тесты NextDish и CI/CD без изменений.

## Где тратится время

Сверены 2 450 номеров завершённых шагов в каждом журнале с
[замерами Playwright](step-clock.md). Во всех шести совпадает порядок
618 действий `click` по паре case_id и step. Родительские шаги
и нажатия вне DSL исключены. Для каждого действия в замере есть один
вызов click и одно дополнительное чтение. Внутренние таймеры Playwright
дали за шесть прогонов 164,410 с на клики, 14,266 с на последующие
чтения и 1,497 с остатка от 180,173 с шагов. В [отчёте движка](row-samples.md)
границы другие, там 164,566 с в вызовах click.

Из 3 708 чтений 3 144 выполнены через input_value, 150 через evaluate
и 414 через evaluate_all. Для последних совпала форма адреса кнопки
по роли в области `.banquet-row:has(.banquet-source span:text-is("…"))`.
Все 414 дали отпечаток кнопки, новый шаблон распознал их по сохранённому
описанию. Старый шаблон не принял ни один. При повторном запуске нужно
также проверить фактическую версию, исходный локатор и область страницы.

| Архив | Сумма 69 чтений, мс | Медиана, мс | p95, мс |
|---|---:|---:|---:|
| y | 556,588 | 3,548 | 19,443 |
| z | 568,772 | 3,788 | 19,287 |
| aa | 579,953 | 3,836 | 20,855 |
| ab | 581,516 | 3,701 | 19,790 |
| ac | 546,604 | 3,487 | 18,460 |
| ad | 549,768 | 3,641 | 19,319 |

В 23 сценариях каждого прогона по три чтения. Первые 138 заняли
2 428,874 мс, вторые 477,797 мс, третьи 476,531 мс. Медианы по позиции
17,217, 3,316 и 3,247 мс. В первом наборе шаги s12 и s14.
Итого 3,383 с, или 23,7% времени дополнительных чтений и 1,88% времени
этих шагов с кликом. Это исходная стоимость участка. Неизвестно, сколько
времени ушло на обновление приложения, поиск и передачу ответа по отдельности.
Переносить эту долю на полный прогон или тысячу тестов нельзя.

## Почему важен контейнер

В установленном `playwright/driver/package/lib/coreBundle.js` версии 1.62.0
(SHA-256 `3258d1cf334c6afc95f22aa9c292436cb976b391e0437f1359c83b84f0cb9d66`)
`hasEngine` выполняет вложенный запрос в области каждого кандидата.
Для комбинатора потомка `_matchesParents` идёт по предкам, а `_matchesSimple`
исключает сам корень области. `internal:and` фильтрует правую часть.
Отсюда два требования к [поиску](../../../../src/testence/engine/outcome_snapshot.py).

1. Найти все точные маркеры штатным селектором. Из их строгих предков
   выбрать подходящие контейнеры, затем из строгих предков контейнеров
   выбрать строки. Саму строку в роли контейнера, родителя вне строки
   и контейнер в соседней ветке принимать нельзя.
2. Сохранить нативный порядок строк правым операндом пересечения.
   Учитывать все вложенные строки и открытые теневые деревья.
   Подпись, роль и поле внутри выбирает исходный дочерний локатор.

Новая форма применяется только при сборе отпечатка в основном документе.
Действие, подтверждение результата и явный CSS без within остаются на
своих путях. Для режима трассировки, других версий, явных позиций,
сложных цепочек и неподдерживаемой грамматики остаётся прежнее чтение.
Повтор после ошибки исключён. У предыдущих опытов [с действием](row-scope.md)
и [исчезновением кнопки](click-boundary.md) другие условия и границы.

## Что удалось проверить

Выполнены разбор сохранённых данных, Ruff по изменённым файлам и
498 файлам проекта, mypy по 153 файлам, синтаксис Python 3.10 и проверка
разницы Git. Статический подсчёт даёт 35 [новых случаев](../../../../tests/test_nested_row_fingerprint.py).
Запуска pytest и проверки браузера на этой ревизии нет. На основном
ноутбуке фоновые тесты исключены, Laptop-2 при сверке недоступен.
Последний прежний полный запуск `r-20261226-192432-415196`
[на другой ревизии](reader-schedule.md) не подтверждает результат.
Первые известные нарушения сценариев архива остаются CORE-455 s131,
CORE-463 s45, CORE-458 s82 и CORE-464 s142. Этот опыт проверяет
диагностику. Для него не менялись claim_id и assertion_id.

Команды в PowerShell из D:/Projects/testence-s873. Чтобы не использовать
повреждённый основной кеш mypy, указан отдельный каталог.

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
def files(t):
    key="s8295-ch"+t
    return z/key/(key+"-pairedcss"),suite/"runs"/(key+"-pairedcss")/"run.jsonl"
def records(tag):
    root,log=files(tag)
    raw=json.loads((root/'step-clock.json').read_text())
    events=list(map(json.loads,log.open("rb")))
    ends=[e for e in events if e['kind']=='step.end']
    assert len(ends)==len(raw)==2450
    assert [r[0] for r in raw]==[e['seq'] for e in ends]
    return list(zip(ends,raw))
tags="y z aa ab ac ad".split()
import re
def alltargets(t):
    events=list(map(json.loads,files(t)[1].open("rb")))
    starts={(e["proof_id"],e["step"]):e["target"] for e in events if e["kind"]=="step.start"}
    for e,r in records(t):
        if (e.get("operation") or {}).get("method")!="click": continue
        yield e,r,starts[e["proof_id"],e["step"]]
sys.path.insert(0,str(Path("src").resolve()))
from testence.engine.outcome_snapshot import _OWNER,_LIST
from statistics import median,quantiles
import ast,hashlib
bundle=Path(".venv/Lib/site-packages/playwright/driver/package/lib/coreBundle.js")
print("Driver",hashlib.sha256(bundle.read_bytes()).hexdigest())
total=collections.Counter()
shapes=collections.Counter()
bins=collections.defaultdict(list)
per_run=[]
by_slot=collections.defaultdict(list)
ids=None
for t in tags:
    current=[]
    readings=[]
    unique=set()
    position=collections.Counter()
    for e,r,s in alltargets(t):
        assert e["status"]=="ok" and e["depth"]>=0
        data=r[-1]
        assert len(data)==2 and data["click"][0]==1 and data["click"][2]==0
        other,=set(data)-{"click"}
        assert data[other][0]==1 and data[other][2]==0
        total.update(dict(click=data["click"][1],diagnostic=data[other][1],
            residual=r[1]-data["click"][1]-data[other][1],step=r[1]))
        shapes[other]+=1
        current.append((e["case_id"],e["step"]))
        if other!="evaluate_all":
            continue
        assert s.startswith("role='button' name=") and s.endswith(")")
        owner=ast.literal_eval(s.split(" within=(css=",1)[1][:-1])
        parts=_OWNER.fullmatch(owner)
        assert not _LIST.fullmatch(owner) and parts and parts.groups()[:2]==(".banquet-row",".banquet-source")
        assert parts[3].startswith("span:text-is(") and ">>" not in owner
        assert e["fingerprint"]["tag"]=="button"
        unique.add(owner)
        readings.append(data[other][1])
        position[e['case_id']]+=1
        by_slot[position[e['case_id']]].append(readings[-1])
        bins[e["step"]].append(data[other][1])
    assert len(position)==23 and set(position.values())=={3}
    assert len(set(current))==len(current)==618 and len(readings)==69
    assert ids is None or ids==current
    ids=current
    per_run.append(sum(readings))
    print(t,len(unique),round(sum(readings)/1e6,3),round(median(readings)/1e6,3),
        round(quantiles(readings,n=100,method="inclusive")[94]/1e6,3))
print(dict(shapes),dict(total),sum(per_run))
print([(k,len(v),round(sum(v)/1e6,2)) for k,v in sorted(bins.items(),key=lambda kv:-sum(kv[1]))[:6]])
for k,v in by_slot.items(): print(k,len(v),sum(v)/1e6,median(v)/1e6)
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archives'}
$files=@('src/testence/engine/outcome_snapshot.py',"$p/nested_fingerprint.py",'tests/test_nested_row_fingerprint.py')
& .venv/Scripts/ruff.exe format --no-cache @files
if($LASTEXITCODE){throw 'format'}
& .venv/Scripts/ruff.exe check --no-cache @files
if($LASTEXITCODE){throw 'ruff'}
git diff --check
@'
from pathlib import Path
import ast,math,sys
for file in sys.argv[1:]:
    tree=ast.parse(Path(file).read_text(encoding="utf-8"),feature_version=(3,10))
counts=[math.prod(len(d.args[1].elts) for d in s.decorator_list if isinstance(d,ast.Call)
            and isinstance(d.func,ast.Attribute) and d.func.attr=="parametrize")
        for s in tree.body if isinstance(s,ast.FunctionDef) and s.name.startswith("test_")]
print(counts,sum(counts))
'@ | & $tv - @files
if($LASTEXITCODE){throw 'syntax'}
& .venv/Scripts/ruff.exe format --check --no-cache src tests bench scripts examples
if($LASTEXITCODE){throw 'format all'}
& .venv/Scripts/ruff.exe check --no-cache src tests bench scripts examples
if($LASTEXITCODE){throw 'lint all'}
& .venv/Scripts/mypy.exe --cache-dir "$z/mypy381-fc898120cdaf4547a9f8fc8e71d0fa15" src scripts
if($LASTEXITCODE){throw 'mypy'}
git diff --check
```

## Ближайшая проверка в интерактивном окне

[Парный опыт](nested_fingerprint.py) по очереди проверяет готовый список
и список сразу после штатного нажатия, которое заменяет кнопку.
Для каждого размера одна прогревочная и 20 измеряемых пар в каждой серии.
Порядок сторон чередуется, во второй серии меняется начальная сторона
и порядок размеров. Сторона 0 использует прежнее ограничение грамматики,
1 включает новый вариант. Время подготовки и независимой проверки
исключено. Числа и логи будут в `outputs/s8155-20261221/s397-*`.

```powershell
$out="$z/s397-$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    & $tv -B -m pytest -q --testence-headless tests/test_nested_row_fingerprint.py --basetemp="$out/controls" --tb=short *> "$out/controls.log"
    if($LASTEXITCODE){throw 'nested owner controls'}
    & $tv -B -m pytest -q --testence-headless tests/test_release_corpus.py tests/test_fingerprint_reuse.py tests/test_fingerprint_diagnostics.py tests/test_outcome_snapshot.py tests/test_fingerprint_roles.py tests/test_ui_actor_writes.py --basetemp="$out/regression" --tb=short *> "$out/regression.log"
    if($LASTEXITCODE){throw 'regression'}
    & $tv -B -u "$p/nested_fingerprint.py" "$out/direct" *> "$out/direct.log"
    if($LASTEXITCODE){throw 'direct order'}
    & $tv -B -u "$p/nested_fingerprint.py" "$out/reversed" --reverse *> "$out/reversed.log"
    if($LASTEXITCODE){throw 'reverse order'}
    & $tv -B -u bench/fingerprint_latency.py *> "$out/base.log"
    if($LASTEXITCODE){throw 'diagnostics'}
    & $tv -B -u bench/fingerprint_latency.py --descendants *> "$out/descendants.log"
    if($LASTEXITCODE){throw 'descendants'}
} finally {
    $lock.Dispose()
}
```

Сверить полный словарь нативного чтения, ID цели, событие isTrusted,
единственность действия, класс заменённой кнопки и видимый текст.
При отличии порядка совпадений, потере отпечатка или воспроизводимом
ухудшении p95 вернуть прежний путь. Для ускорения требуются медианы
обоих порядков, отдельно чтение и путь с нажатием. Потом нужны
[общие проверки](../../../../CONTRIBUTING.md) и сопоставление
всех 1 063 утверждений, 1 783 операций, 408 событий oracle и доступности
отпечатков по каждому шагу NextDish. Обновлены обе дорожные карты,
[журнал](../../../ru/nextdish-observations.md) и [очередь](../../../ru/nextdish-backlog.md).
