# ND-LAB-69 · Нативные свойства видимого поля

27 декабря 2026 года, ветка `codex/nextdish-observation-lab`, база
`9f0456a`. В [ND-LAB-68](../ND-LAB-68/README.md) время отпечатка
разделено с ответом Playwright. [ND-LAB-34](../ND-LAB-34/README.md)
показал, что одноимённая переменная страницы может изменить выбор
элемента при диагностике. Здесь проверяем влияние на сам вердикт
`ex.expect_value` при привязке к требованию.

## Дефект и решение

В синтетическом документе скрипт может объявить `const Document` или
`const HTMLInputElement` на верхнем уровне. Такое имя при поиске
из кода страницы может разрешиться в локальный класс, хотя DOM
и встроенные конструкторы на window прежние. Другой вариант —
собственная функция поля или фрейма вместо checkVisibility или
getBoundingClientRect. На `9f0456a` тесты с такими страницами
получили успешную проверку неверного значения, дубликата, полностью
прозрачного поля, поля нулевого размера или скрытого родительского
фрейма. Во всех 14 случаях ожидаемый StepFailed не возник.

[Движок](../../../../src/testence/engine/playwright_cdp.py) берёт
конструкторы DOM с window, вызывает методы видимости и геометрии
с прототипа Element, читает ownerDocument и isConnected геттерами
прототипа Node. Так же проверяется родительский iframe. Значение, тип
и множественный выбор по-прежнему читаются нативными геттерами
контрола. Защита действует в общей проверке значения для прямых вызовов
и evaluate_all. При прямом поиске CSS и data-testid также закреплены
конструкторы для обхода документа и открытых теневых корней. Внешний
срок, паузы и строгая проверка числа целей не менялись. Код по-прежнему
возвращает только вердикт. Описание в [RU](../../../ru/reference.md)
и [EN](../../../en/reference.md).

**Границы.** Скрипт выполняется в контексте страницы, предполагает
сохранные конструкторы окна и прототипы. Не защищает от подмены
самих встроенных интерфейсов окна. Для сложных локаторов и фреймов
остаётся зазор между формированием массива и его проверкой. Проверка
видимости не гарантирует, что поле не перекрыто и доступно для клика.

## Воспроизведение и контроль

Windows 11 build 26300, CPython 3.13.11, Playwright 1.62.0, Chromium
151.0.7922.34. По умолчанию chromium в тестах, chromium-headless-shell
в сравнении форм и чтениях. Порт 0, общая исключительная блокировка
для каждой браузерной и тяжёлой серии. Только локальные документы
и 127.0.0.1. Код A получен из git archive `9f0456a` с проверкой
источника импорта. B — исправленный код этой ветки.

[Регрессионные тесты](../../../../tests/test_ui_values.py) используют
`retention/a.days`, шаг s1. На A в первом пакете 13 из 13 тестов
выявили ложный успех за 3,72 с. Родительский iframe отдельно за 2,95 с.
На B 193 теста полей, ожиданий и отпечатков прошли за 33,34 с.
После добавления фрейма и двух положительных случаев все 16 новых
контролей прошли за 8,16 с. В положительных случаях объект элемента
сообщает об отсутствии связи с документом, пустой рамке и невидимости,
хотя сам элемент виден и содержит правильное значение. В обоих случаях
элемент принят. При конфликте имён выборка по CSS включает проверку
предка, дубликаты проверены в документе и открытом Shadow DOM.

[Матрица](../ND-LAB-66/matrix.py) на B сопоставила прямой путь и
evaluate_all на 455 статических комбинациях. Совпало 310 missing,
54 ambiguous, 81 matched, 6 different и 4 hidden. Оба пути использовали
исправленный общий предикат. Это проверка выбора и области поиска.
Проверка подмены предиката выполнена отдельно.

## Полная проверка четырёх дефектов

[Сценарий](proof.py) основан на [ND-LAB-66](../ND-LAB-66/README.md).
На каждую неисправность четыре заказа на четырёх воркерах с задержками
обновления 0, 40, 60 и 85 мс. До и после совпадают файлы теста, плана,
обвязки и набор ID вариантов. Форма для каждого дефекта одинаковая
между A и B. За пределами проверяемой секции есть поле с правильным
значением. Оно не подтверждает требуемое изменение. После доверенного
клика на Save синтетический сервер принимает заказ. При этом результат
на странице непригоден как доказательство.

