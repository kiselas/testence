# ND-LAB-67 · Когда видна замена строки

27 декабря 2026 года. Ветка `codex/nextdish-observation-lab`, база
`389cf9e`. Источник гипотезы — S8-468, ревизия
`367ef285d4689cb9164aaba4c01e19e67acdfcd5` ветки `codex/outcome-scopes`,
`docs/audits/2026-12-23/playwright-diagnostics/row-cost.md`. В 12 архивных
проверках на несовпадении 89,08% времени заняли паузы. Эти данные из
отчёта соседней сессии. Прямого доступа к её стенду не требовалось.

Проверяем, обнаруживает ли серия из шести коротких пауз замену быстрее
прежней последовательности и укладывается ли p95 после замены в 40 мс.
Дополнительно проверяем цену постоянного несовпадения, дубликаты и ответ
после срока. Частота опроса в продукте не меняется.

## Условия

Windows 11 build 26300, CPython 3.13.11, Playwright 1.62.0, Chromium
151.0.7922.34, канал chromium, без окна, с трассировкой. Одна страница
с локальным HTML. Как в S8-468, один воркер и нагрузка основного потока
страницы 6 мс каждые 30 мс в pressure и remount. Измеряется проверка
`Actions.expect_together` вместе с записью доказательств, без старта
движка. Нельзя переносить её время на полный цикл с четырьмя воркерами.
Данные [замеров целого процесса](../ND-LAB-66/README.md) относятся
к отдельным заказам с проверкой поля.

Внутри рабочей копии распакованы из git archive только исходники, тесты,
pyproject.toml и лаборатория together. Код браузера и сценариев S8-468
в снимке неизменён. Перед каждым запуском сверяется каталог импорта.
[Обвязка](rows.py) сохраняет исходный контроль ui_steps. Сверх него сверяет
точный набор случаев, по три проверки в заданном порядке для плана rows
и требования reward, источник ui, шаг s1, группу offer, цели, значения и исходы.
Поля status, caption и available должны подтвердить Ready, Use и доступность
одной кнопки. Присутствие скрытого дубликата ломает две проверки
кнопки, отключённая кнопка — только available.

## Задержка ответа

[Контроль](late.py) получает настоящий ответ Playwright `row,v0,v1` для
отключённой кнопки, затем включает её в синтетической разметке.
Следующий настоящий ответ `row,v0,v1,v2` доставляется в обработчик
после срока 250 мс. Искусственная задержка относится к передаче
уже полученных данных. Во всех шести случаях последнее своевременное
наблюдение сохранилось. Два утверждения прошли, available завершилось
с mismatch. Одна зачтённая проба, одна пауза, один поздний ответ, ноль
тайм-аутов драйвера на каждый случай. По часам движка 264,5–269,8 мс.
Последний случай `mismatch-late-5`, шаг s1, журнал
`outputs/nd-lab67/late/r-20261227-200918-478256/run.jsonl`.

## Как считали задержку

В каждом из трёх запусков с seed 225–227 проверено 390 групп из трёх
утверждений. Десять прогревов в каждом режиме входят в проверку
доказательств и исключены из замера. На seed и режим приходится
100 коротких замен через 55–145 мс, 10 готовых строк и 10 длинных
замен через 375–525 мс. Сначала кнопка блокируется, затем вся строка
заменяется новой с доступной кнопкой. Порядок трёх режимов перемешан
внутри каждой тройки. [Разбор](stats.py) воспроизводит исходную
последовательность задержек и режимов, сверяет полноту и номера
проб. Используется p95 по ближайшему рангу вверх.

* baseline — паузы 12, 24, затем 40 мс.
* cap12 — пауза ограничена 12 мс до конца.
* burst — шесть пауз до 12 мс, далее до 40 мс, действующий режим в снимке.
  Сокращение последней паузы у границы срока сохранено во всех режимах.

