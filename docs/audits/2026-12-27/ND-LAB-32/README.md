# ND-LAB-32 · Текст в слотах Shadow DOM и повторные чтения стилей

27 декабря 2026 года, `codex/nextdish-observation-lab`. База `7f9ab7a`,
Windows 11 build 26300, CPython 3.13.11, Playwright 1.62.0, один воркер,
синтетические документы и loopback. Следующий опыт после
[ND-LAB-31](../ND-LAB-31/README.md). Параллельная S8-387 на `7c2b547`
сверяет строку с DELETE. Здесь исследуется другой риск — когда
содержание разметки ошибочно засчитывается как видимый результат.

## Дефекты и решение

1. У видимого `#state` прямой текст `Saved` выводится через
   `<slot style="visibility:hidden">`. `innerText` пуст, но ширина
   диапазона 39,109375 px. Исходный селектор проверял видимость хоста
   и принимал скрытый текст как точное совпадение и подстроку.
   Для прямого текстового узла сначала проверяем видимость фактического
   слота, а у прямого потомка ShadowRoot учитываем хост.
2. У хоста три фрагмента `Sa`, `ve`, `d`. Только средний попадает в
   именованный слот после слота по умолчанию. На одной строке слева
   направо получается `Sadve`. Исходный селектор подтверждал `Saved`.
   И `textContent`, и `innerText` в этом Chromium возвращают `Saved`.
   Первая версия проверки порядка опиралась на `innerText` и сама
   ошиблась (`redb.log`). Регрессионный тест независимо проверяет
   последовательность видимых фрагментов по координатам диапазонов.
   В `redc.log` исходная версия приняла обе ложные надписи на строках
   32 и 90. Селектор теперь обходит открытое теневое дерево, в каждом
   слоте читает назначенные узлы, при их отсутствии — запасные.
   Проверяется порядок слотов. Произвольные перестановки CSS и
   визуальные перекрытия здесь не распознаются.

`tests/test_rendered_fragments.py` проверяет точный и частичный поиск,
режим уникальной цели, привязку `unit/saved` к неуспешной UI-проверке,
изменение видимости без замены локатора, прозрачную ветку с несколькими
фрагментами, смену документа и дубликат. Фильтр Playwright остаётся
перед проверкой отрисовки. Неоднозначные совпадения сохраняются.

### Известное ограничение

Если у слота с назначенными узлами есть неиспользуемый текст `Pending`,
фильтр `has_text` на хосте ищет по строке `SavedPending`. На `Saved`
фильтр находит ноль целей, отдельный селектор отрисовки одну.
На `SavedPending` наоборот. Исходный положительный контроль для
`Saved` на таком хосте завершился ошибкой (`focus.log`, 124 прошли,
один отказ). В [fallback.py](fallback.py) сохранена эта проверка без
изменения ожидаемого значения. Она пока завершается с кодом 1.
В регрессии отдельно проверяется отказ для невидимого сочетания
`SavedPending`, действительное совпадение `Saved` в изолированном
селекторе и полный положительный путь после удаления запасного текста.
Отмена предварительного отбора нарушила бы контракт поиска по коллекции.
Ограничение отражено в обеих версиях справочника. Для хоста, на котором
визуальная последовательность отличается от данных фильтра, также
возможен отказ на фактически видимом значении.


## Что и как измеряли

В `painted` для видимости и прозрачности одного элемента достаточно
одного `getComputedStyle`. При нескольких фрагментах записываем
в локальный `Set` только уже проверенные элементы с ненулевой
прозрачностью. Проход к предкам продолжается даже через знакомый узел,
поскольку выше него может находиться полностью прозрачный контейнер.
В каждом вызове `query` множество создаётся заново и только для группы
фрагментов. Видимость и геометрия продолжают проверяться у каждого
значимого фрагмента. Между попытками не переносится состояние.

Исходный контроль `tasksSingleWire` без изменений продукта, 40 измеряемых
циклов на двух группах. Медиана 550,17 мс, p95 954,22 мс. Это отдельный
контроль ND-LAB-31 с измерением таймеров. С вариантом после правки он
напрямую не сравнивается.

[compare.py](compare.py) сначала считает вызовы получения стиля в
синтетическом документе. Отдельно измеряет те же функции без счётчика
внутри Chromium, 40 пар по 60 точных чтений после четырёх разогревочных
пар. Время в мс. В каждой строке один внешний div и по одному b на
фрагмент, глубина задаёт число общих span.

