# S8-379. Повторное маскирование имени и плана при записи

27 декабря 2026 года, Windows, CPython 3.13.11. Testence от
`3c52bca`, ветка `codex/outcome-scopes`. NextDish из рабочей копии
`135437be`. План, приложение, настройки CI/CD и релиз без изменений.

## Частота повторений

Прочитаны только сохранённые журналы [серии S8-377](worker-overhead.md).
Посчитаны события с именем теста, размер плоского плана и совпадение
значений вместе с порядком полей с началом соответствующей попытки.

| Журнал | Попытки | С именем теста | Имя и план совпадают с началом | Медиана длины имени |
|---|---:|---:|---:|---:|
| r-20261225-202752-a55b62 | 1 000 | 27 004 | 27 004 | 32 |
| r-20261225-202943-b3043e | 1 000 | 27 004 | 27 004 | 32 |
| каждый s8295-ch{y,z,aa,ab,ac,ad}-pairedcss | 24 | 7 115 | 7 115 | 46 |

Планы состоят из пяти строковых полей. Среди событий двух синтетических
журналов с именем теста также было по 27 004 набора параметров из одной
строки. У вызывающего кода остаётся доступ к параметрам. Их, как и вложенные
поля плана, обрабатываем заново. Поле `nodeid` совпадает с именем в 5 000
событиях каждого большого журнала и в 120 событиях каждого малого. У него
свои правила маскирования и лимит, поэтому обрабатываем его отдельно.

Для 1 000 попыток с неизменными правилами, без явных замен и новых секретов
ожидается по 1 000 обработок имени и плана вместо 27 004 для каждого поля.
Для 24 попыток при тех же условиях ожидается по 24 вместо 7 115. По готовой
строке нельзя определить, был ли план передан явно или в какой момент
вызывался `remember_secret`. Реальную экономию измерить отдельно.
Выигрыш в секундах на прогон пока неизвестен.

## Границы хранения

[Writer](../../../../src/testence/evidence/writer.py) использует ту же
блокировку и срок хранения, что и у обработанных полей привязки. Имя
берётся после разрешения псевдонима pytest, проходит маскирование свободного
текста с лимитом 500. Для плана допустима только собственная копия writer,
полученная через аргумент `plan` и состоящая из обычных строк. У возвращённых
событий свои словари. Замены в событии, внешние словари внутри identity,
вложенные структуры и нестандартные строковые типы проходят обычный путь.
Новая привязка и её снятие сбрасывают значения теста. Новый секрет
сбрасывает их у всех активных тестов. Режимы flush и fsync не менялись.

При повторной привязке без промежуточного снятия старый `last_oracle_diff`
оставался доступен по тому же имени. Он мог попасть в пакет другой попытки.
При явной смене pytest node ID прежний псевдоним также мог продолжать
направлять события на текущую попытку. Теперь смена привязки очищает
расхождение, а явная смена node ID удаляет прежние псевдонимы. Если аргумент
node ID не передан, сохраняется прежнее правило адресации. Вложенные данные
расхождения изолированы от изменений через Event и результат чтения.
Риск выявлен по коду. В штатном цикле pytest есть отдельный unbind.

Отдельный риск для следующей проверки — путь, построенный из первых
80 символов имени после маскирования. В восьми журналах одинаковых путей
к пакетам разных попыток внутри одного запуска не обнаружено. При повторах
с тем же именем и при длинном общем префиксе надо отдельно проверить
сохранность ранее записанного пакета, вложений и манифеста.

## Пересчёт и статические проверки

Выполнены из рабочей копии Testence. Скрипты читают данные без импорта
пакета и без вывода имён тестов или значений плана.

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
from statistics import median
roots=[next((z/'scale306'/k/'runs').iterdir()) for k in ('0-full','0-shell')] + [suite/'runs'/('s8295-ch'+s+'-pairedcss') for s in ('y','z','aa','ab','ac','ad')]
for root in roots:
    c=collections.Counter(); lengths=[]; keys=collections.Counter(); proof={}
    for path in sorted(root.glob('run*.jsonl')):
        for e in map(json.loads,path.open(encoding='utf-8')):
            if not e.get('test'): continue
            c['rows']+=1
            if 'case_id' not in e:continue
            t=e['test']
            lengths.append(len(t))
            if e['kind']=='test.start':
                proof[e['proof_id']]=e
                c['starts']+=1
            if e['proof_id'] not in proof: c['early']+=1; continue
            start=proof[e['proof_id']]
            c['name_same']+=t==start['test']
            c['nodeid_same']+=e.get('nodeid')==t
            for key in ('parameters','plan','requirements','issues'):
                value=e.get(key)
                if value and isinstance(value,dict) and all(type(k) is str and type(v) is str for k,v in value.items()):
                    c[key]+=1
                    keys[(key,len(value))]+=1
                    c[key+'_same']+=list(value.items())==list(start[key].items())
    print(root.name,dict(c),[min(lengths),median(lengths),max(lengths)],dict(keys))
