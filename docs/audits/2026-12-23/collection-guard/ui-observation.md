# S8-376. Противоречие между исходом UI-шага и наблюдением

27 декабря 2026 года, Windows 11, CPython 3.13.11. Testence от
`665df0a`, ветка `codex/outcome-scopes`. NextDish `135437be`.
Приложение, планы, CI/CD и релиз без изменений. Доступны статический
разбор и пересчёт архивов. Запуски pytest, Chromium и бенчмарков в фоне
на основном ноутбуке запрещены. Ниже отдельно указаны будущие проверки.

## Что могло пройти незамеченным

В обычном `expect_text` без требования уникальности при успешном dispatch
и верной цели в expected не проверялся `actual.matched`. Противоречие
с `outcome=passed` могло сохраниться даже при проверке утверждённого
плана. В `expect_visible` аналогично пропускалось отсутствие видимости.
Для кнопок при сверке с планом сравнивали словари. В Python значение
1 равно True, 0 равно False. В проверке значения поля тип флага уже
учитывался. Дефект найден в коде, его воспроизведение ещё предстоит.

[Оценка попытки](../../../../src/testence/assurance.py) проверяет
совпадение цели и признаки в actual. Для обычных неуспешных проверок
требуется запись ошибки, иначе по ним нельзя приписать дефект продукту.
Для текста и видимости старые автономные записи без схемы плана могут
содержать в expected только цель. Наблюдение всё равно обязательно.
[Проверка плана](../../../../src/testence/ui_policy.py) получает причину
отказа с ID без значений страницы. Отдельно сохраняется диагностика
записи API внутри шага. Форматы групп и снимков не менялись.
Проверка внутренней согласованности не устанавливает подлинность
полностью подделанного журнала.

## Пересчёт синтетических данных

В [двух архивах на четырёх воркерах](envelope-cost.md)
`r-20261225-202752-a55b62` и `r-20261225-202943-b3043e` по 996 успешных
и четыре неуспешные проверки текста. В [шести архивах банкетов](../playwright-diagnostics/reader-clock.md)
на одном воркере по 645 успешных обычных наблюдений и 10 групповых.
На всех 5 862 успешных обычных наблюдениях совпадают адреса и проверенные
флаги. Ещё восемь записей содержат строку ошибки. Это сведения о формате
входных данных. Новая логика на этих данных ещё не выполнялась.

| В одном архиве NextDish | Обязательных одиночных результатов | Подмена в памяти |
|---|---:|---|
| Текст | 475 | matched → 1 |
| Видимость | 38 | visible → 1 |
| Доступность кнопки | 13 | enabled → 1 |
| Недоступность кнопки | 17 | enabled → 0 |
| Значение поля | 102 | matched → 1 |

Последний журнал `s8295-chad-pairedcss` содержит 24 попытки.
Для ещё одного proof_id есть только шесть заметок. Шаги в пределах
попыток не повторяют номера. Правил persistence нет. Исторический
результат — 20 verified, четыре violated. Первые сбои CORE-455 s131,
CORE-463 s45, CORE-458 s82 и CORE-464 s142. Это не новый прогон.

## Выполненные команды

Из корня Testence. Для пересчёта использована только стандартная библиотека.
Ruff и git diff прошли.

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
def shapes(paths):
    counts=collections.Counter()
    forms=collections.Counter()
    for path in paths:
        stack=[]
        for e in map(json.loads,path.open(encoding='utf-8')):
            kind=e['kind']
            if kind=='test.start':
                counts[('schema',bool(e.get('plan',{}).get('schema')))]+=1
            if kind=='step.start':stack.append(e)
            if kind=='step.end':stack.pop()
            if kind!='assertion' or e.get('oracle_kind')!='ui':continue
            st=stack[-1]
            method=st['operation']['method']
            actual,expected=e.get('actual'),e.get('expected')
            assert st['step']==e['step'] and st['proof_id']==e['proof_id']
            if method=='expect_together':continue
            forms[method,e['outcome'],tuple(sorted(expected)) if type(expected)==dict else type(expected).__name__,tuple(sorted(actual)) if type(actual)==dict else type(actual).__name__]+=1
            if e['outcome']!='passed':
                counts['error str',type(actual.get('error')) is str]+=1
                continue
            counts[method,'target',actual.get('target')==expected.get('target')==st['target']]+=1
            if method in ('expect_text','expect_value'):
                counts[method,'matched',actual.get('matched') is True]+=1
            if method in ('expect_visible','expect_value'):
                counts[method,'visible',actual.get('visible') is expected.get('visible') is True]+=1
            if method in ('expect_enabled','expect_disabled'):
                counts[method,'enabled',actual.get('enabled') is expected.get('enabled') is (method=='expect_enabled')]+=1
    print(counts)
    print(forms)
