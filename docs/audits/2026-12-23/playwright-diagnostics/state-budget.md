# S8-389. Сколько времени осталось на проверку состояния

27 декабря 2026 года, ветка `codex/outcome-scopes`, Testence
от `f5d01cf12ba4ff66b9b43396e5e8ee009502d944`. Windows 11, Python 3.13.11,
Playwright 1.62.0. [Архивы](repeated-steps.md) NextDish на
`135437be8b459b826ef19cc776fbc177b5686580`, Chromium Headless Shell, один воркер.
Приложение, CI/CD и тесты NextDish не менялись.

## Наблюдение

В `banquet_service.py:73–86` после клика «Сохранить» нужен закрытый
диалог и затем новый итог у блюда. По всем сценариям модуля сверили
операции `expect_hidden` со стандартным описанием DSL и таймером шага.
Нет привязки к одному диалогу, таблица охватывает все цели. Проверка
исчезновения не может заменить утверждение о новом итоге.

| Серия | Ожиданий | Вторых вызовов | Внутри wait_for, мс | Вся операция, мс |
|---|---:|---:|---:|---:|
| y | 50 | 1 | 3698,1 | 3700,7 |
| z | 50 | 0 | 3561,4 | 3563,5 |
| aa | 50 | 2 | 3466,8 | 3469,1 |
| ab | 50 | 0 | 3243,4 | 3245,7 |
| ac | 50 | 1 | 3395,2 | 3397,5 |
| ad | 50 | 0 | 3278,3 | 3280,3 |

У 296 из 300 проверок один вызов, у четырёх два. Сумма 20 643,2 мс,
медиана 71,2 мс и p95 ближайшего ранга 97,5 мс внутри wait_for.
Даже удаление всех четырёх повторных вызовов дало бы только 1,32%
по числу команд. В отличие от [заголовка после входа](visibility-probes.md)
эта гипотеза имеет низкий приоритет. Архив не показывает число опросов
DOM и точное время закрытия диалога. Время работы приложения включено.
В этих сериях нет `expect_settled`. Приписывать им выигрыш от правки нельзя.

## Изменение

- В [движке](../../../../src/testence/engine/playwright_cdp.py) восемь
  проверок через `_assert_state` получают один срок, установленный до
  поиска. Срок применяется к скрытию, количеству, значению, видимому
  значению, доступности, отметке флажка, атрибуту и адресу. Истёкший
  положительный интервал не передаётся как нулевой тайм-аут. После
  паузы на последнем опросе видимого поля исключено лишнее evaluate_all.
  Для URL сохраняется запас на отдельное подтверждение адреса.
- Интервалы поиска текста, скрытия, количества и исхода переиспользуют
  готовые кортежи. Стандартные значения прежние. В локальном
  `coreBundle.js` SHA-256 `3258d1cf334c6afc95f22aa9c292436cb976b391e0437f1359c83b84f0cb9d66`,
  строки 23187–23231 и 23446–23480, при тайм-ауте менее 100 мс
  исключается даже пауза 20 мс. Переключать ожидание исчезновения
  на частые запросы без сравнения нагрузки не стали. Переопределение
  начального интервала [текстового опыта](poll_probe.py) сохранено.
- В установленном Python-клиенте `_impl/_locator.py` метод
  `Locator.evaluate` через `_with_element` получает элемент, запускает
  JavaScript и освобождает элемент. Остаток времени перед исполнением
  функции игнорируется лямбдой. Раньше `expect_settled` мог начать
  измерение даже после исчерпания срока и принять поздний успех.
  Теперь время поиска элемента вычитается перед передачей лимита в JS.
  Ответ проверяется по часам хоста до освобождения элемента. Успех
  отменяет таймер, который иначе позже снова обращался к геометрии.
  Ошибка освобождения остаётся ошибкой. [Сводка](../../../../src/testence/timing_deadlines.py)
  учитывает запас времени при получении результата. Проверка срока
  не прерывает заблокированный драйвер, остановленные таймеры страницы
  или уже начатый вызов JavaScript. См. [границы](../../../ru/engine-capabilities.md).
- [61 проверка](../../../../tests/test_state_budget.py) включает
  36 комбинаций исходного лимита и времени поиска, три пограничных
  опроса, две проверки количества во фрейме, три навигации, четыре
  чтения видимого поля, восемь исходов измерения кадра, четыре сочетания
  интервалов и один живой контроль таймера. Синтетическая цель `#field`.
  Это проверки движка без изменения утверждений PlanSpec.

## Что выполнено

Сверены 2 450 номеров завершённых шагов в каждой серии. Последняя
серия `s8295-chad-pairedcss`. Ruff по 493 файлам, mypy по 152 исходным
файлам с [отдельным кэшем](network-taps.md), синтаксис JS через Node
и синтаксис Python 3.10 прошли. Приведённый подсчёт параметризаций
не заменяет сбор pytest. Нового прогона и замера прироста пока нет.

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

(Get-FileHash .venv/Lib/site-packages/playwright/driver/package/lib/coreBundle.js).Hash
$files=@('src/testence/engine/playwright_cdp.py','src/testence/timing_deadlines.py','tests/test_state_budget.py')
& .venv/Scripts/ruff.exe format --no-cache @files
& .venv/Scripts/ruff.exe check --no-cache @files
git diff --check
Get-Date -Format o
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast, math
source=ast.parse(Path("tests/test_state_budget.py").read_text(encoding="utf-8"),feature_version=(3,10))
counts=[math.prod(len(d.args[1].elts) for d in s.decorator_list if isinstance(d,ast.Call)
              and isinstance(d.func,ast.Attribute) and d.func.attr=="parametrize")
        for s in source.body if isinstance(s,ast.FunctionDef) and s.name.startswith("test_")]