| Вариант | Дефект после Save | Ложно verified A / B | Причина B | Время s6 B, мс |
|---|---|---:|---|---:|
| hidden | opacity 0 и собственный checkVisibility | 4 / 0 | hidden | 10 012,4–10 016,8 |
| replacement | scale(0) и собственный getBoundingClientRect | 4 / 0 | hidden | 10 010,4–10 011,9 |
| getter | реальное draft и одноимённый класс со значением filed | 4 / 0 | different | 10 007,9–10 022,3 |
| duplicate | скрытый дубль и локальный Document, возвращающий одно совпадение | 4 / 0 | ambiguous | 7,7–101,2 |

На A все 16 заказов прошли локальную оценку с независимым GET.
Корректное сохранение не компенсирует неверное подтверждение UI.
На B у каждого `session-<вариант>-new` шаг s3, `field/before`,
успешен, s4 fill и s5 click выполнены, s6 `field/after` завершился
ошибкой. Последний отрицательный запуск `session-duplicate-new`.
В каждом запуске B тестовый код 2, оценка качества 10, ноль verified.
Проверки, следующие за остановкой на s6, не засчитаны. На группу
по четыре POST входа, GET формы, POST сохранения и DELETE. На A
12 GET состояния, на B восемь. В обоих случаях проверено пустое
состояние после очистки. У постоянных дефектов срок 10 000 мс,
дубликат отклоняется сразу после обнаружения.

Повторный разбор исходных данных сверил обе границы UI-операции,
привязку к воркеру, попытке и доказательству, источники утверждений,
цели, порядок, причину отказа и запросы очистки. В отдельной копии
данных разобраны восемь искажений. Пропущено утверждение, клик заменён
на POST, отмечен невыполненным, перенаправлен на Cancel или переименован
в press, подменён источник UI на API, изменён воркер или причина ошибки.
Все восемь отклонены проверкой опыта. Это контроль разбора лаборатории,
не доказательство таких же гарантий для всех журналов фреймворка.

## Цена на корректных заказах

Шесть пар по 32 заказа на каждую сторону. План session.scale, сценарий
save. В каждом новом процессе четыре xdist-воркера, отдельный контекст
на заказ. Сверены предварительная проверка канала, байты всех форм,
хеши тестов, плана и вариантов, доверенный ввод и клик, смена узлов
кнопки и поля, `field/before`, `field/after`, `visible/a.visible`,
`stored/a.stored` и очистка. Все 384 заказа подтверждены, 1 536 утверждений.
На запуск 32 POST входа, 32 GET формы, 32 POST сохранения, 96 GET
состояния и 32 DELETE. Последний `session-p5-old`. Разницы B минус A,
мс, без удаления выбросов.

| Пара | Порядок | Процесс A | Процесс B | Δ процесса | Δ pytest | Δ до первого s3 | Δ суммы s3 и s6 |
|---|---|---:|---:|---:|---:|---:|---:|
| p0 | AB | 12 414,9 | 11 813,4 | −601,5 | −589,9 | −239,7 | +67,7 |
| p1 | BA | 10 701,8 | 10 906,6 | +204,8 | +395,0 | +13,1 | +115,6 |
| p2 | AB | 10 746,8 | 11 373,1 | +626,3 | +507,3 | +308,0 | +68,9 |
| p3 | BA | 10 709,7 | 11 338,4 | +628,7 | +546,0 | +394,3 | +141,3 |
| p4 | AB | 11 054,8 | 11 369,7 | +314,9 | +394,2 | +276,3 | −31,8 |
| p5 | BA | 11 731,3 | 10 935,2 | −796,1 | −739,1 | −236,3 | −130,0 |

