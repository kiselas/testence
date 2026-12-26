# S8-380. Сохранность материалов повторов и пустые каталоги

27 декабря 2026 года. Windows, CPython 3.13.11. Testence от
`7821770d2468124874fd227dfed700af25a9d3db`, ветка `codex/outcome-scopes`.
Архивы NextDish из рабочей копии `135437be`. Продукт, планы, CI/CD и релиз
без изменений. Поведение до исправления подтверждено чтением файлов.
Проверки новой версии пока не выполнялись.

## Два падения одного теста

В [S8-379](writer-binding.md) проверили восемь серий с разными именами.
На них пересечения не было. Теперь взяли 63 отдельных архивных запуска
[сценария test_always_fails](../../../../tests/test_reruns.py) с двумя
падениями. Первый доступный запуск `r-20261221-151414-cf03c0`, последний
`r-20261226-193951-af5914`. Во всех 63 случаях два разных `proof_id` в
`test.end` указывали на один и тот же путь. В каждом из трёх документов
по этой ссылке остался только второй идентификатор. Сверены `pack.json`,
`manifest.json` и привязка в `events.json`. Отдельный случай
`test_flaky_once` в каждом архиве имеет только один пакет и служит контролем.
Это 63 воспроизведения одного синтетического дефекта. Данных о частоте
таких перезаписей у пользователей нет.

[Writer](../../../../src/testence/evidence/writer.py) раньше использовал
до 80 символов очищенного имени и открывал существующую папку. Теперь
он занимает её атомарно. При совпадении создаёт отдельную папку с суффиксом,
включая гонку воркеров и повторный запуск с тем же run ID. Относительные
пути и уровень вложенности сохранены. Внутри привязки один каталог
обслуживает псевдоним pytest, снимок, визуальные сравнения, пакет, вложения
и записи. Новая привязка сбрасывает выбор. Для прямого вызова без привязки
граница — `test.start`. Изменение безопасного имени после получения секрета
также меняет каталог для последующих записей. Ранее созданные файлы
не переименовываются. Нумерация вложений обходится без чтения содержимого
каталога. Создание через `xb` не заменяет файл, даже если в нумерации
появился пробел или ещё одно вложение записывается одновременно.

[Согласование журнала](../../../../src/testence/evidence/reconcile.py)
сравнивает записанные пути к пакетам после нормализации разделителей,
точек и регистра по правилам системы чтения. При нескольких владельцах
ошибка `shared_pack` переводит прогон в `incomplete`. Индивидуальные
результаты попыток сохраняются. Все спорные ссылки на пакет удаляются
из представления для чтения. [HTML](../../../../src/testence/report/html.py)
отмечает недоступный пакет. Даже последний манифест может включать
устаревшие файлы от первой попытки. Автоматически восстановить затёртое
содержимое нельзя. Защита при чтении относится к общему пути пакета,
не проверяет физические псевдонимы файлов и не устанавливает происхождение
старых отдельных видео, снимков и вложений вне пакета.

## Что создавалось при выключенной записи

| Набор | Завершений | Пустых папок | Время всей фазы recording, мс |
|---|---:|---:|---:|
| r-20261225-202752-a55b62 | 1 000 | 996 | 569,7 |
| r-20261225-202943-b3043e | 1 000 | 996 | 500,2 |
| s8295-ch{y,z,aa,ab,ac,ad}-pairedcss | 144 | 120 | 37,3 |

В каждой из восьми серий четыре пакета падений, ни одного файла в
`test.end.recordings`. Указана сумма по попыткам, а не время ожидания
пользователя. Выигрыш пока не измерен. В [фикстуре](../../../../src/testence/pytest_plugin.py)
для штатного [Playwright](../../../../src/testence/engine/playwright_cdp.py)
каталог запрашивается только перед сохранением файла. При выключенной
записи фаза остаётся в журнале. В режиме сохранения при падении продолжаем
останавливать трассировку, закрывать контекст с видео и удалять
несохраняемые записи. Подклассы и другие движки получают прежний Path.

## Что проверено

