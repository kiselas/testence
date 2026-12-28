# S8-403. Полнота поиска и стоимость сравнения кандидатов

27 декабря 2026 года. Testence от `79273aad3e452532234b5758cf1ea6c7bbdc9f26`,
ветка `codex/outcome-scopes`. Windows 11, CPython 3.13.11, Playwright 1.62.0.
[Шесть архивов NextDish](step-sources.md) на Testence от `72b8e5f`,
NextDish `135437be8b459b826ef19cc776fbc177b5686580`, Chromium Headless Shell,
один воркер. Последний ID `s8295-chad-pairedcss`. Артефакты лежат в
`$suite/runs/s8295-ch{tag}-pairedcss/run.jsonl` и
`$z/s8295-ch{tag}/s8295-ch{tag}-pairedcss/{step-clock,fingerprints-cost,scan-results}.json`.
На каждый архив приходятся 1 063 наблюдения, 1 783 операции и 408 событий oracle.
Первые нарушения CORE-455 s131, CORE-463 s45, CORE-458 s82, CORE-464 s142.
Набор NextDish, ожидания и CI/CD без изменений.

## Где тратится время

Все 144 заголовка [шага s6](dashboard-return.md) оказались H1. Время чтения
непустого отпечатка по роли в миллисекундах, p95 по ближайшему рангу.

| Группа | Чтений | Медиана | p95 |
|---|---:|---:|---:|
| Заголовок s6 | 144 | 11,006 | 13,196 |
| Кнопка без внешнего контекста | 2 598 | 3,350 | 4,773 |
| Кнопка внутри контекста | 414 | 3,765 | 20,122 |

У элементов различаются и разметка, и состояние страницы. Следующий контроль
должен сопоставить один и тот же H1 сразу после перехода и на стабильной
странице с тем же строгим локатором и отдельным свежим чтением.
Пропуск H4–H6 выявлен при чтении кода. В архиве такого примера нет.

## Изменения

- [Движок](../../../../src/testence/engine/playwright_cdp.py) учитывает H1–H6,
  сохраняет приоритет явной роли и экранирует CSS id. При обнаружении 2 001-го
  подходящего элемента с прямоугольником разметки нет передачи частичного набора.
  Это лимит кандидатов, количество просмотренных узлов DOM может быть больше.
- [Состояние сканирования](../../../../src/testence/engine/_fingerprint.py) и
  [отчёт](../../../../src/testence/pytest_plugin.py) различают полный пустой ответ,
  превышение лимита, неверный ответ и ошибку. См. [поля](../../../ru/architecture.md).
- [Подсказка](../../../../src/testence/triage/heal.py) сохраняет все оценки
  и порог 0,6. В первой пятёрке повторный адрес проверяется один раз.
  В текстовом ревью № 14 Claude указал на риск неподтверждённой уникальности
  и повреждённых данных. Неудачный count оставляет пометку о неоднозначности,
  некорректный адрес, ошибка рейтинга или недопустимая оценка блокируют подсказку.
  Упавшее действие не повторяется, предлагаемое изменение не применяется.
- [Сравнение](../../../../src/testence/kernels/reference.py) переиспользует
  сходство текста с фиксированным образцом внутри одного вызова. Максимум
  256 подписей длиной до 80 символов. Оценка каждого элемента остаётся отдельной.

## Модель нагрузки для Python

Для каждой из 144 попыток взяты все имеющиеся отпечатки шагов и образец s6.
Это искусственный набор из разных моментов и страниц. На каждом архиве
1 781 оценка и 1 087 → 677 вызовов SequenceMatcher. Для каждой пары порядок
расчёта чередовался. Время включает счётчик вызовов, один замер на пару.

| Архив | До, мс | После, мс |
|---|---:|---:|
| y | 32,294 | 23,480 |
| z | 38,883 | 30,275 |
| aa | 30,688 | 24,664 |
| ab | 30,398 | 22,980 |
| ac | 39,058 | 27,989 |
| ad | 30,562 | 22,451 |
| Всего | 201,883 | 151,839 |

Все 10 686 оценок и их порядок совпали, SHA-256
`96c131b1bd9bd277b11396413eb5df51a40b79245d3bf010d5599f3f4ebc971c`.
Число сравнений снизилось с 6 522 до 4 062 (37,7%). В этом замере сэкономлено
50,044 мс (24,8%) на расчёте рейтинга. Статистики реальных падений,
стоимости обхода DOM, вызовов count и ускорения всего прогона пока нет.

## Выполнено в рабочей копии

Разбор архивов, проверка синтаксиса JS через Node из Playwright, Python AST,
Ruff по 501 файлу, mypy по 153 файлам и git diff --check прошли.
Для воспроизведения запустить из корня рабочей копии с установленным editable Testence.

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
from dashboard_report import targets, post_wait
from step_sources import CAPTURES, read_capture, scan_times
from step_clock_check import validate
from statistics import median
from math import ceil
def summary(v):
    return [len(v),round(sum(v),3),round(median(v),3),round(sorted(v)[ceil(.95*len(v))-1],3),round(max(v),3)]
