# ND-LAB-71 · Один проход для проверки списка

28 декабря 2026 года. База `c16b5c0` в `codex/nextdish-observation-lab`.
Windows, Python 3.13.11, Playwright 1.62.0, локальный Chromium 151.0.7922.34.
Цель по S8-474 из очереди NextDish — уменьшить время шага, сохранив
каждое доказательство. На четырёх воркерах медиана шага стала меньше
на 2,2 мс, p95 на 17,2 мс. Ускорение всего прогона не подтверждено.

## Изменение и границы

В `src/testence/engine/row.py` список с 2–8 полями получает маркер
на каждом результате исходного CSS до проверки текста и видимости.
Повторный поиск второго совпадения для этих же адресов больше не нужен.
В `src/testence/engine/outcome_snapshot.py` движок селекторов хранит
два целых числа для текущего чтения, позиции найденных и повторных
совпадений. При следующем чтении сбрасывает оба, в конце выдаёт прежние
признаки дублей перед признаками совпадений, в прежнем порядке.
Ссылок на узлы и результатов между чтениями нет. Поиск, отрисованный
текст, видимость и общий срок ожидания остались прежними.

Нужны штатная Page, неизменённые локаторы Playwright 1.62.0, html,
грамматика counted_list и разные поля в порядке плана. Фреймы, другие
версии драйвера, кнопки, обычные строки и группы заголовков используют
прежнюю схему. Это ограничение связано с порядком вызовов движков
селекторов в Playwright. Перед расширением версий проверить его заново.
В `tests/test_ui_list.py` на базе тест обнаружил отсутствие нового пути.
После изменения обе схемы дали одинаковые признаки для 8 полей
на четырёх последовательных документах, включая два скрытых дубля
с другим текстом на позициях 1 и 8 и исчезновение последнего поля.
Сначала прошли 42 теста за 11,54 с, после добавления трёх проверок подмены
45 за 12,02 с.

## Повторное чтение

`reads.py` берёт разметку и ожидания из снимка S8-474 в
[ND-LAB-70](../ND-LAB-70/README.md). При первой попытке взять разметку из
S8-478 импорт остановился до браузера из-за отсутствующего text_candidate.
Обходы сравниваются в одном документе. Только при построении контрольного
локатора отключается _count_in_place. На каждой паре сверяются все флаги,
на длинных списках ещё и расшифрованные позиции. 1255 → 962 байта UTF-8
на запрос. По 200 пар после 10 прогревочных на разметку, seed 481.

| Страница | Медиана, мс | p95, мс |
|---|---:|---:|
| Готова | 7,049 → 5,741 | 8,699 → 7,072 |
| Пустая | 6,663 → 5,353 | 8,558 → 6,733 |
| Ошибка текста | 6,782 → 5,482 | 9,249 → 7,483 |
| Дубль | 7,044 → 5,680 | 9,403 → 7,827 |
| 32 записи | 10,366 → 9,288 | 14,249 → 13,434 |

Первый проход по 11 формам от 1 до 512 записей, seed 479, по 40 пар
после 6 прогревочных. В 10 случаях медиана уменьшилась. На 512 полных
строках выросла с 64,378 до 67,571 мс, p95 с 97,202 до 99,330 мс.
На 32, 64 и 128 полных строках p95 также вырос на 0,090, 0,043 и 0,849 мс.
Повторно измерены 256 и 512 строк, полные и с пустыми скрытыми дублями.
По 100 пар на форму и seed. Результаты для 512 полных строк приведены ниже.

| Seed | Медиана, мс | p95, мс | Пар быстрее |
|---|---:|---:|---:|
| 480 | 72,443 → 67,147 | 109,537 → 98,849 | 57/100 |
| 481 | 85,826 → 81,292 | 122,575 → 112,873 | 59/100 |
| 482 | 72,829 → 69,094 | 106,975 → 100,711 | 58/100 |

