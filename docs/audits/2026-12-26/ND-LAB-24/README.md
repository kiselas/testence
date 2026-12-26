# ND-LAB-24 · Стоимость записи UI-доказательств

26 декабря 2026 года, `codex/nextdish-observation-lab`. База `87ff79b`,
изменение `8c633f8`. Windows 11 build 26300, CPython 3.13.11,
Playwright 1.62, локальный Chromium headless, один воркер. Все данные
синтетические, HTTP на 127.0.0.1. Запуски под общей блокировкой.
Соседняя серия S8-367 на `codex/outcome-scopes` (`8b88dfc`) изучает
стоимость чтения событий. Здесь по [ND-LAB-23](../ND-LAB-23/README.md)
проверена запись, без изменения чтения и группировки попыток.

## Гипотеза и решение

На входе 104 события из сохранения с 33 привязками. Первый профиль
показал 936 полных классификаций ключей даже при уже подготовленной
привязке теста. Среди них `css` встретился 130 раз, `role` 36,
`fingerprint` и `weakenings` по 35. Дальнейший разбор имени на
части для уже известных ключей повторял одну и ту же работу.
Выборка из `control2` взята с исходным кодом до правки. Сравнение
адресов в `control2` относится к [ND-LAB-22](../ND-LAB-22/README.md),
в оценку новой правки этот запуск не входит.

В `src/testence/evidence/sanitize.py` к существующему списку
предварительно классифицируемых имён добавлены 19 фиксированных полей
утверждений, отпечатков и локаторов. При импорте каждое проходит
штатную проверку по правилам по умолчанию. Если проект задаёт свои
`keys`, используется прежняя полная проверка каждого ключа. Значения,
учёт известных секретов и полей, названных в данных, вложенный JSON,
обновление маскирования, PII и обработка URL сохранены.
Произвольные имена и значения не кешируются. `EvidenceWriter`, запись
на диск, `flush`, `fsync` и контракт событий не менялись.

При отдельной [сверке](audit.py) с первой подготовкой привязки число
полных классификаций упало с 937 до 296, при прямом запуске с 936
до 295. В первом профиле разогрев привязки был перед подсчётом.
Повторный разбор имени теста и пути исходного файла остался. Условия
ускорения для произвольных приложений зависят от состава их событий.

## Сохранность данных

В `tests/test_evidence_ui_fields.py` до правки провалился контроль
повторного разбора фиксированных имён, остальные три теста прошли.
После правки прошли все четыре. Включены новая учётная строка после
первого события, изменение исходных данных и возвращённого события,
переключение между тестами и чтение файла до закрытия. Проверены
пользовательские правила для всех новых имён, маскирование по имени
поля внутри данных, заголовок Bearer и вложенный JSON.
Вместе с тестами утечек, параллельной записи и надёжности прошли
77 проверок за 2,97 с.

[replay.py](replay.py) сравнивает старый и новый модули маскирования
на одном наборе. Для 104 реальных событий синтетического теста
и восьми примеров на каждое из 19 полей использованы четыре политики
и два набора известных значений. Все 2048 сериализованных результатов
совпали. Далее один и тот же сценарий воспроизведён через запись
на диск. Каждая строка доступна до закрытия файла. Проверены повторное
чтение после закрытия, исходные значения, порядок полей, LF, UTF-8,
порядок `seq` и `event_id`. Содержимое строк одинаково после удаления
меняющихся `seq`, `event_id` и `ts`, всего 9152 строки. В браузерных
сериях с разными входными данными ожидаемые результаты сверялись
отдельно для каждого сценария.

## Запись на диск без запуска браузера

По 20 пар из 104 событий после двух прогревочных пар, AB BA BA AB.
Время в мс. p95 inclusive. Суммарная разница считается относительно
старой версии. Парная разница считается из двух времён одного сценария.

| Режим | p50 до → после | p95 до → после | Медиана парных разниц | По сумме | Быстрее |
| --- | ---: | ---: | ---: | ---: | ---: |
| Прямой | 15,933 → 12,685 | 17,572 → 13,832 | −3,284 | −20,96% | 20/20 |
| С привязкой | 19,444 → 15,935 | 24,654 → 19,369 | −3,250 | −20,84% | 19/20 |

## Полный сценарий Playwright

