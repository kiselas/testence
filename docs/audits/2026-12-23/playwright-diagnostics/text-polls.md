# S8-375. Как часто Playwright проверяет текст

27 декабря 2026 года, Testence от `85e8dd5`, ветка `codex/outcome-scopes`.
Windows 11, CPython 3.13.11, Playwright 1.62.0. Источник данных —
[шесть локальных прогонов](reader-clock.md) NextDish `135437be` на
Chromium Headless Shell, по одному воркеру. Приложение, планы и CI/CD
без изменений. На основном ноутбуке выполнены только разбор существующих
данных без импорта проекта и статические проверки. Фоновые запуски тестов
и браузера запрещены. Эксперимент с драйвером ещё не запускался.

## Где сосредоточено время

101 из 475 шагов проверки текста на каждом запуске требовал нескольких
обращений `send`. Суммарно именно эти шаги занимают 45 811,55 из
54 410,42 мс внутри `send` за шесть прогонов, то есть 84,2%.
В среднем это 7,64 с на модуль из 24 сценариев. Время включает ожидание
приложения. Если сократить его на 5% без потерь в других шагах,
получится примерно 382 мс на модуль. Это расчёт чувствительности.
Пересчитывать его в ускорение тысяч других сценариев нельзя.

| Тег | Шагов с несколькими send | Вызовов с исключением | send этих шагов, мс | send всех 475 шагов, мс |
|---|---:|---:|---:|---:|
| y | 102 | 114 | 8 114,6 | 9 583,7 |
| z | 101 | 105 | 7 736,9 | 9 222,1 |
| aa | 101 | 105 | 7 382,6 | 8 769,8 |
| ab | 102 | 107 | 7 644,0 | 9 012,8 |
| ac | 101 | 103 | 7 489,0 | 8 914,0 |
| ad | 102 | 106 | 7 529,7 | 8 908,1 |

В [S8-370](repeated-steps.md) считали всё время шага. Здесь используем
только категорию [таймера](step_clock.py), определяемую именем корутины.
Во всех 2 850 шагах ровно один вызов этой категории завершился без
исключения. Вид исключения и число внутренних проверок в архиве неизвестны.
Количество вызовов с исключением нельзя считать числом ошибок приложения.

При сопоставлении по case_id, variant_id и step для всех шагов совпал
метод предыдущего завершённого шага в сценарии. Из 101 устойчивого повтора
66 идут за кликом, 35 за шагом без метода. После других проверок текста
все 996 случаев обошлись одним вызовом. Всего 372 позиции всегда обходились
одним вызовом, две менялись. В последнем архиве `s8295-chad-pairedcss`
примеры устойчивых повторов — CORE-460 s41 и s58, CORE-442 s29
(номера завершений 123, 170 и 274). Совпадение по порядку не доказывает
причину ожидания. По каждому журналу прежние 20 verified и четыре violated.
Первые сбои CORE-455 s131, CORE-463 s45, CORE-458 s82 и CORE-464 s142.

## Почему стоит проверить ровно 100 мс

В установленном `coreBundle.js` с SHA-256
`3258d1cf334c6afc95f22aa9c292436cb976b391e0437f1359c83b84f0cb9d66`
на строках 23187 и 23446–23480 ожидание селектора оставляет интервалы
20, 50, 100, 100, 500 мс только до одной пятой положительного бюджета.
Первый вызов немедленный, последний интервал повторяется. При бюджете
15 или 85 мс после отсева интервалов остаётся только ноль. Между
проверками нет отдельного таймера, работа с браузером остаётся асинхронной.
При 100 мс остаётся интервал 20 мс. Это отличие от 95 мс из
[предыдущего сравнения](../../2026-12-21/visibility-window/early.md).

В [движке](../../../../src/testence/engine/playwright_cdp.py) прежние
15 и 85 мс вынесены в константу. Только в лаборатории режим paced на время
опыта заменяет первые два окна одним в 100 мс. Штатный режим split
и контроль plain используют прежнее расписание. Трассировка, короткие
таймауты, точный текст, уникальность и проверка срока ответа сохранены.
Действия пользователя не повторяются. Более редкий опрос может ухудшить
время обнаружения и пропустить короткое состояние. Не менять умолчание
по результатам одной серии.

