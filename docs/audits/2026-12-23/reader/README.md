# S8-246–247 · Одно чтение каждого журнала Testence

23 декабря 2026 года. Windows 11, Python 3.13.11, ядро `reference`.
База Testence `ac72d39`, ветка `codex/outcome-scopes`. Входные данные —
[серия 476](../login/README.md) NextDish `4212d6ee`, приложение `04f436f9`,
локальный синтетический RU, Chromium, один воркер. Повторно обрабатывали
уже сохранённые события без запуска приложения и без CI/CD.
Время браузерного прогона и авторства здесь не измеряли.

## Проверка целостности

**S8-246.** До правки читатель разбирал файл, затем открывал его ещё раз
для сверки с манифестом. В [контролях](../../../../tests/test_reader_snapshot.py)
первое чтение возвращало замену той же длины, второе — исходные байты.
Testence мог пропустить подмену и у контроллера, и у воркера. В первом
запуске `reader246a.log` девять проверок упали, две прошли за 0,28 с.
Это воспроизведение на искусственных данных. Признаков такой подмены
в серии 476 нет.

Теперь длина и SHA-256 берутся из буфера разбора. Оборванная строка
входит в расчёт и остаётся ошибкой даже с корректным манифестом.
У каждого журнала ровно одно чтение содержимого. Проверили контроллер
отдельно, с одним и четырьмя воркерами. Обнаруженное изменение файла
или списка журналов даёт `ledger_changed` и статус `incomplete`.
Если воркер исчез, сохранившиеся данные остаются доступны. Появление
HTML-отчёта прогону не мешает. Проверка файловых атрибутов помогает
обнаружить запись во время чтения, но не гарантирует атомарность или
подлинность каталога. Манифест по-прежнему проверяется отдельно.

**S8-247.** Для записей стандартного формата декодер проверяет позицию
конца JSON и сразу собирает словарь события. Копии изменяемых полей
по-прежнему независимы. При лишних символах повторный разбор исходной
строки сохраняет место ошибки. [20 вариантов](../../../../tests/test_kernels.py)
охватывают обычные записи и записи с общим префиксом, в том числе
кириллицу, допустимые пробелы, второй объект, постороннее значение,
неразрывный пробел и NUL. Вместе с 13 проверками чтения это 33 новых
проверки фреймворка. План и состав UI-тестов NextDish остались прежними.

## Измерения

[measure.py](measure.py) чередует порядок версий в свежих процессах.
Две пары на прогрев, 11 на время, одна отдельная с `tracemalloc`.
Сравниваем медианы по версиям. Обе длительности меньше во всех 11 парах.
Вторая включает первую. Пик выделений Python измерен один раз для
каждой версии и не показывает полную память процесса.

| Метрика для 33 948 960 байт | База | Итог | Снижение |
| --- | ---: | ---: | ---: |
| Чтение и проверка, мс | 501,590 | 448,988 | 10,49% |
| От начала чтения до готового LoadedRun, мс | 676,817 | 629,017 | 7,06% |
| Пик выделений Python, байт | 118 377 349 | 97 386 169 | 17,73% |

Во всех 28 процессах совпали 25 117 событий и результат сверки.
SHA-256 событий после построения модели с сортировкой ключей и LF —
`2318c751857eee0d9d0266a5cf013d95afe18afef703b1975fa3e3375da8b53a`.
Вывод команд `inspect --json` и `timing --aggregate --json` совпал
побайтово. Из 164 случаев 125 сохранили `verified`, 39 — `violated`.
Среди них остаются открытые расхождения из [исходного прогона](../login/README.md).

[small.py](small.py) изолирует стоимость чтения на коротком журнале
с одним и тем же декодером обеих версий. После прогрева — девять пар
по 40 чтений каждой версией. Первое решение заново разрешало все пути.
На четырёх воркерах время выросло с 1,584 до 2,399 мс. Перешли к сверке
имён с полным разрешением при ссылках и несовпадениях. В пробной серии
без воркеров получили 0,580 → 0,603 мс, с четырьмя 1,619 → 1,606 мс.
На коротких журналах стабильный выигрыш не подтверждён.

Повтор через сохранённый скрипт в `small246.log` дал 0,689 → 0,721 мс
без воркеров и 1,747 → 1,717 мс с четырьмя воркерами. В первом случае
дополнительные 0,032 мс приходятся на весь журнал.

## Какие проверки нужны при объединении проходов

[serial_guards.py](serial_guards.py) проверяет временные копии серии 476.
В `guards246.json` зафиксировано, принимает ли вход отдельный потребитель.
Приём входа означает успешное чтение с сохранением 39 нарушений.

| Копия | stand.compare.read | login_timing с serial | LoadedRun.from_directory без ошибок целостности |
| --- | --- | --- | --- |
| Исходная | Да | Да | Да |
| Один дополнительный пробел в начале JSONL, прежний манифест | Да | Да | Нет |
| Лишний журнал воркера с копией первой строки | Да | Да | Нет |
| Проверка перенесена за test.end, манифест обновлён | Нет | Да | Да |