Исходный lag равен времени проверки на стороне Python минус фактическое
время от установки таймера до замены в браузере. Вызов проверки
начинается уже после возврата команды установки таймера. Дополнительно
зафиксированы моменты начала и конца этой команды и момент возврата
проверки. Если длительности по двум монотонным часам сопоставимы,
то вычитание времени браузера из интервалов от конца и начала команды
даёт нижнюю и верхнюю оценки задержки до возврата в Python. Начала
отсчёта разных часов друг из друга не вычитались. Итог включает
диагностику и запись после получения ответа, поэтому не равен времени
одного запроса селектора.

## Результаты

| Тип замены | Режим | N | Медиана шага, мс | p95 шага, мс | p95 lag, мс | Оценки p95, мс | Чтения | Паузы |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Короткая | baseline | 300 | 166,80 | 190,62 | 73,80 | 73,81–80,35 | 1 081 | 781 |
| Короткая | cap12 | 300 | 138,81 | 183,58 | 47,67 | 47,68–53,99 | 1 233 | 933 |
| Короткая | burst | 300 | 136,90 | 183,36 | 45,41 | 45,42–52,63 | 1 237 | 937 |
| Длинная | baseline | 30 | 501,90 | 608,90 | 76,38 | 76,38–86,51 | 276 | 246 |
| Длинная | cap12 | 30 | 491,55 | 571,51 | 45,66 | 45,66–52,97 | 432 | 402 |
| Длинная | burst | 30 | 516,28 | 592,93 | 74,25 | 74,26–80,82 | 340 | 310 |
| Готова | baseline | 30 | 25,77 | 31,37 | — | — | 30 | 0 |
| Готова | cap12 | 30 | 24,88 | 30,18 | — | — | 30 | 0 |
| Готова | burst | 30 | 26,18 | 29,90 | — | — | 30 | 0 |

**Цель 40 мс не достигнута.** На коротких заменах p95 lag у burst по
seed равен 43,73, 43,45 и 45,95 мс. В 205 из 300 сравнений с baseline
задержка меньше. Медиана парной разности −10,03 мс. Суммарно 3 964,88 мс
экономии времени проверок при 156 дополнительных чтениях. Паузы заняли
23 281,93 вместо 28 276,29 мс, чтения 13 555,37 вместо 12 658,27 мс.
У burst среднее время вызова паузы — 24,85 мс, чтения — 10,96 мс.
За вычетом этих двух интервалов остаётся медиана 15,44 мс на шаг
и 13,65 мс даже для готовой строки. Эта разность включает работу
до и после опроса. Её нельзя целиком отнести к обработке ответа.

На длинных заменах cap12 относительно burst даёт экономию 18,33 мс
по средней парной разности lag. Требуется 432 чтения вместо 340.
Всего 30 пар. Постоянный cap12 не применяем. Положительные серии
без поздних ответов и тайм-аутов, все 1 170 троек проверены, включая
прогрев. В каждой из 90 готовых измеренных строк ровно одна проба.

## Отказы и проверка журналов

В pressure проверены все 58 ожидаемых провалов. Задержка до появления
скрытого дубликата 45–370 мс, время его существования 130 мс.
Для постоянной ошибки срок 1 000 мс. Длительности ниже включают
подготовку наблюдения и завершение шага.

| Дефект | Режим | N | p95 шага, мс | Чтения | Принятые пробы | Поздние | Тайм-ауты | Паузы |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Дубликат | baseline | 24 | 439,60 | 109 | 109 | 0 | 0 | 85 |
| Дубликат | burst | 24 | 424,22 | 135 | 135 | 0 | 0 | 111 |
| Постоянная ошибка | baseline | 5 | 1 027,46 | 85 | 83 | 1 | 1 | 83 |
| Постоянная ошибка | burst | 5 | 1 026,62 | 95 | 92 | 2 | 1 | 92 |

