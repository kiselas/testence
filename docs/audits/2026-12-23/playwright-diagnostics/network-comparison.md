# S8-405. Сетевые различия в сравнении времени

27 декабря 2026 года. Testence `codex/outcome-scopes` от
`b80b844af9ec65fceff6ba7fc2ff116ff97c873a`. Windows 11, CPython 3.13.11,
Playwright 1.62.0. Синтетические архивы NextDish от
`135437be8b459b826ef19cc776fbc177b5686580`, Testence от `72b8e5f`,
Chromium Headless Shell, один воркер. Приложение, планы и CI/CD без изменений.

## Где могло появиться ложное ускорение

[Сравнение времени](../../../../src/testence/timing_workload.py) уже учитывало
порядок записанных методов API и DSL, локаторы и счётчики части ожиданий.
Но операции wait_for_response, wait_for_request и wait_for_ws пропускались,
а сетевые изменения и события подмен не участвовали в сравнении. При прочих
равных выпадение такой работы могло оставить прежнюю подпись.

[Подпись network](../../../../src/testence/timing_network.py) теперь сравнивает
для каждого варианта порядок изменений, метод, шаблон пути, статус или обрыв,
признак подмены, регистрации подмен и действия с WebSocket. Ожидания
сопоставляются по виду, количеству и записанному исходу с проверкой
[целостности сводки](../../../../src/testence/timing_waits.py).
Принадлежность проверяется в пределах исходной попытки и воркера. Перенос
целого варианта на другой воркер не меняет подпись. В отчёт выходят только
хеш и счётчики. Старый отчёт без network пересчитать из исходного журнала.

Пропуски захвата, насыщение сводки из 40 изменений, отсутствие флага mocked,
неизвестный исход ожидания и ошибочное сопоставление блокируют процент.
При отсутствии сведений о подмене сохраняется отдельная причина
`unknown_network_mock_origin`. Если таймер не задан положительным конечным
числом в допустимом диапазоне, процент недоступен. Диагностические дельты
остаются. [Справка](../../../ru/reference.md) описывает ограничения.

Фоновые GET зависят от времени работы страницы. Они остаются в browser_reads.
Шаблон пути не идентифицирует тело или отдельную сущность. По агрегату
невозможно доказать порядок вызовов внутри группы, факт доставки каждого
события, действия вне области захвата или отсутствие пропусков в обоих
журналах. Признак подмены относится только к зафиксированному запросу.
Подпись не заменяет результат UI, свежую независимую проверку и решение CI.

## Что удалось воспроизвести на 136 исходных журналах

Исполнены загрузка и сравнение соседних архивов внутри каждой группы.
Во всех пяти группах по одной уникальной подписи network. В таблице приведены
суммы по группе. Число ожиданий отражает сохранённые записи, включая
[старое удвоение записей об отмене](network-window.md).

| Архивы | Журналов | Попыток | verified | Изменений | Ожиданий | Подмен и событий WebSocket |
|---|---:|---:|---:|---:|---:|---:|
| mocked | 63 | 252 | 0 | 252 | 252 | 189 |
| native-mocked | 63 | 882 | 0 | 882 | 882 | 441 |
| NextDish y…ad | 6 | 144 | 120 | 1 224 | 0 | 0 |
| scale306 full и shell | 2 | 2 000 | 1 992 | 0 | 0 | 0 |
| Пара first и second | 2 | 4 | 4 | 0 | 0 | 0 |

В 132 старых журналах не хватает флага подмены у 2 358 записей. Ранее
их сравнение уже блокировали другие причины. Случаев ошибочно выданного
процента в архиве не установлено. Из 131 сравнения в 130 процент скрыт.
У [контрольной пары](../../../../tests/test_timing_workload.py) два варианта
и две подтверждённые проверки на запуск. Сохранены заданные 1 000 → 800 мс
и −20%. Это контроль расчёта, прирост производительности не измерялся.

