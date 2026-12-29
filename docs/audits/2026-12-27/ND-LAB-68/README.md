# ND-LAB-68 · Ответ Playwright и завершение проверки строки

27 декабря 2026 года, `codex/nextdish-observation-lab`, `9af87f3`.
Проверяем, где проходит задержка после замены строки из
[ND-LAB-67](../ND-LAB-67/README.md) и можно ли сократить её без изменения
запрошенной паузы. Соседняя S8-468 дала синтетическую разметку и план.
Для этого опыта в движке и оценщике используется код своей ветки.
Из `367ef28` распакован только measure.py. Работа на Windows 11 build
26300, CPython 3.13.11, Playwright 1.62.0, Chromium 151.0.7922.34.
Все тяжёлые серии последовательные под общей блокировкой с портом 0.

## Сценарий и контроль

[Проба](probe.py) заменяет всю строку и задаёт ей новый ID для каждой
проверки. Срок 1 000 мс, шесть первых пауз по 12 мс, затем 40 мс.
Сценарий rows / one, требование reward, группа offer, шаг s1. Доступность
кнопки, видимый текст Use и статус Ready должны совпасть одновременно.
Каждая замена сначала отключает прежнюю кнопку. В готовом варианте
замена синхронна. Сохраняется нагрузка 6 мс каждые 30 мс.
Для каждого шага сверяются порядок и содержимое утверждений
status, caption и available, ui_steps, последовательность флагов
всех чтений, метод, возвращённая операция и отпечаток именно новой
строки. У каждого готового случая одна проба и нет пауз.

Один воркер, локальная разметка, канал chromium. Пилот 228 с трассировкой
прошёл 46 случаев. Далее четыре seed 229–232, для каждого trace on и off
в порядке AB, BA, BA, AB. На пару из двух таймеров приходится одна и та
же задержка, порядок случайный. По 5 прогревов, 50 коротких замен
(55–145 мс), 10 готовых строк и 5 длинных замен (375–525 мс) на таймер
в запуске. Все 1 120 групп проверены, для времени исключено 80 прогревов.

* driver использует штатный Page.wait_for_timeout.
* loop — эксперимент в обвязке. Page._sync передаёт asyncio.sleep
  тому же циклу событий с тем же интервалом. Запрос паузы не отправляется
  в драйвер. В траектории loop нет событий waitForTimeout в trace.zip.
  Меняется диагностическая информация и используется внутренний интерфейс.
  Все запросы состояния и отпечатки при этом должны остаться в трассе.

[Разбор](phases.py) сверяет порядок вызовов в каждом trace.zip, пары
before и after, отсутствие ошибок и наличие снимков кадров. Для каждого
последнего getAttribute и evalOnSelectorAll сопоставляет время Python
со временем от startTime до endTime у драйвера. Разность включает
сериализацию, очереди, передачу и часть сбора трассы. Это не изолированное
время сети или рендерера. Для off в архиве нет часов драйвера.

## Короткая замена

Миллисекунды, 200 наблюдений в каждой строке. Границы p95 рассчитаны
как в [ND-LAB-67](../ND-LAB-67/README.md). Нижняя оценка от возврата
команды установки таймера и верхняя от её отправки, за вычетом
фактического времени до замены в браузере. В первом столбце времени
конец интервала — возврат последнего чтения, во втором — завершение
проверки. Сопоставимость хода часов предполагается.

| Трасса | Таймер | p95 до ответа | p95 до конца шага | Чтения | Средняя пауза | Медиана шага |
|---|---|---:|---:|---:|---:|---:|
| on | driver | 36,51–45,81 | 48,49–56,81 | 791 | 25,39 | 138,44 |
| on | loop | 31,40–38,70 | 44,00–51,96 | 861 | 19,90 | 134,50 |
| off | driver | 31,46–35,05 | 39,45–44,47 | 922 | 22,84 | 127,26 |
| off | loop | 30,66–33,98 | 37,95–41,33 | 920 | 22,53 | 128,81 |

При включённой трассе у driver среднее время паузы внутри драйвера
20,80 мс из 25,39 мс в Python. При loop меньше времени на паузу,
но на 70 чтений больше. По парной разности нижней оценки задержки
до конца шага loop выиграл 100 из 200 с медианой +0,014 мс.
Без трассы 109 из 200, медиана −0,67 мс. Ни одного возврата паузы
раньше запрошенного срока в этих сценариях. Ни один режим не подтвердил
верхнюю оценку p95 до конца шага ниже 40 мс.

