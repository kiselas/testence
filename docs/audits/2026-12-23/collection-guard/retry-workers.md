# S8-363. Обрывы повторов на четырёх воркерах

26 декабря 2026 года. Testence от `02ed8fffba6d3fae2caa96d96a64328516686830`,
Windows 11, CPython 3.13.11, pytest 9.1.1. Продолжение
[учёта попыток](attempt-projection.md) и [проверок HTML и JUnit](attempt-names.md).
Изменены [сверка](../../../../src/testence/evidence/reconcile.py)
и [метрики](../../../../src/testence/metrics.py).

**При одинаковом итоговом числе 192 старый отчёт терял 64 настоящих
пропуска и добавлял 64 ложных.** Ошибка повторилась при обоих порядках
поступления событий. После изменения все 192 пропуска совпадают
с планом по воркеру, варианту и количеству. Исправлено и повторное
чтение длительности всего прогона. Лишних подтверждений у поздних
успехов не обнаружено.

## Три исправления

1. Если A завершился с признаком повтора, B начал работу и не записал
   конец, а затем снова начался A, прежний счётчик A попадал к поздней
   копии. Для первого A возникал лишний `not_run`, у позднего —
   ложный `retry_count`. При обратной ошибке, когда оборвался именно
   начавшийся повтор A, следующий B приводил к двойному учёту A.
   Исчезал настоящий пропуск или возникал `each_unexpected`.
   Теперь при пересечении стартов цепочка этого воркера завершается
   с диагностикой `overlapping_attempt` и `incomplete_retry`.
   Если у открытой попытки тот же вариант, её `aborted` уже учитывает
   запуск. Иначе прерванный вариант учитывается отдельно.
   У позднего A собственный счётчик. Попытка приписать себе два старых
   повтора по-прежнему даёт `retry_count`.
2. В `case_duration_s` синтетические `not_run` и `aborted` вносили
   два нуля. На одном измеренном тесте с длительностью 60 мс медиана
   получалась 0 мс, p95 — 50 мс. Теперь обе оценки равны 60 мс.
   Реальное измерение 0 мс сохраняется. В учёте исходов и уверенности
   пропуски и обрывы остаются.
3. После объединения журналов `run.end` мог содержать имя первого
   воркера и длительность контроллера. Повторная сверка видела только
   конец воркера и теряла время сеанса. В контрольном JUnit поле
   `testsuites/@time` было `0.000` вместо `60.000`.
   Теперь единственный контроллер задаёт координаты и длительность
   итогового события. Худший исход, ошибка и код выхода сохраняются.
   При отсутствии контроллера или неоднозначном времени длительность
   воркера не подставляется. Старый одиночный журнал без поля `worker`
   сохраняет свою длительность. Повторная сверка даёт те же события.

## Как проверяли

[Сценарий](retry_workers.py) создаёт локальные синтетические журналы
`testence/2` через `EvidenceWriter` с манифестом и четырьмя отдельными
файлами воркеров в режиме `each`. Это четыре экземпляра писателя
в одном процессе. События получают воспроизводимые метки времени.
Все старты в очередной группе предшествуют её шагам, а концы записываются
в обратном порядке. В `reverse` меняется порядок воркеров внутри группы.
Это проверка чтения журналов. Время настоящего запуска через xdist
и поведение продукта здесь не измерялись.

В каждом из 64 блоков заказаны A, B, A, A у каждого воркера. Идентификаторы
вариантов меняются между блоками, у всех единое маскированное имя.
У A от одного до четырёх ранних повторов. Роли воркеров меняются циклически.
В повреждённых сериях на одном воркере отсутствует конец B, на втором
отсутствует конец повтора A, третий переходит к B сразу после повтора,
четвёртый завершает цепочку. Затем на том же воркере снова запускается A,
иногда с собственным повтором. На первых трёх по роли воркерах
одна копия A не запускается. В конце у каждого ещё одна копия `tail`
с 32 неудачными попытками. Контроль завершает все цепочки успехом.

У каждой начатой попытки свой `proof_id` и уникальная метка шага.
Требование `save / stored` проверяется через синтетический `custom`.
В каждой повреждённой серии у одного позднего успеха специально
отсутствует подтверждение. При наличии подтверждений у соседей этот
исход остаётся `passed / unverified`. Проверяются список предыдущих
попыток в исходном порядке, все шаги и утверждения, собственная
ошибка каждого контроля, число реально наблюдавшихся подтверждений,
отсутствие доказательств у пропуска, число повторов и состав пропусков
по воркерам и вариантам. Сверка и повторная загрузка используются
вместе, чтобы проверить неизменность результатов.

