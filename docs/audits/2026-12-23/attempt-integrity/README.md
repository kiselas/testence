# S8-275 · Чужой результат в отчёте о попытке

23 декабря 2026 года, Windows 11, Python 3.13.11, pytest 9.1.1,
Playwright 1.62.0, Chromium. Ветка `codex/outcome-scopes`, база `0114dfb`.
Использованы синтетические записи Testence и сохранённая серия NextDish
`nd058-476` на рабочей копии `135437be`. Файлы прогонов и приложение
не менялись, CI/CD не запускался. Локальный вызов evaluate_ci в копиях
проверяет контракт оценки.

## Дефект и контроль

В `shop.save` / `save` кнопка Save даёт проверку интерфейса
`visible/a.visible` и отдельное чтение `stored/a.stored`. Если заменить
идентичность сразу всех трёх событий шага, они по-прежнему согласованы
между собой. В старой оценке этого хватало. Независимое чтение тоже
могло относиться к другой попытке. Дублирование обязательного ID
с `required=false` уменьшало число требований с двух до одного.

[audit.py](audit.py) проверяет 27 изменений. Семь касаются объявления,
по десять меняют принадлежность целого UI-шага или результата API.
В каждой строке указано число принятых подмен на одних и тех же входах.

| Слой проверки | До | После |
| --- | ---: | ---: |
| evaluate_attempt по переданной группе событий | 24 | 1 |
| LoadedRun после группировки | 16 | 1 |
| Сверка с отдельным утверждённым планом | 16 | 0 |
| Локальная оценка сохранённой копии без плана | 0 | 0 |
| Та же оценка с планом | 0 | 0 |

Оставшийся случай без внешнего плана — одиночное корректное по типу
объявление `required=false` без дубля. Узнать, что ранее требовалось
`true`, позволяет только независимое сравнение. Для приёмки нужен
утверждённый UI-план. Неоднозначные объявления отклоняются везде.

Положительный контроль проходит все пять проверок. Копируем его журнал
побайтно. В первых пробах перезапись JSON уже вызывала отказ проверки
целостности. У всех 27 изменённых копий исходный манифест сохранён,
поэтому отказ на диске был и до изменения. Это не доказательство обхода
CI. Сравнение самих событий проведено отдельно в памяти.

## Два реальных варианта локального стенда

[variants.py](variants.py) использует два варианта `reference` и
`setup-read` из четырёх воркеров `fresh-valid`. Вызываются те же
проверки, что в [регрессии](../../../../tests/test_ui_transitions.py).

* 16 подмен в обе стороны охватывают вариант, параметры, воркер и
  идентификатор попытки. После восстановления 16 проверок снова успешны.
  Если оба варианта достались одному воркеру, контроль воркера использует
  отдельное значение.
* Для `a.stored` план требует видимый результат `a.visible`. Первое
  предположение о двух независимых оставшихся проверках для любого обмена
  оказалось неверным. Подмена UI оставляет только `a.ready`, подмена
  чтения оставляет обе UI-проверки. Параметры обязаны совпадать и при
  проверке всей цепочки сохранения.
* 12 изменений объявлений и 12 подмен параметров или контрольных сумм
  у записи, чтения и результата оракула отклонены.
* Ещё девять изменений сводки проверяют повторное использование доказательства,
  подмену параметров и перенос, потерю или дублирование варианта. Сверяем
  записи начала теста с результатами по сценарию. Синтетическая предыдущая
  ошибка подготовки остаётся в истории повтора своего варианта. Это контроль
  представления в памяти. Реальный механизм повторов проверяет test_reruns.
* Сравнение охватывает зарегистрированные попытки. Если вариант отсутствует
  и в сводке, и в исходных событиях, требуется отдельная ведомость ожидаемых
  вариантов. Для режима proven есть [отдельная ведомость](../../../ru/ci.md)
  и ключ `--variant-inventory`. Полноту самой ведомости здесь не доказываем.

## Реализация и цена

Инвентаризация опирается на ND-LAB-09 до `4043416`. Общая проверка событий
добавляет границы попытки, идентичность UI и API, параметры и согласованность
с итогом. Флаг обязательности должен быть логическим. Дубли не уменьшают
знаменатель. Статус исполнения остаётся прежним. Для старого самостоятельного
потока без UI и схемы плана допускаются контрольные суммы только в начале,
если они отсутствуют во всех последующих событиях доказательства.
Обычный поток с версией плана требует совпадения на всём пути.

* `src/testence/assurance.py`
* `src/testence/persistence.py`
* `src/testence/ui_policy.py`
* `tests/test_assurance_inventory.py`
* `tests/test_ui_transitions.py`
* `tests/test_ui_together.py`
* `tests/test_ui_contexts.py` и `tests/test_ui_select.py`
* `docs/en/ui-quality.md` и `docs/ru/ui-quality.md`

