# ND-LAB-65 · Повторное построение локатора и паузы Python

27 декабря 2026 года. Ветка `codex/nextdish-observation-lab`, база
`4dfa3a8`. После [ND-LAB-64](../ND-LAB-64/README.md).
В S8-465 повторно используется определение локатора внутри шага. Сравнить
снимки `5709ea6` и `0827520` на четырёх воркерах. Измерить отдельно
построение локатора при повторе и без него, время запросов к драйверу
и пересечение со сборкой мусора Python. Сборщик сохраняет обычные
настройки. Обязательно проверить отказы при дубликате и замене цели.
Для полного цикла сравнить также запуски без дополнительных наблюдателей.

## Как проводился опыт

Windows 11 build 26300, CPython 3.13.11, Playwright 1.62.0, Chromium
Headless Shell 151.0.7922.34. В этой рабочей копии распакованы архивы
двух коммитов `codex/outcome-scopes` в игнорируемый каталог. Сторона A
`5709ea6`, B `0827520`. [Код](orders.py) использует контроллер и
воркеры из одного снимка. У каждого запуска отдельный процесс, четыре
воркера, по новому контексту на заказ. Только 127.0.0.1, без NextDish,
все браузерные вызовы под исключительной блокировкой с
`TESTENCE_DEBUG_PORT=0`.

В `session.scale/save` на странице есть лишние поле и кнопка с теми
же именами за пределами `section.panel`. Действия выполняются по роли
внутри секции. Обработчик доверенного клика заменяет кнопку на узел с
ID replaced, после сохранения заменяет поле draft на filed с задержкой
0, 40, 60 или 85 мс. [Разбор](analyze.py) требует новые ID в отпечатках,
проверяет все семь шагов и их исполнителей, видимость поля, привязки
`field/before` и `field/after`, Pending → Saved `visible/a.visible` и
отдельный GET состояния `stored/a.stored`. Сохранены статическая проба
и проверка каждого ответа навигации. В журнале 44 раза перед успешным
чтением нового поля встретился статус hidden. Так же обозначается узел,
который уже убрали из DOM. Для этой модели [проверка](../ND-LAB-63/results.py)
требует последнюю пару hidden, matched при таком переходе и независимо
проверяет ID замены. В прежних сериях условие не менялось. Повторный расчёт
обеих исходных сводок ND-LAB-63 и ND-LAB-64 дал прежние значения.

Обе группы включают измеритель s6 из ND-LAB-63. В clock добавлены
[наблюдатели](probe.py) Python в каждом воркере. Отмечаются только
внешние границы `_locate`, число рекурсивных вызовов для родителя и
совпадение возвращённого объекта по слабой ссылке. Вызов
`Channel._inner_send` включает отправку и ожидание ответа от Playwright.
Это время может включать работу браузера, очереди и доставку, отделить
чистое время сети по нему нельзя. Не записываются параметры и содержимое
ответов. Времена сравниваются только внутри одного воркера. Сборка мусора
остаётся включённой с исходными порогами 2000, 10, 10, наблюдение
работает с pytest_sessionstart до очистки конфигурации.

## Результаты

Пилот `session-pilot`, 8 заказов, pytest 7,104 с. Дальше 16 запусков
`session-{plain,clock}{0..3}-{5709ea6,0827520}`. На 512 заказах
подтверждены 2 048 утверждений. Совпали хеши сценария, плана и привязок.
В каждом запуске 32 входа, 32 GET формы, 32 POST сохранения, 96 GET
состояния и 32 DELETE. Последний заказ серии относится к
`session-plain3-5709ea6`. Времена процесса в секундах от запуска Python
до завершения измерителя, вместе со статической пробой и остановкой
сервера. Разность B − A. В последней колонке сумма разностей по воркерам.

| Серия | Порядок | A | B | Δ процесса, с | Δ pytest, с | Δ поиска, мс |
|---|---|---:|---:|---:|---:|---:|
| plain0 | AB | 15,448 | 12,880 | −2,569 | −2,796 | — |
| clock0 | BA | 16,213 | 15,081 | −1,133 | −1,254 | −3,076 |
| clock1 | AB | 14,246 | 13,792 | −0,454 | −0,856 | −2,875 |
| plain1 | BA | 17,759 | 14,762 | −2,997 | −2,492 | — |
| plain2 | AB | 16,937 | 15,341 | −1,596 | −1,636 | — |
| clock2 | BA | 15,055 | 15,544 | +0,489 | +0,078 | −2,104 |
| clock3 | AB | 15,480 | 18,258 | +2,779 | +2,495 | −4,325 |
| plain3 | BA | 15,273 | 18,077 | +2,803 | +1,968 | — |

