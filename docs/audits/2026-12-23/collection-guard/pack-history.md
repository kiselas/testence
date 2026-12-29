# S8-378. Сбор истории при падении

27 декабря 2026 года, Windows, CPython 3.13.11. Testence от `71406cf`,
ветка `codex/outcome-scopes`. NextDish из рабочей копии `135437be`.
Без изменений приложения, утверждённых планов, CI/CD и релиза.

## Что удалось проверить по архивам

После [S8-377](worker-overhead.md) разобраны все 32 пакета из тех же
восьми журналов. В каждом документе `events.json` статус `partial`
из-за чтения последнего 1 МиБ. Во всех 32 памятка `TRIAGE.md` обещала
показать каждый шаг. У всех 32 совпали SHA-256 исходных префиксов,
поля привязки и SHA-256 каждой из 390 сохранённых записей по исходному
смещению. Проверка не выполняла код Testence.

| Набор | Пакеты | Подходящие события | Включены | Отброшены по лимитам | Невалидные |
|---|---:|---:|---:|---:|---:|
| r-20261225-202752-a55b62 и r-20261225-202943-b3043e | 8 | 72 | 72 | 0 | 0 |
| s8295-ch{y,z,aa,ab,ac,ad}-pairedcss | 24 | 7 818 | 318 | 7 500 | 0 |

В каждом запуске NextDish на четыре падения приходятся 1 303 совпадения.
По отдельным пакетам сохраняются 11 из 365, 13 из 407, 14 из 250 и
15 из 281 записей в пределах прочитанного окна. Остаются известные
несовпадения CORE-455 s131, CORE-463 s45, CORE-458 s82 и CORE-464 s142.
Сопоставление чисел по пакетам выше не задаёт порядок этих кейсов.
Падения и их причины повторно не проверялись.

## Изменения и оценка работы

[Сбор истории](../../../../src/testence/triage/history.py) проверяет
формат и привязку в исходном окне. Список или объект вместо типа события
раньше мог прервать сбор. Теперь повреждение учитывается в
`omitted.invalid_records`. В очереди остаются последние 64 совпадения.
Повторная очистка от чувствительных данных, сокращение тел API и хеширование
строки выполняются по мере надобности, начиная с последних событий.
События в файле сохраняют хронологию. Счётчик пропусков включает и записи,
вытесненные из очереди, и исключённые по бюджету.

Первая проба берёт до 16 событий. Дальше двоичный поиск выбирает самое
длинное окончание в пределах 4 000 токенов. Каждое добавление длиннее
возможного сокращения счётчика пропусков на одну цифру. Оценка ядра
монотонна по длине. На каждой пробе используется реальная строка JSON
с точным статусом, счётчиками и переводом строки. Если целиком не помещается
даже последнее событие, список остаётся пустым, пропуск учтён.

По алгоритму и размерам архивов для четырёх падений NextDish ожидается
64 подготовки записей вместо 1 303 и 20 кодирований документа вместо 211.
Для каждой короткой синтетической истории ожидается одно кодирование
вместо двух, все девять событий остаются. Это расчёт числа операций при
прежнем результате. Ускорение по времени ещё не измерено.

[Сбор пакета](../../../../src/testence/triage/pack.py) считает запросы
и ошибки в момент записи соответствующих разделов. До изменения
после снимка повторно читались списки из памяти движка. Это не сетевые
вызовы Playwright. При изменении записей во время снимка итог мог расходиться
с файлами. В исходных 32 пакетах расхождений по сети нет. Новый текст
памятки указывает на ограничения истории. Содержимое `TRIAGE.md` и его
хеш меняются намеренно. Лимиты, сбор снимка, ожидание готовности страницы,
проверки UI, оракулы и правила выдачи зачёта сохранены.

## Пересчёт и статические проверки

Команды из рабочей копии Testence выводят только сводные значения.
Для использования в Windows PowerShell загрузить документ в UTF-8.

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
roots=[next((z/'scale306'/k/'runs').iterdir()) for k in ('0-full','0-shell')] + [suite/'runs'/('s8295-ch'+s+'-pairedcss') for s in ('y','z','aa','ab','ac','ad')]
import re
for root in roots:
    summary=collections.Counter()
    for ev in root.rglob('pack/events.json'):
        doc=json.loads(ev.read_bytes())
        d=ev.parent
        md=(d/'TRIAGE.md').read_text(encoding='utf-8')
        net=d/'full-network.jsonl'
        if not net.is_file(): net=d/'network.jsonl'
        raw=net.read_text(encoding='utf-8').strip()
        try:
            rows=[json.loads(line) for line in raw.splitlines() if line and line!='<empty>']
        except ValueError:
            summary['unreadable']+=1
            continue
        num=re.search(r'network.jsonl.: (\d+) request\(s\) to the API, (\d+) failed',md)
        summary['analyzed']+=1
        if num:
            summary['network diff']+=int(int(num[1])!=len(rows))
            summary['failure diff']+=int(int(num[2])!=sum((r.get('status') or 0)>=400 or r.get('failure') is not None for r in rows))
        else: summary['no summary']+=1
        n=len(doc['events']); total=n+doc['omitted']['events']
        summary['matches']+=total
        summary['retained']+=n
        summary['old_encodes']+=min(total,64)-n+2
        summary['unqualified']+=int('every step the test ran' in md and doc['status']!='complete')
    print(root.name,dict(summary))
