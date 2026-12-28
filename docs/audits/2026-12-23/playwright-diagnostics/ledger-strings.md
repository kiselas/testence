# S8-406. Разбор журналов и диагностика пропавших результатов

27 декабря 2026 года. Testence `codex/outcome-scopes` от
`44508c4e2bf65a5f9e086456515fb74c7bd17ca8`. Windows 11, CPython 3.13.11.
На входе [архивы четырёх воркеров](../collection-guard/envelope-cost.md)
и [NextDish](reader-clock.md) `135437be8b459b826ef19cc776fbc177b5686580`
на Testence `72b8e5f`, Playwright 1.62.0, Chromium Headless Shell, один воркер.
Новых запусков браузера, pytest, CI/CD и публикации нет.

## Почему парсер остался прежним

В cProfile при загрузке отчёта с workload на `r-20261225-202752-a55b62`
вызовы parse_ledger заняли 1 648 из 4 103 мс, на `s8295-chad-pairedcss`
521 из 1 008 мс. Профилирование меняет стоимость вызовов. Ниже отдельное
чтение в памяти без профилировщика. Время в мс по группе файлов.

| Группа | Строк | Исходный цикл | Точный тип str | Точный тип и генератор словаря |
|---|---:|---:|---:|---:|
| Два архива по 1 000 тестов | 54 094 | 1390,949 | 1463,284 | 1337,234 |
| Шесть архивов NextDish y…ad | 42 894 | 1023,081 | 1075,623 | 1119,085 |

Для ревью Claude получил фрагмент [парсера](../../../../src/testence/kernels/reference.py)
без журналов. Вариант со сборкой отдельного словаря при совпадении привязки
требует дополнительного слияния. В одном проходе с чередованием порядка по
крупным файлам он дал −3,9% и +9,4% времени соответственно. Отдельная замена
isinstance замедлила обе группы. Эффект на весь прогон не измерялся.
Как и в [прошлом опыте](../collection-guard/ledger-pool.md), оснований для
переноса в ядро нет. Для продолжения нужны повторные пары на обеих группах
и проверка пика памяти, особенно на коротких записях со связанной метаинформацией.

Для каждого файла все три результата совпали с построчным json.loads по
SHA-256 повторной сериализации с исходным порядком полей. Хеши групп
`6fc64b4b596e19edb73d6f552e4d1f7f73231993e59876bcc9e91e6eafa616af`
и `1e03ca6eb5910bebf63afdd06eeda3dca6d06f9cd96f644ac12e88703b5d072e`.
Такое сравнение не проверяет общие ссылки и повреждённые записи.
Исходные итоги [сохранены отдельно](network-comparison.md). В последнем
NextDish из 24 тестов 20 verified, остаются CORE-455 s131, CORE-463 s45,
CORE-458 s82 и CORE-464 s142. Последний большой архив `r-20261225-202943-b3043e`.
Новые решения по требованиям приложения не принимались.

## Что изменилось в тестах

- [Видимость](../../../../tests/test_visibility_probes.py) и
  [текст](../../../../tests/test_text_probes.py) требуют строку итогов для
  полного журнала даже при отбрасывании повреждённых измерений. Для неполного
  журнала сохранено требование None.
- [Поиск кандидатов](../../../../tests/test_candidate_scan.py) проверяет
  наличие подсказки до проверки её полей. Ожидаемые локаторы заданы отдельно
  от словарей на входе. У адаптера без count явно ограничен набор методов.
- [Повреждённые записи](../../../../tests/test_ledger_pool.py) проверяют тип
  исключения перед сравнением документа или байтов.
  [Пары шагов](../../../../tests/test_repeated_steps.py) объявляют размер
  возвращаемого кортежа. Шесть предупреждений об аргументах относились
  к распаковке этой пары.

Ruff прошёл на 504 файлах, mypy на 154 файлах src и scripts и отдельно на
пяти изменённых тестовых модулях. Дополнительная проверка фиксированного
списка из 42 модулей дала 217 замечаний в 29 файлах до изменений
(`$z/review405.txt`) и 139 в 24 после (`$z/review406.txt`).
Это замечания типизации. Ошибки выполнения по ним не установлены.
Следом разобрать типы смешанных данных для update в test_evidence_scale.py
и test_assurance_scope.py. Сохранить проверки обязательных утверждений и
согласованности группы. Предыдущий полный прогон относится к
[более раннему коду](reader-schedule.md).

## Повторное чтение и статические проверки

