# ND-LAB-63 · Когда заканчивается ожидание значения поля

27 декабря 2026 года, ветка `codex/nextdish-observation-lab`, база
`3bdd541`. После [ND-LAB-62](../ND-LAB-62/README.md).
В соседней S8-455 изменён отсчёт пауз и добавлены счётчики видимых
полей. Проверить на локальных снимках `c9379a5` и `0cac060`, уменьшится
ли время связанной проверки значения и полного цикла при четырёх воркерах.

## Условия

Доверенный Save, сохранение заказа, Pending → Saved и отдельное чтение
состояния. Дополнительное поле с известным начальным и конечным значением.
Явно проверить своевременность ответа, читаемость счётчиков, отсутствие
нового ввода, те же идентификаторы, число проверок и серверных запросов.
Проверить случаи с подменённым и скрытым элементом. Предварительная проба
и проверка ответа каждой навигации обязательны. Сравнить разные моменты
обновления и разделить паузы и работу Playwright. Не переносить изменения
соседней ветки в продукт по результатам одного локального опыта.

## Итог

На контрольной форме не подтверждено ускорение ожидания поля. Сумма
длительностей этого шага выросла во всех пяти парах. В опыте с дубликатом
получен ложный успех одного заказа. Отдельная проба показала, что выборка
узлов Playwright и чтение значения выполняются в разные моменты. В код
этой ветки изменение расписания не переносилось.

Снимки `src` и `tests` из git archive в игнорируемом каталоге. У каждой
стороны собственные контроллер, pytest и локальная оценка из соответствующего
снимка. Windows 11 build 26300, CPython 3.13.11, Playwright 1.62.0,
Chromium Headless Shell 151.0.7922.34. Весь HTTP на 127.0.0.1. Один
браузер на воркер с чистым контекстом на заказ. В начале каждого процесса
проверены две страницы ND-LAB-61. В каждом тесте включена сверка ответа
на переход ND-LAB-62. Все браузерные вызовы под общей блокировкой,
`TESTENCE_DEBUG_PORT=0`. Продукт NextDish не запускался.

## Измерение

[Сценарий](trial.py) расширяет `session.scale/save`. У каждого заказа одна
начальная проверка `field/before` на draft, ввод Order и один клик Save.
Форма требует `event.isTrusted`. Успешный POST выставляет Saved и планирует
изменение видимого поля на filed через 0, 40, 60 или 85 мс по номеру заказа.
Нулевой вариант выполняется синхронно в обработчике ответа. Отсчёт браузера
начинается после ответа сервера. Это не оставшееся время в начале s6.
Проверяем `field/after` на s6, `visible/a.visible` на s7 и
`stored/a.stored` отдельным GET, затем DELETE и пустоту. Таймеры вокруг
исходных `evaluate_all` и `wait_for_timeout` охватывают только s6.
Тела полей в измерительные события не попадают.

В пилоте `session-pilot` за 5,154 с pytest пропустил все 8 заказов,
но оценка плана завершилась кодом 10. Между действием и подтверждением
перехода before → after было дополнительное чтение Saved на s6.
Перенесли подтверждение поля непосредственно за клик, сохранив проверку
Saved и отдельный GET. В `session-direct` прошли все 8 за 4,702 с.
План не менялся. Пилот запущен той же командой, что direct, с именем
pilot и первоначальной последовательностью шагов.

[Разбор](results.py) проверяет все семь шагов, операции Playwright,
четыре утверждения на заказ, ID попыток, отпечатки полей, состояние и
очистку. На новом снимке независимые счётчики повторных чтений и пауз
сошлись с агрегатом. Первый черновик разбора остановился на пустом имени
теста у `browser.worker_start`. Допустили служебные заметки при старте
воркера, сохранили запрет на непривязанные действия, пробы и утверждения,
повторно разобрали исходные файлы.

A — `c9379a5`, B — `0cac060`. В каждом новом процессе 32 заказа.
Знак разницы B − A. Время процесса включает старт Python, статическую
пробу, сервер, pytest, оценку и завершение. Время s6 суммарное по
воркерам, оно перекрывается с работой других заказов.

| Пара | Порядок | A, мс | B, мс | Δ процесса, мс | Δ pytest, мс | Δ суммы s6, мс | Δ чтений |
|---|---|---:|---:|---:|---:|---:|---:|
| p0 | AB | 11 093,6 | 10 804,1 | −289,4 | −387,3 | +2,2 | +9 |
| p1 | BA | 11 350,5 | 11 151,8 | −198,7 | +8,1 | +12,3 | +11 |
| p2 | AB | 10 757,1 | 10 769,5 | +12,5 | −240,0 | +36,5 | +10 |
| p3 | BA | 10 767,5 | 11 195,1 | +427,6 | +356,4 | +88,8 | +14 |
| p4 | AB | 11 000,9 | 10 911,9 | −89,0 | −34,6 | +31,0 | +9 |