В копиях журнала late отдельно удалили утверждение, дублировали его
вместо другого, подменили источник ui на api, метод, цель, вердикт,
требование или убрали целый случай. Все восемь повреждений отклонила
проверка [этого опыта](rows.py). Это проверка лабораторного разбора.
Она не доказывает, что каждое из повреждений отклонит штатный оценщик.

## Проверки и продолжение

232 теста на снимке S8-468 прошли за 16,65 с. Проверены затраты, пробы,
совместные наблюдения, исходы ожиданий и вывод отчёта. Полного прогона
этой соседней ветки не выполняли. Изменения в нашей ветке только
в этом каталоге аудита. Для движка своей ветки последняя полная
регрессия в [ND-LAB-66](../ND-LAB-66/README.md).
При подготовке Ruff указал на порядок импортов в двух новых скриптах.
Исправлено перед запусками. Каталог `outputs/nd-lab67/` хранит
`367ef28/snapshot.zip`, `row-tests.log`, `late.log`, `late/trace.zip`,
`pressure.log`, `225.log`–`227.log`, `*-windows.json`, `stats.json`,
`pairs.log`, `defects.log` и `docs.log`. Последний опыт замены с seed 227.
Журналы временных сценариев проверены до закрытия временного каталога.
Для пересчёта по сохранённым данным достаточно
`Invoke-SerialLab { uv run --no-sync python -B "$d/stats.py" "$z" }`.

Следующая гипотеза — измерить отдельно время до первого чтения,
до вызова и после возврата последнего get_attribute, затем до окончания
шага. Сопоставить трассировку и расходы на отпечаток без пропуска
диагностики. Проверить, какая часть p95 относится к уже полученному
ответу. Критерий прежний, ниже 40 мс при сохранении проверок, отказов
и числа воркеров.

## Воспроизведение

Запуск из корня этой рабочей копии с новым каталогом данных.
В листинге приведены команды для итогового кода.

