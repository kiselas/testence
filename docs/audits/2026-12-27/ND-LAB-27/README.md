# ND-LAB-27 · Стоимость построения локатора и ожидания текста

27 декабря 2026 года, `codex/nextdish-observation-lab`, база `7ae70c5`.
Windows 11 build 26300, CPython 3.13.11, Playwright 1.62.0, один воркер,
Chromium headless. Продолжение [ND-LAB-26](../ND-LAB-26/README.md).
Проверка типов в соседней ветке `codex/outcome-scopes` на `85e8dd5`
остаётся отдельной задачей. Здесь измерен путь чтения видимого текста.

**Решение — оставить сборку через Playwright.** Измерено сокращение
времени `text_collection` во всех 80 парах. Выигрыш в среднем
0,238 и 0,227 мс на 30 проверок на двух и ста группах. Это около
0,06% и 0,02% от средних полных циклов соответственно. Выигрыш
по сумме времени полных циклов не подтверждён. Дублирование формата
внутреннего селектора в движке и потеря точки контроля `or_`
при таком результате не оправданы. Изменения только в этом аудите.

## Что сравнивалось

[assembly.py](assembly.py) меняет один вызов на время сценария.
Штатный путь строит три части через `locator` и два объединения
`or_`. Вариант `direct` формирует ту же строку с помощью `json.dumps`
и создаёт один локатор. Только Playwright 1.62.0, настоящие `Page`
и `Locator` в одном главном фрейме, прямой CSS без `nth`, `within`
и управляющего перехода. В остальных случаях до отправки команды
выбирается штатная реализация. Оба варианта сохраняют фильтр
`has_text`, проверку видимого текста в изолированном контексте,
строгий поиск и новый отпечаток. Не сохраняются узлы или ответы.

[guard.py](guard.py) сверил селектор байт в байт и привязку к тому же
фрейму на 90 комбинациях, включая кириллицу, кавычки, обратную косую
черту, переключатель движка внутри текста, перенос строки, пустую
строку и оба режима точности. В каждом случае проверено отсутствие
отката к штатной сборке. Пять отдельных проверок подтвердили
сохранение прежнего пути. В пилоте на 40 парах блоков из 90 сборок
после двух пар прогрева медиана 1,419 → 0,660 мс, сумма −55,01%.
Поиск источника и `filter` в этом пилоте уже выполнены.

На двух документах для каждой версии проверены новый текст после
перехода, iframe, точный и частичный текст с кавычками, замена
узла, отказ для старого значения и скрытой надписи внутри видимого
блока. Дубликат со скрытым вторым элементом вызвал штатную ошибку
строгости. [deadline.py](deadline.py) отдельно израсходовал 250 мс
на виртуальных часах при возврате из `text_collection`. Ни одна
версия не отправила запрос. Если менять часы только в `Locator.or_`,
как в `test_collection_setup_exhaustion_never_dispatches_zero_timeout`,
штатный путь исчерпывает срок, а кандидат обходит оба вызова.
При нулевом времени на часах перехвачена попытка ожидания на 250 мс.
Это различие в работе перехватчика. Передачи нулевого бюджета нет.

## Полные циклы

Серии `2-0`, `100-0`, `100-1`, `2-1` запущены последовательно
в свежих процессах. Число после дефиса задаёт `arm` оригинала.
В каждом процессе четыре прогрева, 20 измеренных пар с чередованием
сторон и четыре дефекта. Порядок в четвёрках сбалансирован.
Время от создания клиента до результата независимого чтения, включая
навигацию, ввод, 31 подтверждение текста, клик и видимый результат
сохранения. Время закрытия клиента и проверка лабораторных данных
после сценария не учитываются. Старт браузера вне замера.
Отдельный `short` по ND-LAB-25 проверил исходную трассу и не входит
в сравнение сборок.

| Группы и участок | p50, мс | p95, мс | Изменение суммы | Быстрее |
|---|---:|---:|---:|---:|
| 2, сборка `text_collection` | 0,806 → 0,560 | 1,057 → 0,763 | −29,47% | 40/40 |
| 2, сборка с `_locate` и `filter` | 2,059 → 1,892 | 2,602 → 2,377 | −10,08% | 32/40 |
| 2, ожидание | 113,22 → 114,45 | 151,71 → 150,38 | −0,37% | 22/40 |
| 2, отпечатки | 64,89 → 65,07 | 84,89 → 83,52 | −0,51% | 24/40 |
| 2, блок проверок | 230,22 → 235,02 | 302,88 → 296,23 | −0,48% | 23/40 |
| 2, полный цикл | 427,64 → 434,42 | 521,25 → 511,18 | +1,63% | 23/40 |
| 100, сборка `text_collection` | 0,726 → 0,582 | 0,975 → 0,662 | −29,90% | 40/40 |
| 100, сборка с `_locate` и `filter` | 2,081 → 2,010 | 2,721 → 2,424 | −12,27% | 34/40 |
| 100, ожидание | 158,00 → 160,47 | 189,59 → 195,49 | +1,03% | 14/40 |
| 100, отпечатки | 72,03 → 74,01 | 87,89 → 91,79 | +0,61% | 15/40 |
| 100, блок проверок | 286,02 → 292,93 | 346,98 → 355,87 | +0,84% | 13/40 |
| 100, полный цикл | 723,45 → 734,75 | 1969,82 → 1949,48 | +1,88% | 19/40 |

