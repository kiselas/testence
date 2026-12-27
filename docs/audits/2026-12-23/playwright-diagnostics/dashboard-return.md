# S8-402. От появления заголовка до возврата wait_for

27 декабря 2026 года, Windows 11, CPython 3.13.11, Playwright 1.62.0.
Testence `codex/outcome-scopes` от `a39ed754a5f391e50914d513e696a299d68b8ef5`.
NextDish `135437be8b459b826ef19cc776fbc177b5686580`. Шесть
[синтетических архивов](step-sources.md) Chromium Headless Shell, один воркер.
Нового запуска приложения или браузера нет. Поведение обычного движка,
набор NextDish и CI/CD сохранены.

## Где возникало смещение

В [S8-386](visibility-probes.md) лабораторный режим joined менял
`_VISIBILITY_WINDOWS` на весь процесс. Отдельно записывался только s6,
поэтому на результат сравнения могли влиять другие проверки видимости.
Кроме того, момент чтения [браузерного наблюдателя](dashboard_watch.js)
приходится на время после отпечатка и записи step.end.
В старых архивах сверены все 144 заголовка, последовательности шагов,
их независимые таймеры, идентификаторы попыток и группы test.waits.
В таблице время внутри Actions._fingerprint и записи конца шага, мс.

| Архив | Шагов | Сумма | Медиана | p95 | Максимум |
|---|---:|---:|---:|---:|---:|
| y | 24 | 234,019 | 11,908 | 14,219 | 31,440 |
| z | 24 | 207,844 | 10,766 | 13,142 | 13,439 |
| aa | 24 | 201,199 | 11,281 | 12,895 | 12,977 |
| ab | 24 | 239,908 | 11,876 | 13,867 | 14,052 |
| ac | 24 | 257,834 | 12,219 | 14,584 | 14,705 |
| ad | 24 | 189,539 | 4,984 | 13,890 | 13,935 |
| Все | 144 | 1330,343 | 11,568 | 13,871 | 31,440 |

Из них 1 245,052 мс приходятся на element_fingerprint. Медиана 11,006 мс,
p95 13,196 мс. Во всех 144 случаях есть сохранённый отпечаток цели по роли,
внутри шага зафиксированы wait_for и input_value. Для проверки затрат
на поиск нужно разделить [транспорт чтения](input-budget.md) и нагрузку
страницы. Эти длительности не показывают ускорения. В старых данных
отсутствуют часы браузерного наблюдателя и время возврата ожидания.

## Изменение опыта

[Выбор интервалов](dashboard_windows.py) ограничен исходным потоком,
одним верхнеуровневым s6 варианта default в CORE-442…465, страницей входа
и точной целью `role='heading' name='Аналитика'`. Шаг должен иметь
привязку и пустой список ослаблений. Только внутри соответствующего
expect_visible перебор интервалов получает 100 и 200 мс в joined либо
трижды 100 мс в split. В обоих режимах общий срок и хвост остаются
в исходном коде. Каждый вызов передаётся штатному движку один раз.
Срыв измерения не приводит к повторному действию.

[Наблюдатель](dashboard_clock.py) сохраняет номера начала и конца шага,
исчерпанные интервалы, фактические бюджеты всех вызовов и время от
возврата успешного ожидания до начала существующего page.evaluate.
Дополнительных команд браузера нет. [Сверка](dashboard_report.py)
отклоняет старую запись из четырёх чисел, потерю попытки, неверный
порядок интервалов или время после ожидания меньше суммы двух независимых
таймеров. Пять остальных источников проверки — идентичность цели в журнале,
стек шагов, последовательность seq, данные test.waits и результат DOM.
Статус сценария устанавливают исходные проверки.

Пусть D — время по performance.now от регистрации заголовка до чтения
наблюдателя. T — время от возврата ожидания до отправки чтения.
R — длительность обмена с браузером. T и R получены через perf_counter_ns
с переводом в миллисекунды. При сопоставимом ходе часов оценка задержки
от первой регистрации до возврата лежит в интервале **[D − T − R, D − T]**.
Начала шкал времени не вычитаются. Границы не учитывают погрешность часов.
Отрицательная верхняя граница означает более позднюю регистрацию
наблюдателем. Если интервал содержит ноль, порядок неизвестен.
Сохраняются оба случая. Наблюдатель не устанавливает момент вывода пикселя
и может пропустить кратковременную смену состояния.

