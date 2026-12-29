# S8-270 · Проверять маршрут до ответа о готовности

23 декабря 2026 года. Testence `codex/outcome-scopes`, база `dd07bad`.
Windows 11, Python 3.13.11, pytest 9.1.1, Playwright 1.62.
В локальном плане `redirect` сценарий `checkout`, требование `cart`,
проверка `row`. Измеряется только подготовка к запуску, без заключения
о состоянии корзины. Из NextDish `135437be` взяты связи сценариев
и проверок. Все ответы локальные и синтетические.

## Дефект и выбор режима

В исходном варианте запрос к данным мог через 302 прийти на форму
входа и получить 200. Даже при проверке конечного адреса можно пропустить
промежуточный переход с возвратом. В первой серии 11 отказов тестов,
из них девять ложных успехов проверки. В двух случаях чужой адрес
уже отклонялся, но после запроса к нему.

* Без `redirects` сохраняется обычное открытие urllib. Отклоняем историю
  переходов и изменившийся адрес. Остановка **до** второго запроса
  не гарантирована. У стороннего opener, скрывшего историю и вернувшего
  исходный URL, промежуточный переход не виден.
* `"redirects": []` останавливает проверку до следующего запроса.
  Непустой список требует все указанные статусы и адреса в заданном
  порядке, с параметрами, без смены источника и повторов. Пример
  в [руководстве](../../../ru/agent-workflow.md). Отдельно проверяются
  финальный статус и заданное условие JSON. Изменение маршрута требует
  пересмотра хеша определения при закреплённом плане.
* Для явного списка используется отдельный opener. Настройки внешнего
  прокси и доверия нужно проверить в целевой среде. На машине проверены
  параметры TLS через имитацию, без соединения с внешним сервером.
  Лимит TCP относится только к исходному локальному соединению.

## Цена на четырёх последовательных пробах

[timing.py](timing.py) сверяет все пути GET, порядок и причины блокировок.
Медиана checks_ms после одного прогрева, семь повторов с чередованием
режимов. Форма искусственно задержана на 60 мс при каждом обращении.

| Вариант | Данные, мс | Вход, мс | Возврат, мс |
| --- | ---: | ---: | ---: |
| dd07bad, всё ready | 16,8 | 303,7 | 34,5 |
| Первый вариант без списка | 5,6 | 255,6 | 34,9 |
| Первый вариант с пустым списком | 120,9 | 129,6 | 120,0 |
| После отложенного создания контекста TLS, без списка | 6,5 | 305,0 | 29,7 |
| То же с пустым списком | 7,0 | 5,8 | 6,5 |
| Итог без списка | 19,1 | 291,5 | 25,8 |
| Итог с пустым списком | 18,3 | 18,8 | 19,7 |

После исправления только данные дают ready. Для входа получилось 4 GET
вместо 8, для возврата 4 вместо 12. Экономия 93,6% относится к последней
паре с задержанной формой. На прямом ответе стабильный выигрыш не доказан.
Первый вариант создавал хранилище доверия даже для HTTP. Отдельный тест
на это упал до исправления. Для HTTPS сохранены штатные проверки.

[overhead.py](overhead.py) изолирует повторный разбор уже совпавшего URL.
Подмена urlopen, 12 серий по 2000, исключены две прогревочные. Медианы
мс на тысячу проверок статуса / JSON в порядке запуска процессов
после → до → до → после составили 14,285 / 11,365 → 17,992 / 23,5225 →
21,648 / 20,558 → 5,9315 / 9,7615. Нагрузка менялась. Сетевую задержку
и ускорение полного набора из этой пробы оценить нельзя.

## Контроль зависимостей

[matrix.py](matrix.py) собирает один синтетический план по связям 166
сценариев, 26 HTTP и десяти проверок окружения. Каждый запрос ограничен
loopback. Для одного и двух потоков поочерёдно подменяем каждую пробу
формой входа, отдельно убираем запрет из закреплённого определения.
Проверяем порядок, точный набор блокировок и число GET. В контролях
меняются статус, адрес, наличие перехода и значение JSON.

## Воспроизведение

В PowerShell из корня worktree, с отдельным каталогом для каждой серии.
Для исходного замера брать код dd07bad и текущие файлы пробы и теста.
В промежуточной версии до исключения повторного разбора URL сохранена
копия пакета в `$z/lazy270/testence`. Выводы в игнорируемом каталоге.

