# ND-LAB-64 · Уникальность поля в момент чтения

Ветка `codex/nextdish-observation-lab`, база `634ca8d`. В
[ND-LAB-63](../ND-LAB-63/README.md) между поиском по `data-testid` и
чтением нативного значения мог появиться дубликат и получался ложный
успех. Проверить в основной странице поиск и чтение в одной задаче
браузера. Не менять расписание, видимость, строгий выбор при дубликатах
и срок ответа. Не подменять позиционные, вложенные и прочие локаторы.
Контроли — подмена элемента, скрытый дубликат, открытый Shadow DOM,
уход из селектора, запоздалый ответ. Сравнить четырёхворкерный цикл,
число чтений и большие страницы. Не приписывать результат остальным
локаторам.

## Изменение

После [расхождения массива локатора с живым DOM](../ND-LAB-63/README.md)
в [движке](../../../../src/testence/engine/playwright_cdp.py)
добавлен отдельный способ чтения связанного `expect_value`. В Playwright
1.62.0 для точного стандартного `data-testid` на основной странице
сверяется фактическая строка локатора через существующий `is_default_test_id`.
Один вызов `Page.evaluate` на каждую пробу обходит все открытые теневые
деревья, сопоставляет точное значение атрибута и применяет прежний
предикат видимости и нативного значения. При втором совпадении немедленно
возвращается ambiguous, даже если второе поле скрыто. Оба аргумента
передаются как данные. В журнал не выводится значение поля.
Отпечаток остаётся отдельной диагностикой и не служит подтверждением.

Остальные версии, вложенные и позиционные локаторы, фреймы, нестандартные
атрибуты и экранированные селекторы используют прежний вызов
`evaluate_all`, где остаётся риск изменения DOM между выборкой и чтением.
Шаг не проверяет устойчивость во времени и не защищает от произвольной
подмены браузерных прототипов скриптами страницы. Интервалы, срок ответа,
строгость локатора, порядок действий и механизм проверки результата
не менялись. Подробности в [RU](../../../ru/reference.md) и
[EN](../../../en/reference.md).

## Синтетические дефекты

Windows 11 build 26300, CPython 3.13.11, Playwright 1.62.0, браузер
151.0.7922.34. В [регрессии](../../../../tests/test_ui_values.py)
обновление поставлено непосредственно перед выполнением предиката.
Старый механизм воспроизведён с явной границей между получением массива
и выполнением callback на нём. Изначально есть одно поле receipt со
значением draft. До присвоения filed оно получает дубликат, перестаёт
соответствовать селектору или получает дубликат в открытом Shadow DOM.
В каждом случае исходное поле остаётся на странице. На `634ca8d` все
три контроля упали с `DID NOT RAISE StepFailed` за 2,59 с. В исправленном
движке три отказа зарегистрированы правильно. Тесты выбора кода явно
задают проверяемую версию адаптера. Все измерения используют установленную
версию без подмены. Предусмотрены отдельные проверки неизвестного адаптера,
обрыва транспорта, позднего ответа и адресации через nth и within.

[Динамическая проба](pages.py) в `chromium-headless-shell` устанавливает
дубликат перед новым значением через 1–4 мс. В отличие от `base.log` ND-LAB-63,
где изучался единичный вызов предиката на массиве, здесь выполняется
весь `expect_visible_value` с ожиданием. В 240 из 240 случаев движок
отклонил неоднозначный локатор, ноль ложных успехов.

[Заказы](orders.py) в том же канале запускают неизменный план из ND-LAB-63.
На отрицательных контролях `session-{hidden,replacement,getter,duplicate}-new`
по 4 заказа на четырёх воркерах. Каждый раз 4 POST входа, 4 GET формы,
4 сохранения, 4 удаления и 8 GET состояния. Все 16 попыток остановились
на `field/after`, s6. Во всех запусках код pytest 2, код качества 10,
процесса 1, ни одного verified. Пропущенные после сбоя утверждения
остались неподтверждёнными. Скрытое поле, скрытая замена и переопределённый
getter израсходовали по 10 007,5–10 025,4 мс при бюджете 10 000 мс.
Дубликат выявлен за 8,0–103,6 мс. Тайм-аут не снижался.