Последние ID контролей `r-20261226-194021-b96a58`, `r-20261226-194029-98b111`,
`r-20261225-202943-b3043e`. Для [S8-401](step-sources.md) последний ID
`s8295-chad-pairedcss`. В каждом архиве 1 063 утверждения, 408 oracle,
1 783 операции. Первые нарушения CORE-455 s131, CORE-463 s45, CORE-458 s82,
CORE-464 s142. Сводные SHA-256 по именам и подписям в порядке таблицы приведены ниже.

```text
d18485f20f714b2288f85719b9c1011a0c067cac3cdaa6c9fa8d16804e092a5a
f1c7d8bfa44d32e518656a35d419b95a9d7255ab7206577a1fb330d7cf33a1db
e07dfe76cb0db10ac02d2f33fccc5bb9b88c218f1045e64992a697bca7498c10
fdb1152d6429dda0382dad914f299c9b4754d558492f4c978f74c3317369559d
173fce2fd191c8304b74d207f9bad1ea73347d8361fcc913075b0dd41be416f8
```

## Готовность Playwright

[Подробный таймер](step_clock.py) вызывает EventInfo.is_done один раз перед
замером value. Делит чтения на ready, pending и unknown без повторного
получения результата. Данные в event-clock.json связаны с step-clock.json
через SHA-256. В каждом шаге должны сойтись число вызовов, сумма времени
в наносекундах и число исключений. Вызов is_done не входит во время value,
но добавляет работу внутри шага. Pending включает задержку диспетчера.
Приписывать её серверу целиком нельзя. Из [старых архивов](network-candidates.md)
восстановить это разделение невозможно. В [парном отчёте](dashboard_report.py)
с указанным режимом наличие файла обязательно.

## Выполненные команды

В корне рабочей копии с editable Testence. AST, Ruff по 504 файлам
и отдельно по изменённым файлам, mypy по 154 файлам и дополнительный
контроль трёх файлов прошли. Расширенный диагностический просмотр 42
затронутых тестовых модулей на исходной ревизии дал 217 замечаний mypy
вне обязательной области. Среди них подмена движка частичными объектами,
динамические поля и распаковка пар в test_repeated_steps.py. Это число
сообщений анализатора. Исполнение этих тестов пока не подтверждено.
Локальная сводка сохранена в `$z/review405.txt`.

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
from collections import Counter
import hashlib
from testence.timing import load, compare
from step_sources import CAPTURES, read_capture, signature
def mock_runs(pattern):
    for f in sorted(z.glob('pytest-full*/'+pattern+'/*/runs/*/run.jsonl')):
        if any(s.endswith('current') for s in f.parts):continue
        if 'pytest-full155'<=f.parents[4].name<='pytest-full365':
            yield f.parent
def report(label,folders):
    digest=hashlib.sha256()
    previous=None
    changes=Counter()
    issues=Counter()
    shapes=set()
    counts=Counter()
    for folder in folders:
        result=load(folder,include_workload=True)
        w=result['workload']
        issues.update(w['issues'])
        shapes.add(w['network'])
        counts.update({k:w[k] for k in ('attempts','verified','browser_writes','network_waits','network_interventions')})
        counts['runs']+=1
        digest.update((folder.name+' '+w['network']+'\n').encode())
        if previous is not None:
            data=compare(previous,result)['workload']
            changes[(tuple(data['differences']), data['wall_change_pct'])]+=1
        previous=result
    print(label,dict(counts),dict(issues),len(shapes),changes.most_common(3),digest.hexdigest(),folder.name)
for pattern in ('test_mocking_in_a_real*','test_native_mocking_in_a_real*'):
    report(pattern,mock_runs(pattern))
def nextdish():
    for tag in CAPTURES:
        name,events,*_=read_capture(suite,z,tag)
        signature(name,events)
        yield suite/'runs'/name