| Глубина | Фрагментов | Чтения стиля до → после | Медиана до → после | p95 до → после |
|---:|---:|---:|---:|---:|
| 0 | 1 | 5 → 4 | 0,60 → 0,60 | 0,82 → 1,11 |
| 10 | 12 | 180 → 25 | 13,30 → 7,15 | 18,14 → 9,34 |
| 10 | 50 | 750 → 63 | 45,55 → 22,65 | 64,47 → 30,50 |

Для полного цикла сохраняется форма ND-LAB-22. Обычная версия меняет
один текстовый узел, сложная размещает каждый символ той же надписи
в отдельном b под десятью span. В каждой из восьми серий два селектора
зарегистрированы в одном изолированном мире Playwright. В лабораторном
адаптере последний разряд локального адреса задаёт вариант по существующему
расписанию. Тот же разряд и обратное назначение селекторов во второй
серии позволяют сравнить одинаковые случаи. В продукте адаптера нет.
Ниже приведены по 40 пар для каждой формы. Время от входа в сценарий
до окончания GET включает переход, ввод, 30 чтений с отпечатками,
клик, подтверждение и привязки утверждений. `observed` выделяет
только 30 возвратов `expect_text` в движке. `checks` включает также
диагностику и запись этих шагов. Вложенные интервалы не суммируются.

В каждой паре значений слева база, справа новый селектор. Медианы
в мс, p95 с включёнными концами. Последний столбец сравнивает суммы
всех циклов без отбрасывания пауз.

| Группы, текст | Движок p50 | 30 шагов p50 | Цикл p50 | Цикл p95 | Сумма циклов |
|---|---:|---:|---:|---:|---:|
| 2, обычный | 144,08 → 151,34 | 285,77 → 293,30 | 526,50 → 534,47 | 922,76 → 961,01 | −0,46% |
| 2, вложенный | 169,69 → 171,35 | 317,52 → 314,79 | 580,39 → 573,56 | 1000,54 → 1020,76 | −2,60% |
| 100, обычный | 179,40 → 183,56 | 318,87 → 331,09 | 921,06 → 853,14 | 1812,40 → 1714,03 | −2,62% |
| 100, вложенный | 202,76 → 195,72 | 343,53 → 339,69 | 928,56 → 904,06 | 1706,61 → 1704,76 | +1,02% |

На 100 группах с вложениями время работы движка сократилось в обеих
сериях. Суммарно 8398,94 → 8050,25 мс (−4,15%), выигрыш в 24 из 40
пар. Медиана парных разностей −10,61 мс за 30 обращений. Если включить
отпечатки и запись, разность −11,95 мс. По полному циклу в этой группе
20 побед из 40 и парная разность +6,64 мс. Медиана парных разностей
может расходиться с разностью медиан. Время подготовки страницы,
транспорта, ожидания POST и задержки Chromium входят в итог. Скорость
полного цикла по этим четырём группам меняется неодинаково.

### Повтор для короткой формы

Из-за роста медианы отдельных чтений выполнено ещё 40 пар обычного
текста с двумя группами. По всем 80 парам медиана суммы обращений
к движку 145,42 → 150,76 мс, p95 166,99 → 187,15 мс, сумма +10,43%.
Медиана парных разностей +3,53 мс. Это возможная регрессия в чтениях.
Для целого цикла 542,58 → 541,03 мс, p95 878,97 → 969,65 мс,
сумма +1,16%, медиана парных разностей −1,88 мс, 41 победа из 80.

Проверен отдельный путь для одного прямого текстового узла при точном
сравнении (`direct`). В [solo.py](solo.py) медианы 250 синхронных
проверок составили 2,40 мс у базы, 2,20 мс у принятой версии и 1,90 мс
у варианта с отдельным путём. Для документа с 1000 соседними блоками
соответственно 1,65, 1,50 и 1,30 мс. В 40 реальных парах дополнительная
ветвь дала +2,78% к сумме времени движка и +1,95% к полному циклу
относительно базы, выиграла 17 циклов. Ветвь убрана.

Контроль A/A с двумя экземплярами принятого селектора, 40 пар,
даёт +7,97% к сумме времени движка и −3,25% к сумме циклов при
неизменном коде. Медианы парных разностей −0,80 и +2,32 мс.
Это одна проверка разброса, без оценки статистической значимости.
Выгода сокращения обращений к стилям воспроизводится в изолированных
сложных проверках. Устойчивого общего ускорения по полным циклам нет.
Изменение принято ради двух исправлений ложного успеха и измеримого
снижения работы селектора во вложенной разметке. Эффект на коротких
страницах требует отдельного измерения с разделением времени команд.