Пересчёт исходных данных без импорта Testence, статические проверки
из рабочей копии проекта и проверка изменений Git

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
stats=Counter()
for base in sorted(z.glob('pytest-full*')):
    if not 'pytest-full155' <= base.name <= 'pytest-full365': continue
    for file in base.glob('rerun-consumer*/runs/*/run.jsonl'):
        if any(part.endswith("current") for part in file.parts):continue
        ledger=[json.loads(line) for line in file.open('rb')]
        ends=[e for e in ledger if e['kind']=='test.end' and e.get('display_name')=='test_always_fails' and e.get('pack')]
        if len(ends)!=2: continue
        stats['runs']+=1
        stats['unrelated']+=sum(e.get('kind')=='test.end' and e.get('display_name')=='test_flaky_once' and bool(e.get('pack')) for e in ledger)
        stats['nodeids']+=sum(e.get('nodeid','').endswith('test_always_fails') for e in ends)
        stats['same_path']+=int(ends[0]['pack']==ends[1]['pack'])
        stats['different_proof']+=int(ends[0]['proof_id']!=ends[1]['proof_id'])
        valid=[]
        for i,e in enumerate(ends,1):
            pack=(file.parent/e['pack']).resolve()
            if not pack.is_relative_to(file.parent.resolve()): raise ValueError('path')
            if not all((pack/f).is_file() for f in ('pack.json','manifest.json','events.json')): continue
            docs=[json.loads((pack/f).read_bytes()) for f in ('pack.json','manifest.json','events.json')]
            ids=[docs[0].get('proof_id'),docs[1].get('proof_id'),docs[2]['binding'].get('proof_id')]
            valid.append(ids==[e['proof_id']]*3)
            stats[f'readable_{i}']+=1
            stats[f'wrong_all_{i}']+=int(all(v and v!=e['proof_id'] for v in ids))
            stats[f'points_to_second_{i}']+=int(all(v==ends[1]['proof_id'] for v in ids))
        if base.name in ('pytest-full155','pytest-full365'): print(base.name,file.parent.name,valid)
print(dict(stats))
'@ | & $tv - $suite $z $p
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
from statistics import median
roots=[next((z/'scale306'/k/'runs').iterdir()) for k in ('0-full','0-shell')] + [suite/'runs'/('s8295-ch'+s+'-pairedcss') for s in ('y','z','aa','ab','ac','ad')]
for root in roots:
    c=collections.Counter(); recording=[]
    for path in sorted(root.glob('run*.jsonl')):
        for e in map(json.loads,path.open(encoding='utf-8')):
            if e['kind']=='test.end': c['ended']+=1; c['with_files']+=int(bool(e.get('recordings')))
            if e['kind']=='note' and e.get('lifecycle_phase')=='recording': recording.append(e.get('duration_ms',0))
    dirs=[p for p in root.iterdir() if p.is_dir()]
    print(root.name,dict(c),'dirs',len(dirs),'empty',sum(not any(p.iterdir()) for p in dirs),'recording',len(recording),round(sum(recording),2),median(recording) if recording else '-')
'@ | & $tv - $suite $z $p
$files=@('src/testence/evidence/writer.py','src/testence/engine/playwright_cdp.py','src/testence/pytest_plugin.py','tests/test_attempt_artifacts.py','tests/test_trace_video.py','tests/test_reruns.py','src/testence/evidence/reconcile.py','src/testence/report/html.py')
& .venv/Scripts/ruff.exe format --no-cache @files
& .venv/Scripts/ruff.exe check --no-cache @files
& .venv/Scripts/ruff.exe format --check --no-cache @files
git diff --check
Get-Date -Format o
```

## Ближайшая проверка

[Проверки файлов и модели экспорта](../../../../tests/test_attempt_artifacts.py)
включают границы привязки, старые ссылки, сравнение хешей, четыре writer
в отдельных потоках, маскирование, коллизии и пропуски в нумерации.
[Браузерные проверки](../../../../tests/test_trace_video.py) покрывают
выключенную запись и сохранение при падении. У двух реальных падений
сверить документы обеих попыток с соответствующими событиями. Всего
добавлено 23 случая, ещё одна проверка усилена.

Выполнить в разрешённой среде после задания переменных выше. На основном
ноутбуке фоновые тесты, Chromium и бенчмарки исключены. Ниже единственная
последовательная серия с отдельным каталогом результатов. Сначала
файлы и 63 старых журнала, потом браузер и [контроль S8-306](../playwright-diagnostics/scale.md).
На 32 вариантах требуется одно падение. На 1 000 вариантах требуются
четыре падения и все 1 000 обязательных наблюдений в каждом запуске.
В этих сериях не должно остаться пустых каталогов. Сравнить время
`recording`, p95 попыток и длительность прогона отдельно от числа папок.

```powershell
$out="$z/s380-$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    & $tv -m pytest -q tests/test_attempt_artifacts.py tests/test_evidence.py tests/test_evidence_scale.py tests/test_pack.py tests/test_export.py tests/test_report.py tests/test_reconcile_variants.py tests/test_release_corpus.py --basetemp="$out/pack" --tb=short *> "$out/pack.log"
    if($LASTEXITCODE){throw 'pack regression'}
    @'
