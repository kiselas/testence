# ND-LAB-34 · Порядок элементов в диагностическом отпечатке

27 декабря 2026 года, `codex/nextdish-observation-lab`, база `6667f27`.
Windows 11 build 26300, CPython 3.13.11, Playwright 1.62.0. Один воркер,
синтетическая форма, локальные Chromium headless и HTTP 127.0.0.1.
Продолжение [ND-LAB-33](../ND-LAB-33/README.md). Параллельная S8-395
(`55fbab1`) проверяет привязки в журнале. Здесь измеряется получение
самого отпечатка после успешной проверки.

## Воспроизведённый дефект

У двух кнопок одинаковые класс и тестовый атрибут. На объект документа
или открытого теневого корня установлен собственный метод поиска,
возвращающий второй элемент. Первый остаётся на месте. Для обоих
элементов верны `matches` и проверка `testid`. В [snapshots.py](snapshots.py)
штатный прямой поиск дважды вернул `second`, хотя первый элемент нативного
локатора имел ID `first`. Изолированный поиск оба раза выбрал первый.
На двух разных документах при обычном поиске все 72 чтения совпали с
заранее заданными семью полями или ожидаемым отсутствием элемента.
Проверены замена, переход к следующему дубликату, два уровня открытых
теневых корней и удаление. В `red.log` каждому варианту из CSS,
простого и составного значения `data-testid` соответствуют два отказа
нового теста на базовой версии, в документе и в Shadow DOM.

В `PlaywrightCdpEngine._DIRECT_FINGERPRINT` поиск и обход хостов теперь
используют методы `window.Document.prototype` и
`window.DocumentFragment.prototype` с тем же корневым объектом. Сохраняются
порядок обхода, проверка принадлежности текущему документу и один вызов
`Page.evaluate` на прямую диагностику. Порядок строгого UI-ожидания и
свежего получения отпечатка не менялся. Отпечаток служит для диагностики.
Он не подтверждает сохранение и не заменяет проверку видимого результата.

Первая правка с неквалифицированными `Document` и `DocumentFragment`
не выдержала отдельный контроль, где страница объявила одноимённые
переменные. После успешного UI-утверждения `unit/saved` в s1 отпечаток
был пуст (`host.log`). После обращения через `window` переопределение
поиска хостов на документе больше не меняет порядок. В конце шага
и в `FingerprintStore` остаётся `current` с текстом `Saved`, второй
элемент `other` содержит `Pending`. Журнал в
`outputs/nd-lab34/final/test_shadow_host_order_in_stor0/r-20261227-002919-fb5fe3/run.jsonl`.
В `final.log` прошли 111 тестов за 12,75 с. В `again.log` повторён
контроль на исходном и исправленном скриптах.

**Граница исправления.** Защита действует для собственных методов
`querySelector` и `querySelectorAll` у экземпляра корня на пути прямой
диагностики. Код выполняется в контексте страницы. Изменённые прототипы,
глобальные конструкторы и произвольная подмена атрибутов в этот контроль
не входят. Правка не меняет правило первого совпадения у диагностического
снимка и не делает его тождественным выбору по тексту среди дубликатов.

## Стоимость изоляции

В `scan` сравнивались исходный прямой путь и уже имеющийся
`outcome_snapshot.fingerprint` для простого CSS. На втором пути выбор
через `is_simple_css` в процессе опыта направлен в проверенный
`is_scan_css`, последующий вызов `getAttribute` читает результат
изолированного селектора. В `direct` сравнивались два прямых скрипта.
Остальные настройки, сроки ожиданий и действия сохранены. По четыре
разогревочных блока, 20 пар и четыре намеренно дефектных сценария
в каждом запуске. За счёт обратного назначения вариантов получаем
по 40 измеренных пар на размер формы и способ сравнения.

[report.py](report.py) сопоставляет начало `_capture_stack_trace`
и вход в `Connection.dispatch` для каждого отпечатка шагов s4…s33.
Это часть пути получения отпечатка. Построение локатора, возврат из
обработчика, разбор результата приложением и запись журнала входят в
столбец шагов и полный цикл. Из времени драйвера отдельно выделено
объединение интервалов активности CDP. Наблюдатель стека и измеритель
транспорта одинаковы для обеих сторон. Накладные расходы от них остаются.