'@ | & $tv - $suite $z $p
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
from statistics import median
roots=[next((z/'scale306'/k/'runs').iterdir()) for k in ('0-full','0-shell')] + [suite/'runs'/('s8295-ch'+s+'-pairedcss') for s in ('y','z','aa','ab','ac','ad')]
for root in roots:
    paths=collections.defaultdict(set)
    packs=collections.defaultdict(set)
    starts=collections.Counter()
    for path in sorted(root.glob('run*.jsonl')):
        for e in map(json.loads,path.open(encoding='utf-8')):
            if e['kind']=='test.start':
                name=e['test']
                before=''.join(c if c.isalnum() or c in '-_.' else '_' for c in name)[:80]
                paths[before.casefold()].add(e['proof_id'])
                starts[e['proof_id']]+=1
            if e['kind']=='pack':
                packs[e['dir'].casefold()].add(e['proof_id'])
    print(root.name,len(starts),len(paths),sum(len(v)>1 for v in paths.values()),len(packs),sum(len(v)>1 for v in packs.values()))
'@ | & $tv - $suite $z $p
$files=@('src/testence/evidence/writer.py','tests/test_evidence_scale.py')
& .venv/Scripts/ruff.exe format --no-cache @files
& .venv/Scripts/ruff.exe check --no-cache @files
& .venv/Scripts/ruff.exe format --check --no-cache @files
git diff --check
Get-Date -Format o
```

## Ближайшая проверка

[10 новых случаев](../../../../tests/test_evidence_scale.py) охватывают
немедленную и отложенную запись, маскирование всего плана и отдельных
полей, длинное имя, смену секрета на двух активных тестах, изменение
возвращённых данных и смену варианта. Сверить поле за полем с полной
обработкой. Сравнить содержимое событий у подписчика и на диске.

[Существующий бенчмарк](../../../../bench/evidence_scale.py) запускает
по 1 000 тестов с 10 шагами и четырьмя воркерами. В режиме без секретов
требуется 22 000 событий, с одним или меняющимся секретом 23 000.
Сравнить SHA-256 всех записей после исключения только времени `ts`
и сортировки ключей. Измерить медиану пар по каждому режиму, первую и
последнюю десятую часть. Не переносить результат на браузер без контрольного
прогона. При регрессии отдельно измерить время копирования плана.

Выполнить после задания переменных выше в разрешённой среде. На основном
ноутбуке фоновые запуски исключены. Ни pytest, ни парные замеры не выполнялись.
Артефакты каждого режима и журнал `pairs.log` пишутся в новый каталог `$out`.

```powershell
$out="$z/s379-$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    & $tv -m pytest -q tests/test_evidence_scale.py tests/test_evidence.py tests/test_pack.py tests/test_session_forms.py tests/test_redaction.py tests/test_redaction_policy.py tests/test_debug_cycle.py::test_grouped_writer_only_binds_the_exact_active_nodeid tests/test_inventory.py tests/test_parallel_evidence.py tests/test_reruns.py tests/test_release_corpus.py --basetemp="$out/pytest" --tb=short *> "$out/pytest.log"
    if($LASTEXITCODE){throw 'writer regression'}
    git archive --format=zip --output="$out/base.zip" 3c52bcae32df9ae309be988d5da6ccf4cae0d7cd src/testence
    if($LASTEXITCODE){throw 'baseline'}
    Expand-Archive -LiteralPath "$out/base.zip" -DestinationPath "$out/base"
    $sources=@{old="$out/base/src";new="$fw/src"}
    foreach($mode in @("none","shared","rotating")){
        foreach($i in 0..3){
            $order=if($i%2){@("new","old")}else{@("old","new")}
            foreach($side in $order){
                $dir="$out/$mode-$i-$side"
                & $tv -B bench/evidence_scale.py --source $sources[$side] --out $dir --mode $mode --workers 4 --cases 1000 --steps 10 *> "$dir.log"
                if($LASTEXITCODE){throw "writer cost $mode $i $side"}
            }
            $a=Get-Content "$out/$mode-$i-old/result.json" -Raw | ConvertFrom-Json
            $b=Get-Content "$out/$mode-$i-new/result.json" -Raw | ConvertFrom-Json
            if(!$a.sha256 -or $a.sha256 -cne $b.sha256 -or $a.events -ne $b.events){throw 'writer parity'}
            "$mode $i $($a.events) $($a.seconds) $($b.seconds)" | Tee-Object -FilePath "$out/pairs.log" -Append
        }
    }
} finally {
    $lock.Dispose()
}
```

Затем выполнить [регрессию CONTRIBUTING](../../../../CONTRIBUTING.md).
Последний полный запуск до правок описан в
[S8-365](../playwright-diagnostics/reader-schedule.md). Архивная серия NextDish
сохраняет четыре известных несовпадения из [S8-376](ui-observation.md).
