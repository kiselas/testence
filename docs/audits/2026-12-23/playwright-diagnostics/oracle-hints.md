# S8-382. Какие запросы использовать для подсказок о сохранении

27 декабря 2026 года. Windows, CPython 3.13.11, Playwright 1.62.0.
Testence от `008fc5355f2a9c207704842f216bf81122fd3460`, архивы NextDish
из рабочей копии `135437be`. Без изменения сценариев, приложения и CI/CD.
Выполнены чтение синтетических архивов без импорта проекта и статические
проверки. Повторный запуск браузера и новой версии генератора ещё предстоит.

## Где расходились выполнение и помощь автору

[Проверка сохранения](../../../../src/testence/oracle.py) уже отклоняла
запрос, на который тест ответил сам. Однако [сводка и генератор](../../../../src/testence/oracle_suggest.py)
теряли признак `mocked` и принимали статус 201. При этом у самого прогона
была отдельная запись `network.mocked`. В двух наборах
[контрольных сценариев](../../../../tests/test_route_mocking.py)
все записи ниже используют разные proof_id внутри запуска.
Подмена задана сценарием и сверена по событиям, включая нативные
обработчики Playwright на уровне страницы и контекста.

| Архивы pytest-full155…365 | Запусков | POST 201 за запуск | С подменой | Контроль без подмены |
|---|---:|---:|---:|---:|
| mocked | 63 | 3 | 2 | 1 |
| native-mocked | 63 | 11 | 4 | 7 |

Из 882 записей с 201 ни одна не имела собственного флага.
В 378 случаях подмена известна из соответствующего сценария и события.
Для 504 есть контроль без неё. Последние прогоны
`r-20261226-194021-b96a58` и `r-20261226-194029-98b111`. Подсчёт
проверяет исходные журналы. Он не измеряет частоту ошибок пользователей
и не означает 378 ошибочных результатов pytest.

Новые `net.mutations` содержат `mocked`. Только явное false допускает
современную подсказку. В старом формате при событии подмены исключаем
попытку по proof_id. Когда одной из записей не хватает идентификатора,
сверяем имя теста и действуем консервативно. Это может скрыть реальную
запись рядом с подменённой. При отсутствии сигнала подмены старые
подсказки всегда слабые, с предупреждением. Точное происхождение
из одного старого статуса восстановить нельзя.

Раньше для `read_source=traffic` достаточно было пути с любым
ненулевым статусом во всей сводке, включая HEAD и 404. Теперь
`read_match=true` формируется до группировки, если до следующей
мутации начался GET с теми же схемой, сервером и конкретным путём
и получен 200 без подмены и ошибки. Параметры запроса исключают такое
сопоставление. Порядок относится к началу запросов. Совпадение не
гарантирует завершение записи, правильное содержимое и свежесть.
`reads_after` и сгруппированные счётчики остаются диагностикой.
Варианты и повторы имеют собственные кандидаты. В одной сводке
для одинаковых заготовок с одного сервера предпочитаем подтверждённый
маршрут. В CLI и MCP передаём координаты попытки, если они записаны.

## Что видно в NextDish

На каждый из [шести запусков](reader-clock.md) приходится 200 записей
с 2xx. В 139 POST путь содержит один нетерминальный идентификатор.
В 14 DELETE два идентификатора, один из них в конце. Ещё в 23 POST
есть только конечный идентификатор, в 24 POST их нет. Это число записей
до объединения повторов. В этих шести журналах не было `network.mocked`.

Прежняя заготовка для вложенной коллекции могла проверять поля одного
объекта из-за наличия id родителя. В DELETE она подставляла один
`entity_id` и в родителя, и в удаляемый объект. Теперь родительские
параметры `parent_id_1`, `parent_id_2` привязываются по порядку из
подготовки теста. Для создания внутри коллекции без id нового объекта
ищем уникальную запись по данным теста. При наличии id читаем ключи
вложенного ответа по очереди, кодируем значение как сегмент адреса.
Для удаления оставляем проверку отсутствия конкретного объекта.

В четырёх пакетах падения каждого запуска 177 записей network.jsonl.
При повторном использовании шаблонов первых 30 различных путей внутри
каждого пакета на этих сохранённых строках было бы 117 попаданий.
Исходные адреса уже прошли обработку при сохранении. Это оценка на
архиве, а не наблюдение частоты попаданий в самом браузере.
Кэш живёт только до возврата из net_digest. Ответ мутации разбирается
один раз для маскировки и извлечения формы. Время пока не измерено.

## Проверенные команды

В [34 новых случаях](../../../../tests/test_oracle_provenance.py) есть
подменённый POST с реальным GET, другая сущность, ошибки, отсечение
по лимиту, пропуск сигнала в старом журнале, смена попытки, вложенные
маршруты и счётчики разбора. Изменены также описания формата, первые шаги,
руководство по тестированию функции на двух языках и
[инструкция для агента](../../../../src/testence/agent/skills/testence-author/SKILL.md).
Ruff прошёл по 483 файлам. Mypy с отдельным кэшем после
[S8-381](network-taps.md) прошёл по 151 файлу.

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
for pattern in ('test_mocking_in_a_real*','test_native_mocking_in_a_real*'):
    cases=[]
    for f in sorted(z.glob('pytest-full*/'+pattern+'/*/runs/*/run.jsonl')):
        if any(s.endswith('current') for s in f.parts) or not 'pytest-full155'<=f.parents[4].name<='pytest-full365':continue
        events=list(map(json.loads,f.open('rb')))
        mocked={e.get('proof_id') for e in events if e['kind']=='network.mocked'}
        writes=[(e.get('proof_id'),m) for e in events if e['kind']=='net' for m in e.get('mutations',[]) if m.get('status')==201]
        cases.append((f.parent.name,len(writes),len({p for p,m in writes}),sum(bool(p and p in mocked) for p,m in writes),sum('mocked' in m for p,m in writes)))
    print(pattern,len(cases),collections.Counter(x[1:] for x in cases),cases[:1],cases[-1:])