Медианы времени в мс. «Δ пары» — медиана попарных разностей. Проценты
рассчитаны по сумме без исключения выбросов.

| Форма | Показатель | Исходный | Изолированный | Δ пары | Быстрее из 40 | Δ суммы |
|---|---|---:|---:|---:|---:|---:|
| 2 | 30 отпечатков, измеренная часть | 79,13 | 98,98 | +17,62 | 1 | +23,57% |
| 2 | 30 шагов | 295,33 | 309,73 | +16,03 | 17 | −0,38% |
| 2 | Весь цикл | 553,83 | 571,91 | +17,87 | 15 | +1,38% |
| 100 | 30 отпечатков, измеренная часть | 79,39 | 131,00 | +51,26 | 0 | +67,98% |
| 100 | 30 шагов | 325,66 | 376,82 | +50,76 | 3 | +15,11% |
| 100 | Весь цикл | 877,45 | 939,26 | +62,95 | 17 | +4,19% |

В обоих путях медиана числа `checkcache` за 30 команд равна 210.
На большой форме время сбора стека 21,23 → 20,94 мс, транспорта
15,98 → 15,03 мс. Время драйвера вне CDP выросло с 6,98 до 14,09 мс,
активности CDP с 31,15 до 73,97 мс. Поэтому массовый переход на
изолированный поиск простого CSS отклонён.

## Исправленная прямая диагностика

Итоговый код и семь тестов в `1b46e41`. В таблице те же условия
и метрики, контроль и правка используют `evaluateExpression`.

| Форма | Показатель | Исходный | Исправленный | Δ пары | Быстрее из 40 | Δ суммы |
|---|---|---:|---:|---:|---:|---:|
| 2 | 30 отпечатков, измеренная часть | 81,08 | 80,32 | −0,34 | 21 | +11,00% |
| 2 | 30 шагов | 299,52 | 300,79 | +2,34 | 19 | −0,57% |
| 2 | Весь цикл | 531,91 | 540,07 | +2,74 | 17 | +5,78% |
| 100 | 30 отпечатков, измеренная часть | 77,66 | 80,56 | −0,39 | 22 | +5,88% |
| 100 | 30 шагов | 325,45 | 336,24 | −0,63 | 20 | +2,79% |
| 100 | Весь цикл | 887,00 | 855,74 | −12,76 | 20 | −1,71% |

[breakdown.py](breakdown.py) разделяет длительность полного цикла
по границам событий. На двух строках сумма выросла на 1333,71 мс.
Из них на переход пришлось +634,61 мс, на клик +370,98 мс,
на ожидание результата с его диагностикой +337,13 мс.
Переход выполняется до первого отпечатка данного цикла, клик использует
семантическую цель, для неё путь диагностики прежний. На 100 строках
сумма уменьшилась на 740,38 мс, разница на переходах −862,62 мс,
на результате −596,65 мс и на предпросмотрах +360,24 мс.
В разбивке измеряются только интервалы между записью начала шага и
началом записи конца, поэтому сумма по 30 шагам немного отличается
от измерения всей группы с записью доказательств.

На двух строках по одному долгому шагу предпросмотра на вариант.
В `direct2-0Wire` у исправленного варианта `ok-1-3-1`, s30,
команда 2183 заняла 4,82 мс, затем 2184 `evaluateExpression`
382,06 мс. В `direct2-1Wire` у исходного варианта `ok-1-8-1`, s33,
основное время заняли пять ожиданий 2888–2892, а отпечаток 2893
только 3,13 мс. Оба шага оставлены в расчёте. Это объясняет, почему
сумма длительности команд отпечатков могла вырасти, хотя вся группа
проверок оказалась близка по сумме. Эксперимент не доказывает
ускорения или отсутствия небольшой регрессии. Основание для правки —
воспроизводимая ошибка выбора узла при сохранённом числе команд.

## Проверка журнала и команд

