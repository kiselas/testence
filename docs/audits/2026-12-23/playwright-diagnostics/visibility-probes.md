# S8-386. Сколько ожиданий Playwright приходится на проверку видимости

27 декабря 2026 года. Testence от `19f2c9db240e97076f88f60c392748d863861a0d`.
NextDish `135437be8b459b826ef19cc776fbc177b5686580`. Windows 11,
CPython 3.13.11, Playwright 1.62.0. Только чтение синтетических
[архивов](repeated-steps.md) и статическая проверка. Нового ID прогона,
запуска Chromium и измеренного ускорения пока нет. Приложение,
тесты NextDish, планы, параметры CI и стандартные интервалы сохранены.

## Сигнал

В каждом журнале 24 успешных s6 с точной целью «Аналитика» в варианте
default. Сверены номера всех 2 450 шагов с [таймером](step-clock.md).
Фильтр по operation.method в step.end здесь пропустил бы все s6.
Пары сверялись по proof_id и step с проверкой цели на старте.
Указано время внутри wait_for, без последующего чтения отпечатка.

| Архив | Вызовы | Сумма, мс | Медиана шага, мс | p95, мс |
|---|---:|---:|---:|---:|
| y | 67 | 5505,9 | 231,4 | 258,4 |
| z | 65 | 5352,6 | 225,8 | 236,9 |
| aa | 66 | 5427,6 | 229,3 | 250,6 |
| ab | 68 | 5607,0 | 233,3 | 263,4 |
| ac | 70 | 5626,8 | 229,1 | 270,1 |
| ad | 70 | 5545,0 | 228,9 | 261,1 |

В сумме 33 064,9 мс, медиана 229,7 мс, p95 ближайшего ранга 262 мс.
У 26 шагов было два вызова, у 118 три. Из 406 вызовов 262 завершились
исключением. Архив не различает виды исключений. Считать их ошибками
приложения или измеренной стоимостью тайм-аутов нельзя. Время включает
работу приложения. Для сравнения, [вход целиком](collection-transition.md)
занимает 11,86–12,33 с в серии. В каждом журнале 108 операций
expect_visible. Два долгих ожидания CORE-443 s48 и s52 рассматриваем
отдельно. В [предыдущем опыте](presence.md) 99,22% их времени прошло
до обновления списка участников.

## Изменения

- [Движок](../../../../src/testence/engine/playwright_cdp.py) переиспользует
  кортеж интервалов обычного ожидания и отметку времени уже существующей
  проверки срока. Перед возвратом совпадения нет дополнительного чтения
  часов. При ошибке в конце операции промежуточные измерения не попадают
  в успешные. Ошибки строгого поиска прерывают ожидание сразу.
- [Сводка](../../../../src/testence/timing_visibility.py) показывает
  число успешных проверок с несколькими вызовами, общее число вызовов,
  исчерпанные интервалы, их лимиты и фактическую длительность до последнего
  промежуточного тайм-аута. Последний успешный вызов входит только в число
  вызовов и общее время операции. Никаких дополнительных действий браузера.
  Это количество команд со стороны Python. Число проверок DOM внутри
  драйвера по нему неизвестно.
- [Отчёт](../../../../src/testence/timing_waits.py) учитывает все успешные
  проверки, в том числе из дополнительных браузеров. Данные не зависят
  от попадания в пять самых долгих операций. Старые записи остаются без
  замера. Несогласованная группа скрывает только разбивку visibility_probes.
  Имена элементов в неё не записываются.
- [Лаборатория](dashboard_clock.py) меняет второй и третий интервалы
  только при явно выбранном joined в изолированном pairedcss на 1.62.0.
  В split остаются 100, 100, 100 мс, в joined идут 100, 200 мс. Дальше
  интервалы одинаковы. Проверка остаётся строгой и использует публичный
  wait_for. Короткие ожидания, трассировка и чтения текста не меняются.
  [Сверка](dashboard_report.py) сопоставляет отчёт по попытке, часы
  шага и запись браузера. Пропущенный образец блокирует сравнение.

В локальном coreBundle.js SHA-256
`3258d1cf334c6afc95f22aa9c292436cb976b391e0437f1359c83b84f0cb9d66`
на строках 23187 и 23446–23480 интервалы выше одной пятой бюджета
отбрасываются. При 100 и 200 мс остаётся пауза 20 мс. Изменится фаза
проверок около границы 200 мс. В [предыдущих опытах G/H](../../2026-12-21/visibility-window/README.md)
одновременно меняли следующий интервал на 245 мс и получили регрессию
после 550 мс. Для этого опыта оставляем 250 мс. Если бы все 118
третьих вызовов удалось убрать, сэкономили бы 29,1% команд в этих шагах.
По времени такую экономию не предполагаем.

