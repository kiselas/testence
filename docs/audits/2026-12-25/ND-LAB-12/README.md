# ND-LAB-12 · Цена повторного снимка строки

25 декабря 2026 года, ветка `codex/nextdish-observation-lab`. База `4043416`,
проверки целостности [ND-LAB-13](../ND-LAB-13/README.md) в `9f7d9fd`.
Локальный HTML, Windows 11, Python 3.13.11, Playwright 1.62.0, Chromium
151.0.7922.34 headless. Один воркер. Измерений продукта NextDish не было.

## Гипотеза

[ND-LAB-10](../../2026-12-23/ND-LAB-10/README.md) сократил время запроса
на длинном списке. На коротком за дополнительные операции пришлось
платить 0,31 мс по медиане. Проверяем, сколько можно сэкономить на сборе
результата без изменения правил поиска.

В `src/testence/engine/outcome_snapshot.py` только для распознанной формы
`:has(…:text-is("…"))` на проверенном драйвере прежний поиск по предкам
и пересечение в нативном порядке завершаются двумя ветвями `or_`.
Первая выдаёт снимок первого совпадения во временном элементе, вторая
возвращает пустой элемент на случай отсутствия совпадения. Оба вне DOM.
В Playwright 1.62.0 функция `sortInDOMOrder` посещает несвязанные корни
в порядке добавления. Поэтому достаточно прочитать атрибут первого
результата. Убраны вложенная упаковка всего локатора в дополнительный
`or_` и запись отпечатка в общий массив. Обычные и семантические адреса
сохраняют прежний сбор. Нет сохранения узлов или значений между шагами.

Новое испытание `test_row_snapshot_is_fresh_across_navigation_and_context_loss`
в `tests/test_fingerprint_reuse.py` чередует наличие и отсутствие строки
на четырёх документах. На каждом оставлен отвлекающий элемент с тем же
атрибутом. Контроль требует точного совпадения с `evaluate_all`, один
запрос на снимок и отсутствие повторного запроса при потере контекста.
Время ожидания 500 мс относится к диагностике. Проверки интерфейса и
действия используют исходные локаторы без изменения ожиданий.

## Измерения

[probe.py](probe.py) меняет текст перед каждой группой, проверяет
полный словарь и меняет порядок четырёх вариантов по кругу с разворотом.
Формы адреса `list`, `record` и `report` и разметка взяты из ND-LAB-10.
Размер означает число отвлекающих строк. Первые четыре группы каждого
вида исключены из времени. В первом опыте на базе временные обработчики
`capture` и `missing` добавлены в память до запуска браузера. Для повтора
скрипт использует вошедшие в движок обработчики и эталонную функцию
`previous` в [paired.py](paired.py). На каждое измерение приходится
новый запрос к текущему DOM.

* `original` — запрос целым CSS без пересечения, как до ND-LAB-10.
* `current` — обработка строки на `4043416`.
* `capture` — новый способ получения результата.
* `cached` — дополнительное переиспользование описания запроса
  при обязательном новом чтении. В движок этот вариант не вошёл.

Время в мс. Сравнение `current` → `capture`. Экономия по сумме времени.
В `$z/summary.jsonl` также есть p95 и сравнение с двумя другими вариантами.

| Серия | Размер | Медиана | Экономия | Быстрее |
|---|---:|---:|---:|---:|
| probe | 1 | 3,310 → 3,172 | 5,61% | 78/120 |
| recheck | 1 | 2,528 → 2,478 | 4,97% | 118/192 |
| probe | 50 | 3,355 → 3,247 | 3,17% | 74/120 |
| recheck | 50 | 2,086 → 1,982 | 3,22% | 123/192 |
| probe | 1 000 | 8,306 → 8,503 | 0,62% | 61/120 |
| recheck | 1 000 | 6,971 → 6,616 | 3,12% | 114/192 |

На минимальной странице `original` по-прежнему быстрее. В `recheck`
2,342 против 2,478 мс. На 1 000 строках в том же сравнении 25,815
против 6,616 мс, выиграны 192 из 192 пар. Для больших списков p95
относительно `current` вырос с 10,831 до 11,434 мс во второй серии.
Кэш описания локатора не показал устойчивого преимущества по размерам.

## После навигации

`paired.py` повторяет [протокол ND-LAB-10](../../2026-12-23/ND-LAB-10/repeated.py).
Обе стороны проходят через `element_fingerprint`. На каждой стороне
новая навигация, привязанная проверка `order/title`, три новых снимка
и обязательный `evaluate_all` для сверки. Время одного повтора усреднено
внутри стороны. В `pairA` и `pairB` обратный порядок размеров и сторон,
по 12 пар на форму и размер после одной разогревочной пары.
Каждый `repeated/run.jsonl` содержит 234 отдельных ID
`{size}-{shape}-{i}-{arm}`, столько же привязок и отпечатков `picked`.
Числа из `{1,100,1000}.json` объединяет [summary.py](summary.py).