## Доказательства

14 серий сравнения по 48 циклов. В каждой четыре разогрева, 20 пар
и по два намеренных дефекта каждого вида. `wrong-ui` останавливается
на `s35` с провалом `unit/saved`, ошибочная запись в соседнее поле
проваливает `unit/persisted`. Сохранены `unit/updated`, все
`unit/preview.0` … `unit/preview.29`, доверенные ввод, клик `s34`
и отправка. Ровно один POST всех полей. После подтверждения ровно
один GET с `no-cache`. Проверены 4988 событий и 1582 привязки на журнал,
13 исходных подмен и семь типизированных подмен, включая подстановку
API вместо UI. В [summarize.py](summarize.py) сверены обе версии для
одних и тех же ID. Проверены порядок, привязки, фактические данные
успешных утверждений, производители, методы, статусы и отпечатки.
Исключены динамические тайминги, адрес с переменным портом в `s1`
и текст исключений. Дополнительно отвергнуты четыре изменения последнего
preview в каждом журнале.

Последние сравнения `aa/save-2-0-0`. Внутренний ID `source` в каждом
каталоге `save-<группы>-<вложенность>-<обратный порядок>`. В нём
`source/run.jsonl` и `cycles.jsonl`. Сводки `combined.log`, `repeat.log`,
`direct.log`, `aa.log` и `solo.log`. Необработанные данные остаются
в игнорируемом `outputs/nd-lab32`.

## Воспроизведение

Корень ветки с изменением `6a3a284` и скриптами этого аудита. Нужен
свежий каталог вывода. При повторе в той же копии изменить путь
`outputs/nd-lab32` во всех командах. Браузерные серии запускаются
последовательно с блокировкой. Код сравнительного адаптера и перепривязка
варианта существуют только в измерении.

```powershell
$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[Text.UTF8Encoding]::new()
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$env:NO_PROXY='127.0.0.1,localhost'
$d='docs/audits/2026-12-27/ND-LAB-32'
$z="$PWD/outputs/nd-lab32"
New-Item -ItemType Directory -Path "$z/tmp" | Out-Null
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
git show 7f9ab7a:src/testence/engine/rendered_text.py | Set-Content -Encoding utf8NoBOM "$z/base.py"
Copy-Item -LiteralPath 'src/testence/engine/rendered_text.py' -Destination "$z/v1.py"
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
```

Первоначальный контроль `tasksSingleWire` выполнялся на `7f9ab7a` до
изменения кода и до добавления новых тестов. Для воспроизведения
на исходной ревизии в отдельной копии

```powershell
Invoke-SerialLab {
$prior='docs/audits/2026-12-27/ND-LAB-31'
uv run --no-sync python -B "$prior/slices.py" "$z" tasksSingleWire 2 plain free free *> "$z/single.log"
if($LASTEXITCODE){Get-Content "$z/single.log" -Tail 10;exit $LASTEXITCODE}
uv run --no-sync python -B "$prior/timing.py" "$z/tasksSingleWire" *> "$z/timing.log"
if($LASTEXITCODE){Get-Content "$z/timing.log" -Tail 10;exit $LASTEXITCODE}
uv run --no-sync python -B "docs/audits/2026-12-27/ND-LAB-30/report_times.py" "$z/tasksSingleWire" *> "$z/check.log"
if($LASTEXITCODE){exit $LASTEXITCODE}
}
```

Команды сверки на изменённой версии. В `focusb.log` прошли 125 тестов
до добавления проверки записи `unit/saved` и отдельного отрицательного
случая для соседнего фрагмента. В `added.log` с этими дополнениями
прошли все 17 тестов за 11,23 с. Для исходных отказов использовался
тот же вызов pytest с файлом `tests/test_rendered_fragments.py` и новыми
каталогами `red`, `redb` и `redc`. `fallback.py` запускается отдельно,
ожидается описанный выше отказ.