В JUnit проверяются XML, тип исхода, собственная метка шага,
`testence.proof_id`, `testence.variant_id`, `testence.assurance` и
список `testence.rerun`. В Chromium открывается локальный HTML.
С каждого элемента отчёта считываются оба статуса и метка шага,
проверяется предупреждение о неполном прогоне. Код `evaluate_ci`
вызывается как локальная функция в двух режимах с исходным кодом
тестов 0. Задания CI/CD не запускались.

## Результаты длинной серии

В каждом запуске 1 028 выбранных копий из 129 вариантов.
Для `forward` и `reverse` результаты сопоставлены с расписанием
независимо друг от друга.

| Показатель | Контроль | Прямой порядок | Обратный порядок |
|---|---:|---:|---:|
| Записано событий | 9 634 | 7 885 | 7 885 |
| Начатых попыток | 1 924 | 1 600 | 1 600 |
| Неудачных попыток с признаком повтора | 896 | 896 | 896 |
| Повторов при своей итоговой попытке | 896 | 448 | 448 |
| Успешных исходов | 1 028 | 576 | 576 |
| Начатых без конца | 0 | 128 | 128 |
| Копий без старта | 0 | 192 | 192 |
| Подтверждено / без подтверждения | 1 028 / 0 | 575 / 1 | 575 / 1 |
| Неопределённых исходов | 0 | 320 | 320 |
| Строк JUnit | 1 028 | 1 344 | 1 344 |
| Карточек HTML | 1 924 | 1 792 | 1 792 |
| Коды `execution` / `assurance` | 0 / 0 | 10 / 10 | 10 / 10 |

Два повреждённых запуска имеют статус `incomplete`. В каждом
576 успехов, 128 обрывов, 192 пропуска и 132 начатые цепочки
без итоговой попытки. В сумме это 1 028 копий. У 132 цепочек
осталось 448 отдельных неудачных попыток, включая по 32 на последнем
варианте каждого воркера. Старая сверка дала 132 `incomplete_retry`,
128 `overlapping_attempt` и 64 ложных `retry_count`.
Теперь 196 `incomplete_retry` и 128 `overlapping_attempt`.
Эти диагностики пересекаются.

Во всех трёх отчётах проверено время контроллера 60 с при 59 с
у каждого воркера. Это заданные значения, которые должен сохранить
читатель. Предыдущая сверка теряла поле длительности при повторной
обработке всех трёх запусков. В повреждённых сериях число измерений
`case_duration_s` уменьшилось с 896 до 576. Медиана и p95 остались
по 60 мс. По всем попыткам сохранены отдельные измерения шагов,
по 2 мс. У контроля 1 924 попытки за суммарные 66 160 мс.
У двух неполных запусков сводка `attempt_timing` недоступна.
Историческая доля `interaction_flake_rate` равна 0,5039 для контроля
и 1,0 для каждой повреждённой копии.

| Реальное время на машине, с | Запись | Чтение и проверки | JUnit | HTML и проверка DOM |
|---|---:|---:|---:|---:|
| Контроль | 2,953 | 2,245 | 2,444 | 5,095 |
| Прямой порядок | 2,255 | 1,676 | 2,480 | 3,375 |
| Обратный порядок | 1,870 | 1,331 | 2,577 | 3,864 |

Под блокировкой с 22:19:53 до 22:20:29 по Москве прошло 35,93 с,
включая запуск процессов и сравнение с исходной версией. Ожидание
блокировки в эту длительность не входит. По одному измерению на порядок,
это проверка корректности и стоимости самого эксперимента. Выигрыш
по времени для обычной коллекции здесь не измерялся.

## Границы интерпретации

- HTML считает отдельные карточки, включая повторы и пропуски.
  JUnit прячет связанные повторы в свойствах результата и показывает
  каждую брошенную попытку отдельно. Поэтому общее число строк
  в этих форматах нельзя считать числом выбранных тестов.
  У пропуска в JUnit `proof_id=unknown`, а имя в HTML у всех одинаковое.
  Для различения каждой потерянной копии нужны события с воркером
  и вариантом. В `timing.by_test` замаскированное имя также даёт одну
  строку. Для проверки полноты использован исходный состав коллекции.