В повторных сериях медиана улучшилась во всех 12 случаях, p95 в 11.
У 256 полных строк в seed 481 p95 вырос с 62,082 до 64,347 мс.
На больших DOM эффект изменчив. Случаи с дублями остаются отрицательными.

## Заказ от входа до очистки

`cycle.py` расширяет `bench/session_scale.py` только в отдельном процессе.
Для старой версии взят архив src из `c16b5c0`, для новой — `3981635`.
Оба процесса проверяют путь импортов раннера и оценщика. Используется
chromium-headless-shell с проверкой целостности статической страницы
и ответа каждой навигации. В каждой ячейке четыре xdist-воркера, 32
независимых сессии, отдельный контекст на тест. Порядок в парах AB BA.
Время процесса включает проверку среды. Время pytest включает старт
воркеров. Последняя колонка времени цикла включает локальную проверку
доказательств evaluate_ci.

План session.scale, сценарий save. Шаги s1–s6 открывают форму, читают
Pending, вводят номер, нажимают Save, подтверждают Saved и одновременно
проверяют список. Обработчик требует доверенного клика. Claim visible
привязан к a.visible, listing к группе summary с ID heading, count, name,
state, amount, stored к a.stored через независимый GET /state.
В `results71.py` сверены порядок, идентификаторы попыток, хеши теста,
вариантов и плана, типы операций, один контекст, 7 проверок каждой
попытки и точные ответы для начального, сохранённого и очищенного заказа.
Каждый прогон содержит по 32 POST /login, GET /form, POST /save,
DELETE /state и 96 GET /state. Все 384 попытки verified, повторов нет.

| Пара | Процесс Δ, мс | pytest Δ, мс | С проверкой Δ, мс | Медиана s6, мс | p95 s6, мс |
|---|---:|---:|---:|---:|---:|
| 0 | −163 | −33 | −33 | 24,20 → 22,85 | 47,6 → 27,0 |
| 1 | +305 | +225 | +234 | 22,40 → 22,00 | 43,3 → 37,6 |
| 2 | +915 | +763 | +756 | 21,60 → 17,95 | 45,4 → 30,2 |
| 3 | −381 | −348 | −356 | 22,45 → 17,40 | 41,0 → 28,0 |
| 4 | +259 | +295 | +276 | 19,75 → 18,30 | 54,3 → 34,1 |
| 5 | −532 | −528 | −508 | 21,85 → 23,00 | 64,5 → 30,3 |

Медиана парных разниц составила +47,9 мс для процесса, +95,7 мс для pytest
и +100,7 мс с оценкой. На всех 192 заказах каждого варианта медиана s6
22,2 → 20,0 мс, p95 47,4 → 30,2 мс, максимум 64,8 → 42,7 мс.
Задержка шага до 470 мс здесь не воспроизвелась.

`wall.py` разбирает одного воркера в каждом запуске по последнему
test.end. Проверяет часы процесса, не складывает параллельных воркеров
и вложенные фазы. Сумма s6 на этом воркере уменьшилась в 6 из 6 пар
(медиана разниц −33,9 мс). В паре 5 новый воркер закончил 9 заказов
против 8, во всех остальных случаях по 8. В паре 2 до первого теста
этого воркера прошло на 1098,1 мс больше, запуск браузера затем был
быстрее на 417,1 мс. Разность до первого теста колебалась от −554,4
до +1098,1 мс. Этот интервал включает запуск Python, сбор и распределение.

В `startup.py` первая версия предполагала, что collection.end последнего
воркера обязательно раньше test.start остальных. В журналах это неверно,
поэтому границы сбора и первого теста взяты на одном воркере.
На 48 воркерах collection.start → collection.end занял 262–458 мс
при медиане 290 мс. Это время до записи события, включая работу хуков.
В паре 2 у gw2 оно уменьшилось на 17 мс. Дополнительные 1171 мс возникли
между run.start контроллера и первой записью run.start любого воркера.
Медиана этого интервала по 12 процессам составила 1043,5 мс.
Следующая гипотеза — отделить запуск Python и xdist от импорта плагина
и инициализации конфигурации до первого run.start воркера. Сохранить
те же 32 заказа и сравнить с контрольным запуском без измерительных хуков.

