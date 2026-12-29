# S8-385. Отзыв приглашения и время входа

Продолжение в [S8-387](collection-proof.md) добавляет правило `row_id`
для заранее известного параметра pytest. Генерируемые при выдаче
приглашений ID NextDish остаются за пределами этого правила.

27 декабря 2026 года. Windows, CPython 3.13.11, Playwright 1.62.0.
Testence от `0891097b684fffc3ff745f7d28b1d1fc06adb9c8`.
NextDish `135437be8b459b826ef19cc776fbc177b5686580`.
Проверены исходники и шесть существующих синтетических журналов.
Новых запусков pytest или браузера нет. NextDish, планы и CI/CD без изменений.

## Где подсказка вводила в заблуждение

В каждом [архиве](reader-clock.md) 24 события net и 14 DELETE 204
в разных тестах и попытках. Все 84 наблюдения относятся к маршруту
`/api/banquets/{id}/invites/{id}`. В каждом случае в reads_after есть
путь родительского списка. В сводке GET для списка стоит 200, для
отдельного приглашения записей нет. Сводка объединяет разные ID
и источники. По ней нельзя подтвердить конкретный ответ после завершения
DELETE или отсутствие подмен.

В NextDish `app/api/banquets.py:286–307` GET списка доступен менеджеру
и не фильтрует отозванные записи. DELETE вызывает отзыв. В
`app/services/banquets/document.py:715–720` меняется revoked_at у
приглашения и участников. Значит [проверка отсутствия](delete-oracle.md)
здесь не подходит. В `tests_e2e/testence/banquet_invitation.py`
сохраняем нажатие, «Отозвано» и независимую проверку membership
в вызывающих тестах. Видимость и права пользователя проверяются отдельно.

[Подсказки](../../../../src/testence/oracle_suggest.py) для старого
формата теперь требуют ручной сверки маршрута и семантики. В новых
событиях сравниваем исходные адреса до подстановки ID. Для черновика
нужен GET 200 на том же сервере по точному пути списка без параметров,
ошибки и подмены. Окно от начала записи до следующей операции изменения
не доказывает причинной связи. Даже при совпадении подсказка слабая.
Имена полей и состояния автор берёт из плана. Разные варианты подсказки
имеют разные ключи кэша. В журнал добавляется только флаг совпадения.

[Помощник](../../../../src/testence/oracle.py) читает массив за один
проход с постоянной дополнительной памятью после разбора JSON.
Ключ верхнего уровня читается напрямую. Идентификаторы должны быть
одного типа. Проверяем одну строку до клика и ту же после него.
Ошибка начального условия или уже выполненное ожидание блокирует клик.
Отсутствие записи, дубликат и неподходящий формат дают неопределённый
результат. Неизменившаяся запись при успешном чтении даёт ошибку
по истечении срока. Повторять можно только финальное чтение.

В oracle и assertion попадает выбранная строка. Регистрация HTTP
получает исходный ответ со штатными ограничениями и маскированием.
Контроль с ReadGuard проверяет связь с исходным ответом. Ограничение
[правил persistence](../../../../src/testence/persistence.py) сохраняется.
Параметры адресов чтения и записи должны совпадать. Привязка параметра
из URL записи к полю массива ещё требует отдельного решения. Полная
приёмка параметризованного плана для такого маршрута не заявлена.

## Сколько времени занимает вход

Оставшиеся 24 POST 204 в каждом архиве относятся к `/api/auth/login`.
В `tests_e2e/testence/owner.py` вход выполняется через форму. По меткам
проверены открытие формы s1, ввод адреса s2, пароля s3 и клик s5.
Шаг s4 включает s5. За ним следует s6 с ожиданием заголовка.
Суммируем s1, s2, s3, s4 и s6 по 24 раза, без двойного учёта клика.
Знаменатель равен сумме test.end.duration_ms по 24 сценариям.

| Серия | Вход, с | Тесты, с | Доля | Медиана s4, мс | Медиана s6, мс |
|---|---:|---:|---:|---:|---:|
| y | 12,18 | 198,70 | 6,13% | 124,5 | 237,4 |
| z | 11,86 | 193,54 | 6,13% | 123,4 | 230,4 |
| aa | 11,86 | 185,61 | 6,39% | 123,2 | 233,4 |
| ab | 12,32 | 192,15 | 6,41% | 128,4 | 239,8 |
| ac | 12,33 | 186,07 | 6,62% | 125,6 | 239,6 |
| ad | 11,98 | 191,12 | 6,27% | 124,1 | 237,3 |

Для [следующего опыта](dashboard-clock.md) измерить отдельно появление
заголовка и его обнаружение Playwright. Сохранить строгий локатор,
видимый результат, одну отправку, разные сессии и проверки отказов.
При сравнении p50 и p95 учесть пропущенные измерения и накладные расходы
наблюдателя. Доля входа не предсказывает экономию на другом наборе.