report('nextdish',nextdish())
report('scale',[next((z/'scale306'/name/'runs').iterdir()) for name in ('0-full','0-shell')])
base=z/'pytest-full365'/'test_reports_change_for_matchi0'
report('aligned',[base/'first',base/'second'])
for e in map(json.loads,(base/'first'/'run.jsonl').open('rb')):
    if e["kind"] in {"test.start","test.end"}:
        print(e["kind"],e["variant_id"],[k for k in ("worker","nodeid","test","attempt_id","proof_id") if k in e])

'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
from collections import Counter
import hashlib
from testence.timing import load, compare
from step_sources import CAPTURES, read_capture, signature
def mock_runs(pattern):
    for f in sorted(z.glob('pytest-full*/'+pattern+'/*/runs/*/run.jsonl')):
        if any(s.endswith('current') for s in f.parts):continue
        if 'pytest-full155'<=f.parents[4].name<='pytest-full365':
            yield f.parent
def missing(folders):
    c=Counter()
    for folder in folders:
        with (folder/"run.jsonl").open("rb") as file:
            for e in map(json.loads,file):
                if e["kind"]=="net":
                    c.update("with_flag" if "mocked" in m else "missing" for m in e["mutations"])
    print(c)
for pattern in ('test_mocking_in_a_real*','test_native_mocking_in_a_real*'):
    missing(mock_runs(pattern))
missing(suite/'runs'/f's8295-ch{tag}-pairedcss' for tag in CAPTURES)
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
& .venv/Scripts/mypy.exe --cache-dir "$z/mypy381-fc898120cdaf4547a9f8fc8e71d0fa15" --follow-imports=silent --check-untyped-defs tests/test_timing_network.py "$p/test_event_clock.py" "$p/step_clock.py"
if($LASTEXITCODE){throw 'mypy lab'}
$files=@('src/testence/timing_network.py','src/testence/timing_workload.py',"$p/step_clock.py","$p/dashboard_report.py","$p/step_clock_lab.py","$p/test_event_clock.py",'tests/test_timing_network.py')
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

Расширенная диагностика на базе до правок выполнялась командой
`& .venv/Scripts/mypy.exe --cache-dir "$z/mypy381-fc898120cdaf4547a9f8fc8e71d0fa15" --follow-imports=silent --check-untyped-defs --no-error-summary --no-pretty --show-error-codes @(git diff --name-only 5b0ff28 b80b844 -- "tests/*.py")`.

## Следующий последовательный запуск

[54 варианта отчёта](../../../../tests/test_timing_network.py) и
[28 проверок разбиения](test_event_clock.py) подсчитаны по AST. Нового запуска
pytest и Chromium не было. Переменные заданы в начале блока выше.
[Лаборатория](step_clock_lab.py) проверяет готовое событие, отдельный таймаут,
видимый результат и вложенную ошибку. Проверить `$out/lab/event-clock.json`,
`$out/lab/step-clock.json`, `$out/lab/steps/run.jsonl`, затем
[парный опыт](visibility-probes.md) и [регрессию](../../../../CONTRIBUTING.md).

```powershell
$out="$z/s405-$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    & $tv -B -m pytest -q --testence-headless tests/test_timing_network.py "$p/test_event_clock.py" --basetemp="$out/controls" --tb=short *> "$out/controls.log"
    if($LASTEXITCODE){throw 'timing controls'}
    & $tv -B -m pytest -q --testence-headless tests/test_timing_workload.py tests/test_timing_browser.py tests/test_timing_aggregate.py tests/test_reference_and_timing.py tests/test_attempt_timing.py tests/test_network_candidates.py tests/test_network_window.py tests/test_documentation.py tests/test_release_corpus.py --basetemp="$out/regression" --tb=short *> "$out/regression.log"
    if($LASTEXITCODE){throw 'regression'}
    & $tv -B -u "$p/step_clock_lab.py" "$out/lab" *> "$out/lab.log"
    if($LASTEXITCODE){throw 'event clock'}
} finally {
    $lock.Dispose()
}
```