Медиана разности за процесс −89,0 мс, pytest −34,6 мс, до конца
оценки −12,6 мс. Разброс перекрывает эффект. Например, в p1 сумма
длительностей клика выросла на 795,8 мс, в p2 снизилась на 523,3 мс.
Все 320 заказов и 1 280 утверждений подтверждены без повторов действий.
В каждой паре совпали хеши сценария, плана и привязок вариантов,
по 32 GET формы, 32 POST сохранения, 96 GET состояния и 32 DELETE на
сторону. Последний положительный запуск `session-p4-0cac060`.

| Задержка, мс | Медиана s6 A / B, мс | p95 A / B, мс | Чтения A / B | Сумма s6 A / B, мс |
|---:|---:|---:|---:|---:|
| 0 | 8,45 / 8,10 | 9,7 / 10,7 | 41 / 42 | 361,4 / 384,8 |
| 40 | 66,85 / 61,45 | 72,9 / 75,0 | 117 / 125 | 2 620,3 / 2 476,7 |
| 60 | 72,60 / 85,65 | 96,2 / 95,1 | 135 / 152 | 3 155,3 / 3 284,4 |
| 85 | 98,35 / 100,85 | 107,1 / 118,3 | 161 / 188 | 3 965,7 / 4 127,6 |
| Все | 69,80 / 69,00 | 104,4 / 115,2 | 454 / 507 | 10 102,7 / 10 273,5 |

На 160 заказов заданные интервалы сократились с 4 410,0 до 3 429,6 мс.
Фактические паузы Playwright уменьшились только с 7 354,8 до 7 292,1 мс.
Время вызовов чтения выросло с 2 450,8 до 2 688,5 мс. Паузы включают
доставку команды и ответа. Разницу нельзя приписать одному таймеру ОС.

## Дефекты и отказ при дубликате

Отдельно 8 процессов по 4 заказа с 4 POST сохранения в каждом.
В обоих снимках скрытое поле, подмена скрытым элементом с правильным
значением и собственный getter поверх неверного значения отклонены во
всех 24 случаях на s6. Бюджет 10 000 мс, фактически 10 004,0–10 020,1 мс.
У A было 79–80 чтений, у B по 88. При остановке на s6 пропущенные
a.visible и a.stored отмечены отсутствующими. Эти прогоны не вошли в
скоростную серию.

У A отклонены 4 из 4 дубликатов, у B 3 из 4. В последнем запуске
`session-duplicate-0cac060` заказ 2 на gw2 прошёл s6 за 60,8 мс.
В `run-gw2.jsonl`, событие 33, статусы different, different, matched.
Все четыре утверждения зачтены. Прогон целиком завершился с кодом pytest 2
и оценки качества 10. [Разбор](results.py) в режиме negative намеренно
остаётся красным на исходных артефактах, поскольку требует отказа всех
четырёх. По одной серии нельзя приписывать дефект изменению пауз.

В локальном драйвере `coreBundle.js`, `_evalOnSelectorAll` сначала
получает массив, затем отдельно вызывает выражение на этом массиве.
[Проба](split.py) вставляет второй узел **перед** установкой значения
первого в одной задаче браузера. Состояние «единственное поле с filed»
никогда не существовало. Для 60 стабильных дубликатов вернулся ambiguous,
для 60 неизменённых полей different. В серии из 240 переключений за
1–4 мс у 74 вызовов массив содержал один узел, видимый DOM уже два,
а исходный предикат сообщил matched. По задержкам 29, 39, 6 и 0.
Это механизм ложного успеха на том же движке. В исходной записи заказа
нет отдельного измерения размера живого DOM внутри callback.

## Регрессия снимка

На `0cac060` прошли 186 тестов, 1 упал за 17,40 с. В
`tests/test_ui_values.py:305` тест `test_late_answer_is_not_a_pass`
получил inconclusive вместо failed. Контроль с виртуальными часами
(ответ 125 мс при бюджете 80 мс) воспроизвёл inconclusive для голой
строки matched вместо требуемой пары и failed для штатной пары matched
с отпечатком. Ни один запоздалый ответ не засчитан. Тест в соседней
ветке не правили. Изменения этого аудита касаются только лабораторных
скриптов и записей. Полный pytest этой ветки приведён в ND-LAB-62.

## Воспроизведение