Участки измерены для 30 проверок `s4`…`s33`, p95 включительный.
Медианы разных участков не суммируются. Время `_wait_for_visibility`
включает все вложенные окна ожидания `_wait_for_node`. При расчёте
стоимости сборки учтён только поиск для проверки. Повторный поиск
для отпечатка входит в `element_fingerprint`. На исходной версии
медианы `_locate` и `filter` на 30 проверок равны 0,477 и 0,779 мс
на двух группах, 0,566 и 0,772 мс на ста. Сразу после ввода на `s3`
полная сборка первого локатора текста стоила 0,079 → 0,072 мс и
0,074 → 0,065 мс. В серии из 30 последующих чтений медианы за
локатор 0,068 → 0,060 мс и 0,068 → 0,062 мс.

Сумма времени полного цикла в отдельных процессах изменилась
на +6,20%, +3,33%, +0,73% и −1,78% в порядке запуска. В `2-0`
у `ok-0-7-1` переход `s1` занял 512,2 мс до построения первого
локатора, при длительности цикла 855,65 мс. Все остальные 26 шагов
дольше 300 мс пришлись на `s35` большой формы, по 13 на каждую
версию. Максимум ожидания текста результата 1464,22 мс в `100-1`
у `ok-1-3-0`. Все выбросы сохранены. По этим данным нельзя связать
разницу сумм с изменением сборки. Измерители и нагрузка на машине
могут влиять на абсолютные времена.

## Где проходит время ожидания

[transport.py](transport.py) сопоставил идентификаторы команд Python
и драйвера в восьми сериях [ND-LAB-25](../../2026-12-26/ND-LAB-25/README.md)
и новом контроле `short`. Для всех 10 800 проверок предварительного
просмотра в этих девяти трассах у `waitForSelector` было по два
перекрывающих его интервал запроса `Runtime.callFunctionOn`
и один `Runtime.releaseObject`. Суммарная длительность пересечений
учтена один раз. Это временное совпадение, прямой связи RPC по ID
между этими уровнями нет. Отдельная команда `evaluateExpression`
для получения отпечатка в расчёт не входит.

Средние суммы мс на блок из 30 проверок по отдельным процессам.
Транспорт — время от начала отправки в Python до начала команды
в драйвере плюс время от её окончания до получения в Python.
Смещение часов при сложении сокращается. Время драйвера вне
интервалов CDP также включает ожидания. Это не время CPU.

| Группы | Интервал Python | Транспорт | Драйвер вне CDP | При активном CDP |
|---|---:|---:|---:|---:|
| 2, пять серий | 71,90–78,79 | 9,43–10,54 | 11,78–12,58 | 50,62–55,68 |
| 100, четыре серии | 111,15–119,87 | 11,27–12,87 | 14,39–15,96 | 85,50–91,04 |

В четырёх сериях с измерителем сборки из 4 800 проверок
предварительного просмотра 4 799 уложились в первое окно, один
раз понадобилось второе. Максимум ожидания составил 52,294 мс.
Новых задержек около 470 мс на таких чтениях здесь не было.
Обычные повторы на уже готовых данных стоит ускорять на пути
одной команды, без изменения интервалов повторного опроса.

## Доказательства и регрессия

В четырёх сериях 192 сохранения, 19 952 события, 6 328 привязок.
Проверены `unit/updated`, `preview.0`…`preview.29`, `saved`,
`persisted`, адреса источников, точный порядок, идентификаторы
попытки, доверенный ввод, клик `s34` и отправка, единственный
POST со всеми значениями, отдельное свежее чтение с `no-cache`.
Во всех запланированных `wrong-ui` ожидался отказ `saved` на `s35`
без последующего запроса, у `neighbor` отказ `persisted` при верном
тексте подтверждения. Проверены семь полей всех 5 760 отпечатков
предварительного просмотра. В каждом процессе отклонены 13 изменений
по ND-LAB-22 и ещё семь по [ND-LAB-26](../ND-LAB-26/receipts.py),
включая пропуск клика, подмену UI на API и подмену обработчика.
Непредусмотренных падений нет.

На штатном коде 127 профильных тестов прошли за 41,27 с.
Все 14 тестов документации прошли за 0,75 с (`docs.log`).
Ruff проверил 437 файлов, mypy прошёл на 141 файле.
Полная регрессия неизменившейся версии движка и библиотеки
в [ND-LAB-24](../../2026-12-26/ND-LAB-24/README.md).

## Воспроизведение

PowerShell 7, корень отдельной рабочей копии. Использовать новый
каталог вывода. Старые восемь пар файлов `python.json` и `driver.json`
с `cycles.jsonl` нужны только для исторического сравнения транспортных
интервалов. Их получение описано в ND-LAB-25. Для одной новой трассы
передать в `transport.py` только `"$z/short"`.
Сырые данные в `outputs/nd-lab27`, таблицы в `report.log`
и `transport.log`. Последний run ID `source`, серия `2-1`,
`2-1/source/run.jsonl` и `2-1/cycles.jsonl`. В `report.log`
сначала оригинал, затем кандидат. В логах отдельных запусков
первым идёт `arm=0`, что в сериях `-1` соответствует кандидату.

