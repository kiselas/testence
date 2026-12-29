# ND-LAB-66 · Уникальность видимого поля в области CSS

27 декабря 2026 года, ветка `codex/nextdish-observation-lab`, база
`740727c`. В [ND-LAB-65](../ND-LAB-65/README.md) на этой ветке зафиксировано
19 ложных подтверждений точного значения из 80 динамических проверок
CSS. До замены механизма проверить область применимости по фактической
строке Playwright, совпадение множества полей на вложенных и теневых
деревьях и отказы на дубликате и смене селектора. Проверить чтения на
больших страницах и живые заказы на четырёх воркерах. Не менять значение,
видимость, срок, повторные действия и независимое чтение.

## Решение

[Движок](../../../../src/testence/engine/playwright_cdp.py) для одного
поддержанного CSS-селектора в основной странице теперь ищет все
совпадения и проверяет видимость и нативное значение синхронно в одном
вызове браузера. Каждая проба заново обходит документ и открытые теневые
деревья. Подходящий предок хоста распространяет область на его открытое
дерево. На самом элементе область начинается с родителя. Одна цель под
двумя подходящими предками остаётся одной целью. Скрытый дубликат
внутри области делает проверку неоднозначной. Локатор не восстанавливается
автоматически, результат чтения не сохраняется для повторного использования.

[Граница](../../../../src/testence/engine/playwright_wait.py) — Playwright
1.62.0, один составной CSS-селектор из простых ASCII-имён тега, классов
и ID, при необходимости один такой же родитель через `within`. Проверяется
и фактическое представление построенного локатора. Аргументы передаются
отдельно от кода JS. Для атрибутов CSS, псевдоклассов, пробелов,
экранирования, произвольных цепочек, позиций, фреймов, других версий
и обёрток оставлен прежний механизм. Для этих ветвей остаётся риск изменения
DOM после выбора массива. Отдельная диагностика после шага сохраняется.
Проверка не рассчитана на подмену встроенных прототипов страницы.
Описание в [RU](../../../ru/reference.md) и [EN](../../../en/reference.md).

## Согласованность

Windows 11 build 26300, CPython 3.13.11, Playwright 1.62.0, Chromium
Headless Shell 151.0.7922.34 в сравнительных запусках. В регрессии
по умолчанию Chromium. Только 127.0.0.1 и локальная разметка. У каждого
браузерного или тяжёлого запуска исключительная блокировка, отладочный порт 0.

[Шесть контролей](../../../../tests/test_ui_values.py) поменяли цель между
созданием массива и вызовом проверки. Отдельно проверены дубликат,
смена класса и дубликат в Shadow DOM, с областью и без. На `740727c`
все шесть ошибочно завершили утверждение без StepFailed (2,64 с).
Новый путь отклонил все шесть. Тест позднего ответа теперь задерживает
и прямую оценку страницы. Срок и ожидаемый статус отказа сохранены.
180 тестов поля, адаптера и диагностики прошли за 26,64 с.

[Динамический опыт](../ND-LAB-65/race.py) повторён без изменения
последовательности обновления. На CSS, CSS внутри секции и testid
по 30 дубликатов, 10 смен селектора, 8 статических контролей.
Все 144 подтверждения отклонены. Для CSS с учётом обеих форм обращения
получено 0 из 80 ложных динамических успехов против 19 из 80 ранее.
Ложная выдача зависит от момента обновления. Фиксированная граница
в тестах выше проверяет тот же дефект независимо от скорости машины.

[Сравнение с Playwright](matrix.py) включает 13 вариантов разметки,
7 областей, 5 CSS-селекторов. Проверены несколько секций, вложенные
подходящие контейнеры, совпадение самой области с полем, скрытый дубликат,
несколько уровней Shadow DOM, закрытый корень и слот. В 455 сравнениях
вердикты на неизменном DOM совпали. Получены 310 missing, 54 ambiguous,
81 matched, 6 different и 4 hidden. Отдельно проверены количества
совпадений Playwright для каждого вердикта.

## Повторное чтение

60 пар с чередующимся порядком на каждый случай. Перед нужным полем
N других полей на той же странице. Оба варианта проверяют значение.
У старого варианта определение локатора уже построено. Измеряется весь
одиночный вызов Python до возврата ответа. Все числа в мс.