## Контроли

* В `session-units` 32 разных параметра U+D800…U+D81F. Все 32 verified.
  Хеш каждого пересчитан отдельно, номера сохранённых заказов сверены.
  pytest занял 8,323 с по внешним часам.
* Сначала скрипт повторной проверки взял только одну попытку без начала
  прогона. Контроль исходного проекта остановил проверку. В окончательной
  версии исходный журнал gw0 целиком проходит ui_plan_errors. В четырёх
  копиях отдельно удалены count, изменён тип источника count на API,
  добавлен POST во время s6, заменён клик s4 на POST. Отклонены все четыре,
  в последних двух случаях с указанием вмешательства API и отсутствия клика.
* В `session-duplicate` добавлен скрытый p с текстом Wrong перед Ready.
  Во всех четырёх попытках s6 записал все пять ID, провалился только state.
  До независимого чтения a.stored выполнение не дошло, оно осталось
  обязательным. 4 failed за 9,27 с. После maxfail pytest вернул 2,
  assurance 10, итог 2, внешний скрипт 1. Вызовы очистки подтверждены.
  Это последняя серия заказов, специально отрицательная.

## Проверки и воспроизведение

Первый запуск полного набора прервался после 15% без итогового отчёта.
Процесс отсутствовал и его сессия закрылась. В `full.log` сохранён первый
журнал, команду pytest ниже тогда запускали с `--basetemp="$z/full"`.
Повторный запуск с начала использует `full2` и `full2.log`. 3273 passed,
3 failed, 4 skipped, 1 warning за 1716,95 с. В `tests/test_release_corpus.py`
три отказа имели одну причину. В ND-LAB-70 новые тесты были добавлены
в `tests/test_identity.py`. Реестр defect.wrong-identity сверяет весь файл,
так что его SHA-256 изменился с a24e9a31… на e5501788….
В `de0189c` восстановлены байты из `1e26d57`, шесть проверок вынесены
в `tests/test_parameter_fingerprints.py` без изменения эталона или селектора.
Вместе с тестами реестра они дали 19 passed за 0,93 с. Для воспроизведения
ND-LAB-70 на новой ревизии в командах проверки identity добавьте файл
test_parameter_fingerprints.py рядом с test_identity.py.

Команда с full2 ниже документирует первоначальный сбой на `3981635`.
После него примеры в этом вызове не запускались. Исправленная версия
проверяется целиком вместе с ND-LAB-73 в каталоге full3.

Локальные данные в `outputs/nd-lab71`, в том числе `reads.log`, `again.log`,
`wide-*.json`, `audit.log`, `times.json`, `summary.json`, `wall.json`,
`<name>/runs/session-<name>/run-gw*.jsonl`, `<name>/ci.json`.
Имена p0-old … p5-new, units, duplicate. Последний успешный парный ID
`session-p5-old`. Сначала получить архив fca5a45 по команде ND-LAB-70.
Запускать из корня ветки с пустым каталогом вывода.
Для воспроизведения красного теста на исходнике ниже явно задан PYTHONPATH.
В первом прогоне он был запущен до правок src. Для отдельных повторных
запусков нужны новые пути basetemp и имена каталогов.