```powershell
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$env:NO_PROXY='127.0.0.1,localhost'
$ErrorActionPreference='Stop'
$d='docs/audits/2026-12-27/ND-LAB-27'
$z="$PWD/outputs/nd-lab27"
New-Item -ItemType Directory -Path "$z/tmp" | Out-Null
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
git show 87ff79b:src/testence/evidence/sanitize.py | Set-Content -Encoding utf8NoBOM "$z/old_sanitize.py"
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
Invoke-SerialLab {
    uv run --no-sync python -B "docs/audits/2026-12-26/ND-LAB-25/capture.py" "$z" short 2 *> "$z/short.log"
    Get-Content "$z/short.log" -Tail 6
    if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
    uv run --no-sync python -B "$d/guard.py" *> "$z/guard.log"
    Get-Content "$z/guard.log" -Tail 14
    if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
    foreach($pair in '2-0','100-0','100-1','2-1'){
        $size,$reverse=$pair.Split('-')
        uv run --no-sync python -B "$d/assembly.py" "$z" $size $reverse *> "$z/$pair.log"
        Get-Content "$z/$pair.log" -Tail 6
        if($LASTEXITCODE){exit $LASTEXITCODE}
    }
    uv run --no-sync python -B "$d/assembly.py" "$z" *> "$z/report.log"
    if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
    uv run --no-sync pytest -q tests/test_collection_text.py tests/test_expect_text.py tests/test_text_wait_budget.py tests/test_unique_text.py -p no:cacheprovider --basetemp="$z/focused" --tb=short *> "$z/focused.log"
    Get-Content "$z/focused.log" -Tail 10
    if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
    uv run --no-sync python -B "$d/deadline.py" *> "$z/deadline.log"
    Get-Content "$z/deadline.log" -Tail 14
    if($LASTEXITCODE){exit $LASTEXITCODE}
}
@"
from pathlib import Path
import json
from collections import Counter
for d in ("2-0","100-0","100-1","2-1"):
    path=Path("outputs/nd-lab27")/d
    data={r["case"]:r for line in (path/"cycles.jsonl").read_text().splitlines() if (r:=json.loads(line))["fault"]=="ok" and r["i"]>=0}
    steps=[]
    for line in (path/"source/run.jsonl").read_text(encoding="utf-8").splitlines():
        e=json.loads(line)
        if e["kind"]=="step.end" and e["test"] in data and e["duration_ms"]>=300:
            r=data[e["test"]]
            steps.append((e["step"],r["variant"]))
            if e["step"]!="s35":
                print(d,r["case"],r["variant"],e["step"],e["duration_ms"],r["cycle"])
    print(d,Counter(steps),max((r["samples"][-1]["wait"],r["case"]) for r in data.values()))
"@ | uv run --no-sync python -
$past='short','large','largeWire','shortWire','beat2Wire','beat100Wire','tasks100Wire','tasks2Wire' | ForEach-Object {"outputs/nd-lab25/$_"}
uv run --no-sync python -B "$d/transport.py" @past "$z/short" *> "$z/transport.log"
Get-Content "$z/transport.log"
if($LASTEXITCODE){exit $LASTEXITCODE}
$dirs='src','tests','bench','scripts','examples','docs/audits/2026-12-27/ND-LAB-27'
uv run --no-sync ruff format --check @dirs
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync ruff check @dirs
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync mypy src scripts
Invoke-SerialLab {
    uv run --no-sync pytest -q tests/test_documentation.py -p no:cacheprovider --basetemp=outputs/nd-lab27/tmp/docs --tb=short *> outputs/nd-lab27/docs.log
}
```

## Следующая гипотеза

Сравнить на том же полном локаторе `waitForSelector` с нативной
проверкой `expect(locator).to_be_visible` для уже готового текста.
Сначала сравнить число CDP-запросов, неоднозначность с временным
дубликатом, скрытый текст, порог оставшегося времени, закрытие страницы
и смену фрейма. Проверить, одинаково ли быстро отклоняются дубликаты,
пока они ещё присутствуют. Не применять вариант, если он маскирует
строгость или превращает ошибку драйвера в обычный тайм-аут.
Отдельное ожидание видимости без проверки текста не менять.
Контроль с той же функцией блокировки в новом каталоге

```powershell
$z="$PWD/outputs/nd-lab28"
New-Item -ItemType Directory -Path "$z/tmp" | Out-Null
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$env:TESTENCE_DEBUG_PORT='0'
$env:NO_PROXY='127.0.0.1,localhost'
git show 87ff79b:src/testence/evidence/sanitize.py | Set-Content -Encoding utf8NoBOM "$z/old_sanitize.py"
Invoke-SerialLab {
    uv run --no-sync python -B docs/audits/2026-12-26/ND-LAB-25/capture.py "$z" short 2 *> "$z/short.log"
}
```
