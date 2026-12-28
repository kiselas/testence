# S8-412. Повторное маскирование при подготовке отчётов

27 декабря 2026 года, ветка `codex/outcome-scopes`, исходная версия
`a8619ccdce28deaf333796f9857cf751d0e2d73d`. Windows 11, CPython 3.13.11,
ядро reference. [Архивы S8-411](record-types.md) и пять сохранённых журналов
с синтетическими маркерами из pytest-full365. В NextDish использованы
`135437be8b459b826ef19cc776fbc177b5686580`, Testence `72b8e5f`,
Playwright 1.62.0, один воркер Chromium Headless Shell. Нового запуска
браузера, экспорта файлов, pytest, изменений приложения, CI/CD и релиза нет.

## Откуда берутся затраты

[HTML](../../../../src/testence/report/html.py) и
[экспорт одного формата](../../../../src/testence/export/__init__.py)
вызывают load_run по одному разу каждый. Общего запроса на несколько
форматов у этих команд нет. Внутри одного экспорта не найдено второго
чтения файла. Есть повторная сверка попыток по очищенным событиям в
[LoadedRun.from_events](../../../../src/testence/export/_model.py).
Она оставлена на месте. Политика может изменить содержание полей,
и пропуск сверки нельзя обосновать совпадением корректных архивов.

Первый проход до изменения, мс суммарно по группе. Последний столбец
включает вторую сверку и построение модели. Запись файлов не измерялась.

| Группа | Чтение | Первая сверка | Маскирование | Модель |
| --- | ---: | ---: | ---: | ---: |
| NextDish | 1 495,72 | 347,28 | 24 447,71 | 609,25 |
| scale | 1 751,33 | 452,89 | 27 784,07 | 921,44 |
| aligned | 7,69 | 0,71 | 14,80 | 1,21 |
| mock | 388,29 | 43,09 | 3 097,70 | 88,59 |
| native | 1 268,59 | 155,77 | 15 241,93 | 299,95 |

Все 139 108 событий после сверки в этих группах уже были очищены
при записи. Для scale из 54 094 физических записей осталось 54 086
после сведения нескольких run.end к одному на прогон. Подготовка
повторяющихся идентификаторов и проверка одних и тех же полей
потребовали больше времени, чем разбор JSON.

## Изменение и границы

[redact_events](../../../../src/testence/evidence/sanitize.py) заново
выбирает политику при каждом вызове. Срок жизни вспомогательных структур
ограничен одним вызовом. Для точных имён длиной до 96 символов хранятся
не более 512 решений о чувствительности ключа. Для обычных строк до 512
символов сохраняется до 2 048 ссылок на значения, которые проверка текста
вернула тем же объектом. При заполнении соответствующая структура очищается.

Проверки имени поля, пар «имя — значение» и формы адреса элемента
предшествуют повторному использованию текста. Вложенный JSON, JSONL,
изменённые значения и подклассы str проходят обычную обработку.
Списки и словари создаются заново. Отдельный вызов sanitize, включая
запись с известными секретами, не использует эти структуры.
[Описание формата](../../../ru/evidence-schema.md) обновлено.

Claude проверил снимок модуля без запуска кода. По итогам ревью в
[контроли](../../../../tests/test_ledger_redaction.py) включены смена
keys и allow_keys после заполнения обеих структур и смена контекста одной
строки между обычным полем, token и значениями именованной записи.

## Парное чтение архивов

Для каждого каталога обе версии обработали один и тот же список событий.
Очередность версий чередуется. Загрузка и вычисление SHA-256 по JSON
с сохранением типов и порядка вынесены за границы измерения.
Совпали все результаты. Входные события после обработки не изменились.

| Группа | Каталоги | События | До, мс | После, мс |
| --- | ---: | ---: | ---: | ---: |
| NextDish | 6 | 42 894 | 28 403,19 | 5 654,54 |
| scale | 2 | 54 086 | 33 782,66 | 6 286,42 |
| aligned | 2 | 44 | 13,68 | 4,09 |
| mock | 63 | 9 198 | 3 967,67 | 884,17 |
| native | 63 | 32 886 | 15 629,31 | 2 956,62 |
| Всего | 136 | 139 108 | 81 796,51 | 15 785,84 |

В этом обходе время маскирования снизилось на 80,7%. Контрольные суммы
NextDish `68fe2ba1355c47abddcb36fe08ddca339b022c066e1eacd04a0c59c6ecf323f2`
и scale `c393ac620d2661af9a1c9a335d15c6501366566ab21a68e3d07f0144a29dc0e5`.
В scale объединены два архива с разным объёмом диагностики. Нельзя
переносить суммарную экономию на один прогон 1 000 кейсов или на браузер.