for tag in ('y','z','aa','ab','ac','ad'):
    root=suite/'runs'/('s8295-ch'+tag+'-pairedcss')
    nets=[e for e in map(json.loads,(root/'run.jsonl').open('rb')) if e['kind']=='net']
    muts=[m for e in nets for m in e['mutations'] if type(m.get('status')) is int and 200<=m['status']<300]
    print(tag,len(muts),collections.Counter((m['method'],m['path'].count('{id}'),m['path'].endswith('/{id}'))for m in muts))
import urllib.parse
for tag in ('y','z','aa','ab','ac','ad'):
    root=suite/'runs'/('s8295-ch'+tag+'-pairedcss')
    initial=hits=no_url=0
    for f in root.rglob('pack/network.jsonl'):
        seen=set()
        for row in map(json.loads,f.open('rb')):
            url=row.get('url')
            if not url:
                no_url+=1
                continue
            initial+=1
            path=urllib.parse.urlsplit(url).path
            if path in seen:hits+=1
            elif len(seen)<30:seen.add(path)
    print(tag, initial,hits,no_url)
'@ | & $tv - $suite $z $p
& .venv/Scripts/ruff.exe format --check --no-cache src tests bench scripts examples
& .venv/Scripts/ruff.exe check --no-cache src tests bench scripts examples
& .venv/Scripts/mypy.exe --cache-dir "$z/mypy381-fc898120cdaf4547a9f8fc8e71d0fa15" src scripts
git diff --check
```

## Следующий последовательный запуск

Когда доступен интерактивный запуск, из той же папки с переменными
первого блока. Не публиковать журнал или исходные адреса.
Сверить множество идентификаторов каждого набора, затем убедиться,
что исходные и новые заготовки проверяются на тех же вариантах.

```powershell
$out="$z/s382-$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    & $tv -m pytest -q tests/test_oracle_provenance.py tests/test_network_taps.py tests/test_timing_browser.py tests/test_agent_skills.py tests/test_release_corpus.py --basetemp="$out/unit" --tb=short *> "$out/unit.log"
    if($LASTEXITCODE){throw 'unit and registry'}
    & $tv -m pytest -q --testence-headless tests/test_oracle_suggest.py tests/test_route_mocking.py tests/test_mcp.py tests/test_expected_absence.py tests/test_persistence.py --basetemp="$out/live" --tb=short *> "$out/live.log"
    if($LASTEXITCODE){throw 'live controls and pasted snippet'}
    @'
import ast, json, sys
from pathlib import Path
from testence.oracle_suggest import suggest_run
if not __debug__: raise RuntimeError("Assertions required")
z,live,suite=map(Path,sys.argv[1:])
for parent,legacy in [(z,True),(live,False)]:
    counts=[0,0,0]
    for pattern,expected,blocked in [("test_mocking_in_a_real*",1,2),("test_native_mocking_in_a_real*",7,4)]:
        path=("pytest-full*/" if legacy else "")+pattern+"/*/runs/*/run.jsonl"
        for f in parent.glob(path):
            if any(s.endswith("current") for s in f.parts):continue
            if legacy and not 'pytest-full155'<=f.parents[4].name<='pytest-full365':continue
            events=list(map(json.loads,f.open('rb')))
            mocks={e['proof_id'] for e in events if e['kind']=='network.mocked'}
            writes=[(e['proof_id'],m) for e in events if e['kind']=='net' for m in e['mutations'] if m.get('status')==201]
            if not legacy:
                assert all(m.get('mocked') is (proof in mocks) for proof,m in writes)
            wanted={proof for proof,m in writes if proof not in mocks}
            assert len(wanted)==expected and len(writes)==expected+blocked
            result=suggest_run(f.parent)
            hints=result['candidates']
            assert len(hints)==expected and {c['proof_id'] for c in hints}==wanted
            if legacy:assert all(c['strength']=='weak' for c in hints)
            counts[0]+=1
            counts[1]+=len(hints)
            counts[2]+=blocked
    print('legacy',legacy,counts)
    assert counts==([126,504,378] if legacy else [2,8,6])
for tag in ('y','z','aa','ab','ac','ad'):
    root=suite/'runs'/('s8295-ch'+tag+'-pairedcss')
    result=suggest_run(root)
    parents=deletes=0
    for c in result['candidates']:
        source=c['snippet']
        ast.parse(source,feature_version=(3,10))
        assert c['strength']=='weak'
        if c['mutation'].startswith('DELETE ') and c['mutation'].count('{id}')==2:
            assert source.count('{parent_id_1}')==2 and source.count('{entity_id}')==2
            deletes+=1
        if '{id}/' in c['mutation'] and not c['mutation'].endswith('/{id}'):
            assert 'parent_id_1' in source and 'lambda items: any(' in source
            parents+=1
    print(tag,len(result['candidates']),parents,deletes)
    assert parents and deletes
'@ | & $tv -B - $z "$out/live" $suite *> "$out/history.log"
    if($LASTEXITCODE){throw 'old and new provenance'}
} finally {
    $lock.Dispose()
}
```

При первом расхождении сохранить run ID и точный шаг из `$out/unit.log`,
`live.log` или `history.log`. Затем выполнить [общую регрессию](../../../../CONTRIBUTING.md)
и парный замер генерации сводки на повторяющихся и уникальных путях.
Ближайшая предыдущая [полная серия](reader-schedule.md) имела ID
`r-20261226-192432-415196`. Для новой версии статуса исполнения ещё нет.