При переносе сохранились все исходные временные метки и номера.
Обычная сортировка Testence восстановила логический порядок. Для
проверки **порядка на диске** нужен доступ к событиям до сортировки.
Поэтому в NextDish по-прежнему нужны и проверка целостности через
`inspect`, и независимая проверка последовательности. Ошибка в одном
из трёх изменённых вариантов должна блокировать объединённую сводку.
Сводка входов сама по себе для решения о приёмке непригодна.

Следующий эксперимент — прочитать единственный журнал вместе с проверкой
манифеста, передать физический порядок в проверку попыток, затем один раз
собрать модель. Оставить стандартное слияние параллельных журналов
без изменений. Повторить команду с `serial_guards.py` ниже и добавить
её четвёртым потребителем. Проверить совпадение исходов в 476 и
контролей в 472–474. Сравнить время и память до переноса в NextDish.

## Как повторить

Команды выполнялись из корня Testence. Для повторного запуска указать
новый каталог результатов и путь к локальной серии. Файлы результатов,
исходные журналы и распакованная база остаются в игнорируемых каталогах.

```powershell
$fw='D:/Projects/testence-s873'
$z="$fw/outputs/s8155-20261221"
$suite='D:/Projects/ai_rest_gid_nd058/tests_e2e/testence'
$d="$fw/docs/audits/2026-12-23/reader"
$run="$suite/runs/nd058-476"
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
New-Item -ItemType Directory -Force -Path $env:TEMP | Out-Null
$base="$z/base246"
New-Item -ItemType Directory -Path $base -ErrorAction Stop | Out-Null
git archive --format=zip -o "$base/source.zip" ac72d39 src/testence
Expand-Archive -LiteralPath "$base/source.zip" -DestinationPath $base
uv run --no-sync python "$d/measure.py" compare "$base/src" "$fw/src" $run 11 *> "$z/reader246-final.json"
foreach($arm in 'before','after'){
 $env:PYTHONPATH=if($arm -eq 'before'){"$z/base246/src"}else{"$fw/src"}
 uv run --no-sync python -c "from testence.cli import main; raise SystemExit(main())" inspect $run --json *> "$z/inspect246-$arm.json"
 if($LASTEXITCODE){throw "inspect $arm"}
 uv run --no-sync python -c "from testence.cli import main; raise SystemExit(main())" timing $run --aggregate --json *> "$z/timing246-$arm.json"
 if($LASTEXITCODE){throw "timing $arm"}
}
foreach($prefix in 'inspect246','timing246'){
 if((Get-FileHash "$z/$prefix-before.json").Hash -ne (Get-FileHash "$z/$prefix-after.json").Hash){throw "different $prefix"}
 "$prefix identical"
}
$env:PYTHONPATH="$fw/src"
uv run --no-sync python "$d/small.py" "$z/base246" *> "$z/small246.log"
$env:PYTHONPATH="$suite;$fw/src"
uv run --no-sync python "$d/serial_guards.py" $run *> "$z/guards246.json"
Remove-Item Env:PYTHONPATH
```

Первая попытка сравнить CLI через `python -m testence` завершилась до
чтения журнала. У пакета нет `__main__`. Выше приведён рабочий вызов.

## Регрессия

```powershell
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/pytest-reader246e" --tb=short tests/test_reader_snapshot.py tests/test_metrics.py tests/test_startup_cost.py tests/test_kernels.py *> "$z/reader246e.log"
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/pytest-full246" --tb=short --durations=12 *> "$z/full246.log"
uv run --no-sync pytest examples -q --testence-headless -p no:cacheprovider --basetemp="$z/pytest-examples246" --tb=short *> "$z/examples246.log"
uv run --no-sync ruff format --check src tests bench scripts examples docs/audits/2026-12-23/reader
uv run --no-sync ruff check --no-fix src tests bench scripts examples docs/audits/2026-12-23/reader
uv run --no-sync mypy src scripts
uv run --no-sync pytest -q tests/test_documentation.py tests/test_reference_and_timing.py -p no:cacheprovider --basetemp="$z/pytest-doc246" --tb=short *> "$z/doc246.log"
```

Профильная проверка в `reader246e.log` дала 75 passed, 1 skipped за 0,85 с.

Полная серия `full246.log` заняла 1 064,14 с. Из 2 765 проверок прошли
2 760, пропущены четыре, одно предупреждение `PytestWarning` в
`pytest_plugin.py:768`. Упала одна проверка
`test_current_documentation_has_no_broken_local_links`. Обе дорожные
карты, журнал и очередь NextDish уже ссылались на этот отчёт, пока его
файл ещё не был создан. После добавления файла все 19 проверок
документации и сводок, включая упавшую, прошли за 0,44 с в `doc246.log`.
Полная серия повторно не запускалась. В `examples246.log` прошли пять
примеров, один пропущен за 6,90 с. Ruff проверил 426 файлов, mypy — 139.
Изменений в приложении, параметрах CI и тестах NextDish нет.

После обновления записей о трёх копиях журнала повторная проверка
документации дала 14 passed за 0,25 с.

```powershell
uv run --no-sync pytest -q tests/test_documentation.py -p no:cacheprovider --basetemp="$z/pytest-doc246final" --tb=short *> "$z/doc246final.log"
```