**Ограничение по скорости.** Четыре из шести процессов стали дольше,
медиана парных разностей +259,85 мс, pytest +394,57 мс. Время процесса
включает старт, сервер, контроль канала, pytest, оценку и завершение.
[Разделение по часам](segments.py) выделяет от запуска pytest до начала
самого раннего s3 медиану разностей +144,72 мс, от него до последнего
test.end +135,00 мс. Перед первым s3 ни одна из двух проверок поля
ещё не вызывалась. Медианы разностей завершения pytest и оставшегося
времени процесса +3,84 и −34,34 мс. Медианы не складываются. Время
s3 и s6 суммарно по воркерам, его нельзя вычитать из времени процесса.

Для s6 сумма чтений выросла с 2 075,33 до 2 106,05 мс, число чтений
539 → 545, суммарные паузы 9 198,32 → 9 249,29 мс. По 192 шага,
медиана 72,95 → 72,50 мс, p95 111,1 → 110,7 мс. При нулевой заданной
задержке p95 вырос с 15,3 до 41,5 мс. В одном заказе A и четырёх B
потребовались дополнительные чтения. При 85 мс p95 вырос со 126,2
до 129,8 мс. Улучшение полного цикла не установлено.

## Чтение на одной странице

[Прямое сравнение](read.py) выполнено после полной регрессии. На
странице N посторонних полей, затем два контрола с одинаковым
значением, только один в нужной секции. В одном процессе и на том
же DOM вызываются обе версии скрипта. В каждом опыте 4 пары прогрева
и 60 измеренных пар с чередующимся порядком. Python измеряет одиночный
page.evaluate. Отдельно в браузере один замер усредняет 100, 10 или
2 вызова соответственно из-за разрешения часов. Сравнение в мс,
медианы. Последний столбец каждой группы — медиана парных разностей.

| N | Python A | Python B | Δ Python | Браузер A | Браузер B | Δ браузера |
|---:|---:|---:|---:|---:|---:|---:|
| 3 | 2,916 | 2,968 | +0,179 | 0,0085 | 0,008 | +0,001 |
| 1 000 | 3,045 | 3,195 | −0,014 | 0,29 | 0,30 | +0,01 |
| 10 000 | 8,100 | 8,164 | +0,055 | 5,20 | 4,85 | −0,25 |

p95 одиночных вызовов Python на малой странице 4,200 → 4,208 мс,
на 1 000 полях 3,795 → 3,736 мс, на 10 000 полях 9,792 → 10,252 мс.
Результаты не объясняют весь разброс времени запуска. Сохраняем
исправление по причине воспроизводимых ложных подтверждений.
Для разбора остатка задержки стоит сравнить тот же код сам с собой
при одинаковой последовательности четырёх воркеров и отделить холодное
создание браузера от первой проверки.

## Регрессия и передача

Код, тесты и справка зафиксированы в `7379a8c`. Прогон начался
27 декабря и закончился 28 декабря по местному времени. Полный pytest
`r-20261227-203052-f724be` за 1 836,50 с. Прошло 3 266 тестов.
Четыре пропуска в Windows — две недоступные символические ссылки
и два платформенных теста process_tree. Одно предупреждение о параметре
secret в имени теста `test_pytest_id_escapes_are_a_known_form`.
Последний запуск примеров `r-20261227-210131-35ee04` за 13,07 с.
Прошли пять примеров, один демонстрационный отказ требует маркера
demo_failure. Пройденные тесты документации, Ruff и mypy не заменяют
отдельную проверку доказательств выше.

Данные в `outputs/nd-lab69/`. До правки `before.log` и `frame-red.log`,
после `fields.log`, `extend.log`, `matrix.json`. Отказы `damaged.log`,
`strict.log`, `alter.log`, `<дефект>-<версия>/ci.json` и
`<дефект>-<версия>/runs/session-*/run-gw*.jsonl`. Сравнение успешных
заказов `pairs.log`, `times.json`, `orders.log`, `summary.json`,
`timing.log`, `segments.json`, `read.json` и `p*-*/runs/session-*`.
Регрессия `full.log`, `examples.log`, `first-docs.log`, `docs.log`
и `runs/<id>`. Для проверки отказов по имеющимся артефактам достаточно
`Invoke-SerialLab { uv run --no-sync python -B "$d/proof.py" "$z" damaged }`.

