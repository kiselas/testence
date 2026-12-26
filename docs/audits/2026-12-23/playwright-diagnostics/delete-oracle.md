# S8-384. Проверка удаления без тела ответа

Уточнение [S8-385](collection-transition.md) для 14 отзывов NextDish.
Запись остаётся в списке. Подсказка об исчезновении для этих журналов
относится к версии `0891097`. Для новой версии используйте команды S8-385.

27 декабря 2026 года. Windows, CPython 3.13.11, Playwright 1.62.0.
Testence от `07bd2c48876d112641ea1bb984d0c2a85451a28b`.
Существующие синтетические журналы NextDish из рабочей копии
`135437be`. Приложение, планы и CI/CD без изменений.
Нового браузерного запуска, проверки сформированного кода
и замеров скорости ещё нет.

## Что увидит автор

В [шести журналах](reader-clock.md) повторилась одна картина.
В каждом по 24 события net с отключённой записью тел. Из 204 записей
изменения состояния 200 имеют код 2xx. Группировка выполнена отдельно
внутри каждой попытки по серверу, методу, шаблону пути и коду ответа.
Имен полей, полученных из тел, в этих данных нет.

| В каждом запуске | Записей | После группировки | Ожидаемая помощь |
|---|---:|---:|---|
| POST 200, путь коллекции или операции | 139 | 56 | Проверить контракт и уникальное значение из подготовки |
| POST 200, конечный ID | 23 | 23 | Задать непустой expected_fields из плана |
| POST 204 | 24 | 24 | Выбрать независимый источник и переход вручную |
| DELETE 204, два ID | 14 | 14 | Подтвердить наличие и последующее отсутствие одного объекта |

[Предыдущая заготовка](oracle-hints.md) всегда вызывала
save_and_verify_state. Для 38 ответов 204 получение непустого JSON
невозможно. У 23 записей для конкретного объекта без полей получался
вызов ExpectedState.fields с пустым словарём, который запрещён.
Действительно ли по адресам DELETE возможен GET с полем id, из сводок
установить нельзя. Новая [инструкция для авторов](../../../../docs/ru/testing-a-feature.md)
требует подтвердить это до использования. Совпадение имени маршрута
не заменяет проверку контракта приложения.

## Что проверяет Testence

[Оракул](../../../../src/testence/oracle.py) delete_and_verify_absence
требует точный путь к объекту и заданный ID. Перед кликом делает один
get_fresh и сверяет ID вместе с типом. Уже отсутствующая запись,
другая сущность или непригодное чтение дают inconclusive без клика.
Затем применяются [общие проверки сетевого журнала](network-window.md),
включая запрет подмен, повторов и потери запросов. Требуется один
завершённый DELETE 204 без параметров запроса. Проверка состояния
повторяет только GET по тому же адресу. Переадресации и повтор той же
копии ответа подряд отклоняются. Обычный save_and_verify_state
продолжает требовать непустой JSON операции.

При проверке отсутствия GET 200 с пустым HTTP-телом больше не выглядит
как удаление. Валидный JSON null учитывается согласно документации.
У не-HTML 404 сохраняется прежний смысл. Это требует доверенного
источника, где 404 означает отсутствие, а не скрытие записи по правам.
Для интерфейса остаётся отдельное утверждение по результату клика.

[Генератор](../../../../src/testence/oracle_suggest.py) сообщает status
и template. Для остальных 204 и всех 205 возвращает manual, оставляя
snippet пустым. Для обычных сохранений без полей нужны ожидаемые
данные из плана или подготовки. Конфликтующие имена и ключевые слова
Python получают отдельные ключи expected_fields.
[Инструкция агента](../../../../src/testence/agent/skills/testence-author/SKILL.md)
и справочники обновлены.

На каждом архиве у 200 записей всего семь сочетаний метода, пути,
статуса, имён полей, пути к ID, признака старого формата и совпадения
GET. На один вызов suggest сохраняем до 128 заготовок. Ожидаем
семь построений вместо 200, из них одно с ручным выбором.
Сервер разделяет результаты при группировке. Сами адреса серверов
в код не подставляются. Статус подмены, целостность захвата и IDs
попыток проверяются отдельно. Списки полей и замечаний копируются.
Доля сокращённых построений не предсказывает ускорение запуска тестов.

## Выполненные статические проверки