import sys
from pathlib import Path
from testence.export import LoadedRun
from testence.metrics import load_run
if not __debug__: raise RuntimeError('Assertions required')
seen=0
for file in sorted(Path(sys.argv[1]).glob('pytest-full*/rerun-consumer*/runs/*/run.jsonl')):
    if any(s.endswith("current") for s in file.parts):continue
    if not 'pytest-full155' <= file.parents[3].name <= 'pytest-full365':continue
    rows=load_run(file.parent)
    failures=[e for e in rows if e.get('kind')=='test.end' and e.get('display_name')=='test_always_fails']
    if len(failures)!=2: continue
    seen+=1
    assert all(e.get('pack_unavailable')=='shared_pack' and not e.get('pack') for e in failures)
    assert rows[-1]['run_status']=='incomplete'
    model=LoadedRun.from_events(rows,file.parent)
    assert any(e['code']=='shared_pack' for e in model.integrity_errors)
    (last,)=[t for t in model.tests if t.nodeid.endswith('test_always_fails')]
    (prior,)=last.reruns
    assert not last.pack_dir and not prior.pack_dir
    assert last.status==prior.status=='failed'
    assert any(t.pack_dir for test in model.tests for t in test.reruns if t.nodeid.endswith('test_flaky_once'))
print('archived retries',seen)
assert seen==63
'@ | & $tv -B - $z *> "$out/archive.log"
    if($LASTEXITCODE){throw 'archived retries'}
    & $tv -m pytest -q --testence-headless tests/test_trace_video.py tests/test_attachments.py tests/test_reruns.py tests/test_browser_reuse.py tests/test_debug_cycle.py tests/test_parallel_evidence.py tests/test_outcome_snapshot.py --basetemp="$out/browser" --tb=short *> "$out/browser.log"
    if($LASTEXITCODE){throw 'browser regression'}
    & $tv -B -u "$p/scale_channels.py" "$out/smoke" --smoke *> "$out/smoke.log"
    if($LASTEXITCODE){throw 'two browser controls'}
    & $tv -B -u "$p/scale_channels.py" "$out/scale" *> "$out/scale.log"
    if($LASTEXITCODE){throw 'four worker scale'}
    @'
import sys,json
from pathlib import Path
if not __debug__: raise RuntimeError('Assertions required')
for folder,expected in [('smoke',2),('scale',8)]:
    roots=list((Path(sys.argv[1])/folder).glob('*/runs/*'))
    assert len(roots)==expected
    for root in roots:
        dirs=[p for p in root.iterdir() if p.is_dir()]
        assert all(any(p.iterdir()) for p in dirs)
        phases=[e for f in root.glob('run*.jsonl') for e in map(json.loads,f.open('rb')) if e.get('lifecycle_phase')=='recording']
        assert len(phases)==(32 if folder=='smoke' else 1000) and all(e['ok'] for e in phases)
        assert len(list(root.glob('*/pack/pack.json')))==(1 if folder=='smoke' else 4)
        print(root.name,len(dirs),len(phases),round(sum(e['duration_ms'] for e in phases),1))
'@ | & $tv -B - $out *> "$out/directories.log"
    if($LASTEXITCODE){throw 'artifact counts'}
} finally {
    $lock.Dispose()
}
```

Затем выполнить [регрессию CONTRIBUTING](../../../../CONTRIBUTING.md).
Последняя полная серия до правок описана в
[S8-365](../playwright-diagnostics/reader-schedule.md). При расхождении
проверять `$out/pack.log`, `archive.log`, `browser.log`, `smoke.log`,
`scale.log` и `directories.log` по порядку. Архивы не перезаписывать.
