# S8-370. Сколько времени занимают повторяющиеся шаги

26 декабря 2026 года. Ветка `codex/outcome-scopes`, база `1dc13b6`.
Архивы [S8-345 и S8-348](reader-clock.md) получены на Testence от
`72b8e5f` и NextDish `135437be`. Windows 11, Python 3.13.11,
Playwright 1.62.0, Chromium Headless Shell, один воркер. Варианты
запуска чтения и декодирования отличаются. Пары служат для наблюдения
повторяемости. Измерений ускорения от этой правки пока нет.

## Наблюдение

В каждом архиве 2 450 завершённых шагов, 2 432 успешных, 660 разных
ключей и 259 повторяющихся. Первые две группы одинаковы по всем шести
журналам. Их 47 отдельных шагов ни разу не попали в топ-15 по собственному
времени среди всех исходов. Положение в таблице определяется суммой
собственного времени без максимума. В таблице приведены полные суммы
в миллисекундах, включая максимум.

| Тег | Меню, 23 шага | Из них до первой попытки клика | Аналитика, 24 шага | Из них wait_for | Вызовов wait_for |
|---|---:|---:|---:|---:|---:|
| y  | 6286,9 | 5400,3 | 5735,6 | 5505,9 | 67 |
| z  | 6200,5 | 5283,5 | 5556,9 | 5352,6 | 65 |
| aa | 6319,6 | 5414,8 | 5623,6 | 5427,6 | 66 |
| ab | 6413,9 | 5516,0 | 5842,3 | 5607,0 | 68 |
| ac | 6259,9 | 5373,2 | 5879,8 | 5626,8 | 70 |
| ad | 6246,4 | 5351,6 | 5730,1 | 5545,0 | 70 |

- В CORE-442 s8 (`controller`, `step.end` 231) открывают банкеты
  через меню. Все 138 кликов этой группы имеют по одной попытке и одной
  отправке ввода. Время от входа в Frame.click до первой попытки включает
  готовность страницы и поиск. Проверки видимости, стабильности и доступности
  происходят позже. См. [границы наблюдателя](click-cost.md).
- В CORE-460 s6 (31) ждут заголовок аналитики. На 24 успешных шага
  приходится 41–46 промежуточных вызовов wait_for с исключением. Это
  согласуется с делением ожидания на короткие интервалы. Причину каждого
  исключения и момент появления элемента агрегат не хранит.
- Отдельно в 101–102 из 475 успешных expect_text записано более одного
  вызова send. На эти шаги целиком уходит 7,85–8,59 с. Внутреннее имя
  корутины не даёт разбивки по командам. Время содержит ожидание приложения.
- При сравнении сумм двух групп с независимым [таймером](step-clock.md)
  расхождение в пределах 0,6 мс на группу с учётом округления журнала.

Во всех запусках остаются 20 успешных и 4 нарушенных сценария. Первые
падения CORE-455 s131, CORE-463 s45, CORE-458 s82 и CORE-464 s142.
Состав 1 063 привязанных результатов, 408 oracle и 1 783 операций
зафиксирован в исходной серии. Последний рассмотренный журнал
`s8295-chad-pairedcss`. Новых запусков pytest и Chromium в S8-370 нет.

## Изменение и проверка

[Профилировщик](../../../../src/testence/profiling.py) передаёт пары
в [счётчик](../../../../src/testence/_repeated_steps.py) после проверки
времени и вычета прямых детей, до отбора самых долгих. Сбор включён только
при [чтении timing](../../../../src/testence/timing.py). Живой профиль,
критерии успеха и действия браузера прежние. Сравнение сохраняет независимые
сводки. Номер примера действует только внутри одного журнала.
[Правила](../../../ru/reference.md) описывают пределы и пропуски.

В [четырёх тестах](../../../../tests/test_repeated_steps.py) по предложению
Claude проверяются ранжирование, точное совпадение, лимит и отсутствие
текста меток в сводке. В [двух интеграционных](../../../../tests/test_profiling.py)
проверяются граница живого профиля, вложенность, отсечка, повреждения,
старый отчёт и сравнение. Выполнены только статические проверки и независимый
разбор сохранённых чисел ниже. Запуск тестов отложен по правилам фоновой
работы на основном ноутбуке. Предыдущий прогон ядра и непроверенные изменения
см. в [S8-365](reader-schedule.md) и [S8-368/369](list-window.md).

```powershell
$ErrorActionPreference='Stop'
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
$files=@('src/testence/_repeated_steps.py','src/testence/profiling.py','src/testence/timing.py','tests/test_profiling.py','tests/test_repeated_steps.py')
& .venv/Scripts/ruff.exe format --no-cache @files
& .venv/Scripts/ruff.exe check --no-cache @files
& .venv/Scripts/ruff.exe format --check --no-cache @files
git diff --check
```

Следующая проверка в разрешённом окружении. Для ac ожидаются 259 групп,
ноль пропусков, 23 и 24 появления и 5879,5 и 5588,9 мс без максимума.
Сверить и остальные пять журналов с таблицей. Затем выполнить проверки
из [CONTRIBUTING](../../../../CONTRIBUTING.md).

