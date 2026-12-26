# S8-381. Что стоит сбор заголовков Playwright

27 декабря 2026 года. Testence от `665b3092b3b57aa894a4f37074226d1fe8bbe927`,
Windows, CPython 3.13.11, Playwright 1.62.0. Существующие данные
[шести запусков](reader-clock.md) NextDish на `135437be`.
Изменения относятся только к Testence. Нового запуска браузера,
времени до и после или подтверждения регрессии пока нет.

## Сколько раз строится словарь

В локальной установке `playwright/sync_api/_generated.py` свойства
`Request.headers` и `Response.headers` получают результат из реализации
в `playwright/_impl/_network.py`. В ней `RawHeaders.headers()` создаёт
новый словарь, перебирая имена заголовков при каждом обращении.
Это локальная работа Python. Пропущенных сетевых запросов или команд
драйвера из этих чисел вывести нельзя.

В версии архивов `72b8e5f` и в базе S8-380 [наблюдатель](../../../../src/testence/engine/playwright_cdp.py)
читал заголовки каждого принятого запроса один раз, каждого связанного
ответа дважды. При выключенной записи тел эти данные дальше не нужны.
В каждом архиве 24 разных `proof_id` с `net.bodies=false`. По
[сводке](../../../../src/testence/oracle_suggest.py) видны 662 GET,
190 POST и 14 DELETE. GET объединены по шаблону пути, поэтому суммируем
`n` запросов, но на каждую группу учитываем только один известный ответ.
У 289 групп и всех 204 изменений есть статус. Это даёт как минимум
866 + 2 × 493 = 1 852 чтения за запуск.

В четырёх пакетах падений на запуск можно дополнительно посчитать
индивидуальные ответы в `network.jsonl`. Для каждой попытки берём
большее из двух чисел ответов, чтобы не учитывать одни события дважды.

| Окончание серии s8295-ch…-pairedcss | Запросы в net | Нижняя граница ответов | Минимум чтений headers |
|---|---:|---:|---:|
| y, z, ab, ad, каждый | 866 | 573 | 2 012 |
| aa, ac, каждый | 866 | 572 | 2 010 |

Итого минимум 12 068 построений словаря в шести запусках.
У двух контрольных журналов на 1 000 вариантов из S8-306 нет событий
`net`. Для оценки этой правки они непригодны. Ускорение полного набора
пользователя по этим данным неизвестно.

## Что меняется

* В обычном режиме оба обработчика обходятся без чтения заголовков
  и тел. Это не меняет обработку заголовков в маршрутах авторизации.
  Связь с исходным запросом читается из ответа один раз.
* При разрешённой записи ответ на успешный GET обходится без чтения
  заголовков ответа. Для ошибки или другого метода достаточно одного
  чтения. Допуск по типу, размеру и общему объёму остаётся.
  Статус публикуется после обработки тела. В [описании NetRecord](../../../../src/testence/engine/protocol.py)
  уточнены условия доступности идентификатора.
* В Playwright `post_data` декодирует байты в текст. При невалидном
  UTF-8 исключение раньше прерывало обработчик до помещения запроса
  в журнал. Теперь остаются метаданные, связь с ответом и счётчик
  `request_body_error` без содержимого исключения. Отказ политики
  учитывается отдельно. Это риск по коду, признаков такого дефекта
  в самих архивах не установлено.
* [19 новых случаев](../../../../tests/test_network_taps.py) включают
  отказ декодирования в обе стороны, ограничения объёма и числа записей,
  отмену, подмену, смену настройки между запросами и состояние записи
  прямо во время чтения ответа. Идентификаторы сценариев и проверок
  NextDish не менялись.

## Воспроизведение подсчёта и статические проверки

Из корня рабочей копии. В подсчёте используются только стандартная
библиотека и локальные синтетические материалы.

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
for root in roots:
    nets=[e for f in root.glob('run*.jsonl') for e in map(json.loads,f.open('rb')) if e.get('kind')=='net']
    packs={}
    for f in root.rglob('pack/network.jsonl'):
        proof=json.loads((f.parent/'pack.json').read_bytes())['proof_id']
        packs[proof]=sum(type(a.get('status')) is int for a in map(json.loads,f.open('rb')))
    statuses=lower=0
    traffic=collections.Counter()
    for e in nets:
        for a in e['reads']: traffic[a['method']]+=a['n']
        traffic.update(a['method'] for a in e['mutations'])
        n=sum(type(a.get('status')) is int for a in e['reads']+e['mutations'])
        statuses+=n
        lower+=max(n,packs.get(e['proof_id'],0))
    print(root.name,len(nets),len({e['proof_id'] for e in nets}),sum(e['bodies'] is False for e in nets),traffic,len(packs),statuses,lower,sum(traffic.values())+2*lower)