В каждой из восьми серий `source` сравниваем по 4988 событий,
включая 1582 утверждения. Для каждой пары направлений сверяется
проекция [ND-LAB-32](../ND-LAB-32/summarize.py) с ID, порядком,
привязками к коду, операциями, целями после первой навигации,
ожидаемыми значениями, успешными наблюдениями, отпечатками и исходами.
Не сравниваем порт, временные метки и тексты исключений. В каждом
сценарии проверяется ввод, `unit/updated`, затем `unit/preview.0` …
`unit/preview.29` и все семь полей свежего отпечатка на каждом из
этих 30 шагов. Далее идут клик s34, видимый `unit/saved` s35 и
отдельный `unit/persisted` по GET без кэша. Сервер получает единственный
POST с проверкой всего тела. В каждой серии два `wrong-ui` завершаются
ожидаемым отказом s35 без GET и два `neighbor` с неверной записью
обнаруживаются после успешной проверки UI.

Сверяем методы в обеих трассах с ожидаемой схемой на каждый шаг.
Ветка определяется по назначению стороны до чтения журнала. У прямой
диагностики ожидаем `evaluateExpression`, у изолированной — `getAttribute`.
На s35 при ошибке UI ожидаем диагностическое чтение `getAttribute`.
Число опросов внутри одного ожидания не фиксируем. На копиях обеих
трасс меняем метод синхронно. Проверяем отказ при подмене ввода,
клика, последнего ожидания предпросмотра, чтения его отпечатка,
ожидания сохранения и смене способа чтения первого отпечатка.
Проверка методов не доказывает содержание команды. Сохранены
сверка фактических действий формы и независимые контроли журнала
из ND-LAB-22, 25, 26 и 30 (13, 5, 7 и 4 дефекта на серию).

## Воспроизведение

Игнорируемые данные лежат в `outputs/nd-lab34`. В каждой папке
`<режим><размер>-<направление>Wire` сохранены `source/run.jsonl`,
`cycles.jsonl`, `spans.json`, `python.json` и `driver.json`.
Для повторения нужен пустой каталог вывода. Первая версия
`snapshots.py` называлась `compare.py` и при импорте из анализатора
перекрыла одноимённый модуль ND-LAB-26 (`import.log`). Имя исправлено,
анализ выполнен на тех же файлах. Ruff I001 исправлен в порядке
импортов. Первая серия `scan` выполнялась до изменения движка,
на исходном прямом пути. Итоговый скрипт выбирает тот же исходный JS
из `base.js` для контроля. Текст, полученный при запуске на `6667f27`,
сверен с извлечением из Git ниже. Запуски с `--guards` охватывают сразу
исходный и исправленный варианты.