## Цена одного чтения

В одном браузере после установки каждого документа и одной успешной
проверки выполнялись 80 пар в чередующемся порядке. Перед последним
полем receipt расположены N других полей с иным `data-testid`. У всех
значение filed. Для старого варианта используется одно и то же определение
локатора, выборка выполняется заново. В обоих вариантах проверяется
строгое совпадение. Время вызова включает обмен с драйвером.

| N | Медиана до / после, мс | p95 до / после, мс | Медиана парной разности, мс |
|---:|---:|---:|---:|
| 3 | 2,95 / 1,79 | 5,09 / 3,03 | −1,03 |
| 1 000 | 4,12 / 2,70 | 6,46 / 3,94 | −1,45 |
| 10 000 | 12,17 / 10,32 | 17,88 / 14,72 | −2,20 |

## Полный цикл

[Анализатор](../ND-LAB-63/results.py) принимает параметры для этой серии
с отдельным чтением отпечатка. Прежняя серия по умолчанию требует
встроенный отпечаток. Неизменны проверки всех шагов, идентификаторов,
запросов, утверждений и фактического тела формы. Запуск `session-pilot`
на 8 заказов прошёл за 5,153 с pytest. В последующих 12 запусках
`session-p{0..5}-{old,new}` участвовали по 4 воркера и 32 заказа.
На каждую сторону каждой пары по 32 отдельных контекста и 128 успешных
утверждений. Всего 384 заказа, 1 536 утверждений. Сохранены `session.scale/save`,
`field/before` → ввод Order → доверенный Save → `field/after`, проверка
Pending → Saved `visible/a.visible` и свежий GET `stored/a.stored`,
затем DELETE и проверка пустоты. На запуск 32 входа, 32 GET формы,
32 сохранения, 96 GET состояния и 32 удаления. Статическая проба перед
каждым запуском и сверка внутри каждого заказа обязательны.

Время процесса включает старт Python, локальную пробу, сервер, pytest,
оценку и завершение. A — `634ca8d`, B — изменённый движок этой ветки.
Разности B − A. В последних столбцах приведены суммы по воркерам.

| Пара | Порядок | A, мс | B, мс | Δ pytest, мс | Δ чтений s6, мс | Δ всего s6, мс |
|---|---|---:|---:|---:|---:|---:|
| p0 | AB | 11 165,4 | 10 600,2 | −510,9 | −102,1 | +185,5 |
| p1 | BA | 10 136,4 | 11 132,0 | +894,2 | −69,7 | −36,0 |
| p2 | AB | 10 408,0 | 10 501,1 | −67,2 | −134,7 | −23,6 |
| p3 | BA | 10 209,4 | 10 521,8 | +394,4 | −92,8 | −107,6 |
| p4 | AB | 10 392,2 | 10 193,1 | −256,2 | −139,6 | +132,7 |
| p5 | BA | 10 432,1 | 9 988,0 | −481,0 | −118,8 | −67,9 |

Обмен на s6 суммарно сократился с 2 716,0 до 2 058,2 мс. Количество
чтений выросло с 537 до 556, паузы с 8 881,4 до 9 604,9 мс.
Медиана s6 снизилась с 72,9 до 70,1 мс, p95 вырос с 109,1 до 120,8 мс.
Медианы парных разностей времени за процесс −53,0 мс, pytest −161,7 мс,
до окончания оценки −172,7 мс. По полному процессу победы разделились
3 к 3. Ускорение чтения подтверждено, устойчивого выигрыша за цикл нет.

В соседней S8-463 (`8d53a75`) длительности соседних шагов менялись
в противоположных направлениях. [Проверка](adjacent.py) на наших данных
дала такой эффект в 103 из 192 сопоставлений одного заказа в паре.
Для 92 случаев с одинаковым номером воркера в обеих записях таких 55.
Медианы разностей для всех пар заказов составляют +2,30 мс на клике,
−1,35 мс на s6 и +1,25 мс на их сумме. При одинаковом номере воркера
разность суммы +0,60 мс. Здесь складываются длительности шагов, не
учитывается промежуток между ними. Причина сдвига не установлена.

## Регрессия и повторение

