# S8-422. Когда появилась кнопка первого блюда

27 декабря 2026 года. Рабочая ветка codex/outcome-scopes от
`e9a965aa3ed5a7e2c8bac35a0d67e1c96b7e568f`. Стенд NextDish ND-058
`135437be8b459b826ef19cc776fbc177b5686580`. Windows 11, CPython 3.13.11,
Playwright 1.62, Chromium Headless Shell, один воркер. Нового прогона нет.

## Что удалось проверить по архивам

[Серия S8-417](row-order.md) записана на 72b8e5f. Новый
[анализатор](catalog_report.py) сверил в каждом из шести журналов 618 кликов
с данными драйвера и нашёл по 23 тройки. У CORE-455 шаги s14, s19, s25,
у остальных s12, s17, s23. CORE-460 не создаёт такую тройку, остаётся
в проверке состава модуля. Всего 138 троек. Поиск до первой попытки
взаимодействия занял по медиане 33,404 / 2,947 / 2,952 мс соответственно.
В каждой тройке первый дольше среднего двух остальных. Медиана разности
30,522 мс, минимум 22,643 мс. Это наблюдение, оценивать экономию рано.

У 132 попыток в net один GET каталога, у шести CORE-446 по пять.
Есть method, path, status, n, нет времени ответа. В последнем журнале
`s8295-chad-pairedcss` сохранились 20 подтверждений и четыре нарушения
(CORE-455 s131, CORE-463 s45, CORE-458 s82, CORE-464 s142).
Ни одна привязка claim/assertion не менялась.

## Следующий эксперимент

Включить только `S8422_CATALOG=1` в полном профиле pairedcss с часами шагов.
[Плагин](bundle_plugin.py) исключает одновременные пробы dashboard и poll.
[Обёртка](catalog_clock.py) устанавливает [наблюдатель](catalog_watch.js)
при открытии /dashboard. После третьего зафиксированного клика выполняет
одно чтение. В catalog-clock.json идут номер события, номер кейса и семь
отметок performance в мс. Это нажатие «Новый шаблон», начало загрузки
ресурса, конец ответа, наблюдение включённой кнопки в DOM, ввод заголовка,
pointerdown и click. Путь, ввод и названия блюд не выгружаются.

DOM означает первое наблюдение того же узла после последнего появления
или включения. Видимость, завершение анимации, соответствие текста конкретному
блюду и точный момент разрешения локатора по нему не установлены.
Таймер ресурса включает клиентскую работу. Проверяется один завершённый
ресурс с началом между открытием формы и кликом, известный при чтении.
Resource Timing не устанавливает HTTP-метод и не видит ещё не завершённый
запрос. В журнале отдельно требуем GET 200 для всех чтений каталога.
Проверки UI и независимые чтения стенда сохраняются.

В текстовом ревью Claude (партия 25) отметил ограниченность буфера,
стоимость обходов, ввод по символам и границу между DOM и видимостью.
Использован PerformanceObserver с чтением очереди, обход ограничен панелью.
Сценарий требует один fill. Несколько input отклоняются. Намеренно нет
проверки стилей внутри наблюдателя. [Контроли](test_catalog_clock.py)
включают многобуквенный fill, нулевой буфер, пропуск, двойной запрос,
замену узла, клавиатуру, неверный порядок и чужие записи.

Сначала сравнить обычные и инструментированные прогоны ABBA по времени
первых трёх действий и модуля. При заметном сдвиге повторить серию,
измерить стоимость самого наблюдения. Внутри серии B сравнить избыток
seek по группам DOM до/после ввода. Если задержка сохраняется при готовой
к вводу строке, следующий контроль — [перестановка строк](row_order.py).
Если разница сосредоточена после ввода, проверить задержку рендера и
повторный поиск Playwright на отложенной вставке. Часы браузера и драйвера
не вычитать друг из друга. Если группа пуста, сравнение не установлено.

## Выполнено локально

Чтение архивов около 3,4 с. Статические проверки около 20 с.
Ruff проверил 513 файлов и четыре файла лаборатории, mypy 155 и четыре.
При первой проверке mypy потребовались явные типы, путь к stand и
проверка наличия Node. После правок ошибок нет. Проверен синтаксис JS.

