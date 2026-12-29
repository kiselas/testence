# S8-383. Ожидание ответа и пропуски сетевого журнала

27 декабря 2026 года. Windows, CPython 3.13.11, Playwright 1.62.0.
Testence от `90f8a5cb9ed07c5ecd97ddc8cb52d837bca15f1c`.
Исследованы сохранённые синтетические материалы без импорта проекта.
Изменения затрагивают только Testence. Ветка NextDish на `135437be`,
тесты приложения, планы и CI/CD без изменений.

## Где искажалась длительность

На [шести сериях NextDish](reader-clock.md) 144 события test.waits,
но ни одного явного wait_for_response или wait_for_request.
Использованы [те же 126 контролей](oracle-hints.md), в которых есть
отдельный [сценарий отмены запроса](../../../../tests/test_route_mocking.py).
Последние запуски `r-20261226-194021-b96a58` и `r-20261226-194029-98b111`.

| Набор | Запусков | Ожиданий по сценарию | Записано | Из них отмен по сценарию | Время отмен, мс |
|---|---:|---:|---:|---:|---:|
| mocked | 63 | 189 | 252 | 63 | 1 150,4 |
| native-mocked | 63 | 693 | 756 | 63 | 1 222,8 |

У всех 126 отмен два результата одного wait_for_response. Вся длительность
приписана успешному ожиданию, второе записано как ошибка с нулевой
длительностью. Из 22 349,9 мс в группе неправильно распределены 2 373,2 мс.
Статус сценария от этого не меняется. На уровне вызовов ожидаем 882
записи вместо 1 008 на эквивалентной выборке. Старые журналы не меняем.
Эти миллисекунды не являются экономией времени.

## Что меняется

* [Playwright](../../../../src/testence/engine/playwright_cdp.py)
  фиксирует одно ожидание с результатом и его длительностью. Отмена
  и истечение бюджета ответа дают failed. У отрицательной проверки
  самого факта отправки полный интервал остаётся обязательным.
  При следующем опросе пропускается начальный участок, где метод или
  адрес не подошли. Первая подходящая запись и все последующие снова
  проверяются, даже если для корреляции нужно дождаться тела.
  Порядок и срок ожидания не изменены. В синтетическом примере
  с 100 посторонними запросами и двумя паузами ожидаем 100 проверок
  адреса вместо 300. Паузы драйвера остались. Замера скорости пока нет.
* При отказе из-за лимита числа записей или общего числа байтов движок
  запоминает позицию последнего целиком отброшенного запроса.
  Потеря одних байтов тела не считается пропуском запроса.
  Позиция сбрасывается вместе с журналом и изолирована между контекстами.
  Целочисленная отметка не продвигается при потере. Совпадение позиции
  потери и начала интервала считаем неопределённым. Отмеченная позже
  позиция с большим номером не наследует потерю. Запросы вне api_prefix
  не отслеживаются, полное сетевое покрытие не предполагается.
* Если в таком интервале нет подходящей записи, ожидание выдаёт
  [NetworkCaptureError](../../../../src/testence/engine/protocol.py).
  Это также исключает расход остатка срока на поиск потерянной записи.
  Уже пойманный запрос остаётся наблюдаемым. Для утверждения
  об **единственной** записи нужен полный интервал. В
  [проверке сохранения](../../../../src/testence/oracle.py) неполнота
  даёт inconclusive с исходными assertion_id и claim_id.
  Два известных запроса или подмена по-прежнему дают ошибку.
  Возвращённый адаптером ответ сверяется с единственной записью
  после клика. При проверке по старому save_and_verify отсутствие
  завершённого ответа, обрыв и код вне 2xx не позволяют пройти по
  совпадению двух прежних значений. У старых адаптеров без метода
  network_incomplete_since проверить потерю нельзя.
* [Проверка связей](../../../../src/testence/persistence.py) не выдаёт
  ссылку на запись при потере до ожидания или в нём. В
  [DSL](../../../../src/testence/dsl/steps.py) диагностика таймаута
  использует тот же фильтр запроса, включая GraphQL, в уже полученном
  журнале. Старый адаптер без журнала сохраняет проверку простого
  фрагмента. RequestExpectation пропускает ненужный разбор тела
  и читает ответ для корреляции только при необходимости. При обычном
  успешном сохранении JSON результата разбирается один раз для
  проверки наличия и привязки. Независимое чтение сохранено.
* [Плагин](../../../../src/testence/pytest_plugin.py) пишет
  `net.capture_incomplete=true` даже при потере всех запросов.
  [Подсказки](../../../../src/testence/oracle_suggest.py) исключают
  такую сводку целиком. В [статистике GET](../../../../src/testence/timing_browser.py)
  она учитывается как непригодная для подсчёта. Это признак потери
  при работе движка. Ограничения на число групп внутри самой сводки
  остаются отдельными.

## Проверка истории и статики