```powershell
$fw='D:/Projects/testence-s873'
$z="$fw/outputs/s8155-20261221"
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$d="docs/audits/2026-12-23/readiness-redirects"
$env:PYTHONPATH="$fw/src"
# dd07bad
uv run --no-sync pytest -q tests/test_readiness_redirects.py -k 'test_unapproved_redirects or test_final_location' --basetemp="$z/pytest-ready270a" --tb=short -p no:cacheprovider *> "$z/ready270a.log"
uv run --no-sync python "$d/timing.py" --baseline > "$z/before270.jsonl"
# Первая реализация
uv run --no-sync pytest -q tests/test_readiness.py tests/test_settings_hardening.py tests/test_readiness_definitions.py tests/test_readiness_redirects.py --basetemp="$z/pytest-ready270b" --tb=short -p no:cacheprovider *> "$z/ready270b.log"
uv run --no-sync python "$d/timing.py" > "$z/after270.jsonl"
uv run --no-sync pytest -q tests/test_readiness_redirects.py -k 'plain_http_does or strict_tls or authorized_hop' --basetemp="$z/pytest-ready270c" --tb=short -p no:cacheprovider *> "$z/ready270c.log"
# Отложенное создание контекста
uv run --no-sync pytest -q tests/test_readiness.py tests/test_settings_hardening.py tests/test_readiness_definitions.py tests/test_readiness_redirects.py --basetemp="$z/pytest-ready270d" --tb=short -p no:cacheprovider *> "$z/ready270d.log"
uv run --no-sync python "$d/timing.py" > "$z/lazy270.jsonl"
Copy-Item -Recurse -LiteralPath src/testence -Destination "$z/lazy270/testence"
# Итог
uv run --no-sync pytest -q tests/test_readiness.py tests/test_settings_hardening.py tests/test_readiness_definitions.py tests/test_readiness_redirects.py --basetemp="$z/pytest-ready270e" --tb=short -p no:cacheprovider *> "$z/ready270e.log"
uv run --no-sync python "$d/timing.py" > "$z/last270.jsonl"
foreach($mode in @("new1","old1","old2","new2")){
 if($mode -like 'old*'){$env:PYTHONPATH="$z/lazy270"}else{$env:PYTHONPATH="$fw/src"}
 uv run --no-sync python "$d/overhead.py" > "$z/hot270-$mode.jsonl"
}
uv run --no-sync ruff format --check src tests bench scripts examples docs/audits/2026-12-23/readiness-redirects
uv run --no-sync ruff check --no-fix src tests bench scripts examples docs/audits/2026-12-23/readiness-redirects
uv run --no-sync mypy src scripts *> "$z/mypy270f.log"
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/pytest-full270" --tb=short *> "$z/full270.log"
uv run --no-sync pytest examples -q --testence-headless -p no:cacheprovider --basetemp="$z/pytest-examples270" --tb=short *> "$z/examples270.log"
uv run --no-sync python "$d/matrix.py" "D:/Projects/ai_rest_gid_nd058/tests_e2e/testence" *> "$z/matrix270a.log"
uv run --no-sync ruff format --check $d
uv run --no-sync ruff check --no-fix $d
uv run --no-sync pytest -q tests/test_documentation.py tests/test_reference_and_timing.py -p no:cacheprovider --basetemp="$z/pytest-doc270" --tb=short *> "$z/doc270.log"
git diff --check
```

Первая реализация прошла 224 проверки за 6,02 с. В ready270c упал
`test_plain_http_does_not_build_a_tls_store`, ещё две проверки прошли.
После исправления 227 прошли за 4,47 с и после финальной оптимизации
за 4,10 с. Неиспользуемый импорт удалён после первого запуска Ruff.

Для каждого значения http_workers проверены 5 312 результатов за 32
подготовки и 884 GET. Все 26 одиночных подмен обнаружены, 234 зависимых
результата заблокированы. Все 26 удалений ограничения выявлены до GET.
В двух положительных контролях нет блокировок. Четыре отрицательных
заблокировали по 166 сценариев. Вывод в `$z/matrix270a.log`.

Полный pytest `runs/r-20261223-155752-165ff9` прошёл за 1 084,06 с,
3 157 успешно, 4 пропуска, одно прежнее предупреждение о параметре
`test_pytest_id_escapes_are_a_known_form`. Примеры
`runs/r-20261223-161557-e039b1` за 6,22 с, 5 успешно и один пропуск.
Ruff проверил 436 файлов, mypy 141. Документация и отчёты 19 за 0,44 с.
Следующая проба — запустить команду matrix.py выше с добавленным ответом
HTML 200 без перехода для маршрута, которому задан признак JSON.