- `interaction_flake_rate` — историческая метрика по разным статусам
  при одном коде. Она учитывает и сочетание `aborted` / `passed`.
  Доля не означает, что столько случаев нестабильны в продукте.
  В `stability` обычная доля не рассчитана. У синтетической серии
  нет сопоставимых условий, а у повреждённых копий дополнительно
  присутствует причина `incomplete_run`.
- Следующий контроль — смешанная длинная последовательность без общего
  маскированного имени при замене оборвавшегося воркера.

## Дополнительно проверено на реальном xdist

В [регрессии](../../../../tests/test_retry_workers.py)
`test_real_each_worker_crashes_during_retry_without_losing_another_copy`
два воркера получают по два теста с разными именами. Первая попытка
на gw0 намеренно падает. Вторая ждёт, пока сосед выполнит свой последний
тест, и завершает только собственный процесс с кодом 7. Запуск дочернего
pytest использует `-n2 --dist=each --max-worker-restart=0 --testence-reruns=1`.

В `$z/pytest-live363a/test_real_each_worker_crashes_0/runs/r-20261226-192407-df791b`
оба теста gw1 прошли без повторов. На gw0 остались первый неуспех, одна
прерванная попытка `test_retry` и один `not_run` у `test_tail`.
Журналы контроллера и обоих воркеров сохранены локально. При прямом чтении
и повторном разборе статус `incomplete`, причина `incomplete_retry`,
длительность контроллера 1309,1 мс. Прошедшие тесты не имеют плана и
получили `unverified`, два остальных исхода — `inconclusive`.
Включая дополнительную регрессию, 17 проверок прошли за 2,00 с.
См. `$z/live363a.log`. После задания переменных из раздела ниже выполнить
с новым каталогом временных файлов.

```powershell
if(Test-Path "$z/pytest-live363a"){throw 'used basetemp'}
uv run --no-sync pytest -q tests/test_retry_workers.py -p no:cacheprovider --basetemp="$z/pytest-live363a" --tb=short *> "$z/live363a.log"
$rc=$LASTEXITCODE;Get-Content "$z/live363a.log" -Tail 16;if($rc){throw $rc}
```

## Проверки и повторение

Все первые восемь [регрессий](../../../../tests/test_retry_workers.py)
упали на исходной версии, см. `$z/retry363-red.log`. После исправления
первые четыре модуля с учётом шести дополнительных проверок времени
дали 76 успешных проверок и один пропуск. Перед правкой времени
три из этих шести воспроизводили ошибку в `$z/retry363-redtime.log`.
Добавлены ещё две проверки отсутствующего и неоднозначного времени.
Итоговый адресный набор в `$z/retry363-target.log` — 82 успешных
и один пропуск за 0,83 с. В `test_metrics.py:66` Windows отказала
в создании файловой ссылки, WinError 1314. Все 16 новых проверок
прошли. Первый запуск mypy с общим кешем дал внутреннюю ошибку.
С отдельным кешем ошибок типизации нет. Ruff и `git diff --check` прошли.

Исходный пробный генератор не задал обязательные поля события
`assertion`. После исправления добавлены явная привязка
`oracle=custom` и закрытие писателей при исключении. В `retry363-tiny`
на двух блоках впервые обнаружилась потеря времени. Проверки после
исправления на двух и трёх блоках без браузера прошли в `retry363-tiny-b`
и `retry363-tiny-c`. Для повтора выбрать свободные имена каталогов
и файлов. Команды выполняются в `D:/Projects/testence-s873`.

Малая проверка с Chromium заняла окно с 22:14:28 до 22:14:33,
журнал `$z/retry363-smoke.log`. Основная серия сохранила журналы
`$z/retry363-long.log` и `$z/retry363-baseline.log`. В каталогах
`$z/retry363-long/{control,forward,reverse}` лежат соответствующие
файлы `run*.jsonl`, `manifest.json`, `report.html` и `junit/junit.xml`.
Сравнение с базой подставляло только исходные `reconcile.py` и
`metrics.py`. Чтение и проверка идентичности были общими для обоих
вариантов. В момент проверки в рабочей копии одновременно велась
соседняя работа с `events.py`, `reader.py` и `identity.py`.
Их идентификаторы до и после серии совпали — `41cf2dc0`, `84ea7d70`
и `81bdad6e` соответственно.