[browser.py](browser.py) запускает [цикл ND-LAB-22](../ND-LAB-22/cycle.py)
в режиме `--balanced`. По каждой четвёртой позиции по 5 запусков обеих
версий. Один размер и способ привязки на свежий процесс. По 4 прогрева,
20 измеренных пар и 4 отрицательных контроля. У обеих сторон одинаковая
текущая функция определения адреса. Различается только набор имён,
загруженный из старого модуля либо из текущего. В `bound` тест получает
`bind_test` с собственной попыткой и `claims=["unit"]`, затем `unbind_test`.
В `direct` используются прямые идентификаторы Testence. Все проверки
в обоих режимах имеют ID. Сами вызовы привязки и отвязки за пределами
замера. `emit` измеряется внутри полного цикла от создания клиента
перед навигацией до завершения свежего чтения. Время запуска движка,
диагностики после действий и закрытия клиента в цикл не входит.

`s1` открывает форму, `s2` вводит свою порцию в «Единица продажи»
в нужной группе, `unit/updated` на `s3` и `unit/preview.0`…`unit/preview.29`
на `s4`…`s33` проверяют новый текст по отдельности. `s34` нажимает
«Сохранить». `unit/saved` на `s35` ждёт точное видимое сообщение,
`unit/persisted` сверяет все сохранённые значения по одному GET
с `no-cache`. Проверены доверенные input, click, submit и один POST
со всеми значениями. `wrong-ui` обязан провалить `s35` без чтения,
`neighbor` обязан провалить `persisted` при правильном сообщении.

Каждая из четырёх серий дала 48 циклов, 4988 событий и 1582 привязки.
Сверены последовательность, принадлежность к попытке и доказательству,
адреса по AST, типы, цели и результаты. [Сверка ND-LAB-22](../ND-LAB-22/review.py)
отклонила по 13 изменений копий, включая пропуск клика, удаление
независимого чтения и подмену UI на API. Это проверка конкретных
синтетических сценариев, без оценки полноты покрытия продукта.

### Время записи внутри браузерных сценариев

| Режим / группы | p50 до → после, мс | Медиана парных разниц, мс | По сумме | Быстрее |
| --- | ---: | ---: | ---: | ---: |
| bound / 2 | 24,117 → 20,549 | −3,702 | −16,89% | 20/20 |
| bound / 100 | 29,860 → 26,285 | −3,337 | −12,63% | 20/20 |
| direct / 100 | 34,717 → 31,215 | −3,760 | −10,13% | 17/20 |
| direct / 2 | 29,182 → 26,797 | −4,713 | −14,28% | 20/20 |

На 80 парах запись ускорилась в 77, медианная экономия 3,954 мс.
Таймер охватывает весь вызов записи, включая возможное ожидание
планировщика. Это часть цикла, прибавлять её к нему нельзя.

### Время полного цикла

| Режим / группы | p50 до → после, мс | p95 до → после, мс | Медиана парных разниц, мс | По сумме | Быстрее |
| --- | ---: | ---: | ---: | ---: | ---: |
| bound / 2 | 352,86 → 333,93 | 432,76 → 389,45 | −12,682 | −9,63% | 14/20 |
| bound / 100 | 568,75 → 570,66 | 1311,49 → 1340,11 | +7,266 | −4,26% | 9/20 |
| direct / 100 | 594,87 → 602,29 | 1512,70 → 1246,24 | +8,593 | −6,17% | 7/20 |
| direct / 2 | 371,39 → 361,46 | 410,14 → 446,16 | −3,711 | +4,57% | 13/20 |

На больших формах выигрыши по сумме меньше разницы в ожидании
`s35`. В `bound100` на этот шаг ушло 4506,4 → 3538,7 мс,
в `direct100` 4450,6 → 3080,2 мс. Медиана цикла выросла в обоих
режимах. На короткой форме `bound2` в `ok-0-5-0` до правки клик
занял 521,6 мс. В `direct2` в `ok-0-5-1` после правки `s35` занял
533,0 мс, все вызовы записи в том же цикле 28,69 мс. Длительность
шага превышает разницу полных сумм (7758,45 − 7419,72 мс). На большой форме
`direct100` в `ok-0-1-1` ввод занял 470,6 мс, запись событий за
весь цикл заняла 27,83 мс. Причина этих пауз по журналу не видна.
Ни один выброс не отброшен. Повторяемый эффект доказан для записи,
ускорение полного цикла на всех размерах не установлено.


## Воспроизведение

Для повтора выбрать новый каталог результатов вместо `outputs/nd-lab24`.
В исходном запуске файл `old_writer.py` был выгружен для проверки
ревизии, текст `writer.py` совпадает в обеих версиях. `baseline.py`
используется только в контрольной серии по старому протоколу. В
`replay.py` и `browser.py` версия таблицы берётся из `old_sanitize.py`
либо текущей установки. Сверенные blob ID `f179f8fd74f972f40cc3b93cceacd31c8509a085`
и `fbd8b6b6a2ff7e135b71cafceb975ec586eed743`. Зависимости из рабочей копии.
При занятой блокировке повторяется только её захват. Для полной
регрессии использовано исходное окружение прокси в отдельной оболочке.