## Выполнено

[33 случая](../../../../tests/test_visibility_probes.py) по параметризации,
включая ошибки после первого тайм-аута, повреждения сводки и два режима.
Ruff проверил 488 файлов, mypy проверил 152 с [отдельным кэшем](network-taps.md).
Пересчёт ниже использует только стандартную библиотеку. Из корня рабочей копии.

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

Get-FileHash .venv/Lib/site-packages/playwright/driver/package/lib/coreBundle.js |Select-Object -ExpandProperty Hash
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
def files(t):
    key="s8295-ch"+t
    return z/key/(key+"-pairedcss"),suite/"runs"/(key+"-pairedcss")/"run.jsonl"
from statistics import median
from math import ceil
def summary(v):
    return [len(v),round(min(v),1),round(median(v),1),round(sorted(v)[ceil(.95*len(v))-1],1),round(max(v),1),round(sum(v),1)] if v else []
allrows=[]
for t in "y z aa ab ac ad".split():
    root,log=files(t)
    raw=json.loads((root/'step-clock.json').read_text())
    clocks={seq:ops for seq,_,_,ops in raw}
    events=list(map(json.loads,log.open("rb")))
    ends=[e for e in events if e['kind']=='step.end']
    assert len(ends)==len(clocks)==len(raw)==2450
    assert [r[0] for r in raw]==[e['seq'] for e in ends]
    starts={(e['proof_id'],e['step']):e for e in events if e['kind']=='step.start'}
    dash=[e for e in ends if e['step']=='s6']
    assert len({e['case_id'] for e in dash})==len({e['proof_id'] for e in dash})==len(dash)==24
    assert all(e['status']=='ok' and e['variant_id']=='default' and not e.get('weakenings') for e in dash)
    assert all(starts[e['proof_id'],'s6']['target']=="role='heading' name='\u0410\u043d\u0430\u043b\u0438\u0442\u0438\u043a\u0430'" for e in dash)
    rows=[clocks[e['seq']]['wait_for'] for e in dash]
    assert all(n in (2,3) and failed==n-1 for n,ns,failed in rows)
    checks=[e["by_op"]["expect_visible"] for e in events if e["kind"]=="test.waits" and "expect_visible" in e["by_op"]]
    allrows.extend(rows)
    print(t,summary([ns/1e6 for n,ns,bad in rows]),sum(n for n,ns,bad in rows),sum(g["n"] for g in checks),round(sum(g["ms"] for g in checks),1))