```powershell
$out="$z/s370-$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    & $tv -m pytest -q tests/test_repeated_steps.py tests/test_profiling.py tests/test_reference_and_timing.py tests/test_timing_aggregate.py tests/test_timing_workload.py --basetemp="$out/pytest" --tb=short *> "$out/pytest.log"
    if($LASTEXITCODE){throw 'timing regression'}
    foreach($tag in 'y','z','aa','ab','ac','ad'){
        & .venv/Scripts/testence.exe timing "$suite/runs/s8295-ch$tag-pairedcss" --top 259 --json > "$out/$tag.json"
        if($LASTEXITCODE){throw "inspect $tag"}
        $summary=(Get-Content "$out/$tag.json" -Raw | ConvertFrom-Json).repeated_steps
        if($summary.groups -ne 259 -or $summary.omitted_steps -ne 0){throw "counts $tag"}
        $summary.rows | Select-Object -First 2
    }
} finally {
    $lock.Dispose()
}
```

Следующий опыт должен отдельно засечь момент видимости заголовка и
готовности ссылки в браузере. В пределах одного источника часов оценить
задержку обнаружения, не вычитая показания разных часов. Сохранить короткие
появления, строгий локатор, штатную проверку доступности, одиночный ввод,
исходные бюджеты, исходы и подтверждения. Сравнить медианы и p95 в
поочерёдных сериях с тем же вариантом подготовки.

## Воспроизведение подсчёта по архивам

Выполнено в окружении выше. Только стандартная библиотека и синтетические
журналы. Программа не импортирует реализацию отчёта. В кортеже каждой
группы идут сумма без максимума, номер события, число шагов, сумма по
журналу, сумма таймера, попадания в топ-15, вызовы и ошибки wait_for,
число click. Дополнительные интервалы драйвера вложены в стоимость клика.

```powershell
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
for t in "y z aa ab ac ad".split():
    key = f"s8295-ch{t}"
    name = f"{key}-pairedcss"
    raw = json.loads((z/key/name/"step-clock.json").read_text())
    clocks = {seq:(own / 1e6, ops) for seq, _, own, ops in raw}
    stack, costs, text = [], {}, []
    groups = collections.defaultdict(list)
    for e in map(json.loads, (suite/"runs"/name/"run.jsonl").open(encoding="utf-8")):
        if e["kind"] == "step.start":
            stack.append([e, 0])
        if e["kind"] != "step.end":
            continue
        st, sub = stack.pop()
        assert all(st.get(k) == e.get(k) for k in (
            "proof_id", "case_id", "variant_id", "step", "test", "worker", "attempt_id", "depth"))
        dur = e["duration_ms"]
        if stack:
            stack[-1][1] += dur
        assert sub <= dur + 0.1
        seq = e["seq"]
        ms = costs[seq] = max(0, round(dur - sub, 1))
        own, ops = clocks[seq]
        if e["status"] != "ok":
            continue
        method = (e.get("operation") or {}).get("method")
        label = st["intent"], st.get("target"), method
        assert label[0].strip() and sum(len(v or "") for v in label) <= 1024
        groups[label].append((seq, ms, own, ops.get("wait_for", [0,0,0]), ops.get("click", [0])[0]))
        if method == "expect_text":
            text.append((ms, *ops.get("send", [0,0,0])))
    top = set(sorted(costs, key=costs.get, reverse=True)[:15])
    rows = []
    for group in groups.values():
        if len(group) < 2:
            continue
        seqs, times, actual, waits, clicks = zip(*group)
        rows.append((round(sum(times)-max(times),1), seqs[0], len(times), round(sum(times),1),
                     round(sum(actual),1), len(set(seqs)&top), sum(w[0] for w in waits),
                     sum(w[2] for w in waits), sum(clicks)))
    print(t,len(costs),sum(map(len,groups.values())),len(groups),len(rows))
    print(len(text), sum(n for _,n,_,_ in text), sum(n>1 for _,n,_,_ in text),
          sum(f for *_,f in text), round(sum(ms for ms,n,*_ in text if n>1),1))
    for row in sorted(rows, reverse=True)[:2]:
        selected = next(group for group in groups.values() if group[0][0] == row[1])
        totals = collections.Counter()
        for seq,_,own,*_ in selected:
            totals.update({k:v[1]/1e6 for k,v in clocks[seq][1].items()})
        print(row, [(k,round(v,1)) for k,v in totals.most_common(5)])
    menu = next(g for g in groups.values() if g[0][0] == 231)
    expected = {seq for seq,*_ in menu}
    host = json.loads((z/key/name/"click-host.json").read_text())
    driver = json.loads((z/key/name/"click-driver.json").read_text())
    index = {r["id"]:r for r in driver}
    assert list(index)==sorted(index) and len(index)==len(driver)
    steps = [e for e in map(json.loads,(suite/"runs"/name/"run.jsonl").open(encoding="utf-8"))
             if e["kind"]=="step.end" and (e.get("operation") or {}).get("method")=="click"]
    costs, marks = collections.Counter(), collections.Counter()
    last = 0
    for step,call in zip(steps,host,strict=True):
        ident, = call["ids"]
        assert ident > last
        last = ident
        if step["seq"] not in expected:
            continue
        expected.remove(step["seq"])
        assert call["ok"] and not call["fast"] and index[ident]["safe"]
        assert step["operation"]["dispatch"]=="returned" and call["ns"]/1e6 <= step["duration_ms"]+0.051
        ev = index[ident]["events"]
        assert ev[0][0]=="begin" and ev[-1][0]=="end"
        counts = collections.Counter(stage for stage,_ in ev)
        assert counts["input"]==counts["done"]==1
        marks.update(counts)
        assert 0 < ev[-1][1]-ev[0][1] <= call["ns"]
        for (stage,a),(_,b) in zip(ev,ev[1:]):
            assert b>=a
            costs[stage] += (b-a)/1e6
    assert not expected
    print(marks,[(k,round(v,1)) for k,v in costs.most_common(5)])
'@ | & $tv - $suite $z $p
```
