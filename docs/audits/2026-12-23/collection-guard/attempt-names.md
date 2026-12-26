# S8-357. Когда имя старого теста выглядит как идентификатор попытки

26 декабря 2026 года, Windows 11, Python 3.13.11, pytest 9.1.1,
Playwright 1.62.0. Testence от `da9b5d5` с [S8-354 и S8-355](attempt-projection.md).
Имена используются в локальном синтетическом потоке событий. Проверка
начинается с уже прочитанных событий. Она не устанавливает, какие
внешние системы могут присылать такие сочетания в файлах.

[Три проверки](../../../../tests/test_attempt_names.py) создают случай,
когда строка `shop|save|a|attempt-gw0-1` совпадает с прежним
представлением структурированной попытки. Именно порядок начала
и конца двух разных тестов определял, какой результат скрывался.
Тест A проекта shop имеет case `save` и обязательную проверку
`save / stored`. Другой тест использует `prior / prior-check`.

| Проверка | До | После |
| --- | --- | --- |
| Отрицательные проверки | Тест A получил чужой отпечаток old и чужое требование | Собственный отпечаток new. Ошибка prior-check принадлежит только другому тесту |
| Смена результата при неизменном коде A | Пропущена, список пуст | В списке только shop/save/a, доля 0,5 |
| Группы событий HTML | Одна на два теста | Две карточки с разными именами и исходами |
| JUnit | Два теста, одно падение | Два теста, одно падение |

В [контролях](../../../../src/testence/controls.py) и
[метриках](../../../../src/testence/metrics.py) используется такой же
ключ из четырёх частей, как при сверке и экспорте. В
[HTML](../../../../src/testence/report/html.py) имена представлены
массивом из одного элемента, полная идентичность — из четырёх.
Изменение применяется только внутри отчёта. Результат с пустой
историей повторов не объявляется доказательством корректности UI.

До исправления оба теста Python упали, см. `$z/red357.log`. Подсчёт
групп в скрипте статического отчёта через Node дал одну группу.
После изменения — две. Проверка итогового HTML через Playwright
открывает локальный файл в Chromium и читает имена и исходы
из DOM. Для JUnit разбирается XML. Оба отчёта получают одни и
те же синтетические события.

```powershell
Set-Location D:/Projects/testence-s873
$z="$PWD/outputs/s8155-20261221"
$tv="$PWD/.venv/Scripts/python.exe"
$d='docs/audits/2026-12-23/collection-guard'
$p='docs/audits/2026-12-23/playwright-diagnostics'
$suite='D:/Projects/ai_rest_gid_nd058/tests_e2e/testence'
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
uv run --no-sync pytest -q tests/test_attempt_names.py -k 'control or metrics' -p no:cacheprovider --basetemp="$z/pytest-red357" --tb=short *> "$z/red357.log"
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
from tests.test_attempt_names import mixed
from testence.export import export_run
from testence.report import html
from testence import metrics
from xml.etree import ElementTree
import tempfile
with tempfile.TemporaryDirectory() as tmp:
 path=Path(tmp)
 html.load_run=metrics.load_run=lambda _: mixed()
 export_run(path,"junit",path/"junit",attachments="none")
 data=ElementTree.parse(path/"junit/junit.xml")
 print([(e.attrib.get("name"),[c.tag for c in e]) for e in data.findall(".//testcase")])
 page=html.render_report(path,path/"report.html").read_text(encoding="utf-8")
 import subprocess
 script=page.split("<script>\n",1)[1].split("function targetText",1)[0]
 print(subprocess.run(["node","-"],input=script+"\n console.log(byTest.size);",text=True,capture_output=True,check=True).stdout)
'@ | & $tv - $suite $z $p
uv run --no-sync pytest -q tests/test_attempt_names.py -k 'control or metrics' -p no:cacheprovider --basetemp="$z/pytest-unit357" --tb=short *> "$z/unit357.log"
uv run --no-sync pytest -q tests/test_attempt_names.py -p no:cacheprovider --basetemp="$z/pytest-target357" --tb=short *> "$z/target357.log"
uv run --no-sync ruff format --check src tests bench scripts examples "$d/combined_cli.py" "$d/comparison_scale.py" "$d/compare_proof_cost.py" "$d/review_actions.py" "$d/each_coverage.py" "$d/each_probe.py" "$d/retry_probe.py" "$d/attempt_projection.py" "$d/loopback_cost.py" "$d/small_rules.py" "$d/scenario_filled.py" "$d/scenario_scale.py" "$d/attempt_batch.py" $p
uv run --no-sync ruff check --no-fix src tests bench scripts examples "$d/combined_cli.py" "$d/comparison_scale.py" "$d/compare_proof_cost.py" "$d/review_actions.py" "$d/each_coverage.py" "$d/each_probe.py" "$d/retry_probe.py" "$d/attempt_projection.py" "$d/loopback_cost.py" "$d/small_rules.py" "$d/scenario_filled.py" "$d/scenario_scale.py" "$d/attempt_batch.py" $p
uv run --no-sync mypy --cache-dir "$z/mypy-cache332" --show-traceback src scripts *> "$z/mypy357.log"
uv run --no-sync pytest -q tests/test_documentation.py tests/test_reference_and_timing.py -p no:cacheprovider --basetemp="$z/pytest-doc356" --tb=short *> "$z/doc356.log"
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/pytest-full357" --tb=short *> "$z/full357.log"
uv run --no-sync pytest examples -q --testence-headless -p no:cacheprovider --basetemp="$z/pytest-examples357" --tb=short *> "$z/examples357.log"
```

