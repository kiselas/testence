# S8-390. Пробел между видимыми словами

27 декабря 2026 года. Testence от `c8f6bc40079e91836402ce63f956dfdf76659e42`
на `codex/outcome-scopes`. Windows 11, CPython 3.13.11, Playwright 1.62.0.
[Шесть архивов](reader-clock.md) NextDish `135437be8b459b826ef19cc776fbc177b5686580`
получены ранее на Chromium Headless Shell с одним воркером. Приложение,
его планы, тесты и CI/CD без изменений.

## Где искать выигрыш

В [S8-375](text-polls.md) выделили 2 850 успешных операций
`expect_text`. Здесь для каждой нашли отдельное успешное утверждение
UI в том же шаге и попытке, сверили признак точного сравнения и наличие
пробельных символов внутри ожидаемой строки после обрезки краёв.
Сверены все 2 450 номеров завершений в каждом журнале.

| Ожидание | Шагов в серии | Всего | Вызовов send | Медиана на шаг, мс | p95, мс | Сумма, мс |
|---|---:|---:|---:|---:|---:|---:|
| Нет пробельных символов внутри | 64 | 384 | 384 | 3,7 | 7,0 | 1 541,4 |
| Есть | 411 | 2 466 | 3 106 | 4,0 | 89,0 | 52 869,1 |

Каждый раз сравнение точное. Все 640 дополнительных обращений относятся
ко второй группе. Категория send включает ожидание приложения. Это данные
о тексте ожидания, по ним нельзя установить число узлов DOM, природу
повторов или наличие дефекта NextDish. Последняя серия `s8295-chad-pairedcss`.
Режим [совмещённой диагностики](read-deadline.md) оставлен в лаборатории
из-за 12 ложных отказов. Расписание ожиданий не менялось.

## Ошибка и правка

У `Order<i hidden> </i>saved` исходный фильтр видит строку с пробелом.
Старый селектор включал пробельный фрагмент без проверки его видимости.
Получалось совпадение с `Order saved` при слитной надписи на экране.
Это вывод из кода и контрольная разметка. Новый браузерный прогон пока
не выполнялся. Не считать дефект воспроизведённым на приложении.

[Селектор](../../../../src/testence/engine/rendered_text.py) учитывает
внутренний разделитель при наличии видимого прямоугольника. Внешние
пробельные фрагменты по-прежнему отбрасываются. Отдельно проверяется
видимость узла slot и хоста для непосредственного текста в открытом
Shadow DOM. Для подстроки не повторяется проверка уже отвергнутого
скрытого фрагмента. Проверка исходного содержимого, обработка сигмы,
дубли до фильтрации, строгая область, часы и отдельная диагностика
сохранены. [Описание для автора](../../../ru/ui-quality.md).

Для одного прямого текстового узла при точном сравнении исключено
построение двух массивов и обход дерева. Для составной надписи Range
переиспользуется до возврата из синхронного запроса. Для каждого узла
сохраняются проверка собственной видимости, непрозрачности и геометрии.
Если первое прохождение от корня вверх прошло проверку непрозрачности,
следующие фрагменты могут остановиться на том же корне. Отрицательный
результат не помечает цепочку проверенной. Стили и узлы между опросами
не хранятся. Прямоугольники просматриваются до первого непустого без
копии DOMRectList. Прокрутку, перекрытие и видимость родительского iframe
эта правка не подтверждает. На переносе строки отдельно проверяются
видимый пробел ненулевой ширины и его прозрачная копия. При обычном
переносе браузер может свернуть пробел до нулевой ширины. В этом случае
есть риск ложного отказа. Сопоставить ширину и оба результата в `wrap`
до принятия правки. Расхождение при видимом переносе требует разбора.

## Что проверено

Ruff по 494 файлам, mypy по 152 исходным файлам с [отдельным кэшем](network-taps.md).
Синтаксис Python с грамматикой 3.10, четыре варианта JS через Node без
исполнения. При чтении измерителя обнаружено совпадение имени обёртки
с локальной переменной style. Обёртке присвоено отдельное имя.
[71 случай](../../../../tests/test_rendered_fragments.py) по синтаксису
параметризации, без сбора pytest. Нового ID прогона и замеров ускорения нет.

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
    text={(e['proof_id'],e['step']):e for e in ends if (e.get('operation') or {}).get('method')=='expect_text' and e['status']=='ok'}
    checks=[e for e in events if e["kind"]=="assertion" and (e.get("proof_id"),e.get("step")) in text]
    assert len({(e['proof_id'],e['step']) for e in checks})==len(checks)==len(text)==475
    rows=[]
    for a in checks:
        assert a['outcome']=='passed' and a['oracle_kind']=='ui'
        expected=a['expected']
        assert isinstance(expected['text'],str) and type(expected['exact']) is bool
        e=text[a['proof_id'],a['step']]
        n,ns,bad=clocks[e['seq']]['send']
        assert n==bad+1
        rows.append((expected['exact'],any(c.isspace() for c in expected['text'].strip()),n,ns/1e6))
    print(t,collections.Counter((ex,gap) for ex,gap,n,x in rows))
    allrows.extend(rows)