Из корня рабочей копии. В mypy для всей выборки ожидается статус 1.
Для исходного среза использовать код 44508c4 и путь review405.txt.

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
import cProfile,pstats
from testence.timing import load
for folder in (next((z/"scale306/0-full/runs").iterdir()),suite/"runs/s8295-chad-pairedcss"):
    p=cProfile.Profile()
    result=p.runcall(load,folder,include_workload=True)
    stats=pstats.Stats(p)
    print(folder.name,result["tests"],stats.total_tt)
    for (f,l,name),(cc,n,t,c,_) in sorted(stats.stats.items(),key=lambda x:-x[1][2]):
        if t<stats.total_tt/140:break
        print(Path(f).name,l,name[:33],n,round(t*1000),round(c*1000))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import subprocess,types,hashlib,time
src=subprocess.check_output(["git","show","44508c4:src/testence/kernels/reference.py"]).decode().replace("\r\n","\n")
start=src.index("            for k, v in event.items():")
stop=src.index("            claims = event.get",start)
loop=src[start:stop]
exact=loop.replace("isinstance(v, str)","type(v) is str")
merged="""            fields = {
                (share(k,k) if len(k)<=128 else k):
                (share(v,v) if type(v) is str and len(v)<=256 else v)
                for k,v in event.items()
            }
            if reuse:
                complete.update(fields)
            else:
                complete=fields
"""
def build(body):
    module=types.ModuleType("testence.kernels.archive")
    text=src[:start]+body+src[stop:]
    if body==merged:
        text=text.replace("        else:\n            complete = {}\n        if isinstance(event, dict)","        if isinstance(event, dict)")
    exec(compile(text,"reference.py","exec"),module.__dict__)
    return module.parse_ledger
readers=list(map(build,[loop,exact,merged]))
def digest(rows):
    h=hashlib.sha256()
    for row in rows:
        h.update(json.dumps(row,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode()+b"\n")
    return h.digest()
for folders in ([next((z/"scale306"/name/"runs").iterdir()) for name in ("0-full","0-shell")],
                [suite/"runs"/f"s8295-ch{tag}-pairedcss" for tag in "y z aa ab ac ad".split()]):
    ns=[0]*3
    total=shard=0
    group=hashlib.sha256()
    for folder in folders:
        for path in sorted(folder.glob("run*.jsonl")):
            data=path.read_bytes()
            expected=digest(json.loads(line) for line in data.split(b"\n") if line.strip())
            group.update(expected)
            for i in range(3):
                j=(i+shard)%3
                t=time.perf_counter_ns()
                rows=readers[j](data)
                ns[j]+=time.perf_counter_ns()-t
                count=len(rows)
                if digest(rows)!=expected: raise ValueError(path.name)
                del rows
            if count>100: shard+=1
            total+=count
    print(total,shard,[round(t/1e6,3) for t in ns],group.hexdigest())
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@('tests/test_candidate_scan.py','tests/test_ledger_pool.py','tests/test_repeated_steps.py','tests/test_text_probes.py','tests/test_visibility_probes.py')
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
$changed = @(git diff --name-only 5b0ff28 b80b844 -- "tests/*.py")
$report="$z/review406.txt"
$changed.Count
& .venv/Scripts/mypy.exe --cache-dir "$z/mypy381-fc898120cdaf4547a9f8fc8e71d0fa15" --follow-imports=silent --check-untyped-defs --no-error-summary --no-pretty --show-error-codes @changed | Set-Content -Encoding utf8 -LiteralPath $report
$messages=Get-Content $report |Where-Object {$_ -match 'error:'}
$messages.Count
$messages |Group-Object {($_ -split '\[')[-1]} |Sort-Object Count -Descending | Select-Object -First 16 Count,Name
$messages |Where-Object {$_ -match 'call-arg|name-defined|import-not-found|used-before-def|overload|syntax|unbound|return-value|has-type|func-returns-value'}|Select-Object -First 21
if($LASTEXITCODE -ne 1){throw "unexpected mypy exit $LASTEXITCODE"}
($messages |Group-Object {($_ -split ':')[0]}).Count
```

## Ожидает последовательного запуска на разрешённом устройстве

Нужны итоговые статусы обоих запусков и место первого расхождения, если оно
есть. Сохранить журналы под новым каталогом s406.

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
$files=@('tests/test_candidate_scan.py','tests/test_ledger_pool.py','tests/test_repeated_steps.py','tests/test_text_probes.py','tests/test_visibility_probes.py')
$out="$z/s406-$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    & $tv -B -m pytest -q --testence-headless @files --basetemp="$out/controls" --tb=short *> "$out/controls.log"
    if($LASTEXITCODE){throw 'controls'}
    & $tv -B -m pytest -q --testence-headless tests/test_kernels.py tests/test_text_wait_budget.py tests/test_documentation.py tests/test_release_corpus.py --basetemp="$out/regression" --tb=short *> "$out/regression.log"
    if($LASTEXITCODE){throw 'regression'}
} finally {
    $lock.Dispose()
}
```