| Размер | Медиана повтора | Повтор быстрее | Медиана цикла | Экономия за цикл | Цикл быстрее |
|---:|---:|---:|---:|---:|---:|
| 1 | 3,499 → 3,442 | 37/72 | 84,518 → 85,291 | 0,23% | 33/72 |
| 100 | 4,228 → 4,147 | 39/72 | 98,895 → 98,808 | −0,29% | 37/72 |
| 1 000 | 8,766 → 9,239 | 30/72 | 438,352 → 449,134 | 0,81% | 38/72 |

Время полного цикла не даёт устойчивого выигрыша. На 1 000 строках
сумма времени повторов в этом опыте выросла на 2,86%. Влияние
повторной загрузки и разного состояния рендерера проверяется отдельно
в [steady.py](steady.py). В каждой паре на одном и том же документе
меняется первая сторона. Время настройки сравнения вынесено из таймера.
После четырёх пар прогрева по 80 пар на форму и размер. На каждой стороне
проверены id, текст и словарь, после серии — полное сравнение с Playwright.

## Воспроизведение

Рабочая папка `C:/Users/kisel/.codex/worktrees/ae60/testence`.
Для повтора выбрать новый каталог результатов. Серии выполняются
по одной, до освобождения FileStream повторять захват через четыре
секунды. При ненулевом коде проверить лог перед продолжением.
Команда проверки ND-LAB-13 указана в [отдельном аудите](../ND-LAB-13/README.md).

```powershell
$z="$PWD/outputs/nd-lab12"
New-Item -ItemType Directory -Force "$z/tmp" | Out-Null
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$env:TESTENCE_DEBUG_PORT='0'
$env:PYTHONUTF8='1'
$d='docs/audits/2026-12-25/ND-LAB-12'
$path='D:/Projects/testence-s873/outputs/s8155-20261221/serial-lab.lock'
function Invoke-SerialLab([scriptblock]$Run) {
    $lock=[IO.File]::Open($path,'OpenOrCreate','ReadWrite','None')
    try { & $Run } finally { $lock.Dispose() }
}
Invoke-SerialLab { uv run --no-sync python "$d/probe.py" "$z/probe.jsonl" --pairs 40 *> "$z/probe.log" }
Invoke-SerialLab {
    uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/fp" --tb=short tests/test_fingerprint_reuse.py tests/test_fingerprint_roles.py tests/test_outcome_snapshot.py tests/test_role_detachment.py tests/test_playwright_wait.py tests/test_failure_diagnostics.py *> "$z/fp.log"
    uv run --no-sync python "$d/paired.py" "$z/pairA" --pairs 12 *> "$z/pairA.log"
    uv run --no-sync python "$d/paired.py" "$z/pairB" --pairs 12 --reverse *> "$z/pairB.log"
    uv run --no-sync python "$d/probe.py" "$z/recheck.jsonl" --pairs 64 *> "$z/recheck.log"
    uv run --no-sync python bench/fingerprint_latency.py --descendants *> "$z/latency.log"
}
uv run --no-sync python "$d/summary.py" "$z" > "$z/summary.jsonl"
Invoke-SerialLab {
    uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/full" --tb=short --durations=12 *> "$z/full.log"
    uv run --no-sync pytest examples -q --testence-headless -p no:cacheprovider --basetemp="$z/examples" --tb=short *> "$z/examples.log"
}
Invoke-SerialLab {
    uv run --no-sync python "$d/steady.py" "$z/steadyA" --pairs 80 *> "$z/steadyA.log"
    uv run --no-sync python "$d/steady.py" "$z/steadyB" --pairs 80 --reverse *> "$z/steadyB.log"
}
uv run --no-sync ruff format --check src tests bench scripts examples docs/audits/2026-12-25/ND-LAB-12 docs/audits/2026-12-25/ND-LAB-13
uv run --no-sync ruff check src tests bench scripts examples docs/audits/2026-12-25/ND-LAB-12 docs/audits/2026-12-25/ND-LAB-13
uv run --no-sync mypy src scripts
git diff --check 4043416..HEAD
```

В `fp.log` 176 прошедших тестов за 38,23 с. В `latency.log` по 16
проверок за цикл, медианы `locator/direct/cold/warm` 132,576 / 113,853 /
109,621 / 70,913 мс. Смена адреса вызвала новое чтение, дубли и неверный
текст отклонены. Ruff прошёл на 434 файлах, mypy на 139.