В пяти дополнительных архивах из [сценариев старых журналов](../../../../tests/test_redaction_policy.py)
изменилось ровно по одной записи из пяти. В каждом результате одна
замена и ни одного из двух контрольных значений. В пятом архиве остался
открытый параметр view=compact. Все пять сохранили по одному ledger.damage
после преднамеренной замены данных в старых исходниках. Совпало содержимое
обеих версий. Вложения и итоговые HTML не проверялись.

Последний архив NextDish `s8295-chad-pairedcss` сохраняет нарушения
CORE-455 s131, CORE-463 s45, CORE-458 s82, CORE-464 s142 при 20
подтверждениях. Для четырёх воркеров исходная точка
`r-20261225-202943-b3043e` с 996 подтверждениями из 1 000.
Результаты браузерных шагов в этом цикле не переоценивались.

## Воспроизведение

Первый блок Python выполнялся на a8619cc. Для последующих команд нужна
рабочая копия S8-412 с доступной историей Git и сохранёнными архивами.
Ruff прошёл по 506 файлам. В первом проходе mypy для тестов потребовал
тип двух списков и счётчика. После исправления проверены 154 файла и
отдельно оба изменённых файла Python. AST насчитал 31 новый сценарий.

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
import time
sys.path.insert(0,str(Path('src').resolve()))
from testence.metrics import read_raw_run
from testence.evidence.reconcile import reconcile_events
from testence.evidence.sanitize import recorded_policy,redact_events
from testence.export import LoadedRun
def measure(key,f,*args):
    t=time.perf_counter_ns()
    result=f(*args)
    times[key]+=time.perf_counter_ns()-t
    return result
def diff(a,b):
    return sum(x!=y for x,y in zip(a,b))+abs(len(a)-len(b))
def mock_runs(pattern):
    for f in sorted(z.glob('pytest-full*/'+pattern+'/*/runs/*/run.jsonl')):
        if any(s.endswith('current') for s in f.parts):continue
        if 'pytest-full155'<=f.parents[4].name<='pytest-full365':
            yield f.parent
