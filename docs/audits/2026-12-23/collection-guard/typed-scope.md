# S8-374. Принадлежность UI-проверки к попытке

27 декабря 2026 года, Windows 11, CPython 3.13.11. Testence от
`9b933bb` в `codex/outcome-scopes`. NextDish `135437be` без изменений.
Изменены [оценка доказательств](../../../../src/testence/assurance.py)
и [сверка UI с планом](../../../../src/testence/ui_policy.py).
Здесь приведены числа из архивов. На основном ноутбуке фоновые запуски
pytest, браузера и замеры запрещены. Результата по времени пока нет.

## Какие данные можно использовать повторно

В пределах одного вызова проверяем границы попытки, принадлежность
шагов и наблюдений, включая независимые чтения. После успешной строгой
проверки уже известно, что все они относятся к одной попытке. Раньше
при разборе каждого обычного UI-шага ещё трижды собирали те же поля.
В группе заново сравнивали 13 полей для каждого результата и конца шага.
Теперь повторное сравнение требуется при ошибке индекса или при
отдельном вызове `ui_steps`. Результат индекса не хранится между вызовами.

Обязательны непустой строковый идентификатор шага, соответствие
наблюдения действию, фактический исход и отсутствие записи тестового
клиента до конца проверки. Для группы сохраняется сверка состава,
порядка и каждого свойства. Отдельно остаются проверки
[записи после жеста](review-actions.md) и свежего чтения.

В Python словари с числами 1 и флагами true могут сравниваться равными.
Если в начале попытки есть `parameters`, для зачёта требуем словарь
строк со строковыми ключами. Затем равенство с этим словарём достаточно
для JSON. Если поле отсутствует во всей старой записи, это по-прежнему
возможно. Явный null отличается от пропуска. Ошибка в исходном словаре
исключает зачёт всех обязательных наблюдений, сохраняя статус выполнения.
Это проверка типа, формат и происхождение дайджеста она не удостоверяет.
Преобразование значений для [экспорта](attempt-parameters.md) остаётся отдельным.

При статическом ревью Claude по снимку логики и синтетических тестов
указал на тот же риск для worker, run_id и attempt. После сверки с
[форматом событий](../../../../src/testence/contracts/schemas/evidence.schema.json)
добавили проверку строковых полей на исходной записи. Для дополнительного
поля attempt сохраняем целые числа и строки с проверкой типа у каждого
события. Отдельно проверяем копию завершающего события. Эти изменения
сделаны после ревью. Тесты на втором устройстве не выполнялись.
Из 58 066 событий восьми журналов у всех 11 полей были строки.
Дополнительное поле attempt отсутствовало везде. Совместимость с ним
предстоит проверить на синтетических данных.

## Объём повторной работы

В таблице посчитаны события пяти видов в попытках с UI. В последнем
столбце указана расчётная экономия вызовов `attempt_scope` для обычных
шагов за один проход оценки при успешной проверке целостности.

| Архив | Попыток | Событий | Обычных UI | Групп | Вызовов меньше |
|---|---:|---:|---:|---:|---:|
| Chromium `r-20261225-202752-a55b62` | 1 000 | 11 000 | 1 000 | 0 | 3 000 |
| Shell `r-20261225-202943-b3043e` | 1 000 | 11 000 | 1 000 | 0 | 3 000 |
| NextDish y, z, aa, ab, ac, ad, каждый | 24 | 6 011 | 645 | 2 | 1 935 |

[На четырёх воркерах](envelope-cost.md) в обоих исходных журналах
996 passed и 4 failed. В [каждом архиве банкетов](../playwright-diagnostics/reader-clock.md)
CORE-442–465 один воркер, 20 passed и 4 failed. В двух группах
10 наблюдений и 2 завершения, то есть ещё 156 сравнений полей.
Все 408 наблюдений без шага относятся к custom (364) и api (44).
Расхождений полей попытки и нестроковых параметров в подсчёте нет.
Последний архив `s8295-chad-pairedcss` сохраняет первые сбои CORE-455
s131, CORE-463 s45, CORE-458 s82 и CORE-464 s142. Подсчёт не определяет
достоверность результата и не измеряет время браузера.

## Воспроизведение

