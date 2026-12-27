# S8-407. Полнота утверждения и вложенные шаги

27 декабря 2026 года. Testence `codex/outcome-scopes` от
`735813564e2f6bf089ef0a3a4023aa8295735a5c`. Windows 11, CPython 3.13.11.
[Сохранённые синтетические журналы](../playwright-diagnostics/network-comparison.md).
NextDish `135437be8b459b826ef19cc776fbc177b5686580`, Testence `72b8e5f`,
Playwright 1.62.0, один воркер Chromium Headless Shell. Нового прогона
браузера, запуска pytest, изменений приложения, CI/CD и публикации нет.

## Обнаружено по коду

- Запись Event и файловый читатель уже требовали семь полей, но
  [оценка попытки](../../../../src/testence/assurance.py) при прямом
  построении отчёта могла принять привязанное утверждение API без source,
  expected или actual. Для ошибочного результата это могло дать ложный
  вывод о дефекте. Теперь обе оценки используют тот же валидатор.
  Списки и объекты в outcome или oracle_kind обрабатываются до проверки
  принадлежности множеству. Для идентификаторов и источника строка из
  одних пробелов считается пустой. Явный null допустим как значение API.
- В `expect_together` было достаточно сравнения children с нулём.
  False и 0.0 равны ему в Python. Пара вложенных шагов с отдельным
  началом и концом могла исчезнуть из стека до закрытия группы.
  Теперь проверяется тип счётчика и порядковый номер последнего начала
  шага. Счётчик ведётся за один проход. Для вложенного шага и неверного
  числа детей выдаются отдельные причины по ID. Внешний шаг допустим.
  Граница для обычных одиночных проверок требует отдельного анализа.
- [51 новый параметризованный случай](../../../../tests/test_assurance_scope.py)
  охватывает поочерёдное удаление полей при трёх исходах, типы JSON,
  null, источник и внутренний шаг до, между и после наблюдений Shop и Dish
  требования menu. Число по AST выросло с 71 до 122 в этом модуле.
  В [тестах записи](../../../../tests/test_evidence_scale.py) уточнены типы
  получателей и данных. Обновлены [описание формата](../../../ru/evidence-schema.md)
  и [английская версия](../../../en/evidence-schema.md).

## Сравнение без изменения исходных журналов

В одной процедуре согласования обе версии evaluate_attempt получают один
и тот же список событий и терминальное событие. Порядок версий чередуется.
Сравниваются все поля возвращённого словаря. Оба валидатора также применены
к каждому утверждению. Результаты всех 3 282 попыток и 8 382 проверок полей
совпали, ledger.damage отсутствует. Время в мс по группе за последний проход.

| Группа | Журналов | Попыток | verified / violated / unverified | Прошло обязательных | Оценка до / после |
|---|---:|---:|---:|---:|---:|
| NextDish y…ad | 6 | 144 | 120 / 24 / 0 | 6246 из 6378 | 139,92 / 160,17 |
| scale306, четыре воркера | 2 | 2000 | 1992 / 8 / 0 | 1992 из 2000 | 120,83 / 126,92 |
| aligned | 2 | 4 | 4 / 0 / 0 | 4 из 4 | 0,33 / 0,29 |
| mock | 63 | 252 | 0 / 0 / 252 | нет | 6,37 / 6,27 |
| native | 63 | 882 | 0 / 0 / 882 | нет | 25,01 / 26,00 |

В первом проходе до уточнения сообщений оценка NextDish заняла 111,58 и
123,48 мс. Отдельная проверка полей без сортировки и создания множества
заняла 17,898 и 11,677 мс в NextDish, 4,789 и 3,287 мс в scale306.
Замеры из разных проходов не складывать. Выигрыш по полям не доказывает
ускорение отчёта. Нужны повторные замеры от чтения до готового отчёта.
При оптимизации нельзя считать проверенное ранее событие неизменяемым.

Последние архивы `r-20261225-202943-b3043e` и `s8295-chad-pairedcss`.
В каждом NextDish сохранены нарушения CORE-455 s131, CORE-463 s45,
CORE-458 s82 и CORE-464 s142. Сравнение архивов подтверждает совместимость
на этих данных. Отказы на новых повреждённых примерах ещё не воспроизведены.

## Выполнено из корня рабочей копии

После добавления причины для группы mypy нашёл конфликт типов локальной
переменной reason. Отдельное имя group_error устранило конфликт. Ruff прошёл
на 504 файлах, mypy на 154 файлах src и scripts и отдельно на трёх изменённых
модулях. [Расширенный срез](../playwright-diagnostics/ledger-strings.md)
на тех же 42 модулях вернул статус 1, 128 замечаний в 22 файлах вместо
139 в 24. Отчёт `$z/review407.txt`.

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
$files=@('src/testence/assurance.py','tests/test_assurance_scope.py','tests/test_evidence_scale.py')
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
import ast,math,subprocess
path='tests/test_assurance_scope.py'
def sizes(src):
    return {f.name:math.prod(len(d.args[1].elts) for d in f.decorator_list if isinstance(d,ast.Call)
            and isinstance(d.func,ast.Attribute) and d.func.attr=='parametrize')
            for f in ast.parse(src,feature_version=(3,10)).body if isinstance(f,ast.FunctionDef) and f.name.startswith('test_')}