Скрипты выше и эта запись сопровождаются изменениями дорожной карты
на двух языках, журнала и очереди NextDish.

На серии 476 сравниваем полный результат оценки 164 попыток и 95 планов
с зафиксированным образцом. При первой реализации дополнительный обход
полей поднял медианы с 53,91 до 77,90 мс и с 33,43 до 57,16 мс на фоне
регрессии. Для полных событий применили itemgetter, сохранили поэлементное
сравнение для неполных и собираем наблюдения по ID за тот же проход.

Итоговый повтор в четырёх свежих процессах в порядке до, после, после,
до. В каждом исключены два прогрева, взяты десять измерений. Медиана
сверки с планом 55,70 → 59,56 мс. Оценка попыток 32,90 → 36,59 мс.
Медиана суммы 87,57 → 96,37 мс на всю серию. Удорожание 8,80 мс.
Все 126 замечаний и 164 результата совпали с образцом
`7cfe86523c1fe6ba2a5441f580713c18a416c7a63974098e1508e4d7b71fe9b6`.
Оценки — 125 verified и 39 violated. Это разбор в памяти без времени
браузера, не прогноз длительности всего прогона.

## Воспроизведение

Сохранённые локальные входы находятся в `outputs/s8155-20261221`.
Прототип проходил из `stage275/src`. Там отдельно прошли 31 модульный
тест за 0,27 с и проверка типов трёх файлов. Входы для двух проб
создаёт профильный запуск. В новых прогонах нужно подставить имена
каталогов pytest и идентификатор успешного test_real. Для временных
каталогов pytest обязательны новые имена.

В первом профильном запуске 358 passed и 2 failed за 82,83 с.
В обоих вариантах test_action_owner_is_a_real_browser_context прежняя
заглушка не имела истории повторов. В первой замене без run.start
терялся проект, 2 failed за 1,56 с. Теперь проверяется полный LoadedRun
и отказ без test.end. Сохранены три сообщения о чужом контексте и ноль
для своего. Прошли обе проверки за 1,51 с и все 360 профильных за 82,95 с.
Свежие входы `pytest-proof275b` с `r-20261223-171629-8a2cd5` и
`fresh-valid` повторили все результаты проб. Ruff 439 файлов, mypy 142.

В полном прогоне `r-20261223-171730-063642` за 1 111,83 с были
3 283 passed, 4 skipped, одно предупреждение и два отказа.
Примеры `r-20261223-173603-518ca8` дали 5 passed, 1 skipped за 6,19 с.
В test_result_only_context_without_action_rules смена плана только
на test.start теперь обнаруживается. Для положительного контроля
выполняем отдельную сессию по второму плану. В
test_real_dispatch_and_failed_result_do_not_imply_action_omission
после подмены варианта отдельно проверяем ошибку принадлежности
попытке и обе прежние ошибки результата и действия. Код оценки
оставлен без изменений. По двум модулям 100 passed за 26,60 с.

Свежий полный запуск `r-20261223-173725-c7267c` за 1 111,59 с дал
3 285 passed, 4 skipped и одно прежнее предупреждение о параметре
в ID теста. [Сверка](../playwright-diagnostics/compare.py) по имени,
статусу и кратности сохранила все 3 222 результата базы. Добавились
42 успешные проверки переходов и 25 проверок попыток. Примеры
`r-20261223-175556-5e5ee0` дали 5 passed и 1 skipped за 6,32 с.
Справка и документация — ещё 19 passed за 0,38 с.