```powershell
Invoke-SerialLab {
uv run --no-sync pytest -q tests/test_rendered_fragments.py tests/test_collection_text.py tests/test_unique_text.py tests/test_text_wait_budget.py -p no:cacheprovider --basetemp="$z/focusb" --tb=short *> "$z/focusb.log"
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/compare.py" "$z" probe *> "$z/probe.log"
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync python -B "$d/compare.py" "$z" 2 1 0 *> "$z/save-2-1-0.log"
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync python -B "$d/compare.py" "$z" 2 0 1 *> "$z/save-2-0-1.log"
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync python -B "$d/compare.py" "$z" 100 1 1 *> "$z/save-100-1-1.log"
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync python -B "$d/compare.py" "$z" 100 0 0 *> "$z/save-100-0-0.log"
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
$dirs='src','tests','bench','scripts','examples','docs/audits/2026-12-27/ND-LAB-32'
uv run --no-sync ruff format --check @dirs
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync ruff check @dirs
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync mypy src scripts
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync pytest -q tests/test_rendered_fragments.py tests/test_documentation.py -p no:cacheprovider --basetemp="$z/added" --tb=short *> "$z/added.log"
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync python -B "$d/compare.py" "$z" 100 0 1 *> "$z/save-100-0-1.log"
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync python -B "$d/compare.py" "$z" 100 1 0 *> "$z/save-100-1-0.log"
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync python -B "$d/compare.py" "$z" 2 0 0 *> "$z/save-2-0-0.log"
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync python -B "$d/compare.py" "$z" 2 1 1 *> "$z/save-2-1-1.log"
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync python -B "$d/summarize.py" "$z" *> "$z/combined.log"
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
$rep="$z/repeat"
New-Item -ItemType Directory -Path "$rep" | Out-Null
Copy-Item -LiteralPath "$z/base.py" -Destination "$rep/base.py"
uv run --no-sync python -B "$d/compare.py" "$rep" 2 0 0 *> "$rep/save-2-0-0.log"
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync python -B "$d/compare.py" "$rep" 2 0 1 *> "$rep/save-2-0-1.log"
if($LASTEXITCODE){exit $LASTEXITCODE}
@"
from pathlib import Path
import sys
sys.path.insert(0,"docs/audits/2026-12-27/ND-LAB-32")
from summarize import compare, read,stats
from statistics import median
root=Path("outputs/nd-lab32")
compare(root/"repeat",2,0)
groups=[read(p/f"save-2-0-{r}",2,r) for p in (root,root/"repeat") for r in (0,1)]
assert all(proof==groups[0][0] for proof,_ in groups)
for field in ("observed","checks","cycle"):
    x,y=[[r[field] for _,cases in groups for r in cases if r["variant"]==v] for v in (0,1)]
    diff=[q-p for p,q in zip(x,y,strict=True)]
    print("summary",field,stats(x),stats(y),"paired",round(median(diff),2),"wins",sum(d<0 for d in diff),"total %",round(100*(sum(y)/sum(x)-1),2))
"@ | uv run --no-sync python -B - *> "$z/repeat.log"
if($LASTEXITCODE){exit $LASTEXITCODE}
}
```

Для повторения снятого варианта ниже создаётся копия в каталоге
артефактов и подменяется селектор только в процессе измерения.
При первом опыте использовались те же тела функций и временная
правка, после которой восстановлен файл `v1.py`.