```powershell
$ErrorActionPreference='Stop'
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-27/ND-LAB-34'
$z="$PWD/outputs/nd-lab34"
New-Item -ItemType Directory -Path "$z/tmp" | Out-Null
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
function Invoke-SerialLab([scriptblock]$body) {
    $path='D:/Projects/testence-s873/outputs/s8155-20261221/serial-lab.lock'
    $until=(Get-Date).AddMinutes(100)
    while($true){
        try {
            $lock=[IO.File]::Open($path,'OpenOrCreate','ReadWrite','None')
            break
        } catch [IO.IOException] {
            if ((Get-Date) -ge $until) {throw}
            Start-Sleep -Seconds 4
        }
    }
    try { & $body } finally { $lock.Dispose() }
}
git show 6667f27:src/testence/engine/playwright_cdp.py | Set-Content -Encoding utf8NoBOM "$z/base.py"
@"
from pathlib import Path
src=Path('outputs/nd-lab34/base.py').read_text(encoding="utf-8")
def raw(name):
    return src.split(name+' = """',1)[1].split('"""',1)[0]
fn=raw('_FINGERPRINT_FN')
current=raw('_CURRENT_FINGERPRINT').replace('__FINGERPRINT__',fn)
direct=raw('_DIRECT_FINGERPRINT').replace('__FINGERPRINT__',current)
path=Path('outputs/nd-lab34/base.js')
if path.exists():
    assert path.read_text(encoding='utf-8') == direct
else:
    path.write_text(direct,encoding='utf-8')
"@ | uv run --no-sync python -B -
if($LASTEXITCODE){exit $LASTEXITCODE}
$original=$env:NO_PROXY
$env:NO_PROXY='127.0.0.1,localhost'
Invoke-SerialLab {
uv run --no-sync pytest -q tests/test_fingerprint_reuse.py tests/test_fingerprint_roles.py -p no:cacheprovider --basetemp="$z/final" --tb=short *> "$z/final.log"
Get-Content "$z/final.log" -Tail 10
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync python -B "$d/snapshots.py" "$z" --guards *> "$z/again.log"
Get-Content "$z/again.log" -Tail 10
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/snapshots.py" "$z" scan 2 0 *> "$z/scan2-0.log"
Get-Content "$z/scan2-0.log" -Tail 10
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync python -B "$d/snapshots.py" "$z" scan 100 1 *> "$z/scan100-1.log"
Get-Content "$z/scan100-1.log" -Tail 10
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync python -B "$d/snapshots.py" "$z" scan 100 0 *> "$z/scan100-0.log"
Get-Content "$z/scan100-0.log" -Tail 10
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync python -B "$d/snapshots.py" "$z" scan 2 1 *> "$z/scan2-1.log"
Get-Content "$z/scan2-1.log" -Tail 10
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync python -B "$d/report.py" "$z" scan *> "$z/scan.log"
Get-Content "$z/scan.log" -Tail 10
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/snapshots.py" "$z" direct 2 0 *> "$z/direct2-0.log"
Get-Content "$z/direct2-0.log" -Tail 10
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync python -B "$d/snapshots.py" "$z" direct 100 1 *> "$z/direct100-1.log"
Get-Content "$z/direct100-1.log" -Tail 10
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync python -B "$d/snapshots.py" "$z" direct 100 0 *> "$z/direct100-0.log"
Get-Content "$z/direct100-0.log" -Tail 10
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync python -B "$d/snapshots.py" "$z" direct 2 1 *> "$z/direct2-1.log"
Get-Content "$z/direct2-1.log" -Tail 10
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync python -B "$d/report.py" "$z" direct *> "$z/direct.log"
Get-Content "$z/direct.log" -Tail 10
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync python -B "$d/breakdown.py" "$z" *> "$z/breakdown.log"
Get-Content "$z/breakdown.log" -Tail 10
if($LASTEXITCODE){exit $LASTEXITCODE}
}
$env:NO_PROXY=$original
Invoke-SerialLab {
$dirs='src','tests','bench','scripts','examples','docs/audits/2026-12-27/ND-LAB-34'
uv run --no-sync ruff format --check @dirs
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync ruff check @dirs
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync mypy src scripts
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/full" --tb=short --durations=12 *> "$z/full.log"
$r=$LASTEXITCODE
Get-Content "$z/full.log" -Tail 18
uv run --no-sync pytest examples -q --testence-headless -p no:cacheprovider --basetemp="$z/examples" --tb=short *> "$z/examples.log"
Get-Content "$z/examples.log" -Tail 6
if ($r -or $LASTEXITCODE){exit 1}
}
```

Дополнительная сверка длинных шагов в короткой серии

```powershell
@"
from pathlib import Path
import json
for reverse in (0,1):
    path=Path(f"outputs/nd-lab34/direct2-{reverse}Wire")
    py=json.loads((path/"python.json").read_text())
    for a,b in zip(py["steps"][::2],py["steps"][1::2],strict=True):
        if a[0].startswith("ok-") and "--1-" not in a[0] and 4<=int(a[1][1:])<=33 and b[3]-a[4]>300:
            print(path.name,a[0],a[1],int(a[0][-1])^reverse,[(k,m,round(t-s,2)) for k,m,s,f,t in py["calls"] if a[4]<=s<t<=b[3]])
"@ | uv run --no-sync python -B -
```

## Регрессия