```powershell
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-26/ND-LAB-24'
$z="$PWD/outputs/nd-lab24"
New-Item -ItemType Directory -Path "$z/tmp" | Out-Null
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$previousProxy=$env:NO_PROXY
$env:NO_PROXY='127.0.0.1,localhost'
git show d164b85:src/testence/oracle.py | Set-Content -Encoding utf8NoBOM "$z/baseline.py"
git show 87ff79b:src/testence/evidence/writer.py | Set-Content -Encoding utf8NoBOM "$z/old_writer.py"
git rev-parse 87ff79b:src/testence/evidence/writer.py
git hash-object --path=src/testence/evidence/writer.py outputs/nd-lab24/old_writer.py
git show 87ff79b:src/testence/evidence/sanitize.py | Set-Content -Encoding utf8NoBOM "$z/old_sanitize.py"
git rev-parse 87ff79b:src/testence/evidence/sanitize.py
git hash-object --path=src/testence/evidence/sanitize.py outputs/nd-lab24/old_sanitize.py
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
uv run --no-sync python -B "$d/../ND-LAB-22/cycle.py" "$z" "$z/control2" 2 --balanced *> "$z/control2.log"
Get-Content "$z/control2.log" -Tail 3
if($LASTEXITCODE){exit $LASTEXITCODE}
}
uv run --no-sync python -B "$d/../ND-LAB-22/review.py" --balanced "$z/control2" *> "$z/control2-review.log"
Get-Content "$z/control2-review.log" -Tail 4

# Профиль на базе до правки
@"
import cProfile, pstats, json,sys,importlib
from collections import Counter
from pathlib import Path
from unittest.mock import patch
from testence.evidence import EvidenceWriter
s=importlib.import_module("testence.evidence.sanitize")
z=Path("outputs/nd-lab24")
rows=[r for line in (z/"control2/source/run.jsonl").read_text(encoding="utf-8").splitlines() if (r:=json.loads(line))["test"]=="ok-0-0-0"]
ids="project_id case_id variant_id attempt_id run_id proof_id parameters".split()
identity={k:rows[0][k] for k in ids}
envelope=set(ids+"kind seq event_id v worker ts run test".split())
inputs=[(r["kind"],{k:v for k,v in r.items() if k not in envelope}) for r in rows]
for bound in (False,True):
 with EvidenceWriter(z,run_id="source",project_id="synthetic",worker="",deferred=True) as w:
    test="tests/test_inventory.py::test_variant[unit-label-and-result-0]"
    if bound:w.bind_test(test,identity=identity,claims=["unit"])
    keys,values=Counter(),Counter()
    sensitive,text=s._sensitive_key,s.sanitize_text
    def track(k,p):
        keys[k]+=1
        return sensitive(k,p)
    def count(t,**kw):
        values[t]+=1
        return text(t,**kw)
    with patch.object(s,"_sensitive_key",track),patch.object(s,"sanitize_text",count):
        for kind,data in inputs:w.emit(kind,test,**data)
    print(bound,len(inputs),keys.most_common(26),values.most_common(13))
    with cProfile.Profile() as pr:
        for i in range(10):
            for kind,data in inputs:w.emit(kind,test,**data)
    pstats.Stats(pr).strip_dirs().sort_stats('cumtime').print_stats(20)
"@ | uv run --no-sync python -

# До правки на базе со скопированным новым тестом, затем после
uv run --no-sync pytest -q tests/test_evidence_ui_fields.py -p no:cacheprovider --basetemp=outputs/nd-lab24/tmp/red --tb=short *> outputs/nd-lab24/red.log
uv run --no-sync pytest -q tests/test_evidence_ui_fields.py -p no:cacheprovider --basetemp=outputs/nd-lab24/tmp/green --tb=short *> outputs/nd-lab24/green.log
Invoke-SerialLab {
uv run --no-sync pytest -q tests/test_evidence_ui_fields.py tests/test_evidence_scale.py tests/test_evidence_leaks.py tests/test_evidence_durability.py tests/test_evidence.py tests/test_parallel_evidence.py -p no:cacheprovider --basetemp=outputs/nd-lab24/tmp/focused --tb=short *> outputs/nd-lab24/focused.log
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/replay.py" "$z" *> "$z/replay.log"
Get-Content "$z/replay.log" -Tail 10
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
foreach($n in (2,100)){
    uv run --no-sync python -B "$d/browser.py" "$z" bound $n *> "$z/bound$n.log"
    Get-Content "$z/bound$n.log" -Tail 6
    if($LASTEXITCODE){exit $LASTEXITCODE}
}
}
Invoke-SerialLab {
foreach($n in (100,2)){
    uv run --no-sync python -B "$d/browser.py" "$z" direct $n *> "$z/direct$n.log"
    Get-Content "$z/direct$n.log" -Tail 6
    if($LASTEXITCODE){exit $LASTEXITCODE}
}
}
uv run --no-sync python -B "$d/audit.py" "$z" *> "$z/audit.log"
Get-Content "$z/audit.log"
if($LASTEXITCODE){exit $LASTEXITCODE}
$env:NO_PROXY=$previousProxy
Invoke-SerialLab {
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/full" --tb=short --durations=12 *> "$z/full.log"
$r=$LASTEXITCODE
Get-Content "$z/full.log" -Tail 18
uv run --no-sync pytest examples -q --testence-headless -p no:cacheprovider --basetemp="$z/examples" --tb=short *> "$z/examples.log"
Get-Content "$z/examples.log" -Tail 6
if ($r -or $LASTEXITCODE){exit 1}
}
$env:NO_PROXY='127.0.0.1,localhost'
Invoke-SerialLab {
foreach($n in ('direct','bound')){
    uv run --no-sync python -B "$d/reverse.py" "$z" $n *> "$z/reverse-${n}2.log"
    Get-Content "$z/reverse-${n}2.log" -Tail 6
    if($LASTEXITCODE){exit $LASTEXITCODE}
}
}
$env:NO_PROXY=$previousProxy
$dirs='src','tests','bench','scripts','examples','docs/audits/2026-12-26/ND-LAB-24'
uv run --no-sync ruff format --check @dirs
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync ruff check @dirs
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync mypy src scripts
uv run --no-sync pytest -q tests/test_documentation.py -p no:cacheprovider --basetemp=outputs/nd-lab24/tmp/docs --tb=short *> outputs/nd-lab24/docs.log
```