print(counts,sum(counts))
'@ | & $tv - $suite $z $p
@'
from pathlib import Path
import ast
tree=ast.parse(Path("src/testence/engine/playwright_cdp.py").read_text(encoding="utf-8"),feature_version=(3,10))
print(next(ast.literal_eval(s.value) for s in tree.body if isinstance(s,ast.Assign)
           and isinstance(s.targets[0],ast.Name) and s.targets[0].id=="_SETTLED_JS"))
'@ | & $tv - | node --check -
if($LASTEXITCODE){throw 'JS syntax'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
def files(t):
    key="s8295-ch"+t
    return z/key/(key+"-pairedcss"),suite/"runs"/(key+"-pairedcss")/"run.jsonl"
from statistics import median
from math import ceil
def summary(v):
    return [len(v),round(min(v),1),round(median(v),1),round(sorted(v)[ceil(.95*len(v))-1],1),round(max(v),1),round(sum(v),1)] if v else []
allrows=[]
for t in "y z aa ab ac ad".split():
    root,log=files(t)
    raw=json.loads((root/'step-clock.json').read_text())
    clocks={seq:ops for seq,_,_,ops in raw}
    events=list(map(json.loads,log.open("rb")))
    ends=[e for e in events if e['kind']=='step.end']
    assert len(ends)==len(clocks)==len(raw)==2450
    assert [r[0] for r in raw]==[e['seq'] for e in ends]
    starts={(e['proof_id'],e['step']):e for e in events if e['kind']=='step.start'}
    group=collections.Counter()
    for e in ends:
        a=starts[e["proof_id"],e["step"]]
        if a["intent"]=="expect "+str(a.get("target"))+" gone":
            n,ns,bad=clocks[e['seq']].get('wait_for',[0,0,0])
            assert e['status']=='ok' and e['variant_id']=='default' and not e.get('weakenings')
            assert n in (1,2) and bad==n-1
            group[(n,bad)]+=1
            allrows.append((n,ns/1e6,e['duration_ms']))
    totals=[e["by_op"]["expect_hidden"] for e in events if e["kind"]=="test.waits" and "expect_hidden" in e["by_op"]]
    assert sum(group.values())==sum(j["n"] for j in totals)==50
    print(t,group,sum(j["n"] for j in totals),round(sum(j["ms"] for j in totals),1),round(sum(x for m,x,y in allrows[-50:]),1))
for n in sorted(set(r[0] for r in allrows)):
    print(n,summary([x for m,x,y in allrows if m==n]),summary([y for m,x,y in allrows if m==n]))
print('all',len(allrows),sum(m for m,x,y in allrows),summary([x for m,x,y in allrows]))
'@ | & $tv - $suite $z $p
& .venv/Scripts/ruff.exe format --check --no-cache src tests bench scripts examples
& .venv/Scripts/ruff.exe check --no-cache src tests bench scripts examples
& .venv/Scripts/mypy.exe --cache-dir "$z/mypy381-fc898120cdaf4547a9f8fc8e71d0fa15" src scripts
git diff --check
```

## Ближайшая проверка

Запускать последовательно в интерактивном окружении с переменными
первого блока. Проверить границы 249,75 и 250 мс, ответы на 1 000
и 1 001 мс, ошибки транспорта и чистоту таймеров. В живом контроле
ожидается один зарегистрированный таймер, одна отмена и ноль оставшихся.

```powershell
$out="$z/s389-$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    & $tv -B -m pytest -q --testence-headless tests/test_state_budget.py tests/test_expect_settled.py tests/test_state_deadline.py tests/test_enabled_wait_budget.py tests/test_count_url_wait.py --basetemp="$out/state" --tb=short *> "$out/state.log"
    if($LASTEXITCODE){throw 'state'}
    & $tv -B -m pytest -q --testence-headless tests/test_release_corpus.py tests/test_wait_deadlines.py tests/test_visibility_probes.py tests/test_text_wait_budget.py tests/test_playwright_wait.py tests/test_ui_values.py tests/test_dsl_vocabulary.py --basetemp="$out/regression" --tb=short *> "$out/regression.log"
    if($LASTEXITCODE){throw 'regression'}
    $probe='docs/audits/2026-12-21/visibility-window/probe.py'
    & $tv -B -u $probe "$out/forward.json" --holdout --seed 8141 *> "$out/forward.log"
    if($LASTEXITCODE){throw 'forward'}
    & $tv -B -u $probe "$out/reverse.json" --reverse --holdout --seed 8141 *> "$out/reverse.log"
    if($LASTEXITCODE){throw 'reverse'}
} finally {
    $lock.Dispose()
}
```

Зафиксировать ID, команду, первый расходящийся шаг и путь к журналу
в `$out`. [Парная серия](../../2026-12-21/visibility-window/README.md)
сравнивает расписания внутри одной ревизии. Для оценки самой правки
сопоставить штатные ветви на указанной базе и кандидате в обоих
порядках. Проверить p50 и p95, строгий выбор цели, исчезновение
и удаление. Затем [S8-386](visibility-probes.md), [S8-375](text-polls.md)
и [общая регрессия](../../../../CONTRIBUTING.md). Последний известный
[полный запуск](reader-schedule.md) до правок `r-20261226-192432-415196`.
Сохранять выявленные нарушения CORE-455 s131, CORE-463 s45, CORE-458 s82
и CORE-464 s142 при неизменном приложении.