27 декабря 2026 года, реализация `df0492b`. Первый запуск
`tests/test_ui_values.py` прошёл 50 тестов за 11,43 с. После добавления
проверок неподдерживаемой версии и транспорта расширенная серия прошла
158 тестов за 29,19 с. Полный запуск `r-20261227-183741-561feb` занял
2 025,72 с. Успешны 3 228 тестов, 4 платформенных пропуска (права Windows
на ссылки, сохранение PID и таблица процессов POSIX), одно предупреждение
`test_pytest_id_escapes_are_a_known_form` об ID параметра. Примеры
`r-20261227-191128-a96ce0` за 14,03 с, 5 успешны и 1 штатный пропуск
`demo_failure`. Проверки Ruff, mypy (141 файл) и документации (14 тестов)
прошли. Непройденный тест снимка `0cac060` в ND-LAB-63 относится к
отдельной ревизии.

Корень рабочей копии и свежий каталог `outputs/nd-lab64`. Там находятся
`before.log`, `fields.log`, `focused.log`, `full.log`, `examples.log`,
`pages.log`, `pages.json`, `pairs.log`, `times.json`, `results.log`,
`summary.json`, `adjacent.log`, `negative.log` и `reader.log`.
В каждом запуске есть `pytest.log`, `ci.json` и
`runs/session-<имя>/run-gw*.jsonl`. Только при успехе создаётся
`result.json`. Последний положительный запуск пары `session-p5-old`,
последний контроль `session-duplicate-new`. Процессы независимы,
все тяжёлые и браузерные вызовы под общей блокировкой. В контроле
старого движка ожидаются три отказа. Последняя проверка анализатора
требует сохранённой серии ND-LAB-63.

