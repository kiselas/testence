# S8-395. Чтение привязанных событий без копирования всей строки

27 декабря 2026 года, ветка `codex/outcome-scopes`. База
`93e3bc4cd8a3ade5a6d9ac7dd72022e3024cbb8a`. Windows 11, CPython 3.13.11,
reference ABI 1. [Архивы](reader-clock.md) синтетических сценариев NextDish
`135437be8b459b826ef19cc776fbc177b5686580` получены на Chromium
Headless Shell, Playwright 1.62.0, один воркер. Последний ID данных
`s8295-chad-pairedcss`. Приложение, планы, тесты NextDish и CI/CD без изменений.

## Временные копии строк

Шесть файлов содержат 60 700 087 байт. У 42 402 из 42 894 записей начало
совпало с сериализованной привязкой test.start. Включены все 14 полей
от project_id до policy_digest, включая параметры, вариант, попытку,
требования и план. Раньше для каждой строки BytesIO выдавал полную
последовательность байт с LF, затем removesuffix формировал ещё одну
без LF. Только для совпавших строк суммарный размер этих временных
последовательностей равен 2 × 55 628 928 + 42 402 = 111 300 258 байт.
Это объём по всем строкам за время обработки. Пиковая память не измерялась.

[Читатель](../../../../src/testence/kernels/reference.py) находит очередной
LF по смещению и ограничивает сравнение текущей строкой. При совпадении
копируется только оставшаяся часть для JSON-декодера. При смене привязки
читается вся строка. При ошибке в сокращённой записи исходная строка
повторно разбирается целиком для верной позиции ошибки. Ограничение
65 536 байт относится к одной записи test.start. Обработка оборванного
хвоста, проверка манифеста, приведение схемы и контроль дублей остаются
в [модуле целостности](../../../../src/testence/evidence/reader.py).

## Что наблюдалось

Исходный файл, независимое построчное чтение json.loads и повторная
сериализация событий обеих версий дали одинаковые SHA-256 по каждому
из шести журналов. Порядок событий и полей сохранён. Каждый содержит
7 149 событий, 1 063 утверждения, 20 успешных и четыре упавших теста.

| Архив | До, мс | После, мс | SHA-256 исходных и восстановленных байт |
|---|---:|---:|---|
| y | 206,96 | 231,09 | `d9ad00582c6d07b31103641a92835a4c0241b871dcf0540cc6209185bb286619` |
| z | 187,34 | 171,27 | `16006405141dea685240d2bfb127d4d28cb6a043cfc8ac4279fdfcb00498b8c4` |
| aa | 160,88 | 134,45 | `f533894d0b9848e7ba1d307959dab09c8ad6f60456890760ad84b557bc61cd6d` |
| ab | 132,69 | 126,67 | `90942684d41b2b0ae255318dbbd430ec4882b8a5a7616ba75eb396746ad40a8e` |
| ac | 127,42 | 125,41 | `f3c4599a487d20e95087ee8ec2779e416a878a3c8b14c46ada1017aeb85d89c2` |
| ad | 160,75 | 121,75 | `140ea09bf12fd6a2bba1201044d51558edbcfa210ffdac59e00a1f818a7fb6d3` |

Один последовательный разбор архивов до правки и один после неё,
в разных процессах. Время только parse_ledger без чтения с диска,
сериализации и построения отчёта. Суммы 976,0351 и 910,6497 мс.
Разница 65,3854 мс или 6,70% в этом сравнении. Первый файл медленнее
на 24,13 мс. Прогрев и нагрузка не изолированы. Для вывода о скорости
нужны повторные сравнения в обоих порядках. На весь прогон цифру не переносить.

[Агрегированный отчёт](../../../../src/testence/timing_aggregate.py)
на новой версии для каждого архива вернул пустой issues, 24 попытки,
1 944 операции, из них 478 успешных expect_text. У старых данных
нет text_probes. Разделение на 475 привязанных шагов и три ожидания
описано в [S8-394](text-sync.md). Контрольные суммы охватывают в том числе
исходные нарушения CORE-455 s131, CORE-463 s45, CORE-458 s82 и CORE-464 s142.

## Воспроизведение чтения

Из корня рабочей копии. Команда с reference.parse_ledger использовалась
на базе и после изменения. Чтение агрегата и статическая проверка относятся
к кандидату. Ruff по 495 файлам и mypy по 152 с [отдельным кэшем](network-taps.md).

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
import ast
tree=ast.parse(Path("src/testence/kernels/reference.py").read_text(encoding="utf-8"))
keys=next(ast.literal_eval(stmt.value) for stmt in tree.body if isinstance(stmt,ast.Assign) and getattr(stmt.targets[0],"id",None)=="_BINDING_KEYS")
overall=collections.Counter()
values=collections.defaultdict(set)
amount=collections.Counter()
for tag in "y z aa ab ac ad".split():
    f=suite/"runs"/f"s8295-ch{tag}-pairedcss"/"run.jsonl"
    counts=collections.Counter()
    prefix=None
    with f.open("rb") as records:
        for line in records:
            assert line.endswith(b"\n")
            raw=line[:-1]
            e=json.loads(raw)
            counts.update(rows=1,total=len(line))
            if prefix and raw.startswith(prefix):
                counts.update(reused=1,copy=len(raw),prefix=len(prefix),suffix=len(raw)-len(prefix))
                for k,v in e.items():
                    if k not in keys and isinstance(v,str) and len(v)<=256:
                        amount[k]+=1
                        values[k].add(v)
            if e['kind']=='test.start':
                b={k:e[k] for k in keys}
                assert len(raw)<=65536
                assert all(isinstance(v,str) or isinstance(v,(list,dict)) and all(isinstance(q,str) for q in (v.values() if isinstance(v,dict) else v)) for v in b.values())
                prefix=json.dumps(b,ensure_ascii=False,separators=(',',':'))[:-1].encode("utf-8","surrogatepass")+b',"'
            elif e["kind"]=="test.end":prefix=None
    print(tag,dict(counts))
    overall.update(counts)