'@ | & $tv - $suite $z $p
$files=@('src/testence/engine/playwright_cdp.py','src/testence/engine/protocol.py','tests/test_network_taps.py',"$p/network_taps.py","src/testence/assurance.py","src/testence/evidence/writer.py")
& .venv/Scripts/ruff.exe check --no-cache @files
& .venv/Scripts/ruff.exe format --check --no-cache @files
& .venv/Scripts/ruff.exe format --check --no-cache src tests bench scripts examples
& .venv/Scripts/ruff.exe check --no-cache src tests bench scripts examples
$cache="$z/mypy381-$([guid]::NewGuid().ToString('N'))"
Write-Output $cache
& .venv/Scripts/mypy.exe --cache-dir $cache src scripts
git diff --check
```

Ruff прошёл для шести файлов и общего набора из 482 файлов.
Первый вызов `.venv/Scripts/mypy.exe --show-traceback src/testence/engine/playwright_cdp.py src/testence/engine/protocol.py`
после внутренней ошибки показал повреждение SQLite в стандартном кэше.
Его не удаляли. Отдельный каталог
`$z/mypy381-fc898120cdaf4547a9f8fc8e71d0fa15` выявил две ошибки
типов в S8-376 и S8-379. В [assurance.py](../../../../src/testence/assurance.py)
проверка типа и цели expected перенесена в ту же ветку, где проверяется
результат. Проверка таблицы сохраняет собственную защиту. В
[writer.py](../../../../src/testence/evidence/writer.py) явно указан
тип словаря со строками, списком и планом. Повтор с тем же отдельным
кэшем, `mypy 2.3.1`, прошёл по всем 151 файлу.

## Следующая последовательная проверка

[Парный опыт](network_taps.py) использует локальную страницу и один клик,
проверяет видимый результат, затем подаёт одни и те же четыре пары
объектов Chromium обработчикам базовой и новой версий. Подменённые
ответы явно отмечены. В модель 866 обменов входят успешные GET, POST
и DELETE в архивных пропорциях. Два дополнительных режима проверяют
разрешённую запись с успешными GET и отдельно все четыре обмена с 404.
Это измерение обработчиков, без времени отрисовки страницы. Две пары
для прогрева, 20 учитываемых с чередованием порядка. Требовать
равенства содержимого, счётчиков, статусов, методов и происхождения.
Сравнить медианы, p95 и число побед. Ускорение одного режима не
компенсирует пропуск данных ни в одном другом.

После разрешения интерактивного запуска, с переменными из первого блока.

```powershell
$out="$z/s381-$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    & $tv -m pytest -q tests/test_network_taps.py tests/test_network_signals.py tests/test_config.py tests/test_oracle_suggest.py tests/test_evidence_scale.py tests/test_ui_observations.py tests/test_release_corpus.py --basetemp="$out/unit" --tb=short *> "$out/unit.log"
    if($LASTEXITCODE){throw 'capture, UI and binding'}
    & $tv -B -u "$p/network_taps.py" *> "$out/pairs.log"
    if($LASTEXITCODE){throw 'browser pairs'}
    & $tv -m pytest -q --testence-headless tests/test_expect_request_and_auth_export.py tests/test_route_mocking.py tests/test_persistence.py tests/test_redaction.py tests/test_redaction_policy.py tests/test_ui_policy.py tests/test_pack.py --basetemp="$out/live" --tb=short *> "$out/live.log"
    if($LASTEXITCODE){throw 'live network and proof'}
} finally {
    $lock.Dispose()
}
```

Проверить по порядку `$out/unit.log`, `pairs.log`, `live.log`, затем
выполнить [общую регрессию](../../../../CONTRIBUTING.md) с отдельным
кэшем mypy. Последняя [полная серия](reader-schedule.md) до этих правок
имела ID `r-20261226-192432-415196`. Для S8-381 run ID пока отсутствует.
