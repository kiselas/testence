# S8-334. Остановка сервера в тестах API

26 декабря 2026 года. Testence от `39f97a2` с S8-328–333.
Windows 11, Python 3.13.11, pytest 9.1.1.

## Предмет проверки

В полном прогоне локальный обработчик `/slow` пытался вернуть ответ
через секунду, когда клиент уже завершил запрос по таймауту 0,2 с.
В `$z/full332.log` поток сервера сообщил ConnectionAbortedError
с кодом Windows 10053 в `tests/test_api_request_evidence.py:70`.
Это происходило вне основного потока, pytest не отметил падения.
На отдельных исходных запусках a и b сообщение не повторилось.

В [фикстуре](../../../../tests/test_api_request_evidence.py) при
завершении теста освобождается ожидание обработчика через локальный
Event. Если клиент продолжает ждать, обработчик всё так же возвращает
поздний HTTP 200 через секунду. Сам клиент, его таймаут, проверка
исключения, отсутствие ответа в записи и валидация схемы сохранены.
Для этой короткоживущей фикстуры интервал проверки остановки
`serve_forever` уменьшен с 500 до 25 мс. Поток приёма соединений
завершается перед закрытием сервера. У общей реализации
`LoopbackHTTPServer` интервал не меняли. Более частые пробуждения
могут быть нежелательны для долгоживущих процессов.

## Результаты

В четырёх свежих процессах прошли одни и те же 19 тестов.

| Запись | Вариант | Модуль, с | Сумма teardown, с |
|---|---|---:|---:|
| api334 | До | 13,54 | 7,81 |
| api334b | До | 13,56 | 7,80 |
| api334c | После | 6,22 | 0,45 |
| api334d | После | 6,24 | 0,43 |

Сумма времени модуля сократилась на 54,02%, в среднем на 7,32 с.
Времена teardown складывались из округлённых значений pytest.
В c проверка таймаута заняла 0,22 с, остановка 0,03 с.
Ни в c, ни в d нет traceback. Отдельный запрос с таймаутом 3 с
получил 200 и пустой объект через 1,046 с. Две исходные серии
предшествовали двум новым. Выигрыш относится только к этому модулю.
Следующий контроль — чередовать варианты на короткой и длительной
фикстурах, замерить процессорное время и количество пробуждений.

## Команды

Запускать последовательно под [блокировкой стенда](../playwright-diagnostics/row-scope.md).
Здесь перечислены исторические имена каталогов pytest, для повтора
использовать новые имена. Варианты a и b запускались до изменения
фикстуры, c и d — после него.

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
foreach($label in 'api334','api334b','api334c','api334d'){
    uv run --no-sync pytest -q tests/test_api_request_evidence.py -p no:cacheprovider --basetemp="$z/pytest-$label" --durations=0 --durations-min=0 --tb=short *> "$z/$label.log"
}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import re,urllib.request,time
from tests.test_api_request_evidence import server
runs=[]
for arm in ('','b','c','d'):
 log=(z/f'api334{arm}.log').read_text(encoding="utf-8")
 rows=re.findall(r'^([0-9.]+)s teardown (tests/[^\n]+)',log,re.M)
 runs.append(sorted(key for ms,key in rows))
 print(arm or 'a',len(rows),sum(float(ms) for ms,key in rows), '10053' in log)
 assert len(rows)==19 and runs[-1]==runs[0]
 if arm in ('c','d'): assert '10053' not in log and 'Traceback' not in log
fixture=server.__wrapped__()
try:
 host=next(fixture)
 start=time.perf_counter()
 with urllib.request.urlopen(host+'/slow',timeout=3.0) as response:
  assert response.status==200 and response.read()==b'{}'
 elapsed=time.perf_counter()-start
 print("late 200",elapsed)
 assert elapsed>=0.98
finally:
 fixture.close()
'@ | & $tv - $suite $z $p
```

Следующий запуск в новом каталоге

```powershell
uv run --no-sync pytest -q tests/test_api_request_evidence.py -p no:cacheprovider --basetemp="$z/pytest-api334-next" --durations=0 --durations-min=0 --tb=short
```