```powershell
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
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
from testence.evidence import read_serial_ledger
from catalog_report import driver
from statistics import median
counts=collections.Counter()
rows=[]
for tag in "y z aa ab ac ad".split():
    root=z/("s8295-ch"+tag)/("s8295-ch"+tag+"-pairedcss")
    events=list(read_serial_ledger(suite/"runs"/root.name))
    groups=list(driver(root,events))
    assert len(groups)==23
    reads={e["case_id"]:e["reads"] for e in events if e["kind"]=="net"}
    for n,seq,seek in groups:
        rows.append(seek)
        hits=[r for r in reads[f"banquets.ru.core-{n}"] if r["path"].endswith("/catalog")]
        assert hits and all(r["method"]=="GET" and r["status"]==200 for r in hits)
        counts[sum(r["n"] for r in hits),tuple(sorted(hits[0]))]+=1
print(len(rows),counts)
print([round(median(col),3) for col in zip(*rows,strict=True)])
diffs=[a-(b+c)/2 for a,b,c in rows]
print(min(diffs),median(diffs),sum(diffs))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("$p/bundle_plugin.py","$p/catalog_clock.py","$p/catalog_report.py","$p/test_catalog_clock.py")
node --check "$p/catalog_watch.js"
if($LASTEXITCODE){throw 'js syntax'}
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
$env:MYPYPATH=$suite
& .venv/Scripts/mypy.exe --cache-dir "$z/mypy381-fc898120cdaf4547a9f8fc8e71d0fa15" --follow-imports=silent --check-untyped-defs @files
if($LASTEXITCODE){throw 'mypy changed'}
```

## Команды следующей проверки

Только в разрешённой интерактивной сессии с локальным стендом и отдельной
оболочкой. Не добавлять в CI. Новый pytest и полная регрессия не запускались.
При любом отличии от контрольных четырёх нарушений остановиться, сверить
первый расходящийся шаг в `$suite/runs/$run`, диагностические файлы
`$out/$run` и журналы в `$z`. Код выхода 1 сам по себе ничего не подтверждает.

```powershell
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
$lab="$z/catalog422-$([guid]::NewGuid().ToString('N'))"
if($env:S8371_DASHBOARD -or $env:S8375_POLL -or $env:S8386_VISIBILITY -or $env:S8422_CATALOG){throw 'use a fresh shell'}
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    & $tv -B -m pytest -q "$p/test_catalog_clock.py" --basetemp="$lab-pytest" --tb=short *> "$lab-pytest.log"
    if($LASTEXITCODE){throw 'catalog controls'}
    $env:TESTENCE_BROWSER_CHANNEL='chromium-headless-shell'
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
    foreach($tag in 'cat422a','cat422b','cat422c','cat422d'){
        $out="$z/s8295-ch$tag"
        $run="s8295-ch$tag-pairedcss"
        if((Test-Path $out) -or (Test-Path "$suite/runs/$run")){throw 'choose unused tags'}
        $probe=$tag -in 'cat422b','cat422c'
        $env:S8422_CATALOG=if($probe){'1'}else{$null}
        pwsh -NoProfile -File "$p/late_field.ps1" -Replay -ModuleMode pairedcss -ReadinessWorkers 2 -Suite $suite -RunnerPython $tv -Out $out *> "$z/field422-$tag.log"
        $rc=$LASTEXITCODE
        if($rc -ne 1 -or !(Test-Path "$out/completed.json") -or (Get-Content "$out/completed.json" -Raw |ConvertFrom-Json).pairedcss -ne 1){throw "inspect $tag exit $rc"}
        & $tv -B -u "$p/channel_module.py" $suite $z "shell:$tag" *> "$z/compare422-$tag.log"
        if($LASTEXITCODE){throw "module $tag"}
        if(!$probe){
            if(Test-Path "$out/$run/catalog-clock.json"){throw 'unexpected probe'}
            continue
        }
        & $tv -B -u "$p/catalog_report.py" $suite "$out/$run" *> "$z/report422-$tag.log"
        if($LASTEXITCODE){throw "observer $tag"}
    }
} finally {
    $env:S8422_CATALOG=$null
    $lock.Dispose()
}
```