durations=collections.defaultdict(list)
markup=collections.Counter()
empty=collections.Counter()
for tag in CAPTURES:
    name, events, raw, fp, scans=read_capture(suite,z,tag)
    expected=targets(events,name)
    headings=[s for s,(_,kind) in expected.items() if kind==1]
    measured=scan_times(events,fp,scans)
    clock={e["seq"]:(own,costs) for e,own,costs,_,_ in validate(events,raw)}
    times={row["seq"]:row for row in fp["rows"]}
    owners={e["seq"]:e for e in events if e["kind"]=="step.end"}
    starts={(e["proof_id"],e["step"]):e for e in events if e["kind"]=="step.start"}
    counts=collections.Counter()
    for seq,row in times.items():
        end=owners[seq]
        start=starts[end["proof_id"],end["step"]]
        if row["selector"]!="role":continue
        fingerprint=end.get("fingerprint") or {}
        target=start["target"]
        group="dashboard" if seq in headings else "heading" if target.startswith("role='heading'") else "button" if target.startswith("role='button'") else "other"
        if row["scoped"]:group+=" scoped"
        counts[group]+=1
        if not row["present"]:
            empty[group,measured[seq][0]]+=1
            continue
        if group in ("dashboard","heading"):
            markup[group,fingerprint["tag"],fingerprint["role"]]+=1
        durations[group].append(row["read"]/1e6)
    if tag=="ad":print(counts)
for k,v in durations.items():print(k,summary(v))
print(markup,empty)
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
from step_sources import CAPTURES, read_capture, scan_times
from testence.kernels import reference
from collections import defaultdict, Counter
import hashlib, subprocess, types
from time import perf_counter_ns
from difflib import SequenceMatcher
base=types.ModuleType("testence.kernels.base")
source=subprocess.check_output(["git","show","79273aad3e452532234b5758cf1ea6c7bbdc9f26:src/testence/kernels/reference.py"])
exec(compile(source,"reference-79273aa.py","exec"),base.__dict__)
counter=Counter()
def track(mod):
    def counted(*args,**kwargs):
        counter[mod.__name__]+=1
        return SequenceMatcher(*args,**kwargs)
    mod.SequenceMatcher=counted
track(base)
track(reference)
h=hashlib.sha256()
for tag in CAPTURES:
    name, events, raw, fp, scans=read_capture(suite,z,tag)
    measured=scan_times(events,fp,scans)
    groups=defaultdict(list)
    headings={}
    for e in events:
        if e["kind"]=="step.end" and e.get("fingerprint"):
            groups[e["proof_id"]].append(e["fingerprint"])
            if e["step"]=="s6":
                assert e["fingerprint"]["role"]=="heading"
                headings[e["proof_id"]]=e["fingerprint"]
    assert headings.keys()==groups.keys() and len(groups)==24
    counter.clear()
    elapsed=Counter()
    for i,(proof,fps) in enumerate(groups.items()):
        results=[]
        for mod in ((base,reference) if i%2==0 else (reference,base)):
            start=perf_counter_ns()
            scores=mod.score_candidates(headings[proof],fps)
            elapsed[mod.__name__]+=perf_counter_ns()-start
            results.append(scores)
        assert results[0]==results[1] and len(scores)==len(fps)
        h.update(json.dumps(scores,allow_nan=False).encode()+b"\n")
    print(tag,sum(map(len,groups.values())), [(counter[m.__name__],round(elapsed[m.__name__]/1e6,3)) for m in (base,reference)])
print(h.hexdigest())
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import ast,sys,subprocess
path = Path("src/testence/engine/playwright_cdp.py")
tree = ast.parse(path.read_text(encoding="utf-8"))
cls = next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=="PlaywrightCdpEngine")
fp = next(ast.literal_eval(n.value) for n in cls.body if isinstance(n,ast.Assign) and getattr(n.targets[0],"id",None)=="_FINGERPRINT_FN")
method = next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=="candidate_elements")
script = ast.literal_eval(method.body[0].value)
node = Path(sys.executable).parents[1]/"Lib/site-packages/playwright/driver/node.exe"
subprocess.run([str(node),"--check"],input=f"() => ({script})({fp})",text=True,check=True)
print("candidate JavaScript parsed")
'@ | & $tv -B -
if($LASTEXITCODE){throw 'js syntax'}
$files=@('src/testence/engine/_fingerprint.py','src/testence/engine/playwright_cdp.py','src/testence/triage/heal.py','src/testence/pytest_plugin.py','src/testence/kernels/reference.py','tests/test_candidate_scan.py')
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

## Ожидает проверки на свободном стенде

[Новые проверки](../../../../tests/test_candidate_scan.py) по AST дают 62 варианта,
из них 14 с Chromium. Сборка pytest, исполнение, регрессия и latency для этой
ревизии не проводились. [Предыдущий полный запуск](reader-schedule.md)
`r-20261226-192432-415196` относится к другому коду. Для первого прогона
использовать переменные из начала блока выше. После него сверить вывод
в `$out`, счётчик обращений к одинаковым адресам, границу 2 000/2 001 и
сохранение исходного падения. Далее нужны [общие проверки](../../../../CONTRIBUTING.md).

```powershell
$out="$z/s403-$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    & $tv -B -m pytest -q --testence-headless tests/test_candidate_scan.py --basetemp="$out/controls" --tb=short *> "$out/controls.log"
    if($LASTEXITCODE){throw 'candidate scan'}
    & $tv -B -m pytest -q --testence-headless tests/test_kernels.py tests/test_heal.py tests/test_fingerprint_roles.py tests/test_fingerprint_diagnostics.py tests/test_fingerprint_reuse.py tests/test_candidate_names.py tests/test_attempt_timing.py tests/test_pack.py tests/test_release_corpus.py --basetemp="$out/regression" --tb=short *> "$out/regression.log"
    if($LASTEXITCODE){throw 'regression'}
    & $tv -B -u bench/assertion_latency.py *> "$out/latency.log"
    if($LASTEXITCODE){throw 'latency'}
} finally {
    $lock.Dispose()
}
```