print('total',dict(overall))
print([(k,n,len(values[k])) for k,n in amount.most_common(14)])
'@ | & $tv - $suite $z $p
@'
import hashlib,sys,time,json
from pathlib import Path
from collections import Counter
sys.path.insert(0,str(Path("src").resolve()))
from testence.kernels import reference
totals=Counter()
for tag in "y z aa ab ac ad".split():
    f=Path(sys.argv[1])/"runs"/f"s8295-ch{tag}-pairedcss"/"run.jsonl"
    raw=f.read_bytes()
    start=time.perf_counter_ns()
    rows=reference.parse_ledger(raw)
    elapsed=time.perf_counter_ns()-start
    kinds=Counter(e["kind"] for e in rows)
    digest=hashlib.sha256()
    for e in rows:
        digest.update(json.dumps(e,ensure_ascii=False,separators=(",",":")).encode()+b"\n")
    print(tag,len(rows),kinds["assertion"],kinds["test.waits"],kinds["test.end"],digest.hexdigest(),round(elapsed/1e6,2))
    totals.update(rows=len(rows),assertions=kinds["assertion"],ns=elapsed)
    del rows,raw
print(dict(totals))
'@ | & $tv -B - $suite
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import hashlib
for tag in "y z aa ab ac ad".split():
    f=suite/"runs"/f"s8295-ch{tag}-pairedcss"/"run.jsonl"
    digest=hashlib.sha256()
    actual=hashlib.sha256()
    kinds=collections.Counter()
    current=collections.Counter()
    with f.open("rb") as stream:
        for record in stream:
            actual.update(record)
            row=json.loads(record)
            digest.update(json.dumps(row,ensure_ascii=False,separators=(",",":")).encode()+b"\n")
            kinds[row["kind"]]+=1
            if row["kind"]=="test.end":current[row.get("status")]+=1
    print(tag,digest.hexdigest(),actual.digest()==digest.digest(),sum(kinds.values()),dict(current))
'@ | & $tv - $suite $z $p
@'
from pathlib import Path
import sys
sys.path.insert(0,str(Path("src").resolve()))
from testence.timing_aggregate import load_aggregate
from testence.kernels import active_backend
print(active_backend())
for tag in "y z aa ab ac ad".split():
    f=Path(sys.argv[1])/"runs"/f"s8295-ch{tag}-pairedcss"
    summary=load_aggregate(f)
    waits=summary["wait_outcomes"] or {}
    print(tag,summary["issues"],summary["attempts"],summary["wall_ms"],round(summary["attempt_ms"],1),
        sum(row["n"] for row in summary["operations"]),waits.get("by_op",{}).get("expect_text",{}).get("ok"),"text_probes" in waits)
'@ | & $tv -B - $suite
if($LASTEXITCODE){throw 'aggregate'}
$files=@('src/testence/kernels/reference.py','tests/test_kernels.py')
& .venv/Scripts/ruff.exe format --no-cache @files
& .venv/Scripts/ruff.exe check --no-cache @files
if($LASTEXITCODE){throw 'ruff'}
git diff --check
@'
from pathlib import Path
import ast,math,sys
for file in sys.argv[1:]:
    tree=ast.parse(Path(file).read_text(encoding="utf-8"),feature_version=(3,10))
for s in tree.body:
    if isinstance(s,ast.FunctionDef) and s.name in ("test_ledger_ranges_are_local_to_each_attempt",
       "test_late_bad_record_reports_original_line_not_sliced_suffix","test_reference_binding_limit_is_measured_per_record"):
        print(s.name,math.prod(len(d.args[1].elts) for d in s.decorator_list))
'@ | & $tv - @files
if($LASTEXITCODE){throw 'syntax'}
& .venv/Scripts/ruff.exe format --check --no-cache src tests bench scripts examples
& .venv/Scripts/ruff.exe check --no-cache src tests bench scripts examples
& .venv/Scripts/mypy.exe --cache-dir "$z/mypy381-fc898120cdaf4547a9f8fc8e71d0fa15" src scripts
git diff --check
```

## Ближайшая проверка в разрешённой сессии

[32 новых случая](../../../../tests/test_kernels.py) по синтаксису параметризации.
Девять сочетаний разделителей и окончания журнала, 20 ошибок после
нескольких длинных строк, три границы длины. Нового ID прогона нет.
Фоновые тесты и Chromium в этой итерации не запускались.

```powershell
$out="$z/s395-$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    & $tv -B -m pytest -q tests/test_kernels.py tests/test_serial_ledger.py tests/test_evidence.py tests/test_evidence_durability.py tests/test_parallel_evidence.py tests/test_each_evidence.py tests/test_evidence_scale.py tests/test_timing_aggregate.py --basetemp="$out/controls" --tb=short *> "$out/controls.log"
    if($LASTEXITCODE){throw 'reader controls'}
} finally {
    $lock.Dispose()
}
```

Сохранить первый сбой, параметр и путь к журналу в `$out`. Для каждой
версии брать отдельный процесс, читать те же файлы, чередовать порядок
базы и кандидата. Сверить хеши, медианы по каждому файлу и полное время
отчёта с проверками целостности. На отдельных шардах дополнительно
проверить сортировку и адреса попыток. Предыдущий [полный запуск](reader-schedule.md)
`r-20261226-192432-415196` предшествовал изменению.
Остаётся [общая регрессия](../../../../CONTRIBUTING.md).