```powershell
Invoke-SerialLab {
@"
from pathlib import Path
p=Path("outputs/nd-lab32/v1.py")
s=p.read_text(encoding="utf-8")
s=s.replace("        const fragments = [];\n        const needle", """        // A single text child is already the complete exact candidate.
        // Leave replacement content and distributed children to collect().
        const child = root.firstChild;
        if (token[0] === 'x' && child && child === root.lastChild &&
                child.nodeType === Node.TEXT_NODE && !root.shadowRoot &&
                !['SLOT','STYLE','SCRIPT','NOSCRIPT','INPUT'].includes(root.nodeName)) {
            const text = child.data.trim();
            const actual = text && painted(child) ? text : '';
            return actual === expected.trim() ? root : null;
        }
        const fragments = [];
        const needle""")
p.with_name("direct.py").write_text(s,encoding="utf-8",newline="\n")
"@ | uv run --no-sync python -B -
$rep="$z/direct"
New-Item -ItemType Directory -Path "$rep" | Out-Null
Copy-Item -LiteralPath "$z/base.py" -Destination "$rep/base.py"
@"
import sys,runpy
from pathlib import Path
from unittest.mock import patch
from testence.engine import playwright_cdp
sys.path.insert(0,"docs/audits/2026-12-27/ND-LAB-32")
compare=runpy.run_path(sys.path[0]+"/compare.py")
root=Path("outputs/nd-lab32").resolve()
with patch.object(playwright_cdp,"SELECTOR",runpy.run_path(str(root/"direct.py"))["SELECTOR"]):
    compare['probe'](root/"direct")
    for reverse in (1,0):
        compare['measure'](root/"direct",2,0,reverse)
"@ | uv run --no-sync python -B -
uv run --no-sync python -B "$d/solo.py" "$z" *> "$z/solo.log"
if($LASTEXITCODE){exit $LASTEXITCODE}
@"
from pathlib import Path
import sys
sys.path.insert(0,"docs/audits/2026-12-27/ND-LAB-32")
from summarize import compare
compare(Path("outputs/nd-lab32/direct"),2,0)
"@ | uv run --no-sync python -B - *> "$z/direct.log"
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
$rep="$z/aa"
New-Item -ItemType Directory -Path "$rep" | Out-Null
Copy-Item -LiteralPath "src/testence/engine/rendered_text.py" -Destination "$rep/base.py"
uv run --no-sync python -B "$d/compare.py" "$rep" 2 0 1 *> "$rep/save-2-0-1.log"
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync python -B "$d/compare.py" "$rep" 2 0 0 *> "$rep/save-2-0-0.log"
if($LASTEXITCODE){exit $LASTEXITCODE}
@"
from pathlib import Path
import sys
sys.path.insert(0,"docs/audits/2026-12-27/ND-LAB-32")
from summarize import compare
compare(Path("outputs/nd-lab32/aa"),2,0)
"@ | uv run --no-sync python -B - *> "$z/aa.log"
if($LASTEXITCODE){exit $LASTEXITCODE}
}
```

Отдельное воспроизведение ограничения нативного фильтра

```powershell
Invoke-SerialLab {
    uv run --no-sync python -B "$d/fallback.py" *> "$z/fallback.log"
}
```

Полная проверка в свежих процессах с исходной настройкой прокси
из окружения. Для неё отдельная оболочка без локальной подмены `NO_PROXY`,
тот же `TESTENCE_DEBUG_PORT=0`, каталоги и функция блокировки.

```powershell
Invoke-SerialLab {
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/full" --tb=short --durations=12 *> "$z/full.log"
$r=$LASTEXITCODE
uv run --no-sync pytest examples -q --testence-headless -p no:cacheprovider --basetemp="$z/examples" --tb=short *> "$z/examples.log"
if ($r -or $LASTEXITCODE){exit 1}
}
```

## Регрессия и пересечение с S8-391

Полный запуск на `6a3a284`, `runs/r-20261226-233543-ce3061/run.jsonl`
и `full.log`. 3097 прошли, четыре прежних пропуска, 1663,81 с.
Прежнее предупреждение `pytest_plugin.py:768` о параметре в ID в
синтетическом тесте защиты секретов. Примеры
`runs/r-20261227-000328-bb8ed8/run.jsonl` и `examples.log`,
пять прошли, один прежний пропуск, 11,45 с. Проверены мультимножества
ID и статусов относительно ND-LAB-29. Все прежние результаты
сохранены, в полном запуске ровно три новых успешных теста.

Пока шёл прогон, в `codex/outcome-scopes` появились `cf718fb` и
`cd55491`. Там тоже добавлен файл `tests/test_rendered_fragments.py`.
После полного прогона только наши три новых теста переименованы вместе
с файлом в [test_rendered_slots.py](../../../../tests/test_rendered_slots.py).
Тела не менялись. В командах до этого раздела для повторения на итоговом
состоянии использовать новое имя. После переименования собрано 3101
тестов, 17 тестов слотов и документации прошли за 11,79 с. Сначала
прямое сравнение списка pytest с журналом дало расхождение на
синтетических параметрах. Журнал маскирует ID. После применения того же
`sanitize_text` к списку и учёта переименования нет потерь или добавлений.
Повторный полный прогон после переименования не проводился. Ruff проверил
формат 441 файла и правила, mypy прошёл по 141 файлу.