prior=sizes(subprocess.check_output(['git','show','7358135:'+path]))
now=sizes(Path(path).read_text(encoding="utf-8"))
print(len(prior),sum(prior.values()),len(now),sum(now.values()),[n for f,n in now.items() if f not in prior])
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import subprocess,types,time
from collections import Counter
sys.path.insert(0,str(Path("src").resolve()))
from testence import assurance
from testence.evidence.reconcile import reconcile_events
from testence.metrics import read_raw_run
old=types.ModuleType("testence.previous")
source=subprocess.check_output(["git","show","7358135:src/testence/assurance.py"])
exec(compile(source,"assurance-7358135.py","exec"),old.__dict__)
before,after=old.evaluate_attempt,assurance.evaluate_attempt
def compare(events,end):
    versions=(before,after) if c['attempts']%2==0 else (after,before)
    results=[]
    for fn in versions:
        t=time.perf_counter_ns()
        value=fn(events,end)
        ns[fn]+=time.perf_counter_ns()-t
        results.append(value)
    c['attempts']+=1
    c['changed']+=results[0]!=results[1]
    c[results[0]['assurance']]+=1
    c['required']+=results[0]['required_assertions']
    c['observed']+=results[0]['observed_required_assertions']
    return results[0]
replay=types.FunctionType(reconcile_events.__code__,dict(reconcile_events.__globals__,evaluate_attempt=compare))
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
    c,ns=Counter(),Counter()
    for folder in folders:
        events=read_raw_run(folder)
        c['runs']+=1
        for e in events:
            if e['kind']=='ledger.damage':c['damage']+=1
            if e['kind']=='assertion':
                c['checks']+=1
                c['fields_changed']+=old.assertion_errors(e)!=assurance.assertion_errors(e)
        replay(events)
    print(label,dict(c),[round(ns[fn]/1e6,2) for fn in (before,after)])
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$changed = @(git diff --name-only 5b0ff28 b80b844 -- "tests/*.py")
$report="$z/review407.txt"
$changed.Count
& .venv/Scripts/mypy.exe --cache-dir "$z/mypy381-fc898120cdaf4547a9f8fc8e71d0fa15" --follow-imports=silent --check-untyped-defs --no-error-summary --no-pretty --show-error-codes @changed | Set-Content -Encoding utf8 -LiteralPath $report
$messages=Get-Content $report |Where-Object {$_ -match 'error:'}
$messages.Count
$messages |Group-Object {($_ -split '\[')[-1]} |Sort-Object Count -Descending | Select-Object -First 16 Count,Name
$messages |Where-Object {$_ -match 'call-arg|name-defined|import-not-found|used-before-def|overload|syntax|unbound|return-value|has-type|func-returns-value'}|Select-Object -First 21
if($LASTEXITCODE -ne 1){throw "unexpected mypy exit $LASTEXITCODE"}
($messages |Group-Object {($_ -split ':')[0]}).Count
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import subprocess,types,time
from collections import Counter
sys.path.insert(0,str(Path("src").resolve()))
from testence import assurance
from testence.evidence.reconcile import reconcile_events
from testence.metrics import read_raw_run
old=types.ModuleType("testence.previous")
source=subprocess.check_output(["git","show","7358135:src/testence/assurance.py"])
exec(compile(source,"assurance-7358135.py","exec"),old.__dict__)
for folders in ([suite/'runs'/f's8295-ch{tag}-pairedcss' for tag in "y z aa ab ac ad".split()],
                [next((z/'scale306'/name/'runs').iterdir()) for name in ('0-full','0-shell')]):
    total=Counter()
    for i,folder in enumerate(folders):
        rows=[e for e in read_raw_run(folder) if e['kind']=='assertion']
        for mod in ((old,assurance) if i%2==0 else (assurance,old)):
            check=mod.assertion_errors
            t=time.perf_counter_ns()
            invalid=sum(bool(check(e)) for e in rows)
            total[mod]+=time.perf_counter_ns()-t
            if invalid:raise ValueError("invalid input")
    print([round(total[m]/1e6,3) for m in (old,assurance)])
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
```

## Ожидает запуска на разрешённом устройстве

Сначала новые случаи и проверки писателя, затем регрессия и проверка
корпуса. Сохранить `controls.log`, `regression.log` и первый упавший шаг
в новом каталоге s407. Предыдущий [полный прогон](../playwright-diagnostics/reader-schedule.md)
относится к другой ревизии.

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
$files=@('tests/test_assurance_scope.py','tests/test_evidence_scale.py')
$out="$z/s407-$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    & $tv -B -m pytest -q --testence-headless @files --basetemp="$out/controls" --tb=short *> "$out/controls.log"
    if($LASTEXITCODE){throw 'controls'}
    & $tv -B -m pytest -q --testence-headless tests/test_assurance.py tests/test_assurance_inventory.py tests/test_ui_assertions.py tests/test_ui_observations.py tests/test_ui_policy.py tests/test_ui_together.py tests/test_evidence.py tests/test_run_projection.py tests/test_documentation.py tests/test_release_corpus.py --basetemp="$out/regression" --tb=short *> "$out/regression.log"
    if($LASTEXITCODE){throw 'regression'}
} finally {
    $lock.Dispose()
}
```
