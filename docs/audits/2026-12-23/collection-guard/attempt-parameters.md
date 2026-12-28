# S8-372 и S8-373. Параметры и имена при сборке отчёта

26 декабря 2026 года. Ветка `codex/outcome-scopes`, исходная точка
`52e124c`. Экспорт S8-372 в `a1e435e`. Windows 11, CPython 3.13.11.
Оба изменения после последнего полного запуска. Тесты, бенчмарк и
браузеры не запускались по правилам фоновой работы на основном ноутбуке.
Выполнены пересчёт синтетических архивов без импорта Testence, статические
проверки Ruff и git diff. Скорость по времени пока не измерена.

## S8-372. Преобразования в экспортной модели

Проверены [два набора S8-306](envelope-cost.md) на четырёх воркерах и
[шесть архивов NextDish](../playwright-diagnostics/reader-clock.md)
на одном. NextDish `135437be`, 24 сценария CORE-442–465, теги y, z,
aa, ab, ac, ad. Последняя запись `s8295-chad-pairedcss` сохраняет
первые ошибки CORE-455 s131, CORE-463 s45, CORE-458 s82 и CORE-464 s142.
Приложение, тесты приложения и CI/CD без изменений.

| Журнал | Всего событий | С параметрами и тестом | Попыток | Полей в словаре |
|---|---:|---:|---:|---:|
| Chromium `r-20261225-202752-a55b62` | 27 047 | 27 004 | 1 000 | 1 |
| Shell `r-20261225-202943-b3043e` | 27 047 | 27 004 | 1 000 | 1 |
| NextDish, каждый из шести | 7 149 | 7 115 | 24 | 0 |

По исходным записям все эти события содержат полные координаты.
Изменений словаря внутри попытки в этих наборах нет. Раньше
[LoadedRun.from_events](../../../../src/testence/export/_model.py) после
обработки каждой такой строки создавал строковый словарь. Для данных
первой строки расчётное сокращение числа этих преобразований составляет
26 004 из 27 004. Пустые словари на каждом событии не создаются,
у каждой попытки есть собственный пустой словарь по умолчанию.
Разбор JSON, получение событий и все проверки подтверждений сохранены.

Новое состояние попытки объединяет тест, стек шагов и ссылку на последний
словарь до конца сборки. Обращение по ключу теперь одно на уже известную
попытку. При наличии полного ключа используем четыре уже преобразованных
поля. Пропущенные и неверно типизированные параметры не заменяют последний
словарь. Пустой словарь очищает параметры. Результат копируется отдельно
для каждой попытки, включая неудачный повтор. Не сравниваем словари для
пропуска работы, поскольку в Python равенство 1 и True не означает
совпадение строковых представлений.

[Восемь проверок](../../../../tests/test_export_parameters.py) включают
шесть предложений Claude по обезличенному фрагменту фикстуры. При переносе
исправлен счётчик повторов, добавлены одинаковые списки у обоих воркеров
и проверка целостности. Дополнительно подготовлены подсчёт обращений к
словарю и проверка событий со старым неполным набором полей.

## S8-373. Одинаковое короткое имя на двух воркерах

[Сверка событий](../../../../src/testence/evidence/reconcile.py) раньше
подставляла пропущенный nodeid по последнему test.start с тем же полем
test. При порядке «начало A на gw0, начало B на gw1, конец A без nodeid»
мог подставиться путь B. Тогда конец A не совпадал с его началом, а
в перечне мог появиться лишний результат not_run. У импортированного
шага подмена затрагивала и координаты попытки. Это вывод по исходному
коду. На двух больших журналах по 22 004 строки без nodeid, в ac таких
6 995. Во всех найдено начало той же попытки с тем же именем и воркером.
Совпадений имени у разных воркеров на этих данных нет.

* Событие с полными координатами получает путь только от своей попытки.
  Явно переданный путь сохраняется даже при противоречии. Такое расхождение
  по-прежнему проверяет история попыток.
* Для старой схемы /1 с вычисленными координатами имя разрешается в
  пределах воркера. При отсутствии воркера допускается один известный
  владелец. Неоднозначный импорт с известным именем даёт ambiguous_alias
  и неполный прогон. Неизвестный владелец не получает чужой proof_id.
* Экспорт не выполняет повторный поиск по короткому имени.
  Лист событий для оценки подтверждений создаётся только при первом
  обращении к попытке. Сами события не удаляются.

[Десять синтетических случаев](../../../../tests/test_attempt_aliases.py)
охватывают порядок между воркерами, неверный явный путь, чужую попытку,
шаг без координат, старую метку при полном ключе и четыре варианта
владельца для импорта. Ограничение старых журналов сохраняется при полном
совпадении всех координат у нескольких запусков. Эти данные не позволяют
доказать раздельность попыток.