```powershell
$ErrorActionPreference='Stop'
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-27/ND-LAB-64'
$z="$PWD/outputs/nd-lab64"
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
$original=$env:NO_PROXY

$env:NO_PROXY='127.0.0.1,localhost'
Invoke-SerialLab {
@"
from pathlib import Path
import subprocess, zipfile
base=Path(r'$z')/'634ca8d'
base.mkdir()
archive=base/'snapshot.zip'
subprocess.run(['git','archive','--format=zip','--output='+str(archive),'634ca8d','src'],check=True)
with zipfile.ZipFile(archive) as f:
    assert f.comment.decode().startswith('634ca8d')
    f.extractall(base)
"@ | uv run --no-sync python -B -
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
$files="src/testence/engine/playwright_cdp.py","tests/test_ui_values.py",$d,"$d/../ND-LAB-63/results.py"
uv run --no-sync ruff format @files
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync ruff check @files --fix
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/orders.py" "$z" pilot new 8 clean *> "$z/pilot.log"
$r=$LASTEXITCODE
Get-Content "$z/pilot.log" -Tail 15
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/orders.py" "$z" *> "$z/pairs.log"
$r=$LASTEXITCODE
Get-Content "$z/pairs.log" -Tail 15
if($r){exit $r}
}
Invoke-SerialLab {
@"
import sys
from pathlib import Path
sys.path.insert(0,r'$d/../ND-LAB-63')
from results import report
report(Path(r'$z'), revisions=('old','new'),pairs=6)
"@ | uv run --no-sync python -B - *> "$z/results.log"
$r=$LASTEXITCODE
Get-Content "$z/results.log" -First 10
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/pages.py" "$z" *> "$z/pages.log"
$r=$LASTEXITCODE
Get-Content "$z/pages.log" -Tail 15
if($r){exit $r}
}
Invoke-SerialLab {
foreach($fault in 'hidden','replacement','getter','duplicate'){
    $name="$fault-new"
    uv run --no-sync python -B "$d/orders.py" "$z" $name new 4 $fault *> "$z/$name.log"
    $r=$LASTEXITCODE
    Get-Content "$z/$name.log" |Select-String '^session-|^requests'
    if($r -ne 1 -or (Test-Path "$z/$name/result.json") -or !(Test-Path "$z/$name/ci.json")){throw "Unexpected outcome $name"}
}
@"
import sys
from pathlib import Path
sys.path.insert(0,r'$d/../ND-LAB-63')
from results import negative
negative(Path(r'$z'), revisions=('new',))
"@ | uv run --no-sync python -B - *> "$z/negative.log"
$r=$LASTEXITCODE
Get-Content "$z/negative.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/adjacent.py" "$z" *> "$z/adjacent.log"
$r=$LASTEXITCODE
Get-Content "$z/adjacent.log" -Tail 15
if($r){exit $r}
}
$env:NO_PROXY=$original
Invoke-SerialLab {
$savedPath=$env:PYTHONPATH
try {
$env:PYTHONPATH="$z/634ca8d/src"
@"
import testence, pytest, sys
from pathlib import Path
assert Path(testence.__file__).resolve().parent.parent==Path(r'$z/634ca8d/src')
raise SystemExit(pytest.main(sys.argv[1:]))
"@ | uv run --no-sync python -B - -q tests/test_ui_values.py -k old_test_id_match_array --tb=short -p no:cacheprovider --basetemp="$z/tmp/before" *> "$z/before.log"
$r=$LASTEXITCODE
Get-Content "$z/before.log" -Tail 16
if($r -ne 1){throw "Unexpected baseline $r"}
} finally { $env:PYTHONPATH=$savedPath }
}
Invoke-SerialLab {
uv run --no-sync pytest -q tests/test_ui_values.py --tb=short -p no:cacheprovider --basetemp="$z/tmp/fields" *> "$z/fields.log"
$r=$LASTEXITCODE
Get-Content "$z/fields.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
$dirs='src','tests','bench','scripts','examples',$d
uv run --no-sync ruff format --check @dirs
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync ruff check @dirs
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync mypy src scripts
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync pytest -q tests/test_documentation.py -p no:cacheprovider --basetemp="$z/tmp/docs" --tb=short *> "$z/docs.log"
Get-Content "$z/docs.log" -Tail 4
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
uv run --no-sync pytest -q tests/test_ui_values.py tests/test_playwright_wait.py tests/test_fingerprint_reuse.py --tb=short -p no:cacheprovider --basetemp="$z/tmp/focused" *> "$z/focused.log"
$r=$LASTEXITCODE
Get-Content "$z/focused.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/full" --tb=short -rs --durations=12 *> "$z/full.log"
$r=$LASTEXITCODE
Get-Content "$z/full.log" -Tail 18
if($r){exit $r}
uv run --no-sync pytest examples -q --testence-headless -p no:cacheprovider --basetemp="$z/examples" --tb=short -rs *> "$z/examples.log"
Get-Content "$z/examples.log" -Tail 6
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
$dirs='src','tests','bench','scripts','examples',$d,"$d/../ND-LAB-63/results.py"
uv run --no-sync ruff format --check @dirs
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync ruff check @dirs
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync mypy src scripts
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync pytest -q tests/test_documentation.py -p no:cacheprovider --basetemp="$z/tmp/final-docs" --tb=short *> "$z/final-docs.log"
Get-Content "$z/final-docs.log" -Tail 4
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
@"
import json,sys
from pathlib import Path
sys.path.insert(0,r'$d/../ND-LAB-63')
from results import report, negative
old=Path('outputs/nd-lab63')
before=json.loads((old/'summary.json').read_bytes())
report(old)
assert before == json.loads((old/'summary.json').read_bytes())
report(Path(r'$z'), revisions=('old','new'), pairs=6)
negative(Path(r'$z'), revisions=('new',))
"@ | uv run --no-sync python -B - *> "$z/reader.log"
$r=$LASTEXITCODE
Get-Content "$z/reader.log" -Tail 4
if($r){exit $r}
}
```

## Дальше

В соседней S8-465 (`0827520`) одно описание локатора используется
несколько раз внутри шага. Для следующей проверки измерить создание
локатора отдельно от запроса к браузеру на четырёх воркерах и совместить
метки стандартного сборщика мусора с задержками. Не менять его настройки.
Потребовать правильных отказов при дубликате и смене селектора между
поиском и callback. В этой ветке отдельно остаются сложные локаторы
и CSS, где применимость прямого поиска ещё требует проверки.
Первое воспроизводимое действие на сохранённых запусках для сравнения
с новой серией не требует запуска браузера.

```powershell
uv run --no-sync python -B "$d/adjacent.py" "$z"
```
