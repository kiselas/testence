# S8-391. Два слова на разных строках

27 декабря 2026 года. Testence от `cf718fb665401a88b01943e0c03ee8026bce9f99`
на `codex/outcome-scopes`. Windows 11, CPython 3.13.11, Playwright 1.62.0.
Использованы [архивы](reader-clock.md) синтетических сценариев NextDish
`135437be8b459b826ef19cc776fbc177b5686580`, Chromium Headless Shell,
один воркер. Последний ID данных `s8295-chad-pairedcss`. Приложение,
планы, тесты NextDish и CI/CD без изменений.

## Что удалось узнать из журналов

В каждой из шести серий сверены номера всех 2 450 завершений шагов.
У каждого из 475 успешных `expect_text` найдено своё UI-утверждение
по паре `proof_id` и `step`. Сравнения точные. Типы пробельных символов
считались внутри ожидаемой строки после обрезки краёв.

| Разделители | Шагов | Дополнительные send | Всего в send, мс |
|---|---:|---:|---:|
| Нет | 384 | 0 | 1 541,4 |
| Только обычный пробел U+0020 | 1 746 | 397 | 34 562,7 |
| Обычный и неразрывный | 90 | 0 | 280,7 |
| Только неразрывный U+00A0 | 630 | 243 | 18 025,6 |

В 720 ожиданиях есть U+00A0. На последнюю группу приходится 243 из 640
дополнительных обращений. Это повод включить U+00A0 в контрольный набор.
Время включает ожидание приложения и драйвера. По архивам нельзя определить
раскладку, число внутренних опросов, причину повторов или выигрыш от правки.
Отдельно измерить готовность текста и стоимость протокола по [S8-375](text-polls.md).

## Когда принимать разделитель

В [S8-390](text-layout.md) выявлен риск отказа при автоматическом переносе.
У `<span>Order</span> <span>saved</span>` в узком контейнере разделитель
может потерять ширину. [Селектор](../../../../src/testence/engine/rendered_text.py)
обращается к соседям только для одиночного U+0020 без положительного
прямоугольника, после проверок видимости и непрозрачности. Нужен горизонтальный
текст, положительный размер шрифта, разрешённый перенос и обычные соседи
в потоке. Сверяем последний прямоугольник слева и первый справа по высоте.
Затем сравниваем `innerText` и `textContent` родителя с обрезкой краёв.
Сохраняем результат только для последнего такого родителя до конца
синхронного запроса. Используется тот же Range. Новых команд Playwright нет.

Для слотов, вертикальной записи, сложного позиционирования и отличий
в остальном тексте родителя возможен консервативный отказ. Неразрывный
пробел по-прежнему требует собственной геометрии, точное сравнение различает
оба символа. Поиск подстроки сохраняет прежнюю нормализацию.
[Памятка автору](../../../ru/ui-quality.md). Условия уникальности до фильтрации,
тайм-ауты и независимое чтение без изменений.

## Выполнено

В [файле проверок](../../../../tests/test_rendered_fragments.py) по синтаксису
параметризации 99 случаев, включая 71 из S8-390. Из 28 новых случаев
14 используют обычный движок и 14 локально подменяют только выдачу
прямоугольников разделителя в изолированном примере селектора.
Вторая группа нужна, даже если установленный браузер сохраняет ширину.
Счётчик должен подтвердить, что подмена действительно сработала один раз.
Ruff проверил 494 файла и отдельно измеритель, mypy проверил 152 файла
с [отдельным кэшем](network-taps.md). Разобран синтаксис шести вариантов
JS без исполнения. В этой итерации фоновые pytest и Chromium не запускались.
Новых результатов браузера, ID и измерений ускорения нет.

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
        value=expected['text'].strip()
        assert expected['exact']
        rows.append((tuple(sorted(set(ord(c) for c in value if c.isspace()))), n, ns/1e6))
    allrows.extend(rows)
for key in sorted({k for k,n,x in allrows}):
    subset=[(n,x) for k,n,x in allrows if k==key]
    print(key,len(subset),sum(n-1 for n,x in subset),round(sum(x for n,x in subset),1))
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
    for js in (raw,raw.replace("getComputedStyle(","countStyle390(").replace("document.createRange()","countRange390()").replace("parent.innerText","countText391(parent)")):
        body=string(script,"SAMPLE").replace("__SELECTOR__",js)
        subprocess.run(["node","--check","-"],input=body.encode(),check=True)
tests=source("tests/test_rendered_fragments.py")
forced=string(tests,"COLLAPSED").replace("__SELECTOR__",raw.replace("document.createRange()","collapsedRange()"))
for expression in (forced,string(tests,"LINES")):
    subprocess.run(["node","--check","-"],input=expression.encode(),check=True)
print("six JS sources parsed")
'@ | & $tv - $p
if($LASTEXITCODE){throw 'syntax'}
& .venv/Scripts/ruff.exe format --check --no-cache src tests bench scripts examples
& .venv/Scripts/ruff.exe check --no-cache src tests bench scripts examples
& .venv/Scripts/mypy.exe --cache-dir "$z/mypy381-fc898120cdaf4547a9f8fc8e71d0fa15" src scripts
git diff --check
```

## Ближайшая проверка в разрешённой сессии

В той же папке с переменными из первого блока запустить последовательно.
Проверить узкую, широкую и снова узкую карточку в одном документе. На
скрытом пробеле отказ обязателен и при разных строках. В контроле без
прямоугольника допускается только обычный перенос. Смещение второго слова
через CSS, два блока, нулевой шрифт, подмена регистра, U+00A0 и одна строка
должны дать отказ. При первом расхождении сохранить ID, шаг и журнал из
`$out`. Проверки не повторять ради зелёного результата.

```powershell
$out="$z/s391-$([guid]::NewGuid().ToString('N'))"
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

[Измеритель](text_layout.py) сравнивает с
`c8f6bc40079e91836402ce63f956dfdf76659e42` до S8-390, поэтому измеряет
обе правки вместе. На скрытом разделителе ожидаем 1 совпадение у базы и 0
у кандидата. На пяти положительных страницах все результаты должны совпасть.
На первых четырёх ожидаем ноль чтений `innerText`, на переносе одно при
отсутствии положительного прямоугольника, иначе ноль. Счётчики включаются
отдельно. Требуются один Range, меньше запросов стилей и отсутствие роста
медианы в каждом порядке. Сверить хеши в forward.json и reverse.json,
по 12 пар из 200 запросов на вариант в каждом порядке после прогрева.
Ускорение внутри страницы ещё предстоит проверить на полном шаге.

При сравнении с NextDish сохранить первые нарушения CORE-455 s131,
CORE-463 s45, CORE-458 s82 и CORE-464 s142. Последний
[полный запуск](reader-schedule.md) `r-20261226-192432-415196`
предшествовал изменению. Остаётся [общая регрессия](../../../../CONTRIBUTING.md).