Первая команда относится к состоянию S8-355 перед изменениями
в учёте контролей и метрик. Для воспроизведения замените значения
`--basetemp` на свободные. Следующий контроль — длинные цепочки
повторов в HTML и JUnit. Для каждой ожидаемой копии сопоставить
попытки и сработавшие утверждения отдельно от сводных чисел.

## Итог S8-352–357

Первый полный набор запущен до добавления S8-357, изменения вносились
во время прогона. Его результаты сохранены отдельно. Второй запуск
в новом процессе охватывает все изменения ядра и все новые тесты.

| Журнал в `runs/` | Лог в `$z` | Прошли | Пропуски | Время, с |
| --- | --- | ---: | ---: | ---: |
| `r-20261226-165955-97c19a` | full355.log | 3 782 | 4 | 1 265,19 |
| `r-20261226-172101-481e9b` | examples355.log | 5 | 1 | 6,61 |
| `r-20261226-172110-9d0c46` | full357.log | 3 785 | 4 | 1 232,19 |
| `r-20261226-174143-d0dee1` | examples357.log | 5 | 1 | 6,43 |

Все четыре запуска завершены с кодом 0 и статусом `passed`.
`LoadedRun` подтвердил число тестов и отсутствие ошибок целостности.
Успешные проверки фреймворка имеют уровень `unverified`, пропуски —
`inconclusive`. Это подтверждение выполнения регрессии. Пропущены две
проверки символических ссылок, две проверки работы с PID и в примерах
`test_pack_assembly_demo`. В каждом полном запуске одно предупреждение
из `test_pytest_id_escapes_are_a_known_form` о параметре в имени теста.
Время запусков не использовано для сравнения производительности.

Три новых контроля прошли отдельно за 0,94 с. Ruff — 603 файла,
mypy — 149. Документация после добавления отчёта — 19 passed за 0,45 с.
Команды первого запуска приведены в [S8-355](attempt-projection.md).

```powershell
uv run --no-sync pytest -q tests/test_documentation.py tests/test_reference_and_timing.py -p no:cacheprovider --basetemp="$z/pytest-doc357" --tb=short *> "$z/doc357.log"
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
from testence.export import LoadedRun
for name in ["r-20261226-172110-9d0c46","r-20261226-174143-d0dee1"]:
 r=LoadedRun.from_directory(Path("runs")/name)
 print(name,r.run_status,len(r.integrity_errors),collections.Counter((t.status,t.assurance) for t in r.tests))
 print([t.nodeid for t in r.tests if t.status=='skipped'])
'@ | & $tv - $suite $z $p
```

Следующий шаг по скорости — [протокол гостя](../playwright-diagnostics/loyalty-pipe.md)
до раннего запуска чтений в CORE-297 и CORE-299. Приложение и CI/CD
не менялись, проверок пользовательской инфраструктуры не было.