## Выполненные проверки

Ruff по 486 файлам и mypy по 151 исходному файлу прошли. Использован
[отдельный кэш](network-taps.md). Для подсчётов использовалась стандартная
библиотека. Выполнять из корня рабочей копии. Метки в командном блоке
записаны в ASCII для Windows PowerShell.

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
for tag in ('y','z','aa','ab','ac','ad'):
    root=suite/'runs'/('s8295-ch'+tag+'-pairedcss')
    nets=[e for e in map(json.loads,(root/'run.jsonl').open('rb')) if e['kind']=='net']
    rows=[(e,m) for e in nets for m in e['mutations'] if m['method']=='DELETE']
    print(tag,len(nets),len(rows),len({e['test'] for e,m in rows}),len({e['proof_id'] for e,m in rows}))
    counts=collections.Counter()
    for e,m in rows:
        path=m['path']
        parent=path.rpartition('/')[0]
        gets={r['path']:r.get('status') for r in e['reads'] if r['method']=='GET'}
        counts[(path=='/api/banquets/{id}/invites/{id}', 'mocked' in m, m.get('status'),
                path in m['reads_after'], parent in m['reads_after'],path in gets,gets.get(parent))]+=1
    print(counts)
'@ | & $tv - $suite $z $p
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import re
for tag in ('y','z','aa','ab','ac','ad'):
    root=suite/'runs'/('s8295-ch'+tag+'-pairedcss')
    nets=[e for e in map(json.loads,(root/'run.jsonl').open('rb')) if e['kind']=='net']
    rows=[m for e in nets for m in e['mutations'] if m['method']=='POST' and m.get('status')==204]
    print(tag,len(rows),collections.Counter(m['path']=='/api/auth/login' for m in rows),collections.Counter(len(m['reads_after']) for m in rows))
'@ | & $tv - $suite $z $p
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
from statistics import median
labels=["\u041e\u0442\u043a\u0440\u044b\u0442\u044c \u0444\u043e\u0440\u043c\u0443 \u0432\u0445\u043e\u0434\u0430","\u0423\u043a\u0430\u0437\u0430\u0442\u044c \u0430\u0434\u0440\u0435\u0441","\u0412\u0432\u0435\u0441\u0442\u0438 \u043f\u0430\u0440\u043e\u043b\u044c \u0441\u0438\u043d\u0442\u0435\u0442\u0438\u0447\u0435\u0441\u043a\u043e\u0433\u043e \u043f\u043e\u043b\u044c\u0437\u043e\u0432\u0430\u0442\u0435\u043b\u044f","\u0412\u043e\u0439\u0442\u0438 \u0447\u0435\u0440\u0435\u0437 \u0438\u043d\u0442\u0435\u0440\u0444\u0435\u0439\u0441 \u0430\u0434\u043c\u0438\u043d\u0438\u0441\u0442\u0440\u0430\u0442\u043e\u0440\u0430"]
for tag in ('y','z','aa','ab','ac','ad'):
    root=suite/'runs'/('s8295-ch'+tag+'-pairedcss')
    events=list(map(json.loads,(root/'run.jsonl').open('rb')))
    ids={(e['proof_id'],e['step']):i for e in events if e['kind']=='step.start' for i,label in enumerate(labels) if e['intent'].startswith(label)}
    times=[[] for _ in labels]
    for e in events:
        if e['kind']=='step.end' and (key:=(e['proof_id'],e['step'])) in ids:
            times[ids[key]].append(e['duration_ms'])
    total=sum(e['duration_ms'] for e in events if e['kind']=='test.end')
    subtotal=sum(map(sum,times))
    print(collections.Counter((i,k[1]) for k,i in ids.items()))
    print(tag,[len(v) for v in times],[round(median(v),1) if v else None for v in times],round(subtotal/1000,2),round(total/1000,2),round(100*subtotal/total,2))
'@ | & $tv - $suite $z $p
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
from statistics import median
labels=["s1","s2","s3","s4","s6"]
for tag in ('y','z','aa','ab','ac','ad'):
    root=suite/'runs'/('s8295-ch'+tag+'-pairedcss')
    events=list(map(json.loads,(root/'run.jsonl').open('rb')))
    ids={(e['proof_id'],e['step']):labels.index(e['step']) for e in events if e['kind']=='step.start' and e['step'] in labels}
    times=[[] for _ in labels]
    for e in events:
        if e['kind']=='step.end' and (key:=(e['proof_id'],e['step'])) in ids:
            times[ids[key]].append(e['duration_ms'])
    total=sum(e['duration_ms'] for e in events if e['kind']=='test.end')
    subtotal=sum(map(sum,times))
    print(collections.Counter((e['step'],e['depth'],str(e['children'])=='0') for e in events if e['kind']=='step.end' and e['step'] in labels+["s5"]))
    print(tag,[len(v) for v in times],[round(median(v),1) if v else None for v in times],round(subtotal/1000,2),round(total/1000,2),round(100*subtotal/total,2))