## Выполненные команды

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
$files=@('src/testence/export/_model.py','tests/test_export_parameters.py')
$files+=@('src/testence/evidence/reconcile.py','tests/test_attempt_aliases.py',"$d/attempt_projection.py")
& .venv/Scripts/ruff.exe format --no-cache @files
& .venv/Scripts/ruff.exe check --no-cache @files
& .venv/Scripts/ruff.exe format --check --no-cache @files
git diff --check
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
def counts(paths):
    fields = ('project_id','case_id','variant_id','attempt_id')
    sizes=collections.Counter()
    all_records=0
    full=0
    entries=0
    touched=set()
    params={}
    changes=0
    for path in paths:
        with path.open(encoding='utf-8') as stream:
            for event in map(json.loads,stream):
                all_records+=1
                if not event.get('test') or event['kind'] in {'run.start','run.end','testplan.unresolved','target.info'}: continue
                entries+=1
                key=tuple(event.get(f) for f in fields)
                if not all(key): continue
                full+=1
                touched.add(key)
                current=event.get('parameters')
                if isinstance(current,dict):
                    sizes[len(current)]+=1
                    changes+=int(key in params and params[key]!=current)
                    params[key]=current
    print(all_records,entries,full,len(touched),sorted(sizes.items()),len(params),changes)
for channel in ('0-full','0-shell'):
    root,=(z/'scale306'/channel/'runs').iterdir()
    counts(sorted(root.glob('run*.jsonl')))
for tag in ('y','z','aa','ab','ac','ad'):
    counts([suite/'runs'/f's8295-ch{tag}-pairedcss'/'run.jsonl'])
'@ | & $tv - $suite $z $p
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
def aliases(paths):
    by_name=collections.defaultdict(set)
    by_worker=collections.defaultdict(set)
    name_to_workers=collections.defaultdict(set)
    missing=0
    for path in paths:
        for event in map(json.loads,path.open(encoding='utf-8')):
            if not event.get('test'): continue
            if event['kind']=='test.start':
                name=event['test']; node=event.get('nodeid') or name
                by_name[name].add(node)
                name_to_workers[name].add(event.get('worker'))
                by_worker[name,event.get('worker')].add(node)
            elif 'nodeid' not in event:
                missing+=1
    print(len(by_name),sum(len(v)>1 for v in by_name.values()),sum(len(v)>1 for v in by_worker.values()),sum(len(v)>1 for v in name_to_workers.values()),missing)
for channel in ('0-full','0-shell'):
    root,=(z/'scale306'/channel/'runs').iterdir()
    aliases(sorted(root.glob('run*.jsonl')))
aliases([suite/'runs'/'s8295-chac-pairedcss'/'run.jsonl'])
'@ | & $tv - $suite $z $p
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
def missing(paths):
    fields = ('project_id','case_id','variant_id','attempt_id')
    started = {}
    seen = collections.Counter()
    for path in paths:
        for event in map(json.loads,path.open(encoding='utf-8')):
            if not event.get('test'): continue
            key = tuple(event.get(k) for k in fields)
            if event['kind']=='test.start':
                started[key] = (event['worker'],event['test'],event.get('nodeid'))
            elif 'nodeid' not in event:
                source=started.get(key)
                seen["matching" if source and source[:2]==(event['worker'],event['test']) else "other"]+=1
    print(len(started),seen)
for channel in ('0-full','0-shell'):
    root,=(z/'scale306'/channel/'runs').iterdir()
    missing(sorted(root.glob('run*.jsonl')))
missing([suite/'runs'/'s8295-chac-pairedcss'/'run.jsonl'])
'@ | & $tv - $suite $z $p
```

## Следующая проверка

Запускать последовательно на разрешённой машине. В [программе замера](attempt_projection.py)
две новые базы. Первая охватывает обе правки, вторая изолирует разницу
после изменения параметров. Требуются полное совпадение данных на двух
эталонных журналах и 996 успешных и 4 упавших результата на каждую
тысячу вариантов. Оценивать отдельно медианы и число выигранных пар
для сборки из памяти и полного чтения. При замедлении разделить затраты
на поиск владельца и преобразование параметров. Защиту от чужого
подтверждения сохранять при любом результате измерения.

```powershell
$out="$z/s372-$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    & $tv -m pytest -q tests/test_export_parameters.py tests/test_attempt_aliases.py tests/test_export.py tests/test_export_junit.py tests/test_reconcile_variants.py tests/test_attempt_names.py tests/test_assurance_inventory.py tests/test_event_adapter.py tests/test_serial_ledger.py tests/test_reader_snapshot.py --basetemp="$out/pytest" --tb=short *> "$out/pytest.log"
    if($LASTEXITCODE){throw 'export regression'}
    foreach($base in '52e124c','a1e435e'){
        & $tv -B -u "$d/attempt_projection.py" "$z/scale306" --base $base *> "$out/$base.log"
        if($LASTEXITCODE){throw "projection $base"}
    }
} finally {
    $lock.Dispose()
}
```

Затем выполнить [регрессию передачи очереди](each-handoff.md) и
[проверки CONTRIBUTING](../../../../CONTRIBUTING.md). Об открытых
проверках предыдущих изменений см. [S8-365](../playwright-diagnostics/reader-schedule.md).