Для следующего опыта по очереди NextDish сравнить корректность
и стоимость обнаружения дубликатов до фильтрации в прототипе
S8-474 `fca5a45a28a1897908669211b390c552eb4f7b69`. Отдельно сопоставить
со сборкой цепочки из S8-478 `87e6c4cd731640d9848927178506794d6542a7fb`,
сохранить пять исходов совместной проверки и добавить длинный список.

## Воспроизведение

Из корня этой рабочей копии с новым каталогом данных. Листинг для
итогового кода. Первые 193 теста запускались до добавления трёх
дополнительных случаев. Первый разбор отказов предшествовал усиленной
сверке идентичности. Повторный разбор использует прежние журналы,
без повторения заказов.

```powershell
$ErrorActionPreference='Stop'
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-27/ND-LAB-69'
$z="$PWD/outputs/nd-lab69"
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
base=Path(r'$z')/'9f0456a'
base.mkdir()
archive=base/'snapshot.zip'
subprocess.run(['git','archive','--format=zip','--output='+str(archive),'9f0456a','src'],check=True)
with zipfile.ZipFile(archive) as f:
    assert f.comment.decode().startswith('9f0456a')
    f.extractall(base)
"@ | uv run --no-sync python -B -
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
uv run --no-sync ruff format tests/test_ui_values.py
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync ruff check tests/test_ui_values.py
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
$savedPath=$env:PYTHONPATH
try {
$env:PYTHONPATH="$z/9f0456a/src"
@"
import testence, pytest, sys
from pathlib import Path
assert Path(testence.__file__).resolve().parent.parent==Path(r'$z/9f0456a/src')
raise SystemExit(pytest.main(sys.argv[1:]))
"@ | uv run --no-sync python -B - -q tests/test_ui_values.py -k "visible_field_uses_browser_geometry_and_value or visible_field_cannot_lose_a_duplicate_to_script_names" --tb=short -p no:cacheprovider --basetemp="$z/tmp/before" *> "$z/before.log"
$r=$LASTEXITCODE
Get-Content "$z/before.log" -Tail 16
if($r -ne 1){throw "Unexpected baseline $r"}
} finally { $env:PYTHONPATH=$savedPath }
}
Invoke-SerialLab {
uv run --no-sync pytest -q tests/test_ui_values.py tests/test_playwright_wait.py tests/test_fingerprint_reuse.py --tb=short -p no:cacheprovider --basetemp="$z/tmp/fields" *> "$z/fields.log"
$r=$LASTEXITCODE
Get-Content "$z/fields.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync pytest -q tests/test_ui_values.py -k "uses_browser_geometry or lose_a_duplicate or accepts_native_state or hidden_parent_cannot" --tb=short -p no:cacheprovider --basetemp="$z/tmp/extend" *> "$z/extend.log"
$r=$LASTEXITCODE
Get-Content "$z/extend.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
$savedPath=$env:PYTHONPATH
try {
$env:PYTHONPATH="$z/9f0456a/src"
@"
import testence, pytest, sys
from pathlib import Path
assert Path(testence.__file__).resolve().parent.parent==Path(r'$z/9f0456a/src')
raise SystemExit(pytest.main(sys.argv[1:]))
"@ | uv run --no-sync python -B - -q tests/test_ui_values.py -k "hidden_parent_cannot_report_its_own_visibility" --tb=short -p no:cacheprovider --basetemp="$z/tmp/frame-red" *> "$z/frame-red.log"
$r=$LASTEXITCODE
Get-Content "$z/frame-red.log" -Tail 16
if($r -ne 1){throw "Unexpected baseline $r"}
} finally { $env:PYTHONPATH=$savedPath }
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/../ND-LAB-66/matrix.py" "$z" *> "$z/matrix.log"
$r=$LASTEXITCODE
Get-Content "$z/matrix.log" -Tail 15
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync ruff check "$d" --fix
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
uv run --no-sync ruff format "$d"
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync ruff check "$d"
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
foreach($fault in 'hidden','replacement','getter','duplicate'){
    foreach($rev in 'old','new'){
        $name="$fault-$rev"
        uv run --no-sync python -B "$d/proof.py" "$z" $rev $name 4 $fault *> "$z/$name.log"
        $r=$LASTEXITCODE
        Get-Content "$z/$name.log" |Select-String '^session-|^requests'
        if($rev -eq 'old' -and $r){throw "Unexpected baseline $name"}
        if($rev -eq 'new' -and ($r -ne 1 -or (Test-Path "$z/$name/result.json") -or !(Test-Path "$z/$name/ci.json"))){throw "Unexpected outcome $name"}
    }
}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/proof.py" "$z" damaged *> "$z/damaged.log"
$r=$LASTEXITCODE
Get-Content "$z/damaged.log" -Tail 15
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/proof.py" "$z" *> "$z/pairs.log"
$r=$LASTEXITCODE
Get-Content "$z/pairs.log" -Tail 15
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/proof.py" "$z" report *> "$z/orders.log"
$r=$LASTEXITCODE
Get-Content "$z/orders.log" -Tail 15
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/proof.py" "$z" damaged *> "$z/strict.log"
$r=$LASTEXITCODE
Get-Content "$z/strict.log" -Tail 15
if($r){exit $r}
}
Invoke-SerialLab {
@"
from copy import deepcopy
from pathlib import Path
import sys
sys.path.insert(0,r'$d')
from proof import rejected,scoped
root=Path(r'$z')/'duplicate-new'
base=scoped.base
url=base.read(root/'testence.json')['base_url']
sample=next(base.attempts(root/'runs/session-duplicate-new'))
assert __debug__ and rejected(sample,'duplicate',url)
for defect in ('missing','api','skip','retarget','source','action','worker','verdict'):
    ev=deepcopy(sample)
    start,end=[e for e in ev if e['kind'] in ('step.start','step.end') and e['step']=='s5']
    proof,=[e for e in ev if e.get('assertion_id')=='after']
    if defect=='missing':ev.remove(proof)
    if defect=='api':end.update(kind='api.request',method='POST',url=url+'/save',status=200)
    if defect=='skip':end['operation']['dispatch']='not_called'
    if defect=='retarget':start['target']="role='button' name='Cancel'"
    if defect=='source':proof['oracle_kind']='api'
    if defect=='action':start['operation']['method']='press'
    if defect=='worker':end['worker']='gw99'
    if defect=='verdict':proof['actual']={'error':'unrelated'}
    try:rejected(ev,'duplicate',url)
    except (AssertionError, ValueError):print('rejected',defect)
    else:raise AssertionError(defect)
"@ | uv run --no-sync python -B - *> "$z/alter.log"
$r=$LASTEXITCODE
Get-Content "$z/alter.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
@"
import json,sys
from pathlib import Path
from statistics import median
sys.path.insert(0,r'$d/../ND-LAB-63')
from results import describe,DELAYS
root=Path(r'$z')
data=json.loads((root/'summary.json').read_bytes())['rows']
for delay in DELAYS:
    for rev,rows in data.items():
        samples=[r for r in rows if r['delay']==delay]
        print(delay,rev,describe(samples))
"@ | uv run --no-sync python -B - *> "$z/timing.log"
$r=$LASTEXITCODE
Get-Content "$z/timing.log" -Tail 10
if($r){exit $r}
}
$env:NO_PROXY=$original
Invoke-SerialLab {
$dirs='src','tests','bench','scripts','examples',$d
uv run --no-sync ruff format --check @dirs
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync ruff check @dirs
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync mypy src scripts
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync pytest -q tests/test_documentation.py -p no:cacheprovider --basetemp="$z/tmp/first-docs" --tb=short *> "$z/first-docs.log"
Get-Content "$z/first-docs.log" -Tail 4
if($LASTEXITCODE){exit $LASTEXITCODE}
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
$env:NO_PROXY='127.0.0.1,localhost'
Invoke-SerialLab {
uv run --no-sync python -B "$d/segments.py" "$z" *> "$z/segments.log"
$r=$LASTEXITCODE
Get-Content "$z/segments.log" -Tail 15
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/read.py" "$z" *> "$z/read.log"
$r=$LASTEXITCODE
Get-Content "$z/read.log" -Tail 15
if($r){exit $r}
}
$env:NO_PROXY=$original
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
```

Итоговая проверка Ruff охватила 444 файла, mypy — 141 исходный файл.
14 тестов документации прошли за 0,90 с.