'@ | & $tv - $suite $z $p
$files=@('src/testence/oracle.py','src/testence/oracle_suggest.py','tests/test_delete_oracle.py','tests/test_collection_transition.py')
& .venv/Scripts/ruff.exe format --no-cache @files
& .venv/Scripts/ruff.exe check --no-cache @files
git diff --check
Get-Date -Format o
& .venv/Scripts/ruff.exe format --check --no-cache src tests bench scripts examples
& .venv/Scripts/ruff.exe check --no-cache src tests bench scripts examples
& .venv/Scripts/mypy.exe --cache-dir "$z/mypy381-fc898120cdaf4547a9f8fc8e71d0fa15" src scripts
```

## Следующая последовательная проверка

[52 случая](../../../../tests/test_collection_transition.py) по параметризации
и [два новых браузерных контроля](../../../../tests/test_delete_oracle.py).
Синтетические привязки widgets.revoke и revoked. Оба браузерных
варианта показывают Revoked. При изменении соседней строки проверка
должна завершиться OracleFailed. Сначала подтвердить это, затем проверить
регрессию и все 117 подсказок в каждой серии. Сравнение генерации
использует чередующийся порядок, две прогревочные и 20 измеряемых пар.
Код из журналов не исполняется.

```powershell
$out="$z/s385-$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    & $tv -m pytest -q --testence-headless tests/test_collection_transition.py tests/test_delete_oracle.py tests/test_expected_absence.py tests/test_expected_state.py tests/test_network_window.py tests/test_oracle_provenance.py tests/test_release_corpus.py --basetemp="$out/controls" --tb=short *> "$out/controls.log"
    if($LASTEXITCODE){throw 'delete controls'}
    & $tv -m pytest -q --testence-headless tests/test_agent_skills.py tests/test_persistence.py tests/test_oracle_suggest.py tests/test_route_mocking.py tests/test_save_and_verify.py tests/test_mcp.py --basetemp="$out/live" --tb=short *> "$out/live.log"
    if($LASTEXITCODE){throw 'oracle regression'}
    @'
import ast,sys,subprocess
from collections import Counter
from pathlib import Path
from statistics import median,quantiles
from time import perf_counter_ns
from types import ModuleType
from unittest.mock import patch
from testence.metrics import load_run
from testence import oracle_suggest as current
if not __debug__: raise RuntimeError("Assertions required")
old=ModuleType("testence._prior_hints")
src=subprocess.check_output(["git","show","0891097b684fffc3ff745f7d28b1d1fc06adb9c8:src/testence/oracle_suggest.py"])
exec(compile(src,"prior_hints","exec"),old.__dict__)
for tag in ('y','z','aa','ab','ac','ad'):
    events=load_run(Path(sys.argv[1])/'runs'/('s8295-ch'+tag+'-pairedcss'))
    with patch.object(current,'_draft',wraps=current._draft) as drafts:
        new=current.suggest(events)['candidates']
        assert drafts.call_count==7
    prior=old.suggest(events)['candidates']
    def scope(rows):return Counter((c['test'],c['proof_id'],c['mutation']) for c in rows)
    assert len(new)==117 and scope(new)==scope(prior)
    assert Counter(c['template'] for c in new)=={'manual':24,'review_collection':14,'save_and_verify_state':79}
    for c in new:
        if c['template'] in ('manual','review_collection'):
            assert not c['snippet'] and c['status']==204
        else:
            ast.parse(c['snippet'],feature_version=(3,10))
        if c['template']=='review_collection':
            assert c['read_source']=='unverified collection path'
            assert c['read']=='GET /api/banquets/{id}/invites'
            assert c['strength']=='weak' and c['expect']=='review transition'
    assert sum(c['template']=='delete_and_verify_absence' for c in prior)==14
    times=[[],[]]
    for i in range(22):
        for side in ((0,1) if i%2==0 else (1,0)):
            fn=(old.suggest,current.suggest)[side]
            start=perf_counter_ns()
            result=fn(events)
            ms=(perf_counter_ns()-start)/1e6
            assert result['candidates']==(prior,new)[side]
            if i>=2:times[side].append(ms)
    print(tag,[median(v) for v in times],[quantiles(v,n=20,method='inclusive')[-1] for v in times],sum(a>b for a,b in zip(*times,strict=True)))
'@ | & $tv -B - $suite *> "$out/hints.log"
    if($LASTEXITCODE){throw 'scope, validity and timing'}
} finally {
    $lock.Dispose()
}
```

Последняя [полная серия](reader-schedule.md) до правок имела ID
`r-20261226-192432-415196`. При расхождении сохранить новый ID,
точный шаг и путь к controls.log, live.log или hints.log в каталоге
`$out`. Затем выполнить [общую регрессию](../../../../CONTRIBUTING.md).