| N | Область | Медиана до / после | p95 до / после | Медиана разности |
|---:|---|---:|---:|---:|
| 3 | страница | 3,427 / 2,330 | 4,744 / 2,915 | −0,990 |
| 3 | секция | 3,567 / 2,175 | 4,652 / 3,094 | −1,302 |
| 1 000 | страница | 3,520 / 2,650 | 5,426 / 3,539 | −1,052 |
| 1 000 | секция | 4,088 / 2,784 | 5,266 / 4,124 | −1,299 |
| 10 000 | страница | 10,838 / 10,021 | 14,669 / 12,978 | −1,719 |
| 10 000 | секция | 12,145 / 10,191 | 14,992 / 12,456 | −1,876 |

## Заказы на четырёх воркерах

[Сценарий](scoped.py) расширяет форму ND-LAB-65. Вторая цель с правильным
значением filed находится вне секции. Внутри секции проверяется draft,
затем ввод Order и один доверенный Save. После POST заменяются кнопка
и поле, проверяются отпечатки новых узлов. `session.scale/save`,
`field/before` и `field/after`, Pending → Saved `visible/a.visible`,
свежее независимое чтение `stored/a.stored` и проверка пустоты после
очистки обязательны. Сохранены статическая проба ND-LAB-61 и проверка
тела каждой навигации ND-LAB-62. В каждом новом процессе четыре воркера,
отдельный контекст на заказ, никаких повторов действий.

Пилот `session-pilot`, 8 заказов, pytest 5,237 с. Для сравнения
`session-p{0..5}-{old,new}`, A — `740727c`, B — текущая реализация.
Сценарий, план, варианты и ожидаемые обращения совпадают. Во всех
12 запусках по 32 входа, 32 GET формы, 32 POST сохранения, 96 GET
состояния и 32 DELETE. Подтверждены 384 заказа и 1 536 утверждений.
Процесс включает старт, сервер, проверку канала, pytest, оценку
и завершение. Разности B − A. Время чтений и s6 суммарное по воркерам.

| Пара | Порядок | A, мс | B, мс | Δ процесса, мс | Δ pytest, мс | Δ чтений s6, мс | Δ всего s6, мс |
|---|---|---:|---:|---:|---:|---:|---:|
| p0 | AB | 11 246,8 | 10 551,1 | −695,7 | −687,6 | −212,9 | −141,1 |
| p1 | BA | 10 811,6 | 10 545,0 | −266,6 | −355,6 | −143,5 | +48,6 |
| p2 | AB | 10 513,0 | 10 346,8 | −166,2 | −85,3 | −135,5 | +97,3 |
| p3 | BA | 10 586,3 | 10 469,1 | −117,2 | −151,7 | −156,0 | −115,0 |
| p4 | AB | 10 456,0 | 10 297,7 | −158,3 | −59,2 | −146,2 | −21,9 |
| p5 | BA | 10 472,5 | 10 430,6 | −41,9 | +21,4 | −149,6 | −81,8 |

Новый процесс быстрее во всех шести парах. Медиана парных разностей
−162,2 мс, для pytest −118,5 мс, до конца оценки −113,6 мс. Это локальное
наблюдение для такой формы и нагрузки. Изменения старта и клика также
влияют на длительность процесса. Время непосредственно чтений сократилось
с 2 857,4 до 1 913,7 мс, сумма пауз выросла с 8 888,1 до 9 646,1 мс.
Число проб 542 → 554, промежуточный вердикт hidden 14 → 0.
Медиана парной разности суммы клика и s6 −1,65 мс.

| Задержка обновления, мс | Медиана s6 A / B, мс | p95 A / B, мс | Чтения A / B |
|---:|---:|---:|---:|
| 0 | 13,25 / 11,35 | 17,9 / 14,1 | 50 / 48 |
| 40 | 70,25 / 71,25 | 78,6 / 77,3 | 140 / 143 |
| 60 | 80,90 / 75,70 | 101,2 / 100,4 | 156 / 160 |
| 85 | 107,50 / 105,70 | 126,8 / 126,1 | 196 / 203 |
| Все | 73,75 / 73,90 | 111,8 / 122,7 | 542 / 554 |

**Ограничение.** В объединённой выборке p95 s6 вырос на 10,9 мс.
Его определяет элемент 183 из 192 по возрастанию. Все 10 самых долгих
шагов на каждой стороне имеют задержку обновления 85 мс. Из этих
48 заказов на A понадобилось пять чтений в 4 случаях, на B в 11.
Общий p95 попал на пятую пробу. Внутри группы 85 мс это соответствует
p80. Время ответа поля не улучшилось равномерно, даже с более быстрым
чтением. Периодичность и сроки в этом изменении сохранены.

## Отказы