Только чтение синтетических JSONL без импорта проекта. Из корня рабочей копии
выполнены также Ruff и проверка пробелов.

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
def counts(paths):
    fields = ('attempt','worker','test','proof_id','case_id','project_id','run_id','attempt_id','variant_id','plan_digest','test_digest','policy_digest','parameters')
    counts = collections.Counter()
    for path in paths:
        stack=[]
        start=None
        for e in map(json.loads,path.open(encoding='utf-8')):
            kind=e['kind']
            if kind not in ('test.start','step.start','assertion','step.end','test.end'):continue
            if kind=='test.start':
                counts['starts']+=1
                if any(a.get('oracle')=='ui' for a in e.get('assertions',())):
                    start=e
                    counts['ui']+=1
            if not start:continue
            counts['indexed']+=1
            if kind in ('step.start','assertion','step.end') and (not isinstance(e.get('step'),str) or not e['step']):counts['missing-step', kind, e.get('oracle_kind')]+=1
            params=e.get('parameters')
            if not isinstance(params,dict) or not all(isinstance(k,str) and isinstance(v,str) for k,v in params.items()):counts['invalid']+=1
            if any(start.get(k)!=e.get(k) for k in fields):counts['foreign']+=1
            if kind=='step.start':stack.append((e,[]))
            if kind=='assertion' and stack:stack[-1][1].append(e)
            if kind=='step.end':
                step,obs=stack.pop()
                if not obs:continue
                if not all(c.get('step')==step.get('step') and c.get('oracle_kind')=='ui' for c in obs) or step.get('step')!=e.get('step'):continue
                method=e.get('operation',{}).get('method')
                if method=='expect_together':
                    counts['groups']+=1
                    counts['rows']+=len(obs)+1
                elif len(obs)==1 and method in ('expect_text','expect_visible','expect_value','expect_enabled','expect_disabled','expect_screenshot','expect_table'):
                    counts['ordinary']+=1
            if kind=='test.end':
                counts['ends']+=1
                counts[e.get('status')]+=1
                start=None
    print(counts)
for channel in ('0-full','0-shell'):
    root,=(z/'scale306'/channel/'runs').iterdir()
    counts(sorted(root.glob('run*.jsonl')))
for tag in ['y','z','aa','ab','ac','ad']:
    counts([suite/'runs'/f's8295-ch{tag}-pairedcss'/'run.jsonl'])
'@ | & $tv - $suite $z $p
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
events = [json.loads(row) for row in (suite/'runs'/'s8295-chad-pairedcss'/'run.jsonl').open(encoding='utf-8')]
print(collections.Counter((e.get('oracle_kind'),e.get('outcome')) for e in events if e['kind']=='assertion'))
print(collections.Counter(e.get('method') for e in events if e['kind']=='api.request'))
print(collections.Counter(e.get('operation',{}).get('method') for e in events if e['kind']=='step.end' and e.get('operation',{}).get('method','').startswith('expect_')))
print(sum(1 for e in events if e.get('kind')=='test.start' and len(set(a['id'] for a in e['assertions'] if a['oracle']=='ui'))))
starts=[e for e in events if e['kind']=='test.start']
for e in starts:
    name=e['plan']['id'].split('.')[1]
    if not name.startswith("banquet-") or not name.replace("-","").isalpha() or not (suite/'specs'/f'{name}.md').exists():print('bad path')
print("distinct plans", len({e['plan']['id'] for e in starts}))
print("required UI",sum(a['required'] and a['oracle']=='ui' for e in starts for a in e['assertions']))
print("probe collision",sum(e.get('step')=='probe' or e.get('event_id')=='probe:1' for e in events))
print("group checks",collections.Counter((len([a for a in e['assertions'] if 'simultaneous' in a])) for e in starts))
'@ | & $tv - $suite $z $p
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
def ids(paths):
    fields = ('worker','test','proof_id','case_id','project_id','run_id','attempt_id','variant_id','plan_digest','test_digest','policy_digest')
    counts = collections.Counter()
    for path in paths:
        for e in map(json.loads,path.open(encoding='utf-8')):
            if e['kind'] not in ('test.start','step.start','assertion','step.end','test.end'):continue
            counts['indexed']+=1
            if 'attempt' in e:counts['attempt',type(e['attempt']).__name__]+=1
            if not all(isinstance(e.get(k),str) for k in fields):counts['missing_or_nonstring']+=1
    print(counts)