Медианы этапов, мс. Показатели рассчитаны по отдельности и не обязаны
складываться в медиану итога. Записи включают три assertion и step.end.
step.start входит в интервал до первого чтения.

| Трасса | Таймер | До первого чтения | Последнее чтение | После ответа | Из них отпечаток | Записи | Остальное |
|---|---|---:|---:|---:|---:|---:|---:|
| on | driver | 2,51 | 10,78 | 14,57 | 11,37 | 2,99 | 0,19 |
| on | loop | 2,49 | 12,15 | 13,09 | 9,86 | 3,05 | 0,19 |
| off | driver | 2,38 | 7,54 | 7,59 | 4,31 | 3,03 | 0,18 |
| off | loop | 2,42 | 8,12 | 7,32 | 4,24 | 2,89 | 0,18 |

У driver с трассой внутри последнего чтения медианы 6,80 мс в драйвере
и 3,79 мс вне него. При получении отпечатка 5,68 и 3,90 мс соответственно.
Без трассы движок использует прямое чтение data-testid. С трассой
действует evaluate_all, так что влияние одного сбора трассы этим
сравнением не изолировано. Для готовой строки медиана шага с driver
26,96 мс с трассой и 15,86 мс без неё. Для длинной замены по 20 случаев,
нижняя оценка p95 до окончания шага для driver и loop с трассой
90,84 и 72,27 мс, без трассы 67,22 и 67,74 мс.

## Полный цикл

[Обвязка](four.py) меняет только способ ожидания между запросами
в s6. Обе стороны используют `9af87f3`. Канал chromium-headless-shell
без трассы, 127.0.0.1, четыре xdist-воркера, порт 0. Прежде чем
сравнивать, проверили 8 заказов пилота `session-pilot`, 6,169 с pytest.
Сохранены контроль канала, проверка байтов всех 384 форм, очистка
заказов и сверка доказательств [ND-LAB-66](../ND-LAB-66/README.md).
Для каждого запуска `session-p{0..5}-{old,new}` выполнены 32 входа,
32 GET формы, 32 POST сохранения, 96 GET состояния и 32 DELETE.
Подтверждены 384 варианта исполнения и 1 536 утверждений. Между
запусками совпадают 32 ID вариантов, хеши теста и плана. Проверены
`session.scale/save`, `field/before` и `field/after` на разных узлах,
`visible/a.visible` с действием Save и `stored/a.stored` со свежим GET.

A — driver (old), B — loop (new). Время процесса включает запуск
стенда, контроль канала, pytest, оценку результатов и завершение.
Числа в мс. Время s6 — сумма по воркерам.

| Пара | Порядок | A | B | Δ процесса | Δ pytest | Δ s6 |
|---|---|---:|---:|---:|---:|---:|
| p0 | AB | 11 082 | 11 679 | +597 | +771 | +126 |
| p1 | BA | 11 487 | 11 791 | +304 | −4 | −86 |
| p2 | AB | 12 467 | 11 083 | −1 385 | −1 335 | −465 |
| p3 | BA | 11 206 | 11 432 | +225 | +210 | −38 |
| p4 | AB | 11 484 | 11 341 | −143 | +123 | +48 |
| p5 | BA | 12 375 | 11 600 | −775 | −403 | −170 |

Медиана парных разностей процесса +41,3 мс, pytest +59,2 мс,
суммы шагов s6 −61,9 мс. Суммарная экономия на s6 585,3 мс,
из неё 465,2 мс в одной паре. Медиана шага 71,7 → 72,5 мс,
p95 112,0 → 108,5 мс. При задержке 85 мс потребовалось пять или
более чтений в 5 из 48 случаев у A, в 1 из 48 у B. Медиана фактической
паузы 27,069 → 26,890 мс, число пауз 357 → 344. Во всех вызовах
запрошено 15 мс, ранних возвратов нет. Показатель p95 у текущего
движка изменился с 122,7 мс в ND-LAB-66 до 112,0 мс с тем же алгоритмом.
Причинный вывод по единственному снижению на 3,5 мс был бы ненадёжен.

**Решение.** Сохраняем Page.wait_for_timeout. У loop нет устойчивой
экономии полного цикла, меняется видимость пауз в трассе. Часть
задержки после получения ответа приходится на независимый свежий
отпечаток. Не переносим его в прошлое наблюдение и не выключаем
трассировку у пользователя.