[Регистратор](poll_probe.py) передаёт [наблюдатель](poll_watch.mjs)
единственному локальному драйверу через окружение. Пакет на диске
не меняется. На границе Python сохраняются номера событий, бюджеты,
ID команд, длительность и категория завершения. Драйвер считает входы
в функцию опроса, включая её предварительные проверки. Это не число
DOM-запросов. В `extra_polls_without_timer` не входит первый вызов каждой
команды. `cpu_us` относится ко всему процессу Node за интервалы команд,
включая сопутствующую работу и погрешность системных часов. CPU браузера
и Python считать отдельно. Аргументы страницы и результаты поиска в
файлы наблюдателя не попадают.

[Сверка](poll_report.py) требует одинаковый идентификатор сессии, возрастающие
ID команд, одну команду на окно, правильную последовательность бюджетов
в первые 300 мс и соответствие интервалов реальному бюджету каждого вызова.
Все промежуточные завершения обязаны быть таймаутами. Для полевого прогона
числа вызовов, ошибок и длительности сверяются с отдельным таймером.
Группы 101, 372 и 2 заданы шестью старыми журналами до сравнения новых.
Неизменность сценариев проверяется отдельно через [сверку модуля](channel_module.py).

## Воспроизведение подсчёта

Из корня рабочей копии. Ruff, проверка синтаксиса Node и git diff прошли.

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
import statistics
def records(t):
    key = f"s8295-ch{t}"
    name = f"{key}-pairedcss"
    raw = json.loads((z/key/name/"step-clock.json").read_text())
    clocks = {seq:(own / 1e6, ops) for seq, _, own, ops in raw}
    stack=[]
    for e in map(json.loads,(suite/"runs"/name/"run.jsonl").open(encoding="utf-8")):
        if e["kind"]=="step.start":stack.append(e)
        if e["kind"]!="step.end":continue
        st=stack.pop()
        assert all(st.get(k)==e.get(k) for k in ("proof_id","case_id","variant_id","step","test","worker","attempt_id","depth"))
        if e.get("operation",{}).get("method")!="expect_text":continue
        own,ops=clocks[e["seq"]]
        n,ns,err=ops.get("send",(0,0,0))
        yield e,st,ops,n,ns/1e6,err,own
def joins(t):
    rec={e['seq']:(e,st,ops,n,ms,err,own) for e,st,ops,n,ms,err,own in records(t)}
    history=[]
    name=f"s8295-ch{t}-pairedcss"
    for e in map(json.loads,(suite/"runs"/name/"run.jsonl").open(encoding="utf-8")):
        if e['kind']=='test.start':history=[]
        if e['kind']!='step.end':continue
        if e['seq'] in rec:yield rec[e['seq']],history[-3:]
        history.append(e.get('operation',{}).get('method','nested'))
runs=[]
for t in "y z aa ab ac ad".split():
    group={}
    for (e,st,ops,n,ms,err,own),h in joins(t):
        assert e['run_id']==f's8295-ch{t}-pairedcss' and e['status']=='ok'
        assert e['operation']['dispatch']=='returned' and e['children']==0
        assert n>=1 and err==n-1 and 0<ms<=own
        key=(e['case_id'],e['variant_id'],e['step'])
        assert key not in group
        group[key]=(n,ms,h[-1],e['seq'])
    assert len(group)==475
    runs.append(group)
    many=[v for v in group.values() if v[0]>1]
    print(t,len(many),sum(v[0]-1 for v in many),round(sum(v[1] for v in many),1),round(sum(v[1] for v in group.values()),1),collections.Counter(v[2] for v in many),collections.Counter(v[2] for v in group.values()))
assert all(set(g)==set(runs[0]) for g in runs)
assert all(len({g[k][2] for g in runs})==1 for k in runs[0])
repeat={k for k in runs[0] if all(g[k][0]>1 for g in runs)}
print(len(repeat),collections.Counter(runs[0][k][2] for k in repeat))
print(collections.Counter(sum(g[k][0]>1 for g in runs) for k in runs[0]))
print("example",[(k[0][-3:],k[2],v[3]) for k,v in runs[-1].items() if k in repeat][:3])
print("ms",round(sum(v[1] for g in runs for k,v in g.items() if k in repeat),2),
    round(sum(v[1] for g in runs for v in g.values()),2))