В [новом модуле](../../../../tests/test_network_window.py) 28 случаев
по параметризации. Добавлены два ограничения захвата, потеря перед
ответом и в ожидании, отложенная корреляция, подмена ответа адаптером,
контроль числа кликов, чтений и операций. Исполнение ещё предстоит.
Ruff прошёл по 484 файлам, mypy по 151 с отдельным кэшем из [S8-381](network-taps.md).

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
    runs=ops=tms=aborted=zero=0
    by_case=collections.defaultdict(list)
    for f in sorted(z.glob('pytest-full*/'+pattern+'/*/runs/*/run.jsonl')):
        if any(s.endswith('current') for s in f.parts) or not 'pytest-full155'<=f.parents[4].name<='pytest-full365':continue
        runs+=1
        for e in map(json.loads,f.open('rb')):
            if e['kind']!='test.waits':continue
            w=e.get('by_op',{}).get('wait_for_response')
            if not w:continue
            ops+=w['n'];tms+=w['ms']
            label='aborted' if 'abort' in e['test'] else 'other'
            by_case[label].append((w['n'],w['ms'],tuple(sorted(w.get('outcomes',{})))))
            aborted+=int(label=='aborted')
            if label=='aborted':zero+=int(w['outcomes']['failed']=={'n':1,'ms':0} and w['outcomes']['ok']=={'n':1,'ms':w['ms']})
    print(pattern,runs,ops,round(tms,1),aborted,zero)
    for label,rows in by_case.items():
        print(label,len(rows),collections.Counter((n,outcomes)for n,ms,outcomes in rows),round(sum(ms for n,ms,outcomes in rows),1))
for tag in ('y','z','aa','ab','ac','ad'):
    root=suite/'runs'/('s8295-ch'+tag+'-pairedcss')
    waits=[e['by_op'] for e in map(json.loads,(root/'run.jsonl').open('rb')) if e['kind']=='test.waits']
    print(tag,len(waits),sum(w.get(op,{}).get('n',0) for w in waits for op in ('wait_for_response','wait_for_request')))
'@ | & $tv - $suite $z $p
& .venv/Scripts/ruff.exe format --check --no-cache src tests bench scripts examples
& .venv/Scripts/ruff.exe check --no-cache src tests bench scripts examples
& .venv/Scripts/mypy.exe --cache-dir "$z/mypy381-fc898120cdaf4547a9f8fc8e71d0fa15" src scripts
git diff --check
```

## Ближайшая последовательная проверка

При интерактивном запуске из корня с теми же переменными.
Первый контроль требует трёх и одиннадцати вызовов по двум
браузерным наборам, включая по одной отмене. Парное сравнение
обработчиков с S8-380 проверяет сохранность записей.
Время самого ожидания проверять отдельно от обработчиков.

```powershell
$out="$z/s383-$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    & $tv -m pytest -q tests/test_network_window.py tests/test_network_taps.py tests/test_network_signals.py tests/test_wait_deadlines.py tests/test_wait_outcomes.py tests/test_timing_browser.py tests/test_expected_state.py tests/test_expected_absence.py tests/test_oracle_provenance.py tests/test_release_corpus.py --basetemp="$out/unit" --tb=short *> "$out/unit.log"
    if($LASTEXITCODE){throw 'unit and registry'}
    & $tv -m pytest -q --testence-headless tests/test_speed.py tests/test_save_and_verify.py tests/test_route_mocking.py tests/test_persistence.py tests/test_oracle_suggest.py tests/test_expect_request_and_auth_export.py --basetemp="$out/live" --tb=short *> "$out/live.log"
    if($LASTEXITCODE){throw 'live network and proof'}
    @'
import json,sys
from pathlib import Path
if not __debug__: raise RuntimeError("Assertions required")
for pattern,count in [('test_mocking_in_a_real*',3),('test_native_mocking_in_a_real*',11)]:
    f,=Path(sys.argv[1]).glob(pattern+'/*/runs/*/run.jsonl')
    rows=[(e['test'],e['by_op']['wait_for_response']) for e in map(json.loads,f.open('rb')) if e['kind']=='test.waits' and 'wait_for_response' in e['by_op']]
    assert len(rows)==count and sum('abort' in label for label,w in rows)==1
    for label,w in rows:
        key='failed' if 'abort' in label else 'ok'
        assert w['n']==1 and w['outcomes']=={key:{'n':1,'ms':w['ms']}}
    print(f.parent.name,count,round(sum(w['ms'] for label,w in rows),1))
'@ | & $tv -B - "$out/live" *> "$out/waits.log"
    if($LASTEXITCODE){throw 'wait attribution'}
    & $tv -B -u "$p/network_taps.py" *> "$out/taps.log"
    if($LASTEXITCODE){throw 'tap parity with S8-380'}
} finally {
    $lock.Dispose()
}
```

При первом расхождении сохранить шаг и ID из `$out/unit.log`,
`live.log`, `waits.log` или `taps.log`. Затем выполнить
[общую регрессию](../../../../CONTRIBUTING.md). Предыдущая
[полная серия](reader-schedule.md) имела ID `r-20261226-192432-415196`.
Для этих изменений ещё нет новых результатов pytest или браузера.