Журналы находятся под `outputs/nd-lab24`. У `control2` и каждой
браузерной серии есть `cycles.jsonl` и `source/run.jsonl` с run ID
`source`, в корне лежат одноимённые `.log`. Результаты прямого
воспроизведения `{direct,bound}/source/run.jsonl` и `times.json`,
сводки `replay.log` и `audit.log`. Неожиданных ошибок браузера
в первых четырёх сериях не было.


## Обратный контроль короткой формы

Из-за разных знаков изменения в первых двух коротких сериях
[reverse.py](reverse.py) меняет местами таблицы при прежних номерах
сценариев, сохраняя порядок и все проверки. Сначала `direct`, затем
`bound`. В сырой части вывода `reverse-*.log` сторона 0 соответствует
новой версии. Последние шесть строк в каждом файле и результаты ниже
всегда показывают изменение от старой версии к новой. Учтены все
длинные ожидания. В каждой дополнительной серии те же 4988 событий
и 1582 привязки, все 13 искажений отклонены.

| Режим и число пар | Запись по сумме | Запись быстрее | Цикл p50 до → после, мс | Цикл p95 до → после, мс | Цикл по сумме | Цикл быстрее |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| direct, только обратные 20 | −13,75% | 19 | 335,33 → 333,03 | 407,52 → 454,41 | −0,75% | 13 |
| bound, только обратные 20 | −16,76% | 20 | 341,86 → 329,93 | 374,86 → 376,02 | −2,36% | 13 |
| direct, оба порядка 40 | −14,03% | 39 | 344,45 → 340,93 | 410,14 → 454,41 | +1,93% | 26 |
| bound, оба порядка 40 | −16,83% | 40 | 343,20 → 331,44 | 399,36 → 384,12 | −6,17% | 27 |

В `reverse-direct2` до правки клик `s34` в `ok-0-1-1` занял 544,7 мс,
после правки переход `s1` в `ok-1-8-0` занял 503,8 мс. Все записи
за соответствующий цикл заняли 29,35 и 29,13 мс. Время операций
браузера в отдельных случаях меняет знак итоговой суммы.

Итого по шести сериям запись событий заняла 3419,27 → 2947,23 мс
(−13,81%), 116 побед в 120 парах. Медиана экономии на пару 3,673 мс.
В этом подсчёте короткие формы представлены вдвое чаще больших.
Включая прогрев и контролируемые дефекты, сверены 288 циклов,
29 928 событий и 9492 привязки. Предварительный `control2` сюда не входит.
Причина сохранения правки — ускорение записи с тем же результатом
маскирования и без накопления произвольных данных пользователя.