Медиана разности за процесс plain −2,082 с, clock +0,018 с. В clock
сумма времени построения сократилась во всех четырёх парах, медиана
−2,975 мс на 32 заказа. Вклад слишком мал, чтобы объяснить колебания
полного процесса на секунды. Числа включают влияние самого измерителя.
Устойчивого ускорения цикла не установлено. Медиана суммы клика и s6
уменьшилась с 131,55 до 129,25 мс в plain и с 130,00 до 123,45 мс в clock.
Верхние 5% стали медленнее по границе p95 (183,9 → 216,6 и 178,4 → 180,7 мс).

| Обращения за локатором | n на сторону | Медиана A / B, мкс | Сумма A / B, мс |
|---|---:|---:|---:|
| Первое во вложенном действии | 256 | 59,1 / 61,6 | 15,906 / 16,839 |
| Диагностика того же действия | 256 | 58,6 / 4,9 | 17,179 / 1,287 |
| Одиночное для поля CSS | 256 | 34,9 / 38,2 | 9,935 / 10,270 |
| Исключённое из повторного использования по testid | 512 | 43,7 / 47,3 | 23,612 / 25,856 |
| Всего | 1 280 | 47,1 / 44,5 | 66,631 / 54,252 |

Слабая ссылка совпала 256 раз на B и ни разу на A. В обоих случаях
каждый заказ выполнил fill, click, inputValue диагностики поля ввода и
отдельное чтение отпечатка кнопки. Вызовов evalOnSelectorAll на A 632,
на B 619. Расхождение в точности соответствует разнице числа свежих
чтений s6 (376 и 363). В первом черновике ожидали ещё один вызов на
каждый ввод. Разбор первого воркера показал, что диагностика вложенного
поля уже использует inputValue из S8-461. Исправили подсчёт и проверяем
обе операции отдельно. Ошибка импорта results после сортировки Ruff
устранена явным указанием каталога анализа. Повторно использованы
те же журналы.

## Сборка мусора и длинные ответы

32 сборки поколения 2 начались **после** последнего pytest_runtest_protocol
на каждом из 32 экземпляров воркера. У A медиана 41,24 мс, у B 38,56 мс,
максимум 47,52 мс. Пересечений сборки с построением локатора нет.
Вызовы драйвера пересекались со сборками младших поколений,
максимальное пересечение 11,19 мс. Время перекрытия не вычитали.

Было 12 вызовов newPage от 400 мс, 7 на A и 5 на B, максимум 767,22 мс.
Ни один не пересёкся с зарегистрированной сборкой. В том числе
`clock3-0827520` на gw2, 487,21 и 472,83 мс. Это другая операция,
чем медленное чтение ранее. Для самих evalOnSelectorAll максимум
53,84 и 74,60 мс. Эксперимент не отделяет источники задержек в драйвере
и браузере. Настройки сборщика оставляем прежними.

## Отрицательный контроль чтения

[Опыт](race.py) проверяет настоящий связанный `ex.expect_value`. В пределах
одной задачи страницы сначала добавляется второй экземпляр с draft.
В режиме rename у исходного поля также снимается совпадение с локатором.
Только потом исходному полю задаётся filed. Оно всё время подключено
к DOM. Ни в один момент нет единственного совпадения с filed. Каждый
успех проверен по утверждению и привязке UI и считается ошибкой.
Проверено итоговое состояние страницы. Изменение планируется с задержкой
1–5 мс или до начала чтения. Во всех трёх версиях по 24 статических
отказа верны. В таблице динамические ложные успехи из 30 дубликатов
и 10 смен селектора на адрес и версию.

| Локатор | A | B | Эта ветка `4dfa3a8` |
|---|---:|---:|---:|
| testid receipt | 6 / 1 | 4 / 2 | 0 / 0 |
| CSS input.receipt | 7 / 3 | 12 / 3 | 6 / 3 |
| Та же цель внутри section.panel | 6 / 2 | 10 / 4 | 7 / 3 |

Дефект присутствует до повторного использования локатора. Соотношение
срабатываний в этих коротких сериях зависит от момента обновления и
не измеряет относительную надёжность версий. Исправление ND-LAB-64
защитило обычный testid. Следующий приоритет — одновременно установить
совпадение, уникальность и значение для простых CSS и вложенной области.
Сверить выбор на открытых Shadow DOM, при скрытых дубликатах и за
пределами секции. До такой сверки не заменять сложные селекторы.

## Проверки и артефакты

98 тестов соседнего снимка `0827520` прошли за 8,83 с. В этой ветке
изменялись только скрипты аудита. Ruff проверил 446 файлов, mypy 141,
14 тестов документации прошли за 1,62 с. Полная регрессия этой версии
движка приведена в ND-LAB-64. Корень рабочей копии, свежий каталог
`outputs/nd-lab65`. В нём `focus.log`, `pairs.log`, `times.json`,
`report.log`, `summary.json`, `race-*.log`, `tail.log` и `reader.log`.
В каждом запуске `result.json`, `pytest.log`, `ci.json`,
`runs/session-<имя>/run-gw*.jsonl`, у clock также `clock-gw*.json`.
Проверка reader требует исходных каталогов серий 63 и 64. Команда
тестов снимка выполняется в отдельном процессе PowerShell.