print(summary([ns/1e6 for n,ns,bad in allrows]),collections.Counter(n for n,ns,bad in allrows))
print(sum(n for n,ns,bad in allrows),sum(bad for n,ns,bad in allrows))
'@ | & $tv - $suite $z $p
$files=@('src/testence/engine/playwright_cdp.py','src/testence/engine/secondary_waits.py','src/testence/timing_waits.py','src/testence/timing_visibility.py','tests/test_visibility_probes.py',"$p/bundle_plugin.py","$p/dashboard_clock.py","$p/dashboard_report.py")
& .venv/Scripts/ruff.exe format --no-cache @files
& .venv/Scripts/ruff.exe check --no-cache @files
git diff --check
Get-Date -Format o
& .venv/Scripts/ruff.exe format --check --no-cache src tests bench scripts examples
& .venv/Scripts/ruff.exe check --no-cache src tests bench scripts examples
& .venv/Scripts/mypy.exe --cache-dir "$z/mypy381-fc898120cdaf4547a9f8fc8e71d0fa15" src scripts
git diff --check
```

## Ближайшая проверка

Обновление [S8-402](dashboard-return.md) ограничивает расписание
только заголовком. [S8-490](dashboard-samples.md) проверяет совпадение
часов с записью именно этого заголовка. В каждом измеряемом режиме
сумма `heading_samples` и `outside_top_five` должна быть равна 24.

Запускать последовательно на разрешённой машине в новом PowerShell
после задания переменных выше. Последний архив `s8295-chad-pairedcss`.
Сначала проверить дедлайны и [14 контролей](dashboard_lab.py)
из [S8-371](dashboard-clock.md). Код возврата 1 на стенде допустим
только при прежних 20 verified и четырёх violated. Первые сбои
CORE-455 s131, CORE-463 s45, CORE-458 s82 и CORE-464 s142.
Сверить каждый из 1 063 привязанных результатов, 408 oracle и
1 783 операций, сохранить исходные требования видимости и однократные
клики. Каждый отчёт с измерителем должен отвергнуть 21 повреждение
основной записи и 14 повреждений visibility-clock.json.

```powershell
$lab="$z/visibility386-$([guid]::NewGuid().ToString('N'))"
if($env:S8371_DASHBOARD -or $env:S8375_POLL -or $env:S8386_VISIBILITY){throw 'use a fresh shell'}
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    & $tv -B -m pytest -q "$p/test_dashboard_windows.py" "$p/test_dashboard_samples.py" --basetemp="$lab-windows" --tb=short *> "$lab-windows.log"
    if($LASTEXITCODE){throw 'dashboard windows'}
    & $tv -B -m pytest -q tests/test_visibility_probes.py tests/test_release_corpus.py tests/test_wait_deadlines.py tests/test_expect_text.py tests/test_playwright_wait.py tests/test_text_wait_budget.py tests/test_ui_headings.py --basetemp="$lab-pytest" --tb=short *> "$lab-pytest.log"
    if($LASTEXITCODE){throw 'visibility regression'}
    & $tv -B -u bench/assertion_latency.py *> "$lab-latency.log"
    if($LASTEXITCODE){throw 'latency controls'}
    $env:TESTENCE_BROWSER_CHANNEL='chromium-headless-shell'
    & $tv -B -u "$p/dashboard_lab.py" $lab *> "$lab.log"
    if($LASTEXITCODE){throw 'browser controls'}
    $env:S8348_EARLY='1'
    $env:S8344_PORT='normal'
    $env:S8345_READER='session'
    $env:S8339_DETAIL='1'
    $env:S8335_CLOCK='1'
    $env:S8307_CHANNEL='1'
    $env:S8301_CHANNELS='1'
    $env:S8310_CLICK='1'
    $env:S8315_FINGERPRINT='1'
    $env:S8316_SCAN='1'
    $env:S8305_ARM='shell-port'
    $arms=[ordered]@{ao='plain';ap='split';aq='joined';ar='joined';'as'='split';at='plain'}
    foreach($tag in $arms.Keys){
        $out="$z/s8295-ch$tag"
        $run="s8295-ch$tag-pairedcss"
        if((Test-Path $out) -or (Test-Path "$suite/runs/$run")){throw 'choose unused tags'}
        $mode=$arms[$tag]
        $env:S8371_DASHBOARD=if($mode -ne 'plain'){'1'}else{$null}
        $env:S8386_VISIBILITY=if($mode -ne 'plain'){$mode}else{$null}
        pwsh -NoProfile -File "$p/late_field.ps1" -Replay -ModuleMode pairedcss -ReadinessWorkers 2 -Suite $suite -RunnerPython $tv -Out $out *> "$z/field386-$tag.log"
        $rc=$LASTEXITCODE
        if($rc -ne 1 -or !(Test-Path "$out/completed.json") -or (Get-Content "$out/completed.json" -Raw |ConvertFrom-Json).pairedcss -ne 1){throw "inspect $tag exit $rc"}
        & $tv -B -u "$p/channel_module.py" $suite $z "shell:$tag" *> "$z/compare386-$tag.log"
        if($LASTEXITCODE){throw "module $tag"}
        if($mode -eq 'plain'){
            if((Test-Path "$out/$run/dashboard-clock.json") -or (Test-Path "$out/$run/visibility-clock.json")){throw 'unexpected probe'}
            continue
        }
        & $tv -B -u "$p/dashboard_report.py" $suite "$out/$run" $mode *> "$z/report386-$tag.log"
        if($LASTEXITCODE){throw "observer $tag"}
    }
} finally {
    $env:S8371_DASHBOARD=$null
    $env:S8386_VISIBILITY=$null
    $lock.Dispose()
}
```

Сохранить ID, первый расходящийся шаг и путь к журналу при любом
расхождении. В `$out/$run` сопоставить step-clock.json, dashboard-clock.json
и visibility-clock.json. Сверить логи report386 и compare386. Оценить
влияние наблюдателя по plain и split. В обоих порядках split и joined
сравнить p50, p95 задержки после появления заголовка, всё время s6,
длительность модуля и поздние проверки. [Границы наблюдателя](dashboard-clock.md)
остаются прежними. При регрессии p95, пропуске дефекта либо расхождении
доказательств оставить исходный режим. Перед сменой расписания проверить
другой порядок сценариев, нагрузку четырёх воркеров и выполнить
[общую регрессию](../../../../CONTRIBUTING.md).