```powershell
$z='D:/Projects/testence-s873/outputs/s8155-20261221'
$tv='.venv/Scripts/python.exe'
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$f='src/testence/evidence/reconcile.py','src/testence/metrics.py','tests/test_retry_workers.py','docs/audits/2026-12-23/collection-guard/retry_workers.py'
uv run --no-sync ruff format --check $f
uv run --no-sync ruff check --no-fix $f
uv run --no-sync mypy --cache-dir "$z/mypy363" --show-traceback src/testence/evidence/reconcile.py src/testence/metrics.py
git diff --check -- $f
git hash-object $f
Get-Date -Format o
$name="retry363-target"
if((Test-Path "$z/$name") -or (Test-Path "$z/$name.*")){throw 'choose fresh names'}
& $tv -m pytest -q -p no:cacheprovider tests/test_retry_workers.py tests/test_reconcile_variants.py tests/test_metrics.py tests/test_run_projection.py tests/test_each_evidence.py::test_interrupted_retry_never_pays_for_a_second_or_foreign_copy tests/test_each_evidence.py::test_one_missing_copy_per_worker_even_when_the_variant_passes_elsewhere tests/test_attempt_names.py::test_control_never_attributes_a_legacy_failure_to_the_other_case tests/test_attempt_names.py::test_metrics_compare_the_original_test_code_when_old_names_overlap -rs --basetemp="$z/$name" --tb=short *> "$z/$name.log"
$rc=$LASTEXITCODE
Get-Content "$z/$name.log" -Tail 18
if ($rc) {throw 'pytest'}

$d='docs/audits/2026-12-23/collection-guard'
$deadline=(Get-Date).AddMinutes(55)
$lock=$null
while(!$lock -and (Get-Date) -lt $deadline){try{$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")}catch [IO.IOException]{Start-Sleep -Milliseconds 500}}
if(!$lock){throw 'busy'}
try {
    Get-Date -Format o
    # Малый запуск выполнялся под отдельной блокировкой перед основным.
    & $tv "$d/retry_workers.py" "$z/retry363-smoke" --blocks=1 --browser *> "$z/retry363-smoke.log"
    if($LASTEXITCODE){throw 'smoke'}
    $name="retry363-long"
if((Test-Path "$z/$name") -or (Test-Path "$z/$name.*")){throw 'choose fresh names'}
& $tv "$d/retry_workers.py" "$z/$name" --blocks=64 --browser *> "$z/$name.log"
$rc=$LASTEXITCODE
Get-Content "$z/$name.log" -Tail 18
if($rc){throw 'series failed'}
@'
from collections import Counter
import subprocess,sys
from pathlib import Path
from types import ModuleType
from testence.metrics import read_raw_run
from testence.evidence.reconcile import reconcile_events

def prior(path):
    source=subprocess.check_output(["git","show","02ed8ff:src/testence/"+path+".py"])
    module=ModuleType("testence."+path.replace("/",".")+"_before")
    exec(compile(source,path,"exec"),module.__dict__)
    return module

old=prior("evidence/reconcile").reconcile_events
metrics=prior("metrics")
metrics.reconcile_events=old
def missing(events):
    return Counter((e["worker"],e["variant_id"]) for e in events if e.get("status")=="not_run")

for name in ("control","forward","reverse"):
    directory=Path(sys.argv[1])/name
    raw=read_raw_run(directory)
    a=old(raw)
    b=reconcile_events(raw)
    lost,extra=missing(b)-missing(a),missing(a)-missing(b)
    print(name,"old issues",dict(Counter(e["code"] for e in a[-1].get("integrity_errors",[]))),
        "old missing",missing(a).total(),"lost",lost.total(),"extra",extra.total(),
        "old reprojected wall",old(a)[-1].get("duration_ms"),
        "old samples",metrics.aggregate([directory])["case_duration_s"])
    assert old(a)[-1].get("duration_ms") is None and b[-1]["duration_ms"]==60000
    assert lost.total()==extra.total()==(0 if name=="control" else int(sys.argv[2]))
'@ | & $tv - "$z/retry363-long" 64 *> "$z/retry363-baseline.log"
$rc=$LASTEXITCODE
Get-Content "$z/retry363-baseline.log"
if($rc){throw 'baseline'}
    Get-Date -Format o
}finally{$lock.Dispose()}
```