Новый каталог `outputs/nd-lab63`. Сводки `pairs.log`, `times.json`,
`results.log`, `summary.json`, `negative.log`, `split.log`, `late.log`,
`focus.log`. У каждого запуска свои `pytest.log`, `ci.json` и
`runs/session-<имя>/run-gw*.jsonl`. Успешные запуски содержат также
`result.json`. Последняя команда выполняет тесты соседнего снимка
в отдельном процессе PowerShell. Два зафиксированных отказа описаны выше.

```powershell
$ErrorActionPreference='Stop'
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-27/ND-LAB-63'
$z="$PWD/outputs/nd-lab63"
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
for rev in ('c9379a566c26f6b359516ef50f849d55cd06d084','0cac060ec84cdc985f7c667ffdc0bfb20f1cedee'):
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
uv run --no-sync ruff format $d
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync ruff check $d --fix
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/trial.py" "$z" 0cac060 direct 8 clean *> "$z/direct.log"
$r=$LASTEXITCODE
Get-Content "$z/direct.log" -Tail 15
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/trial.py" "$z" *> "$z/pairs.log"
$r=$LASTEXITCODE
Get-Content "$z/pairs.log" -Tail 15
if($r){exit $r}
}
Invoke-SerialLab {
foreach($fault in 'hidden','replacement','getter','duplicate'){
    foreach($rev in 'c9379a5','0cac060'){
        $name="$fault-$rev"
        uv run --no-sync python -B "$d/trial.py" "$z" $rev $name 4 $fault *> "$z/$name.log"
        $r=$LASTEXITCODE
        Get-Content "$z/$name.log" |Select-String '^session-|^requests'
        if($r -ne 1 -or (Test-Path "$z/$name/result.json") -or !(Test-Path "$z/$name/ci.json")){throw "Unexpected outcome $name"}
    }
}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/results.py" "$z" *> "$z/results.log"
$r=$LASTEXITCODE
Get-Content "$z/results.log" -Tail 15
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/results.py" "$z" negative *> "$z/negative.log"
$r=$LASTEXITCODE
Get-Content "$z/negative.log" -Tail 15
if($r){Write-Output "Negative audit failed ($r), see negative.log"}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/split.py" "$z/0cac060/src" *> "$z/split.log"
$r=$LASTEXITCODE
Get-Content "$z/split.log" -Tail 15
if($r){exit $r}
}
$env:NO_PROXY=$original
Invoke-SerialLab {
@"
import sys
from pathlib import Path
src=Path(r'$z/0cac060')
sys.path[:0]=[str(src/'src'),str(src)]
import pytest,testence
from tests.test_field_sample import actions, BIND, FIELD, FP, PRIVATE, StepFailed
from tests.test_state_budget import setup_clock
assert Path(testence.__file__).resolve().parent.parent == src/'src'
for shape,expected in [('bare','inconclusive'),('sample','failed')]:
    with pytest.MonkeyPatch.context() as mp:
        engine,clock,loc,page,_=setup_clock(mp,limit=80)
        def late(script,value):
            assert script == engine._VISIBLE_VALUE_SAMPLE
            clock.now=125
            return 'matched' if shape=='bare' else ['matched',FP]
        loc.evaluate_all.side_effect=late
        ex,events=actions(engine)
        with pytest.raises(StepFailed):
            ex.expect_value(FIELD,PRIVATE,**BIND)
        print(shape,events[1]['outcome'])
        assert events[1]['outcome']==expected
"@ | uv run --no-sync python -B - *> "$z/late.log"
$r=$LASTEXITCODE
Get-Content "$z/late.log"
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
$rev='0cac060'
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
"@ | uv run --no-sync python -B - -q "$t/test_field_pacing.py" "$t/test_field_sample.py" "$t/test_field_timing.py" "$t/test_state_budget.py" "$t/test_ui_values.py" -p no:cacheprovider --basetemp="$z/tmp/focus" --tb=short -rs *> "$z/focus.log"
$r=$LASTEXITCODE
Get-Content "$z/focus.log" -Tail 14
if($r){exit $r}
}
```

## Следующая проверка

В своей ветке воспроизвести расхождение массива с DOM. Для обычного
`data-testid` проверить поиск и предикат внутри одного вызова, включая
открытые Shadow DOM. Проверить дубликат, смену адреса поля, поздний ответ,
неизменность UI и GET хранилища и стоимость на большом документе.
Первый контроль на текущей ветке использует тот же измеритель.

```powershell
Invoke-SerialLab { uv run --no-sync python -B "$d/split.py" "$PWD/src" }
```

На базе `3bdd541` в `base.log` получено ещё 59 ложных matched из 240
переключений (30, 28, 0, 1). Все 120 стабильных контролей верны.
Ruff проверил 444 файла, mypy 141, 14 тестов документации прошли за 0,60 с.