for ex,gap in sorted(set(r[:2] for r in allrows)):
    group=[(n,x) for exact,space,n,x in allrows if exact==ex and space==gap]
    print(ex,gap,sum(n for n,x in group),summary([x for n,x in group]))
'@ | & $tv - $suite $z $p
$files=@('src/testence/engine/rendered_text.py','tests/test_rendered_fragments.py',"$p/text_layout.py")
& .venv/Scripts/ruff.exe format --no-cache @files
& .venv/Scripts/ruff.exe check --no-cache @files
git diff --check
Get-Date -Format o
@'
from pathlib import Path
import ast, math, subprocess, sys
def source(file):
    return ast.parse(Path(file).read_text(encoding="utf-8"),feature_version=(3,10))
def string(tree,key):
    return next(ast.literal_eval(s.value) for s in tree.body if isinstance(s,ast.Assign)
                and isinstance(s.targets[0],ast.Name) and s.targets[0].id==key)
tree=source("tests/test_rendered_fragments.py")
counts=[math.prod(len(d.args[1].elts) for d in s.decorator_list if isinstance(d,ast.Call)
              and isinstance(d.func,ast.Attribute) and d.func.attr=="parametrize")
        for s in tree.body if isinstance(s,ast.FunctionDef) and s.name.startswith("test_")]
print(counts,sum(counts))
path="src/testence/engine/rendered_text.py"
script=source(Path(sys.argv[1])/"text_layout.py")
base=string(script,"BASE")
before=ast.parse(subprocess.check_output(["git","show",base+":"+path]))
for tree in (before,source(path)):
    raw=string(tree,"SELECTOR")
    for js in (raw,raw.replace("getComputedStyle(","countStyle390(").replace("document.createRange()","countRange390()")):
        body=string(script,"SAMPLE").replace("__SELECTOR__",js)
        subprocess.run(["node","--check","-"],input=body.encode(),check=True)
print("four JS sources parsed")
'@ | & $tv - $p
if($LASTEXITCODE){throw 'syntax'}
& .venv/Scripts/ruff.exe format --check --no-cache src tests bench scripts examples
& .venv/Scripts/ruff.exe check --no-cache src tests bench scripts examples
& .venv/Scripts/mypy.exe --cache-dir "$z/mypy381-fc898120cdaf4547a9f8fc8e71d0fa15" src scripts
git diff --check
```

## Ближайшая последовательная проверка

Запускать в интерактивном окружении с переменными первого блока.
В обычном, неточном и уникальном поиске скрытый разделитель должен
привести к отказу. Два совпадения исходного фильтра должны сохранить
ошибку строгого выбора. После замены элемента нужна новая проверка.
В совместной проверке строки `#one` ожидаем ошибку только для
`state/saved`, соседнее поле `flag/saved` остаётся успешным.

```powershell
$out="$z/s390-$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    & $tv -B -m pytest -q --testence-headless tests/test_rendered_fragments.py --basetemp="$out/controls" --tb=short *> "$out/controls.log"
    if($LASTEXITCODE){throw 'rendered fragment controls'}
    & $tv -B -m pytest -q --testence-headless tests/test_release_corpus.py tests/test_expect_text.py tests/test_text_wait_budget.py tests/test_collection_text.py tests/test_unique_text.py tests/test_ui_headings.py tests/test_ui_together.py tests/test_playwright_wait.py tests/test_state_budget.py --basetemp="$out/regression" --tb=short *> "$out/regression.log"
    if($LASTEXITCODE){throw 'regression'}
    & $tv -B -u "$p/text_layout.py" "$out/forward.json" *> "$out/forward.log"
    if($LASTEXITCODE){throw 'forward'}
    & $tv -B -u "$p/text_layout.py" "$out/reverse.json" --reverse *> "$out/reverse.log"
    if($LASTEXITCODE){throw 'reverse'}
} finally {
    $lock.Dispose()
}
```

[Измеритель](text_layout.py) сравнивает JS из указанной ревизии и рабочей
копии на отдельной синтетической странице. На контрольном дефекте ожидаем
одно совпадение на базе и ноль на кандидате. На каждой из четырёх
положительных страниц оба варианта должны подтвердить все ответы.
Счётчики стилей и Range включаются отдельно от измерения времени.
В каждом порядке по 12 чередующихся пар из 200 запросов на вариант
после разогрева. Требуем меньше чтений стилей, один Range, отсутствие
регрессии медианы в обоих порядках. Время JS внутри страницы не включает
протокол и поиск Playwright. Сравнить дополнительно весь шаг с S8-375.
При расхождении сохранить первый сбойный шаг, ID и путь к журналу
в `$out`. Сверить хеши в forward.json и reverse.json. Для полного
сопоставления сохраняются первые нарушения CORE-455 s131, CORE-463 s45,
CORE-458 s82 и CORE-464 s142. Последний [полный запуск](reader-schedule.md)
до правки `r-20261226-192432-415196`. Остаётся
[общая регрессия](../../../../CONTRIBUTING.md).