```powershell
$ErrorActionPreference='Stop'
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-27/ND-LAB-65'
$z="$PWD/outputs/nd-lab65"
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
import subprocess, zipfile
from pathlib import Path
z = Path(r'$z')
for rev in ('5709ea6fa184ee581f9c78b91b6931d5aa7d658d','0827520e79df760ed594b7504c218ea15315a676'):
    target = z / rev[:7]
    target.mkdir()
    path = target / 'snapshot.zip'
    subprocess.run(['git','archive','--format=zip','--output='+str(path),rev,'src','tests','pyproject.toml'],check=True)
    with zipfile.ZipFile(path) as archive:
        assert archive.comment.decode() == rev
        archive.extractall(target)
    print(rev, (target / 'src/testence/__init__.py').is_file())
"@ | uv run --no-sync python -B -
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
uv run --no-sync ruff format $d "$d/../ND-LAB-63/results.py"
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync ruff check $d "$d/../ND-LAB-63/results.py" --fix
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/orders.py" "$z" 0827520 pilot 8 clock clean *> "$z/pilot.log"
$r=$LASTEXITCODE
Get-Content "$z/pilot.log" -Tail 15
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/orders.py" "$z" *> "$z/pairs.log"
$r=$LASTEXITCODE
Get-Content "$z/pairs.log" -Tail 16
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/analyze.py" "$z" *> "$z/report.log"
$r=$LASTEXITCODE
Get-Content "$z/report.log" -Tail 15
if($r){exit $r}
}
Invoke-SerialLab {
foreach($rev in '5709ea6','0827520','lab'){
    $source=if($rev -eq 'lab'){"$PWD/src"}else{"$z/$rev/src"}
    uv run --no-sync python -B "$d/race.py" $source *> "$z/race-$rev.log"
    $r=$LASTEXITCODE
    Get-Content "$z/race-$rev.log" -Tail 6
    if($r){exit $r}
}
}
Invoke-SerialLab {
@"
from pathlib import Path
import json
from collections import Counter
p=Path(r'$z')
for rev in ('5709ea6','0827520'):
    for mode in ('plain','clock'):
        rows=Counter()
        for f in p.glob(mode+'*-'+rev+'/runs/*/run-gw*.jsonl'):
            for e in map(json.loads,f.read_bytes().splitlines()):
                if 'states' in e:
                    rows['steps']+=1
                    rows['hidden']+=e['states'].count('hidden')
        print(rev,mode,dict(rows))
    records=[]
    for f in p.glob('clock*-'+rev+'/clock-gw*.json'):
        spans=json.loads(f.read_bytes())['spans']
        for k,m,start,end in (e for e in spans if e[0]=='request' and e[1]=='newPage'):
            if end-start>=400000000:
                overlap=sum(max(0,min(end,e[3])-max(start,e[2])) for e in spans if e[0]=='gc')
                records.append((f.parent.name,f.stem,round((end-start)/1e6,2),round(overlap/1e6,2)))
    print(records)
"@ | uv run --no-sync python -B - *> "$z/tail.log"
$r=$LASTEXITCODE
Get-Content "$z/tail.log" -Tail 6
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
"@ | uv run --no-sync python -B - *> "$z/reader.log"
$r=$LASTEXITCODE
Get-Content "$z/reader.log" -Tail 5
if($r){exit $r}
}
Invoke-SerialLab {
$dirs='src','tests','bench','scripts','examples',$d,"$d/../ND-LAB-63/results.py"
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
$rev='0827520'
$t="$z/$rev/tests"
$env:PYTHONPATH="$z/$rev/src;$z/$rev"
$env:TESTENCE_RUNS_ROOT="$z/runs-$rev"
@"
from pathlib import Path
import sys
sys.path.insert(0,r'$z/$rev')
import testence
assert Path(testence.__file__).resolve().parent.parent == Path(r'$z/$rev/src')
import pytest
raise SystemExit(pytest.main(sys.argv[1:]))
"@ | uv run --no-sync python -B - -q "$t/test_step_locator.py" "$t/test_scoped_field_fingerprint.py" "$t/test_field_sample.py" "$t/test_field_pacing.py" -p no:cacheprovider --basetemp="$z/tmp/focus" --tb=short -rs *> "$z/focus.log"
$r=$LASTEXITCODE
Get-Content "$z/focus.log" -Tail 14
if($r){exit $r}
}
```

Ближайшая повторная проверка в своей ветке со свежим браузером.

```powershell
Invoke-SerialLab { uv run --no-sync python -B "$d/race.py" "$PWD/src" }
```