## Регрессия на 8c633f8

- `full.log`, `runs/r-20261226-203245-512df1/run.jsonl`. Прошли
  3075 тестов, 4 пропущены за 1278,31 с. Одно прежнее предупреждение
  `pytest_plugin.py:768` о параметре в ID синтетического теста
  `test_pytest_id_escapes_are_a_known_form`.
- `examples.log`, `runs/r-20261226-205404-95209d/run.jsonl`.
  Прошли 5 примеров, 1 пропущен за 8,85 с.
- Сверка мультимножеств имён и статусов `test.end` с ND-LAB-22
  сохранила все 3075 старых исходов и 6 результатов примеров.
  Добавлены только четыре успешных теста `tests/test_evidence_ui_fields.py`.
  Пропусков сверх прежних нет. Сверка не устанавливает полноту
  продуктового покрытия внешнего плана.
- Ruff проверил формат 438 файлов, замечаний линтера нет.
  mypy прошёл на 141 файле. В `docs.log` 14 тестов документации
  прошли за 0,40 с. Последний браузерный журнал
  `outputs/nd-lab24/reverse-bound2/source/run.jsonl`.

```powershell
@"
from collections import Counter
import json
from pathlib import Path
def outcomes(run):
    with (Path("runs")/run/"run.jsonl").open(encoding="utf-8") as file:
        return Counter((e["test"], e["status"]) for line in file if (e:=json.loads(line))["kind"]=="test.end")
for a,b,n in [("r-20261226-195048-fc342e","r-20261226-203245-512df1",4),("r-20261226-201214-fb74c0","r-20261226-205404-95209d",0)]:
    old,new=map(outcomes,(a,b))
    print(a,b,old.total(),new.total(),Counter((case.split("::")[0],status) for case,status in (new-old).elements()))
    assert not old-new and (new-old).total()==n
from statistics import median
base=Path("outputs/nd-lab24")
pairs=[]
for folder in ("direct2","direct100","bound2","bound100","reverse-direct2","reverse-bound2"):
    data=[json.loads(line) for line in (base/folder/"cycles.jsonl").read_text().splitlines()]
    old=int(folder.startswith("reverse-"))
    a,b=[[r for r in data if r["i"]>=0 and r["fault"]=="ok" and r["arm"]==arm] for arm in (old,1-old)]
    assert len(a)==len(b)==20
    for x,y in zip(a,b,strict=True):
        assert (x["i"],x["n"],x["direction"])==(y["i"],y["n"],y["direction"])
        pairs.append((x["write"],y["write"]))
print(len(pairs),sum(b<a for a,b in pairs),median(b-a for a,b in pairs),[sum(v) for v in zip(*pairs)])
from pathlib import Path
import json
for folder in ("reverse-direct2","reverse-bound2"):
    p=Path("outputs/nd-lab24")/folder
    chosen={r["case"]:r for line in (p/"cycles.jsonl").read_text().splitlines() if (r:=json.loads(line))["fault"]=="ok" and r["i"]>=0}
    for line in (p/"source/run.jsonl").read_text(encoding="utf-8").splitlines():
        e=json.loads(line)
        if e["test"] in chosen and e["kind"]=="step.end" and e["duration_ms"]>=400:
            print(folder,e["test"],e["step"],e["duration_ms"],chosen[e["test"]]["write"])
"@ | uv run --no-sync python -
```

## Следующая гипотеза

Задержки около 470–540 мс возникают на переходе, вводе и клике,
когда суммарная стоимость всей записи существенно меньше.
Нужно разделить время до отправки команды из Python, передачи драйверу,
ожидания ответа CDP и возврата в Python на короткой форме. Сопоставить
со временем GC и проверить отдельный случай задержки подтверждения
после POST. Для этого расширить наблюдение из
[ND-LAB-15](../ND-LAB-15/boundary.py) на полный цикл. Сохранять
только номера команд, названия методов и интервалы. В контрольной серии
не добавлять запросов диагностики во время действий.
Контроль в новом каталоге с блокировкой из раздела воспроизведения

```powershell
$z="$PWD/outputs/nd-lab25"
New-Item -ItemType Directory -Path "$z/tmp" | Out-Null
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$env:TESTENCE_DEBUG_PORT='0'
$env:NO_PROXY='127.0.0.1,localhost'
git show 87ff79b:src/testence/evidence/sanitize.py | Set-Content -Encoding utf8NoBOM "$z/old_sanitize.py"
Invoke-SerialLab {
    uv run --no-sync python -B "$d/browser.py" "$z" direct 2 *> "$z/direct2.log"
}
```