base=z/'pytest-full365'/'test_reports_change_for_matchi0'
for label,folders in [
  ('nextdish',[suite/'runs'/f's8295-ch{tag}-pairedcss' for tag in "y z aa ab ac ad".split()]),
  ('scale',[next((z/'scale306'/name/'runs').iterdir()) for name in ('0-full','0-shell')]),
  ('aligned',[base/'first',base/'second']),
  ('mock',mock_runs('test_mocking_in_a_real*')),
  ('native',mock_runs('test_native_mocking_in_a_real*'))]:
    times=collections.Counter()
    count=changes=recomputed=0
    for i,folder in enumerate(folders,1):
        raw=measure("raw",read_raw_run,folder)
        events=measure("reconcile",reconcile_events,raw)
        del raw
        cleaned=measure("redact",redact_events,events,recorded_policy(events))
        changes+=measure("diff",diff,events,cleaned)
        count+=len(events)
        del events
        model=measure("project",LoadedRun.from_events,cleaned,folder)
        recomputed+=diff(model.events,cleaned)
        del model,cleaned
    print(label,i,count,changes,recomputed,{k:round(v/1e6,2) for k,v in times.items()},flush=True)
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import time,types,hashlib,subprocess,importlib
sys.path.insert(0,str(Path("src").resolve()))
from testence.metrics import load_run
current=importlib.import_module("testence.evidence.sanitize")
key="testence.evidence.sanitize_before"
old=sys.modules[key]=types.ModuleType(key)
path="a8619cc:src/testence/evidence/sanitize.py"
exec(compile(subprocess.check_output(["git","show",path]),path,"exec"),old.__dict__)
def digest(rows):
    h=hashlib.sha256()
    for row in rows:
        h.update(json.dumps(row,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()+b'\n')
    return h.digest()
print(current.__file__)
def mock_runs(pattern):
    for f in sorted(z.glob('pytest-full*/'+pattern+'/*/runs/*/run.jsonl')):
        if any(s.endswith('current') for s in f.parts):continue
        if 'pytest-full155'<=f.parents[4].name<='pytest-full365':
            yield f.parent
base=z/'pytest-full365'/'test_reports_change_for_matchi0'
for label,folders in [
  ('nextdish',[suite/'runs'/f's8295-ch{tag}-pairedcss' for tag in "y z aa ab ac ad".split()]),
  ('scale',[next((z/'scale306'/name/'runs').iterdir()) for name in ('0-full','0-shell')]),
  ('aligned',[base/'first',base/'second']),
  ('mock',mock_runs('test_mocking_in_a_real*')),
  ('native',mock_runs('test_native_mocking_in_a_real*'))]:
    totals=[0,0]
    group=hashlib.sha256()
    count=0
    for i,folder in enumerate(folders,1):
        events=load_run(folder)
        count+=len(events)
        baseline=digest(events)
        hashes=[]
        for j in (i%2,1-i%2):
            mod=(old,current)[j]
            t=time.perf_counter_ns()
            clean=mod.redact_events(events)
            totals[j]+=time.perf_counter_ns()-t
            hashes.append(digest(clean))
            del clean
        assert hashes[0]==hashes[1] and digest(events)==baseline
        group.update(hashes[0])
        del events
    print(label,i,count,[round(t/1e6,2) for t in totals],group.hexdigest(),flush=True)
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import time,types,hashlib,subprocess,importlib
sys.path.insert(0,str(Path("src").resolve()))
from testence.metrics import load_run
current=importlib.import_module("testence.evidence.sanitize")
key="testence.evidence.sanitize_before"
old=sys.modules[key]=types.ModuleType(key)
path="a8619cc:src/testence/evidence/sanitize.py"
exec(compile(subprocess.check_output(["git","show",path]),path,"exec"),old.__dict__)
def digest(rows):
    h=hashlib.sha256()
    for row in rows:
        h.update(json.dumps(row,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()+b'\n')
    return h.digest()
base=z/'pytest-full365'
names=['test_export_and_report_redact_0','test_export_masks_email_next_t0',
 'test_export_applies_the_policy0/with-policy','test_export_applies_the_policy0/plain',
 'test_fragment_policy_is_reappl0']
for name in names:
    root=base/name/'runs/r-legacy'
    if not root.is_dir():
        print(name,"absent")
        continue
    events=load_run(root)
    before=digest(events)
    expected=old.redact_events(events)
    actual=current.redact_events(events)
    assert digest(expected)==digest(actual) and digest(events)==before
    content=json.dumps(actual)
    print(name,len(events),sum(a!=b for a,b in zip(events,actual)),
        content.count("<redacted>"),content.count("legacy-clear-authtoken-77"),
        content.count("legacy-field-83"),content.count("view=compact"),
        sum(e["kind"]=="ledger.damage" for e in actual))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@('src/testence/evidence/sanitize.py','tests/test_ledger_redaction.py')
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
& .venv/Scripts/mypy.exe --cache-dir "$z/mypy381-fc898120cdaf4547a9f8fc8e71d0fa15" --follow-imports=silent --check-untyped-defs @files
if($LASTEXITCODE){throw 'mypy changed'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast,math
for f in ['tests/test_ledger_redaction.py']:
    tree=ast.parse(Path(f).read_text(encoding="utf-8"),feature_version=(3,10))
    sizes={a.targets[0].id:len(a.value.elts) for a in tree.body if isinstance(a,ast.Assign) and isinstance(a.value,ast.Tuple) and isinstance(a.targets[0],ast.Name)}
    cases=[math.prod(sizes[d.args[1].id] if isinstance(d.args[1],ast.Name) else len(d.args[1].elts) for d in n.decorator_list if isinstance(d,ast.Call) and getattr(d.func,"attr","")=="parametrize") for n in tree.body if isinstance(n,ast.FunctionDef) and n.name.startswith("test_")]
    print(f,cases,sum(cases))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
```

## Следующий запуск

Фоновые тесты на основном ноутбуке ограничены. Открыты 31 контроль,
регрессия маскирования и экспорта. Запускать последовательно, сохранить
время, номера запусков и первую ошибку в каталоге s412 под
outputs/s8155-20261221. Затем измерить полное время до готового файла
для каждого формата. Для нескольких форматов сравнить число чтений и
пиковую память. Отклонить общий снимок, если он позволяет обработчику
изменить результат другого формата или пропустить проверку при новом запросе.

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
$files=@('tests/test_ledger_redaction.py','tests/test_redaction.py','tests/test_redaction_policy.py','tests/test_evidence_filtering.py','tests/test_secret_outside_values.py')
$out="$z/s412-$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    & $tv -B -m pytest -q --testence-headless @files --basetemp="$out/controls" --tb=short *> "$out/controls.log"
    if($LASTEXITCODE){throw 'controls'}
    & $tv -B -m pytest -q --testence-headless tests/test_evidence.py tests/test_evidence_scale.py tests/test_pack.py tests/test_report.py tests/test_export.py tests/test_export_parameters.py tests/test_export_junit.py tests/test_allure_compat.py tests/test_allure_stream.py tests/test_documentation.py tests/test_release_corpus.py --basetemp="$out/regression" --tb=short *> "$out/regression.log"
    if($LASTEXITCODE){throw 'regression'}
} finally {
    $lock.Dispose()
}
```