Контроли `session-{hidden,replacement,getter,duplicate}-new` по 4 заказа.
Несмотря на filed за пределами секции, все 16 случаев отклонены на
`field/after`, s6. Проверки после отказа не засчитаны. В каждом запуске
4 входа, 4 GET формы, 4 POST сохранения, 8 GET состояния и 4 DELETE.
Код pytest 2, качества 10, процесса 1, ноль verified. Скрытое поле,
скрытая замена и собственный getter заняли 10 008,8–10 024,1 мс
при сроке 10 000 мс. Дубликат 27,2–102,7 мс. Первый расчёт отрицательного
контроля указал область только у s3 и отверг s6. Указали тот же полный
локатор у обоих шагов и пересчитали исходные журналы без перезапуска.

## Регрессия и артефакты

Изменение движка, тестов и справки — `f945412`. Проверены исходники
этой ревизии до коммита. Полный pytest `r-20261227-193014-b90a7b`
завершился за 2 253,02 с. Прошло 3 250 тестов. Два пропуска из-за
отсутствия права на символические ссылки в Windows и два из-за платформы
в test_process_tree. Одно предупреждение о параметре secret в имени
синтетического теста `test_pytest_id_escapes_are_a_known_form`.
Последний запуск примеров `r-20261227-200749-a26b5d` за 11,40 с,
5 прошли и 1 пропущен по маркеру demo_failure. Ruff и mypy прошли,
14 тестов документации прошли. После расширения [разбора](../ND-LAB-63/results.py)
и [генератора](../ND-LAB-65/orders.py) пересчёт сохранил прежние
`summary.json` опытов 63, 64 и 65.

Сырые данные остаются локально. Каталог `outputs/nd-lab66/` содержит
`before.log`, `fields.log`, `race.log`, `matrix.json`, `pairs.log`,
`times.json`, `summary.json`, `timing.log`, `tails.log`, `negative.log`,
`reader.log`, `full.log`, `examples.log` и `final-docs.log`.
Журналы под `p*-*/runs/session-*/run-gw*.jsonl`. Последний отрицательный
контроль `duplicate-new/runs/session-duplicate-new`. Полный прогон и примеры
в `runs/<id>`. Сценарии синтетические. О качестве реального продукта по ним
судить нельзя.

## Воспроизведение

Из корня этой рабочей копии с новым каталогом результатов. Блок перечтения
старых журналов требует сохранённых исходных опытов 63–65. Пересчитать
только пары без повторного запуска можно командой
`Invoke-SerialLab { uv run --no-sync python -B "$d/scoped.py" "$z" report }`.