for name in ('0-full','0-shell'):
    folder,=(z/'scale306'/name/'runs').iterdir()
    shapes(sorted(folder.glob('run*.jsonl')))
shapes([suite/'runs'/f's8295-ch{t}-pairedcss'/'run.jsonl' for t in ('y','z','aa','ab','ac','ad')])
'@ | & $tv - $suite $z $p
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
events=list(map(json.loads,(suite/'runs'/'s8295-chad-pairedcss'/'run.jsonl').open(encoding='utf-8')))
attempts={}
for e in events:
    if e.get("proof_id"):attempts.setdefault(e['proof_id'],[]).append(e)
print(len(attempts),collections.Counter((sum(e['kind']=='test.start' for e in rows),sum(e['kind']=='test.end' for e in rows)) for rows in attempts.values()))
print("persistence",sum('persistence' in spec for e in events if e['kind']=='test.start' for spec in e['assertions']))
print("non-group required",collections.Counter((spec['oracle'],spec.get('required'), 'simultaneous' in spec) for e in events if e['kind']=='test.start' for spec in e['assertions']))
print("duplicate step ids",sum(1 for rows in attempts.values() if len({e["step"] for e in rows if e["kind"]=="step.start"})!=sum(e["kind"]=="step.start" for e in rows)))
print(collections.Counter(e['kind'] for rows in attempts.values() if not any(r['kind']=='test.start' for r in rows) for e in rows))
'@ | & $tv - $suite $z $p
$files=@('src/testence/assurance.py','src/testence/ui_policy.py','tests/test_ui_policy.py','tests/test_ui_observations.py','tests/test_comparison.py','tests/test_compare_proof_guard.py',"$d/review_scope.py","$d/attempt_projection.py")
& .venv/Scripts/ruff.exe format --no-cache @files
& .venv/Scripts/ruff.exe check --no-cache @files
& .venv/Scripts/ruff.exe format --check --no-cache @files
git diff --check
Get-Date -Format o
```

## Ближайшая проверка

[Одиночные проверки](../../../../tests/test_ui_observations.py) используют
`menu / Dish`. В [проекте с браузером](../../../../tests/test_ui_policy.py)
после реального клика Save подставить в `visible / a.visible` фактическое
значение независимого чтения `stored / a.stored`. Зачесть только чтение.
Для [сравнения](../../../../tests/test_compare_proof_guard.py) повредить
`save / screen` в одном варианте и проверить обе стороны сравнения.
В двух генераторах тестовых данных добавлены структурированные actual
для обычных UI-шагов вместо произвольной строки. Значения expected
и существующие проверки оставлены прежними.

На разрешённой машине после задания переменных выше последовательно
сравнить [все поля отчётов](attempt_projection.py) с базой `665df0a`.
В [режиме --observations](review_scope.py) до подмены требовать совпадения
исходов и диагностики. При независимой подмене каждого из 645 флагов
должен исчезнуть ровно один результат при прежнем числе обязательных
проверок. В старой версии ожидается отказ для 102 полей и пропуск
543 подмен. Это гипотеза по коду. Проверить хеш журнала после работы.
В обычном режиме сохранить [контроли S8-374](typed-scope.md). Сопоставить
время сборки отчётов и 48 пар сверки утверждённых планов. При замедлении
профилировать проверку полей без исключения обязательных условий.

```powershell
$out="$z/s376-$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    & $tv -m pytest -q tests/test_ui_observations.py tests/test_assurance_scope.py tests/test_assurance_inventory.py tests/test_assurance.py tests/test_comparison.py tests/test_combined_comparison.py tests/test_compare_proof_guard.py tests/test_run_projection.py --basetemp="$out/proof" --tb=short *> "$out/proof.log"
    if($LASTEXITCODE){throw 'proof regression'}
    & $tv -m pytest -q tests/test_ui_policy.py tests/test_ui_action_windows.py tests/test_ui_values.py tests/test_ui_transitions.py tests/test_ui_together.py tests/test_ui_table.py --basetemp="$out/ui" --tb=short *> "$out/ui.log"
    if($LASTEXITCODE){throw 'UI regression'}
    & $tv -B -u "$d/attempt_projection.py" "$z/scale306" --base 665df0a --banquets "$suite/runs/s8295-chad-pairedcss" *> "$out/projection.log"
    if($LASTEXITCODE){throw 'unchanged archive parity'}
    & $tv -B -u "$d/review_scope.py" $suite --observations *> "$out/observations.log"
    if($LASTEXITCODE){throw 'typed flags'}
    & $tv -B -u "$d/review_scope.py" $suite *> "$out/action-windows.log"
    if($LASTEXITCODE){throw 'action windows'}
} finally {
    $lock.Dispose()
}
```

Далее выполнить [проверки CONTRIBUTING](../../../../CONTRIBUTING.md).
Последняя полная регрессия до текущих правок описана в
[S8-365](../playwright-diagnostics/reader-schedule.md).