```powershell
$ErrorActionPreference='Stop'
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-28/ND-LAB-71'
$z="$PWD/outputs/nd-lab71"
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
base=Path(r'$z')/'c16b5c0'
base.mkdir()
archive=base/'snapshot.zip'
subprocess.run(['git','archive','--format=zip','--output='+str(archive),'c16b5c0','src'],check=True)
with zipfile.ZipFile(archive) as f:
    assert f.comment.decode().startswith('c16b5c0')
    f.extractall(base)
"@ | uv run --no-sync python -B -
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
$saved=$env:PYTHONPATH
try {
    $env:PYTHONPATH="$z/c16b5c0/src"
    uv run --no-sync pytest -q tests/test_ui_list.py -k counts_before_filters --testence-headless --basetemp="$z/tmp/baseline" -p no:cacheprovider --tb=short *> "$z/baseline.log"
$r=$LASTEXITCODE
Get-Content "$z/baseline.log" -Tail 10
if($r -ne 1){throw "unexpected original $r"}
} finally { $env:PYTHONPATH=$saved }
}
Invoke-SerialLab {
$files='src/testence/engine/row.py','src/testence/engine/outcome_snapshot.py','tests/test_ui_list.py'
uv run --no-sync ruff format @files
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync ruff check @files
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
uv run --no-sync pytest -q tests/test_ui_list.py --testence-headless --basetemp="$z/tmp/basic" -p no:cacheprovider --tb=short *> "$z/basic.log"
$r=$LASTEXITCODE
Get-Content "$z/basic.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/reads.py" "$z" *> "$z/reads.log"
$r=$LASTEXITCODE
Get-Content "$z/reads.log" -Tail 15
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/reads.py" "$z" 480 481 482 *> "$z/again.log"
$r=$LASTEXITCODE
Get-Content "$z/again.log" -Tail 15
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/cycle.py" "$z" new units 32 identity *> "$z/units.log"
$r=$LASTEXITCODE
Get-Content "$z/units.log" -Tail 15
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/cycle.py" "$z" *> "$z/cycle.log"
$r=$LASTEXITCODE
Get-Content "$z/cycle.log" -Tail 15
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/cycle.py" "$z" new duplicate 4 duplicate *> "$z/duplicate.log"
$r=$LASTEXITCODE
Get-Content "$z/duplicate.log" -Tail 15
if($r -ne 1){throw "unexpected control $r"}
}
Invoke-SerialLab {
uv run --no-sync pytest -q tests/test_ui_list.py --testence-headless --basetemp="$z/tmp/with-api" -p no:cacheprovider --tb=short *> "$z/with-api.log"
$r=$LASTEXITCODE
Get-Content "$z/with-api.log" -Tail 10
if($r){exit $r}
}
$env:NO_PROXY=$original
Invoke-SerialLab {
uv run --no-sync python -B "$d/results71.py" "$z" *> "$z/audit.log"
$r=$LASTEXITCODE
Get-Content "$z/audit.log" -Tail 15
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/wall.py" "$z" *> "$z/wall.log"
$r=$LASTEXITCODE
Get-Content "$z/wall.log" -Tail 22
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/startup.py" "$z" *> "$z/startup.log"
$r=$LASTEXITCODE
Get-Content "$z/startup.log" -Tail 15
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
uv run --no-sync pytest -q tests/test_documentation.py -p no:cacheprovider --basetemp="$z/tmp/first-docs" --tb=short *> "$z/first-docs.log"
Get-Content "$z/first-docs.log" -Tail 4
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/full2" --tb=short -rs --durations=12 *> "$z/full2.log"
$r=$LASTEXITCODE
Get-Content "$z/full2.log" -Tail 18
if($r){exit $r}
uv run --no-sync pytest examples -q --testence-headless -p no:cacheprovider --basetemp="$z/examples" --tb=short -rs *> "$z/examples.log"
Get-Content "$z/examples.log" -Tail 6
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
uv run --no-sync pytest -q tests/test_identity.py tests/test_parameter_fingerprints.py tests/test_release_corpus.py -p no:cacheprovider --basetemp="$z/tmp/holdout" --tb=short *> "$z/holdout.log"
$r=$LASTEXITCODE
Get-Content "$z/holdout.log" -Tail 6
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync ruff format "$d/wall.py" "$d/startup.py"
if($LASTEXITCODE){exit $LASTEXITCODE}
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
```