```powershell
$ErrorActionPreference='Stop'
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-27/ND-LAB-66'
$z="$PWD/outputs/nd-lab66"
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
base=Path(r'$z')/'740727c'
base.mkdir()
archive=base/'snapshot.zip'
subprocess.run(['git','archive','--format=zip','--output='+str(archive),'740727c','src'],check=True)
with zipfile.ZipFile(archive) as f:
    assert f.comment.decode().startswith('740727c')
    f.extractall(base)
"@ | uv run --no-sync python -B -
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
$files='src/testence/engine/playwright_cdp.py','src/testence/engine/playwright_wait.py','tests/test_ui_values.py','tests/test_playwright_wait.py',$d,"$d/../ND-LAB-65/orders.py","$d/../ND-LAB-63/results.py"
uv run --no-sync ruff format @files
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync ruff check @files --fix
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/../ND-LAB-65/race.py" "$PWD/src" *> "$z/race.log"
$r=$LASTEXITCODE
Get-Content "$z/race.log" -Tail 15
if($r){exit $r}
}
Invoke-SerialLab {
$savedPath=$env:PYTHONPATH
try {
$env:PYTHONPATH="$z/740727c/src"
@"
import testence, pytest, sys
from pathlib import Path
assert Path(testence.__file__).resolve().parent.parent==Path(r'$z/740727c/src')
raise SystemExit(pytest.main(sys.argv[1:]))
"@ | uv run --no-sync python -B - -q tests/test_ui_values.py -k css_field_checks_the_current_match_set --tb=short -p no:cacheprovider --basetemp="$z/tmp/before" *> "$z/before.log"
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
uv run --no-sync python -B "$d/matrix.py" "$z" *> "$z/matrix.log"
$r=$LASTEXITCODE
Get-Content "$z/matrix.log" -Tail 15
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/scoped.py" "$z" new pilot 8 clean *> "$z/pilot.log"
$r=$LASTEXITCODE
Get-Content "$z/pilot.log" -Tail 15
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/scoped.py" "$z" *> "$z/pairs.log"
$r=$LASTEXITCODE
Get-Content "$z/pairs.log" -Tail 15
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/scoped.py" "$z" report *> "$z/report.log"
$r=$LASTEXITCODE
Get-Content "$z/report.log" -Tail 15
if($r){exit $r}
}
Invoke-SerialLab {
foreach($fault in 'hidden','replacement','getter','duplicate'){
    $name="$fault-new"
    uv run --no-sync python -B "$d/scoped.py" "$z" new $name 4 $fault *> "$z/$name.log"
    $r=$LASTEXITCODE
    Get-Content "$z/$name.log" |Select-String '^session-|^requests'
    if($r -ne 1 -or (Test-Path "$z/$name/result.json") -or !(Test-Path "$z/$name/ci.json")){throw "Unexpected outcome $name"}
}
@"
import sys
from pathlib import Path
sys.path.insert(0,r'$d')
from scoped import base, FIELD
base.INTENTS[2]=base.INTENTS[5]=f"expect exact visible value at {FIELD}"
base.negative(Path(r'$z'), revisions=('new',))
"@ | uv run --no-sync python -B - *> "$z/negative.log"
$r=$LASTEXITCODE
Get-Content "$z/negative.log" -Tail 10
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
for rev in data:
    notes=[e for f in root.glob('p*-'+rev+'/runs/*/run-gw*.jsonl') for e in map(json.loads,f.read_bytes().splitlines()) if "states" in e]
    assert len(notes)==192
    print(rev,'hidden',sum("hidden" in e['states'] for e in notes))
pairs=list(zip(data['old'],data['new'],strict=True))
print('click+field',median((b['click']+b['ms'])-(a['click']+a['ms']) for a,b in pairs))
"@ | uv run --no-sync python -B - *> "$z/timing.log"
$r=$LASTEXITCODE
Get-Content "$z/timing.log" -Tail 12
if($r){exit $r}
}
Invoke-SerialLab {
@"
from pathlib import Path
import json
from collections import Counter
import math
rows = json.loads((Path(r'$z')/'summary.json').read_bytes())['rows']
for mode,samples in rows.items():
    top=sorted(samples,key=lambda r:r['ms'])
    cut=math.ceil(len(top)*0.95)-1
    print(mode,cut+1,top[cut]['ms'],Counter((r['delay'],r['reads']) for r in top[cut:]))
    for delay in (0,40,60,85):
        group=[r for r in top if r['delay']==delay]
        print(delay,group[math.ceil(.8*len(group))-1]['ms'],Counter(r['reads'] for r in group),len([r for r in group if r['ms']>110]))
"@ | uv run --no-sync python -B - *> "$z/tails.log"
$r=$LASTEXITCODE
Get-Content "$z/tails.log"
if($r){exit $r}
}
$env:NO_PROXY=$original
Invoke-SerialLab {
@"
import json,sys
from pathlib import Path
sys.path.insert(0,r'$d/../ND-LAB-63')
from results import report,negative
for number in (63,64):
    root=Path('outputs/nd-lab'+str(number))
    before=json.loads((root/'summary.json').read_bytes())
    if number==63:
        report(root)
    else:
        report(root,revisions=('old','new'),pairs=6)
        negative(root,revisions=('new',))
    assert json.loads((root/'summary.json').read_bytes())==before
    print('same',number)
sys.path.insert(0,r'$d/../ND-LAB-65')
import analyze
root=Path('outputs/nd-lab65')
before=json.loads((root/'summary.json').read_bytes())
analyze.report(root)
assert before==json.loads((root/'summary.json').read_bytes())
print('same',65)
"@ | uv run --no-sync python -B - *> "$z/reader.log"
$r=$LASTEXITCODE
Get-Content "$z/reader.log" -Tail 5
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
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/full" --tb=short -rs --durations=12 *> "$z/full.log"
$r=$LASTEXITCODE
Get-Content "$z/full.log" -Tail 18
if($r){exit $r}
uv run --no-sync pytest examples -q --testence-headless -p no:cacheprovider --basetemp="$z/examples" --tb=short -rs *> "$z/examples.log"
Get-Content "$z/examples.log" -Tail 6
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
$dirs='src','tests','bench','scripts','examples',$d,"$d/../ND-LAB-65/orders.py","$d/../ND-LAB-63/results.py"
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
```

## Дальше

В соседней ревизии `367ef28` (S8-468) проверить 58 ожидаемых провалов
и по 390 троек на трёх seed для совместной проверки строки. Сопоставить
паузы, обращения к движку и время обнаружения замены. Задержать успешный
ответ за пределами срока и проверить, что он не меняет последний
своевременный результат. Не менять частоту опроса до сверки этих данных.