Для всех 24 образцов, включая первый вход и успех с первого вызова,
считаются медиана и p95 ближайшего ранга отдельно по каждой границе.
Дополнительно выводится число шагов, дошедших до второго интервала.
При пересечении диапазонов сравнение задержки само по себе не доказывает
выигрыш. Сравнить также длительность всего шага, входа и модуля.

## Выполнено

Из корня рабочей копии. Ruff проверил пять лабораторных файлов и 500
файлов проекта. Mypy проверил 153 файла src и scripts с [отдельным кэшем](network-taps.md).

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
$files=@("$p/dashboard_clock.py","$p/dashboard_windows.py","$p/dashboard_report.py","$p/dashboard_lab.py","$p/test_dashboard_windows.py")
& .venv/Scripts/ruff.exe format --no-cache @files
if($LASTEXITCODE){throw 'format'}
& .venv/Scripts/ruff.exe check --no-cache @files
if($LASTEXITCODE){throw 'ruff'}
git diff --check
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
all_ms=[]
bykind=collections.defaultdict(list)
for tag in CAPTURES:
    name, events, raw, fp, scans=read_capture(suite,z,tag)
    expected=targets(events,name)
    headings=[s for s,(_,kind) in expected.items() if kind==1]
    measured=scan_times(events,fp,scans)
    clock={e["seq"]:(own,costs) for e,own,costs,_,_ in validate(events,raw)}
    tails=post_wait(events,fp)
    assert list(tails)==headings
    times={row["seq"]:row for row in fp["rows"]}
    owners={e["seq"]:e for e in events if e["kind"]=="step.end"}
    groups={e["proof_id"]:e for e in events if e["kind"]=="test.waits"}
    assert len(groups)==24
    sample=[]
    for seq in headings:
        e=owners[seq]
        assert all(groups[e["proof_id"]][k]==e[k] for k in ("run","project_id","case_id","variant_id","attempt_id"))
        row=times[seq]
        own,costs=clock[seq]
        assert row["present"] and row["selector"]=="role"
        assert measured[seq][1]==row["read"]>0
        assert own>=costs["wait_for"][1]+row["ns"]
        bykind[tuple(sorted(set(costs)-{"wait_for"}))].append(row["read"]/1e6)
        sample.append(tails[seq]/1e6)
    print(tag,summary(sample))
    all_ms.extend(sample)
print("overall",summary(all_ms))
for k,v in bykind.items():print(k,summary(v))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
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

## Следующая проверка

[Команда и порядок режимов](visibility-probes.md#ближайшая-проверка)
обновлены. Запускать в свежем PowerShell последовательно на доступной
машине. Сначала [28 случаев](test_dashboard_windows.py), проверки срока
и задержки, затем [14 браузерных контролей](dashboard_lab.py), включая
отложенное появление в двух режимах, два совпадения и навигацию в другой
документ. После этого plain, split, joined, joined, split, plain.
Отчёт каждого измеренного запуска должен отклонить 21 искажение основного
журнала и 14 искажений параметров ожидания. Эти проверки пока не запущены.

Пути измерений — `$out/$run/dashboard-clock.json`, `visibility-clock.json`,
`step-clock.json`, `fingerprints-cost.json`, отчёты `$z/report386-$tag.log`
и `$z/compare386-$tag.log`. Последний архив `s8295-chad-pairedcss`.
Сохранить прежние 1 063 утверждения, 408 oracle, 1 783 операции,
20 verified и четыре violated с первыми нарушениями CORE-455 s131,
CORE-463 s45, CORE-458 s82 и CORE-464 s142. При смене исходов, потере
данных или регрессии p95 исходный режим сохраняется. До решения о переносе
нужны проверка в другом порядке, четыре воркера и
[общая регрессия](../../../../CONTRIBUTING.md).