```powershell
$fw='D:/Projects/testence-s873'
$z="$fw/outputs/s8155-20261221"
$tv="$fw/.venv/Scripts/python.exe"
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$env:PYTHONPATH="$fw/src"
& $tv "docs/audits/2026-12-23/attempt-integrity/audit.py" "$z/pytest-ui272b/ui-policy0" r-20261223-161822-d0ca86 *> "$z/audit275e.log"
$env:PYTHONPATH="$z/stage275/src;$fw"
& $tv "docs/audits/2026-12-23/attempt-integrity/variants.py" "$z/stage275" "$z/pytest-ui272b/transition0/valid" *> "$z/variants275g.log"
$env:PYTHONPATH="$z/stage275/src"
& $tv "docs/audits/2026-12-23/attempt-integrity/audit.py" "$z/pytest-ui272b/ui-policy0" r-20261223-161822-d0ca86 --require *> "$z/audit275h.log"
uv run --no-sync ruff format --check src tests bench scripts examples docs/audits/2026-12-23/attempt-integrity
uv run --no-sync ruff check --no-fix src tests bench scripts examples docs/audits/2026-12-23/attempt-integrity
uv run --no-sync mypy src scripts *> "$z/mypy275.log"
$ErrorActionPreference='Stop'
$d="docs/audits/2026-12-23/ui-client"
$i=0
foreach ($v in 'before','after','after','before') {
 $i++
 $env:PYTHONPATH=if($v -eq 'before'){"$z/base275"}else{"$fw/src"}
 & $tv "$d/review.py" "D:/Projects/ai_rest_gid_nd058/tests_e2e/testence" *> "$z/review275final-$i.log"
 if($LASTEXITCODE){throw 'review'}
 $r=Get-Content "$z/review275final-$i.log" -Raw|ConvertFrom-Json
 "$v $($r.review_ms) $($r.assess_ms) $($r.digest) $($r.assurance)"
}
$env:PYTHONPATH="$fw/src"
uv run --no-sync pytest -q tests/test_assurance.py tests/test_assurance_inventory.py tests/test_ui_transitions.py tests/test_ui_action_windows.py tests/test_ui_policy.py tests/test_ui_together.py tests/test_ui_table.py tests/test_persistence.py tests/test_reruns.py tests/test_negative_proof.py tests/test_inventory.py --basetemp="$z/pytest-proof275" --tb=short -p no:cacheprovider *> "$z/proof275.log"
uv run --no-sync pytest -q tests/test_ui_together.py -k test_action_owner_is_a_real_browser_context --basetemp="$z/pytest-owner275" --tb=short -p no:cacheprovider *> "$z/owner275.log"
uv run --no-sync pytest -q tests/test_ui_together.py -k test_action_owner_is_a_real_browser_context --basetemp="$z/pytest-owner275b" --tb=short -p no:cacheprovider *> "$z/owner275b.log"
uv run --no-sync ruff format --check src tests bench scripts examples docs/audits/2026-12-23/attempt-integrity
uv run --no-sync ruff check --no-fix src tests bench scripts examples docs/audits/2026-12-23/attempt-integrity
uv run --no-sync mypy src scripts *> "$z/mypy275b.log"
uv run --no-sync pytest -q tests/test_assurance.py tests/test_assurance_inventory.py tests/test_ui_transitions.py tests/test_ui_action_windows.py tests/test_ui_policy.py tests/test_ui_together.py tests/test_ui_table.py tests/test_persistence.py tests/test_reruns.py tests/test_negative_proof.py tests/test_inventory.py --basetemp="$z/pytest-proof275b" --tb=short -p no:cacheprovider *> "$z/proof275b.log"
$env:PYTHONPATH="$fw/src"
& $tv "docs/audits/2026-12-23/attempt-integrity/audit.py" "$z/pytest-proof275b/ui-policy0" r-20261223-171629-8a2cd5 --require *> "$z/audit275final.log"
$env:PYTHONPATH="$fw/src;$fw"
& $tv "docs/audits/2026-12-23/attempt-integrity/variants.py" "$fw" "$z/pytest-proof275b/transition0/valid" *> "$z/variants275final.log"
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/pytest-full275" --tb=short *> "$z/full275.log"
uv run --no-sync pytest examples -q --testence-headless -p no:cacheprovider --basetemp="$z/pytest-examples275" --tb=short *> "$z/examples275.log"
uv run --no-sync ruff format --check $d
uv run --no-sync ruff check --no-fix $d
uv run --no-sync pytest -q tests/test_documentation.py tests/test_reference_and_timing.py -p no:cacheprovider --basetemp="$z/pytest-doc275" --tb=short *> "$z/doc275.log"
uv run --no-sync ruff format --check src tests bench scripts examples docs/audits/2026-12-23/attempt-integrity
uv run --no-sync ruff check --no-fix src tests bench scripts examples docs/audits/2026-12-23/attempt-integrity
uv run --no-sync mypy src scripts *> "$z/mypy275c.log"
uv run --no-sync pytest -q tests/test_ui_contexts.py tests/test_ui_select.py --basetemp="$z/pytest-scope275c" --tb=short -p no:cacheprovider *> "$z/scope275c.log"
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/pytest-full275c" --tb=short *> "$z/full275c.log"
uv run --no-sync pytest examples -q --testence-headless -p no:cacheprovider --basetemp="$z/pytest-examples275c" --tb=short *> "$z/examples275c.log"
& $tv "docs/audits/2026-12-23/playwright-diagnostics/compare.py" r-20261223-165418-ddde5d r-20261223-173725-c7267c 67 > "$z/compare275c.log"
@'
import json
from pathlib import Path
from statistics import median
root=Path("outputs/s8155-20261221")
for arm in [(1,4),(2,3)]:
 rows=[pair for i in arm for pair in json.loads((root/f"review275final-{i}.log").read_text(encoding="utf-8-sig"))["samples"]]
 assert len(rows)==20
 print(arm,median(x for x,y in rows),median(y for x,y in rows),median(x+y for x,y in rows),sum(x+y for x,y in rows))
'@ | & $tv -
```

Дальше измерить стоимость общего разбора для плана и отчёта без кэша
между обращениями к изменяемому LoadedRun. При любом изменении повторить
подмены и проверить полное совпадение исходов в серии 476.