'@ | & $tv - $suite $z $p
$files=@('src/testence/engine/playwright_cdp.py',"$p/bundle_plugin.py","$p/poll_probe.py","$p/poll_report.py","$p/poll_lab.py")
& .venv/Scripts/ruff.exe format --no-cache @files
& .venv/Scripts/ruff.exe check --no-cache @files
& .venv/Scripts/ruff.exe format --check --no-cache @files
& .venv/Lib/site-packages/playwright/driver/node.exe --check "$p/poll_watch.mjs"
if($LASTEXITCODE){throw 'JS syntax'}
git diff --check
Get-Date -Format o
```

## Ближайшая проверка

Запускать последовательно на разрешённой машине в новом PowerShell
после задания переменных выше. Начать с [контролей](poll_lab.py)
`state / ready, delayed, hidden, wrong, duplicate`. Ждём два исхода passed,
два failed и один inconclusive во всех трёх режимах. Для каждого режима
с наблюдением нужны отклонение десяти повреждений и согласие с записанным
UI-шагом. До успешного контроля не использовать измеритель на стенде.

```powershell
$lab="$z/polls375-$([guid]::NewGuid().ToString('N'))"
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    if($env:S8371_DASHBOARD -or $env:S8375_POLL){throw 'use a fresh shell'}
    & $tv -B -m pytest -q tests/test_expect_text.py tests/test_playwright_wait.py tests/test_text_wait_budget.py tests/test_ui_headings.py --basetemp="$lab-pytest" --tb=short *> "$lab-pytest.log"
    if($LASTEXITCODE){throw 'text regression'}
    & $tv -B -u bench/assertion_latency.py *> "$lab-latency.log"
    if($LASTEXITCODE){throw 'latency controls'}
    $env:TESTENCE_BROWSER_CHANNEL='chromium-headless-shell'
    & $tv -B -u "$p/poll_lab.py" $lab *> "$lab.log"
    if($LASTEXITCODE){throw 'browser controls'}
    $env:S8348_EARLY='1'
    $env:S8344_PORT='normal'
    $env:S8345_READER='session'
    $env:S8339_DETAIL='1'
    $env:S8335_CLOCK='1'
    $env:S8307_CHANNEL='1'
    $env:S8301_CHANNELS='1'
    $env:S8310_CLICK='1'
    $env:S8315_FINGERPRINT='1'
    $env:S8316_SCAN='1'
    $env:S8305_ARM='shell-port'
    $arms=[ordered]@{ai='plain';aj='split';ak='paced';al='paced';am='split';an='plain'}
    foreach($tag in $arms.Keys){
        $out="$z/s8295-ch$tag"
        $run="s8295-ch$tag-pairedcss"
        if((Test-Path $out) -or (Test-Path "$suite/runs/$run")){throw 'choose unused tags'}
        $mode=$arms[$tag]
        $env:S8375_POLL=if($mode -ne 'plain'){$mode}else{$null}
        pwsh -NoProfile -File "$p/late_field.ps1" -Replay -ModuleMode pairedcss -ReadinessWorkers 2 -Suite $suite -RunnerPython $tv -Out $out *> "$z/field375-$tag.log"
        $rc=$LASTEXITCODE
        if($rc -ne 1 -or !(Test-Path "$out/completed.json") -or (Get-Content "$out/completed.json" -Raw |ConvertFrom-Json).pairedcss -ne 1){throw "inspect $tag exit $rc"}
        & $tv -B -u "$p/channel_module.py" $suite $z "shell:$tag" *> "$z/compare375-$tag.log"
        if($LASTEXITCODE){throw "module $tag"}
        & $tv -B -u "$p/poll_report.py" $suite "$out/$run" $mode *> "$z/report375-$tag.log"
        if($LASTEXITCODE){throw "observer $tag"}
    }
} finally {
    $env:S8375_POLL=$null
    $lock.Dispose()
}
```

Сначала оценить накладные расходы наблюдения по plain и split. Сравнить
split и paced в обоих порядках по числу опросов, CPU драйвера, сумме
и p95 длительностей шагов в каждой группе и полному времени запуска.
Код pytest 1 ожидается только при той же сверке всех 1 063 наблюдений,
1 783 операций, 408 oracle и четырёх известных нарушений. Для переноса
потребуются повтор на другом порядке сценариев и контроль под нагрузкой
с четырьмя воркерами. При пропуске дефекта отклонить вариант независимо
от скорости. Завершить [проверки проекта](../../../../CONTRIBUTING.md).