## Проверки и продолжение

Последняя серия строк `232-off/r-20261227-201934-07f333`. В заказах
последний `p5-old/runs/session-p5-old`. Данные в `outputs/nd-lab68/`,
включая `*-*/observed.json`, `*-on/trace.zip`, `phases.log`, `cases.json`,
`result.json`, `pairs.log`, `times.json`, `orders.log`, `summary.json`
и `previous.log`. Изменён только запуск дочернего сценария в
[scoped.py](../ND-LAB-66/scoped.py) с прежним значением по умолчанию.
Пересчёт ND-LAB-66 дал тот же summary.json. Блок previous требует
предыдущих локальных данных. Полная регрессия движка для этой ревизии
описана в ND-LAB-66. Повторить расчёт по существующим трассам можно
командой `Invoke-SerialLab { uv run --no-sync python -B "$d/phases.py" "$z" }`.

При разборе отпечатков замечено, что прямое чтение поля зависит
от имён конструкторов в странице и собственных методов элемента.
В [ND-LAB-34](../ND-LAB-34/README.md) такой конфликт менял выбор
первого узла в диагностике. Далее проверить, влияет ли он на сам
вердикт о видимости, уникальности и нативном значении поля. Контроли
с невидимым полем и вторым совпадением должны завершиться отказом.

## Воспроизведение

Из корня этой рабочей копии с новым каталогом данных. При подготовке
обвязки Ruff исправил порядок импортов и удалил неиспользуемый импорт.
Воспроизведение приведено для итоговых скриптов.

```powershell
$ErrorActionPreference='Stop'
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-27/ND-LAB-68'
$z="$PWD/outputs/nd-lab68"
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
subprocess.run(['git','archive','--format=zip','--output='+str(archive),revision,'docs/audits/2026-12-23/together/measure.py'],check=True)
with zipfile.ZipFile(archive) as f:
    assert f.comment.decode()==revision
    f.extractall(base)
"@ | uv run --no-sync python -B -
if($LASTEXITCODE){exit $LASTEXITCODE}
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
uv run --no-sync python -B "$d/probe.py" "$z" on 228 3 *> "$z/pilot.log"
$r=$LASTEXITCODE
Get-Content "$z/pilot.log" -Tail 15
if($r){exit $r}
}
Invoke-SerialLab {
foreach($seed in 229,230,231,232){
    $order=if($seed -in 229,232){'on','off'}else{'off','on'}
    foreach($trace in $order){
        uv run --no-sync python -B "$d/probe.py" "$z" $trace $seed 50 *> "$z/$seed-$trace.log"
        $r=$LASTEXITCODE
        Get-Content "$z/$seed-$trace.log" -Tail 10
        if($r){exit $r}
    }
}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/phases.py" "$z" *> "$z/phases.log"
$r=$LASTEXITCODE
Get-Content "$z/phases.log" -Tail 4
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/four.py" "$z" new pilot 8 clean *> "$z/four-pilot.log"
$r=$LASTEXITCODE
Get-Content "$z/four-pilot.log" -Tail 15
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/four.py" "$z" *> "$z/pairs.log"
$r=$LASTEXITCODE
Get-Content "$z/pairs.log" -Tail 15
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/four.py" "$z" report *> "$z/orders.log"
$r=$LASTEXITCODE
Get-Content "$z/orders.log" -Tail 15
if($r){exit $r}
}
Invoke-SerialLab {
@"
import json,sys
from pathlib import Path
sys.path.insert(0,r'$d/../ND-LAB-66')
from scoped import report
root=Path('outputs/nd-lab66')
before=json.loads((root/'summary.json').read_bytes())
report(root)
assert before==json.loads((root/'summary.json').read_bytes())
print('same 66')
"@ | uv run --no-sync python -B - *> "$z/previous.log"
$r=$LASTEXITCODE
Get-Content "$z/previous.log" -Tail 4
if($r){exit $r}
}
$env:NO_PROXY=$original
Invoke-SerialLab {
$dirs='src','tests','bench','scripts','examples',$d,"$d/../ND-LAB-66/scoped.py"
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

Ruff проверил 445 файлов, mypy — 141 исходный файл. Прошли
14 тестов документации за 0,87 с. Журнал `docs.log`.