```powershell
$ErrorActionPreference='Stop'
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-27/ND-LAB-67'
$z="$PWD/outputs/nd-lab67"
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
base=Path(r'$z')/'367ef28'
base.mkdir()
revision='367ef285d4689cb9164aaba4c01e19e67acdfcd5'
archive=base/'snapshot.zip'
subprocess.run(['git','archive','--format=zip','--output='+str(archive),revision,'src','tests','pyproject.toml','docs/audits/2026-12-23/together'],check=True)
with zipfile.ZipFile(archive) as f:
    assert f.comment.decode()==revision
    f.extractall(base)
"@ | uv run --no-sync python -B -
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
uv run --no-sync ruff format "$d"
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync ruff check "$d"
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
uv run --no-sync ruff check "$d" --fix
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
$base="$z/367ef28"
$saved=$env:PYTHONPATH
try {
    $env:PYTHONPATH="$base/src"
    $tests='row_cost','row_samples','ui_together','wait_outcomes','inspect_timing' | ForEach-Object {"$base/tests/test_$_.py"}
@"
from pathlib import Path
import testence, pytest, sys
assert Path(testence.__file__).resolve().parent.parent == Path(r'$base/src')
raise SystemExit(pytest.main(sys.argv[1:]))
"@ | uv run --no-sync python -B - -q @tests --testence-headless --basetemp="$z/tmp/row-tests" -p no:cacheprovider --tb=short -rs *> "$z/row-tests.log"
    $r=$LASTEXITCODE
    Get-Content "$z/row-tests.log" -Tail 10
    if($r){exit $r}
} finally { $env:PYTHONPATH=$saved }
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/late.py" "$z" *> "$z/late.log"
$r=$LASTEXITCODE
Get-Content "$z/late.log" -Tail 15
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/rows.py" "$z" pressure *> "$z/pressure.log"
$r=$LASTEXITCODE
Get-Content "$z/pressure.log" -Tail 12 | ForEach-Object { $_.Substring(0,[Math]::Min(155,$_.Length)) }
if($r){exit $r}
}
Invoke-SerialLab {
foreach($seed in 225,226,227){
    uv run --no-sync python -B "$d/rows.py" "$z" $seed *> "$z/$seed.log"
    $r=$LASTEXITCODE
    Get-Content "$z/$seed.log" -Tail 6 | ForEach-Object { $_.Substring(0,[Math]::Min(165,$_.Length)) }
    if($r){exit $r}
}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/stats.py" "$z" *> "$z/stats.log"
$r=$LASTEXITCODE
Get-Content "$z/stats.log" -Tail 15
if($r){exit $r}
}
Invoke-SerialLab {
@"
import json,sys
from copy import deepcopy
from pathlib import Path
sys.path.insert(0,r'$d')
from rows import check
root=Path(r'$z')
src=root/'367ef28'
sys.path[:0]=[str(src/'src'),str(src/'docs/audits/2026-12-23/together')]
import measure,testence
assert __debug__ and Path(testence.__file__).resolve().parent.parent == src/'src'
path,=(root/'late').glob('r-*/run.jsonl')
expected={f'mismatch-late-{i}' for i in range(6)}
check(path,expected,measure.FIELDS)
events=list(map(json.loads,path.read_bytes().splitlines()))
i,j,k=[n for n,e in enumerate(events) if e['kind']=='assertion'][:3]
for fault in ('missing','repeated','api','method','target','late-pass','claim','omit-case'):
    altered=deepcopy(events)
    if fault=='missing':del altered[i]
    if fault=='repeated':altered[j]=altered[i]
    if fault=='api':altered[i]['oracle_kind']='api'
    if fault=='method':altered[i]['expected']['check']='expect_enabled'
    if fault=='target':altered[i]['expected']['target']=altered[j]['expected']['target']
    if fault=='late-pass':altered[k]['outcome']='passed'
    if fault=='claim':altered[i]['claim_id']='other'
    if fault=='omit-case':altered=[e for e in altered if e.get('test')!='mismatch-late-0']
    file=root/f'altered-{fault}.jsonl'
    file.write_text(''.join(json.dumps(e)+'\n' for e in altered),encoding='utf-8')
    try:check(file,expected,measure.FIELDS)
    except AssertionError:print('rejected',fault)
    else:raise AssertionError(fault)
"@ | uv run --no-sync python -B - *> "$z/defects.log"
$r=$LASTEXITCODE
Get-Content "$z/defects.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
@"
from pathlib import Path
import sys
from statistics import median,mean
sys.path.insert(0,r'$d')
from stats import read,p95
root=Path(r'$z')
rows=[r for seed in range(225,228) for r in read(root,str(seed))]
for label,keep in [('short',lambda d:0<d<300),('ready',lambda d:d==0),('long',lambda d:d>300)]:
    triples=[{r['mode']:r for r in rows[i:i+3]} for i in range(0,len(rows),3) if keep(rows[i]['delay'])]
    assert len(triples)==(300 if label=='short' else 30)
    for mode in ('baseline','cap12','burst'):
        samples=[t[mode] for t in triples]
        rest=[r['elapsed']-(r['read_us']+r['pause_us'])/1000 for r in samples]
        print(label,mode,'other median/p95',round(median(rest),3),p95(rest),'read ms/call',round(sum(r['read_us'] for r in samples)/sum(r['samples'] for r in samples)/1000,3),'pause ms/call',round(sum(r['pause_us'] for r in samples)/max(1,sum(r['pauses'] for r in samples))/1000,3))
    if label!='ready':
        for mode in ('baseline','cap12'):
            delta=[t['burst']['lag']-t[mode]['lag'] for t in triples]
            print(label,'burst minus',mode,'median/mean/wins',round(median(delta),3),round(mean(delta),3),sum(d<0 for d in delta))
"@ | uv run --no-sync python -B - *> "$z/pairs.log"
$r=$LASTEXITCODE
Get-Content "$z/pairs.log" -Tail 16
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

Проверки после записи отчёта прошли. Ruff проверил 444 файла, mypy —
141 исходный файл, 14 тестов документации прошли за 0,77 с.