[42 случая](../../../../tests/test_delete_oracle.py) по параметризации,
включая два будущих запуска Chromium на локальном HTTP-сервере.
Два варианта показывают Deleted после одного клика. Потерянное удаление
обязано дать OracleFailed при совпавшем тексте интерфейса.
Ruff прошёл по 485 файлам, mypy по 151 с отдельным кэшем из
[S8-381](network-taps.md). Для подсчётов использовалась только стандартная
библиотека. Ни приложение, ни тестовые модули не импортировались.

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
    rows=[m for e in nets for m in e['mutations'] if type(m.get('status')) is int and 200<=m['status']<300]
    compact=[m for e in nets for m in {(m['origin'],m['method'],m['path'],m['status']):m for m in e['mutations'] if type(m.get('status')) is int and 200<=m['status']<300}.values()]
    print(tag, len(nets),sum(e['bodies'] is False for e in nets),len(rows),sum(bool(m['request_keys'] or m['response_keys']) for m in rows),collections.Counter((m['method'],m['status']) for m in rows),len(compact),collections.Counter((m['method'],m['status'],m['path'].endswith('/{id}'))for m in compact))
for tag in ('y','z','aa','ab','ac','ad'):
    root=suite/'runs'/('s8295-ch'+tag+'-pairedcss')
    nets=[e for e in map(json.loads,(root/'run.jsonl').open('rb')) if e['kind']=='net']
    keys=collections.Counter()
    for e in nets:
        rows=[(m.get('method'),m.get('path'),m.get('status'),tuple(m.get('request_keys',[])),tuple(m.get('response_keys',[])),m.get('id_path'),m.get('read_match') is True,'mocked' in m) for m in e['mutations'] if type(m.get('status')) is int and 200<=m['status']<300 and not m.get('failure')]
        keys.update(rows)
    print(tag,sum(keys.values()),len(keys),collections.Counter((k[0],k[2]) for k in keys))
'@ | & $tv - $suite $z $p
& .venv/Scripts/ruff.exe format --check --no-cache src tests bench scripts examples
& .venv/Scripts/ruff.exe check --no-cache src tests bench scripts examples
& .venv/Scripts/mypy.exe --cache-dir "$z/mypy381-fc898120cdaf4547a9f8fc8e71d0fa15" src scripts
git diff --check
```

## Следующий последовательный запуск

Из корня рабочей копии в интерактивном режиме с переменными первого блока.
Время измерять только для suggest на уже загруженных событиях.
Сравниваем с базой в одном процессе, две прогревочные пары и 20
измеряемых с чередованием порядка. Сверяем каждую попытку и метод,
проверяем синтаксис для Python 3.10. Код из архивов не исполняется.

```powershell
$out="$z/s384-$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    & $tv -m pytest -q --testence-headless tests/test_delete_oracle.py tests/test_expected_absence.py tests/test_expected_state.py tests/test_network_window.py tests/test_oracle_provenance.py tests/test_release_corpus.py --basetemp="$out/controls" --tb=short *> "$out/controls.log"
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
src=subprocess.check_output(["git","show","07bd2c48876d112641ea1bb984d0c2a85451a28b:src/testence/oracle_suggest.py"])
exec(compile(src,"prior_hints","exec"),old.__dict__)
for tag in ('y','z','aa','ab','ac','ad'):
    events=load_run(Path(sys.argv[1])/'runs'/('s8295-ch'+tag+'-pairedcss'))
    with patch.object(current,'_draft',wraps=current._draft) as drafts:
        new=current.suggest(events)['candidates']
        assert drafts.call_count==7
    prior=old.suggest(events)['candidates']
    def scope(rows):return Counter((c['test'],c['proof_id'],c['mutation']) for c in rows)
    assert len(new)==117 and scope(new)==scope(prior)
    assert Counter(c['template'] for c in new)=={'manual':24,'delete_and_verify_absence':14,'save_and_verify_state':79}
    for c in new:
        if c['template']=='manual':
            assert not c['snippet'] and c['status']==204
        else:
            ast.parse(c['snippet'],feature_version=(3,10))
            if c['template']=='delete_and_verify_absence':
                assert c['snippet'].count('{parent_id_1}')==c['snippet'].count('{entity_id}')==2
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

При расхождении сохранить ID и шаг из `$out/controls.log`,
`live.log` или `hints.log`. Затем выполнить
[общую регрессию](../../../../CONTRIBUTING.md).
Последняя [полная серия](reader-schedule.md) до правок имела ID
`r-20261226-192432-415196`. Для этих изменений выполнения пока нет.