'@ | & $tv - $suite $z $p
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
roots=[next((z/'scale306'/k/'runs').iterdir()) for k in ('0-full','0-shell')] + [suite/'runs'/('s8295-ch'+s+'-pairedcss') for s in ('y','z','aa','ab','ac','ad')]
import hashlib
for root in roots:
    counts=collections.Counter()
    for path in root.rglob('pack/events.json'):
        doc=json.loads(path.read_bytes())
        m=json.loads((path.parent/'pack.json').read_bytes())
        cp=doc['source']
        file,=[f for f in root.glob('run*.jsonl') if f.name==cp['path']]
        with file.open('rb') as h:
            raw=h.read(cp['bytes'])
        counts['prefix_ok']+=int(len(raw)==cp['bytes'] and hashlib.sha256(raw).hexdigest()==cp['sha256'])
        counts['bound']+=int(all(m.get(k)==v for k,v in doc['binding'].items()))
        counts['digests']+=sum(bool(m.get(k)) for k in ('policy_digest','test_digest','plan_digest'))
        counts['test']+=int(all(m.get('test')==r['event']['test'] for r in doc['events']))
        counts['line_ok']+=sum(hashlib.sha256(raw[r['offset']:r['offset']+r['bytes']]).hexdigest()==r['sha256'] for r in doc['events'])
        counts['retained']+=len(doc['events'])
    print(root.name,dict(counts))
'@ | & $tv - $suite $z $p
$files=@('src/testence/triage/history.py','src/testence/triage/pack.py','tests/test_pack.py',"$d/archive_history.py")
& .venv/Scripts/ruff.exe format --no-cache @files
& .venv/Scripts/ruff.exe check --no-cache @files
& .venv/Scripts/ruff.exe format --check --no-cache @files
git diff --check
Get-Date -Format o
```

## Ближайшая проверка

[14 новых случаев](../../../../tests/test_pack.py) включают изменение
объектов и списков при снимке, раннее повреждение перед 120 шагами,
чужой тест и 12 точных границ бюджета. Сверить пустой ответ, переход
`partial` в `complete`, смену числа цифр в счётчике, Unicode и экранирование.
В трёх прежних проверках ограничений добавлены требования к памятке.

[Сравнение версий](archive_history.py) использует [парный замер](attempt_projection.py).
Потребовать байтового совпадения `events.json` у обеих версий с каждым
архивным файлом. Используется сохранённая политика маскирования без доступа
к динамическим секретам. Любое несовпадение останавливает проверку.
Для обеих синтетических серий и последней серии NextDish измерить по
десять пар в чередующемся порядке. Сравнить медианы и число побед.
Время включает чтение истории из зафиксированного префикса, исключает
fsync, снимок, остальные секции и запуск приложения. Далее измерить
полную сборку пакета в равных условиях и проверить манифесты.

Выполнить в разрешённой среде после задания переменных выше. На основном
ноутбуке фоновые тесты и замеры исключены, эти команды пока не запускались.
Результаты сохраняются в новом каталоге `$out`.

```powershell
$out="$z/s378-$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    & $tv -m pytest -q tests/test_pack.py tests/test_api_request_evidence.py tests/test_step_operation.py tests/test_redaction.py tests/test_redaction_policy.py tests/test_attempt_timing.py --basetemp="$out/pack" --tb=short *> "$out/pack.log"
    if($LASTEXITCODE){throw 'pack regression'}
    & $tv -B -u "$d/archive_history.py" "$z/scale306" "$suite/runs" *> "$out/history.log"
    if($LASTEXITCODE){throw 'history parity'}
    & $tv -m pytest -q tests/test_release_corpus.py --basetemp="$out/corpus" --tb=short *> "$out/corpus.log"
    if($LASTEXITCODE){throw 'corpus regression'}
} finally {
    $lock.Dispose()
}
```

Затем выполнить [регрессию CONTRIBUTING](../../../../CONTRIBUTING.md).
Последний полный запуск до правок описан в
[S8-365](../playwright-diagnostics/reader-schedule.md).