for channel in ('0-full','0-shell'):
    root,=(z/'scale306'/channel/'runs').iterdir()
    ids(sorted(root.glob('run*.jsonl')))
for tag in ['y','z','aa','ab','ac','ad']:
    ids([suite/'runs'/f's8295-ch{tag}-pairedcss'/'run.jsonl'])
'@ | & $tv - $suite $z $p
$files=@('src/testence/assurance.py','src/testence/ui_policy.py','tests/test_assurance_scope.py',"$d/attempt_projection.py","$d/review_scope.py")
& .venv/Scripts/ruff.exe format --no-cache @files
& .venv/Scripts/ruff.exe check --no-cache @files
& .venv/Scripts/ruff.exe format --check --no-cache @files
git diff --check
```

## Следующий запуск

[Новые случаи](../../../../tests/test_assurance_scope.py) используют
`checkout.persisted / assert.checkout.persisted` и `menu / Shop, Dish`.
Проверить повреждённые параметры при обоих исходах, чужой вариант,
границы обычного и группового шага, подмену GET на POST после наблюдения,
число обращений к полям попытки. Затем сверить все поля старой и новой
моделей на независимо прочитанных данных. [Программа сравнения](attempt_projection.py)
загружает оценку доказательств из того же коммита, что и старую сверку событий.
Остальные транзитивные зависимости остаются общими. До замеров сравнить
типы и значения рекурсивно, включая JSON-флаги и числа. При расхождении
в журнале останется путь к полю. В архиве банкетов
обязательны 20 verified и 4 violated. Сравнить медианы и число выигранных
пар по каждой серии, включая чтение с диска. При ухудшении отдельно оценить
стоимость проверки типов. Сохранить отказ в зачёте повреждённых входов.

Дополнительно [сверить 24 плана](review_scope.py) на том же архиве ad.
Среди 655 обязательных UI-наблюдений 645 успешных и 10 неуспешных.
Это другая разбивка, чем 645 одиночных и 10 групповых проверок выше.
Проверены наличие 24 файлов планов и отсутствие совпадений с именами
вставок. Сравнение диагностики и времени ещё предстоит. В 48 парах
менять порядок двух версий. Затем только в памяти по одному изменять
параметры, переносить результат на чужой шаг и сразу за наблюдением
вставлять GET или POST. Всего 2 620 изменений. Требовать прежний
список ошибок для GET, явную ошибку привязки для чужих параметров
и ошибку записи для каждого POST. Для успешного наблюдения с чужим
шагом требовать отсутствие связанной UI-проверки. Для уже проваленного
наблюдения сверить весь список ошибок с предыдущей версией. В конце
проверить хеш исходного журнала. Сетевые запросы не выполняются.

Последовательно на разрешённой машине после задания переменных выше.

```powershell
$out="$z/s374-$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    & $tv -m pytest -q tests/test_assurance_scope.py tests/test_assurance_inventory.py tests/test_assurance.py tests/test_export_parameters.py tests/test_reconcile_variants.py --basetemp="$out/unit" --tb=short *> "$out/unit.log"
    if($LASTEXITCODE){throw 'assurance regression'}
    & $tv -m pytest -q tests/test_ui_together.py tests/test_ui_headings.py tests/test_ui_policy.py tests/test_ui_action_windows.py --basetemp="$out/ui" --tb=short *> "$out/ui.log"
    if($LASTEXITCODE){throw 'UI regression'}
    & $tv -B -u "$d/attempt_projection.py" "$z/scale306" --base 9b933bb --banquets "$suite/runs/s8295-chad-pairedcss" *> "$out/projection.log"
    if($LASTEXITCODE){throw 'report comparison'}
    & $tv -B -u "$d/review_scope.py" $suite *> "$out/review.log"
    if($LASTEXITCODE){throw 'UI review comparison'}
} finally {
    $lock.Dispose()
}
```

Затем выполнить [регрессию предыдущих изменений](attempt-parameters.md)
и [проверки проекта](../../../../CONTRIBUTING.md). Последний полный запуск
до этих изменений описан в [S8-365](../playwright-diagnostics/reader-schedule.md).