В [slot_check.py](slot_check.py) отдельно проверено взаимодействие двух
версий селектора. Ветка соседа не менялась. В нашем движке с телом
соседнего селектора из `d3cafd2` два наших теста прошли, но перестановка
слотов дала ложный успех (`original.log`, строка 106).
В памяти к соседнему селектору добавлен только обход распределённых
потомков. Элемент SLOT также исключён из соседней оптимизации одного
дочернего узла, поскольку у слота этот узел может быть запасным.
На таком варианте 102 теста прошли за 30,33 с, включая 99 из S8-391.
Это проверка совместимости в нашем движке. Ветки не объединялись.
Для интеграции важно сохранить соседнюю проверку скрытых пробелов и
переноса, не заменять весь файл одной из версий. В этой ветке отдельное
подтверждение видимости пробельных разделителей из S8-391 отсутствует.

```powershell
git show d3cafd2:src/testence/engine/rendered_text.py | Set-Content -Encoding utf8NoBOM "outputs/nd-lab32/neighbor.py"
git show d3cafd2:tests/test_rendered_fragments.py | Set-Content -Encoding utf8NoBOM "outputs/nd-lab32/test_neighbor.py"
Invoke-SerialLab {
uv run --no-sync python -B "$d/slot_check.py" "$z" original *> "$z/original.log"
Get-Content "$z/original.log" -Tail 10
uv run --no-sync python -B "$d/slot_check.py" "$z" composed *> "$z/composed.log"
Get-Content "$z/composed.log" -Tail 10
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
$dirs='src','tests','bench','scripts','examples','docs/audits/2026-12-27/ND-LAB-32'
uv run --no-sync ruff format --check @dirs
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync ruff check @dirs
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync mypy src scripts
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync pytest -q --collect-only -p no:cacheprovider --basetemp="$z/collection" *> "$z/collection.log"
Get-Content "$z/collection.log" -Tail 6
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync pytest -q tests/test_rendered_slots.py tests/test_documentation.py -p no:cacheprovider --basetemp="$z/slots" --tb=short *> "$z/slots.log"
Get-Content "$z/slots.log" -Tail 12
if($LASTEXITCODE){exit $LASTEXITCODE}
}
@"
from collections import Counter
import json
from pathlib import Path
def outcomes(run):
    with (Path("runs")/run/"run.jsonl").open(encoding="utf-8") as file:
        return Counter((e["test"], e["status"]) for line in file if (e:=json.loads(line))["kind"]=="test.end")
for a,b,n in [("r-20261226-222249-ee631d","r-20261226-233543-ce3061",3),("r-20261226-225025-319bc7","r-20261227-000328-bb8ed8",0)]:
    old,new=map(outcomes,(a,b))
    print(a,b,old.total(),new.total(),Counter((case.split("::")[0],status) for case,status in (new-old).elements()))
    assert not old-new and (new-old).total()==n
    print("skips", [test for test,status in new if status=="skipped"])
    for case,status in (new-old).elements():
        assert case.startswith("tests/test_rendered_fragments.py::") and status=="passed"

before=outcomes("r-20261226-233543-ce3061")
ids=Counter(case.replace("tests/test_rendered_fragments.py::","tests/test_rendered_slots.py::") for case,status in before.elements())
from testence.evidence.sanitize import sanitize_text
now=Counter(sanitize_text(line,limit=500) for line in Path('outputs/nd-lab32/collection.log').read_text(encoding="utf-8").splitlines() if line.startswith("tests/") and "::" in line)
print("collected",now.total(),"missing",(ids-now).total(),"new",(now-ids).total())
assert ids==now
"@ | uv run --no-sync python -
```

## Следующая гипотеза

Отделить замедление на обычной короткой строке от различия в нагрузке
процессов. На одном готовом документе попарно сравнить возвраты
`waitForSelector`, перекрытия CDP, транспорт Python ↔ Node и время вне
команд. Сохранить фиксированную группу из 30 готовых целей и отдельные
результаты для смены документа и текста. Не отбирать шаги по числу
команд после эксперимента. Это дополняет соседнюю S8-392, в которой
меняются окна опроса после действий. Сравнить A/A и A/B с обратным
порядком, проверить пропуск, подмену API и ложный результат на слоте.
Первая контрольная серия с функцией блокировки и `$d` выше

```powershell
$z="$PWD/outputs/nd-lab33"
New-Item -ItemType Directory -Path "$z/tmp" | Out-Null
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
git show 7f9ab7a:src/testence/engine/rendered_text.py | Set-Content -Encoding utf8NoBOM "$z/base.py"
Invoke-SerialLab {
    uv run --no-sync python -B "$d/compare.py" "$z" 2 0 0 *> "$z/control.log"
}
```