На `1b46e41` с локальными скриптами этого аудита Ruff проверил
439 файлов, mypy — 141. Полный pytest в свежем процессе
`runs/r-20261227-003325-30c2db/run.jsonl`, `full.log`, 1654,10 с.
3104 прошли, четыре прежних пропуска. Прежнее предупреждение
`pytest_plugin.py:768` в синтетическом тесте защиты параметра в ID.
Примеры `runs/r-20261227-010101-85a0f8/run.jsonl`, `examples.log`,
пять прошли, один прежний пропуск, 11,61 с. Для обоих процессов
оставлены исходные настройки прокси окружения.

С предыдущей полной проверкой совпали все 3101 пары ID и исхода
с учётом переименования файла тестов слотов в ND-LAB-32. Добавились
ровно семь новых успешных тестов в `tests/test_fingerprint_reuse.py`.
Все шесть результатов примеров совпали. Команды для исходных отказов
выполнялись на промежуточных состояниях с новыми тестами, перед
изменением `_DIRECT_FINGERPRINT` и перед добавлением `window.`
соответственно. На итоговой версии все случаи входят в `final.log`.

```powershell
# Только на исходном состоянии с шестью новыми тестами
Invoke-SerialLab {
uv run --no-sync pytest -q tests/test_fingerprint_reuse.py -k page_lookup_overrides -p no:cacheprovider --basetemp="$z/red" --tb=short *> "$z/red.log"
Get-Content "$z/red.log" -Tail 10
if($LASTEXITCODE -ne 1){exit 2}
}
# Только на промежуточном состоянии с седьмым тестом
Invoke-SerialLab {
uv run --no-sync pytest -q tests/test_fingerprint_reuse.py -k shadow_host_order_in_stored -p no:cacheprovider --basetemp="$z/host" --tb=short *> "$z/host.log"
Get-Content "$z/host.log" -Tail 10
}
```

Сверка завершённых запусков

```powershell
@"
from collections import Counter
import json
from pathlib import Path
def outcomes(run):
    with (Path("runs")/run/"run.jsonl").open(encoding="utf-8") as file:
        return Counter((e["test"].replace("tests/test_rendered_fragments.py::","tests/test_rendered_slots.py::"),e["status"]) for line in file if (e:=json.loads(line))["kind"]=="test.end")
for a,b,n in [("r-20261226-233543-ce3061","r-20261227-003325-30c2db",7),("r-20261227-000328-bb8ed8","r-20261227-010101-85a0f8",0)]:
    old,new=map(outcomes,(a,b))
    print(a,b,old.total(),new.total(),"missing",(old-new).total(),"added",(new-old).total())
    assert not old-new and (new-old).total()==n
    print("unchanged skips",sum(num for (test,status),num in new.items() if status=="skipped"))
    for test,status in (new-old).elements():
        print(test,status)
        assert test.startswith("tests/test_fingerprint_reuse.py::test_") and status=="passed"
    if n:
        names=Counter(test.split("::")[-1].split("[")[0] for test,_ in (new-old).elements())
        assert names=={"test_direct_snapshot_does_not_follow_page_lookup_overrides":6,"test_shadow_host_order_in_stored_ui_evidence":1}
"@ | uv run --no-sync python -B -
```

## Следующая гипотеза

В соседней S8-397 (`340c69b`) меняется поиск маркеров строк через
`outcome_snapshot`. Для простых ID здесь остаётся более узкий
эксперимент. На документе в стандартном режиме сравнить
`getElementById` с прямым `querySelector` на одном корне. Проверить
точное совпадение регистра, дубликаты, отсутствие, вложенные хосты,
переходы и переопределение поиска на экземпляре. Отдельно проверить
режим совместимости, где совпадения CSS по регистру могут отличаться.
Не менять выбор локатора при неоднозначной цели, сохранять прежнюю
проверку `matches` и независимое чтение каждого отпечатка. Если
выигрыш ниже разброса A/A или отличается первое совпадение, не
добавлять в движок специальный путь. Контроль перед опытом с теми же
переменными, каталогом и функцией блокировки

```powershell
Invoke-SerialLab {
    uv run --no-sync python -B "$d/snapshots.py" "$z" --guards
    if($LASTEXITCODE){exit $LASTEXITCODE}
    uv run --no-sync python -B "$d/report.py" "$z" direct
}
```
