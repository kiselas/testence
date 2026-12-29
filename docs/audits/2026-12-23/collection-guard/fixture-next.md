# S8-353. HTTP-сервер в тестах повторного использования браузера

26 декабря 2026 года, Windows 11, Python 3.13.11, pytest 9.1.1.
База `da9b5d5cc4a2c633abab32e9bfe6ec39ad903cbf`.
Из второй очереди [S8-336](loopback.md) взята фикстура
[`consumer`](../../../../tests/test_browser_reuse.py) с областью одного
теста. Это продолжение [первого переноса](fixture-pilot.md).

## Выбор режима

Фикстура запускает 13 отдельных HTTP-серверов за проход модуля.
Пять вариантов отказывают до запуска браузера. Ещё пять прогоняют
вложенные сценарии с разными режимами видео на штатном или обёрнутом
движке. Остальные три проверяют четыре воркера, неудачный вход и
согласованность жизненного цикла с MCP.

Вместо отдельного запуска потока и ручной остановки используется
`serving_fixture(poll_interval=0.1)`. У отдельных запусков с записью
и четырьмя воркерами много секунд работы на одну остановку.
Интервал 100 мс ограничивает частоту проверок по сравнению с обычными
для короткого контекста 25 мс. Это инженерный выбор из ранее
[измеренных вариантов](loopback.md), не поиск оптимума для этой машины.

Обработчик, ответы, свободный порт, настройки и содержимое вложенного
проекта сохранены. Подготовка проекта вынесена в отдельную функцию
внутри срока жизни сервера. Даже при ошибке создания файлов контекст
остановит и закроет сервер. Подпроцессы завершают работу до выхода из
фикстуры. Стандартный долгоживущий сервер и код Testence не менялись.

## Результаты

**Завершение 13 фикстур за проход модуля сократилось в среднем
с 3,820 до 0,709 с. Экономия 3,111 с, или 81,44%.** Для каждого адреса
теста сравнивается фаза teardown в паре A/B и в обратной паре B/A.
В первой быстрее все 13, во второй 12 из 13. Исключение во второй паре —
`test_reuse_preserves_context_isolation_and_failure_trace[off]`,
где 36,67 мс в A и 58,54 мс в B. Момент завершения теста относительно
ближайшей проверки остановки влияет на отдельную длительность.

| Запись и начало UTC+3 | Вариант | pytest, с | Сумма teardown, с | Медиана teardown, мс | Холостые итерации | CPU потоков приёма, мс |
|---|---|---:|---:|---:|---:|---:|
| a, 19:53:53 | A, 500 мс | 63,42 | 3,842 | 320,46 | 70 | 109,375 |
| b, 19:55:47 | B, 100 мс | 55,60 | 0,683 | 59,60 | 437 | 140,625 |
| c, 19:56:44 | B, 100 мс | 55,42 | 0,735 | 58,54 | 438 | 109,375 |
| d, 19:57:41 | A, 500 мс | 62,21 | 3,799 | 296,94 | 67 | 62,500 |

Пять ранних отказов дали в среднем 1,142 с экономии на завершении
фикстуры, пять вариантов с разными режимами видео — 1,561 с,
параллельная проверка — 0,149 с. Остальные две проверки вместе —
около 0,259 с. Исходные адреса и порядок 29 тестов, статусы всех
87 фаз и результаты JUnit совпали в каждом проходе. Проверены и
75 узлов синтаксического дерева с утверждениями, вызовами pytest
и текстом генерируемого проекта. Намеренное падение внутри проекта
по-прежнему проверяется родительскими тестами вместе со следами и видео.

Во всех четырёх проходах принято по 153 соединения. Счётчики по тестам
совпали внутри обеих пар. У пяти проверок несовместимых параметров
соединений нет. Ошибок обработчиков и незакрытых слушающих сокетов
не обнаружено. При завершении процесса pytest ни один из наблюдавшихся
потоков приёма не был жив. Счётчик соединений не измеряет число HTTP-запросов.

Холостые итерации оценены как вызовы `service_actions` за вычетом
принятых соединений. Их стало в среднем 437,5 вместо 68,5 за модуль.
Сумма `thread_time_ns` между первой и последней отметками на каждом
сервере выросла в среднем с 85,94 до 125,00 мс. Это грубая оценка
с квантом 15,625 мс на этой машине. В неё входят измерения, отсутствует
работа до первой отметки и после последней. Обработка запросов в
отдельных потоках не измерялась. Повышенная частота пробуждений —
причина ограничить перенос функцией `consumer`.

Среднее полное время pytest составило 62,815 с в A и 55,510 с в B.
Во время серий менялись `src/testence/evidence/reconcile.py`,
`src/testence/export/_model.py` и `src/testence/identity.py`
в рамках S8-354 и S8-355. Их могут импортировать дочерние процессы.
На длительность запуска также влияют прогрев и нагрузка машины.
Поэтому эффект переноса оцениваем по локальной фазе завершения,
без приписывания ему всех 7,305 с разницы и без прогноза для NextDish.

## Повторение

Рабочая копия `D:/Projects/testence-s873`. Состояние файла проверялось
через `git hash-object tests/test_browser_reuse.py`.
Исходная редакция A — `1dd115450ea0b85afc4c2b16e8ee6370e3e0df48`.
Опытная B — `3db26d4c4b4293a5f9142fdc5a800bbad4dc2f47`.

Порядок свежих процессов — `a` (A), `b` (B), `c` (B), `d` (A).
При повторении указывать имя запуска на соответствующей редакции.
В последней паре блокировка удерживалась и при временном возврате
исходного файла, с проверкой неизменности байтов перед восстановлением
опытной редакции. Время подготовки и ожидания очереди в замер не входит.

Каждый процесс создаёт `$z/fixture353-<буква>.log`, `.xml`, `.json`
и отдельный каталог pytest. Для повтора использовать новые имена.
Наблюдатель хранит только адреса тестов, статусы, длительности,
число принятых соединений и срабатываний цикла. Сведения о запросах,
ответах и заголовках в его JSON не включаются.

```powershell
$z='D:/Projects/testence-s873/outputs/s8155-20261221'
$tv='.venv/Scripts/python.exe'
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-23/collection-guard'
$target='tests/test_browser_reuse.py'
$deadline=(Get-Date).AddMinutes(55)
$lock=$null
while(!$lock -and (Get-Date) -lt $deadline){try{$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")}catch [IO.IOException]{Start-Sleep -Milliseconds 500}}
if(!$lock){throw 'busy'}
try {
    Get-Date -Format o
    $name="fixture353-b"
if((Test-Path "$z/$name") -or (Test-Path "$z/$name.*")){throw 'choose fresh names'}
git rev-parse HEAD;git hash-object $target
@'
import json,sys,threading,time
from pathlib import Path
import pytest
from testence.loopback import LoopbackHTTPServer

base = Path(sys.argv[1])
reports = {}
listeners = {}
original_bind = LoopbackHTTPServer.server_bind
original_tick = LoopbackHTTPServer.service_actions
original_accept = LoopbackHTTPServer.get_request
original_close = LoopbackHTTPServer.server_close
original_error = LoopbackHTTPServer.handle_error
active = None

def bind(server):
    original_bind(server)
    assert active and active not in listeners
    server.trace = listeners[active] = dict(start=time.perf_counter_ns(),ticks=0,accepted=0,errors=0)

def tick(server):
    original_tick(server)
    trace=server.trace
    trace['ticks'] += 1
    trace['thread'] = threading.current_thread()
    now = time.thread_time_ns()
    trace.setdefault('first', now)
    trace['cpu'] = now - trace['first']

def accept(server):
    conn=original_accept(server)
    server.trace['accepted'] += 1
    return conn

def error(server,*args):
    server.trace['errors'] += 1
    original_error(server,*args)

def close(server):
    original_close(server)
    if hasattr(server, 'trace'):
        server.trace['elapsed'] = time.perf_counter_ns()-server.trace.pop('start')
        server.trace['closed'] = server.fileno()==-1

class Observe:
    @pytest.hookimpl(tryfirst=True)
    def pytest_runtest_setup(self,item):
        global active
        active=item.nodeid

    def pytest_runtest_logreport(self,report):
        row=reports.setdefault(report.nodeid,{})
        assert report.when not in row
        row[report.when] = [report.outcome,report.duration]

LoopbackHTTPServer.server_bind=bind
LoopbackHTTPServer.service_actions=tick
LoopbackHTTPServer.get_request=accept
LoopbackHTTPServer.handle_error=error
LoopbackHTTPServer.server_close=close
result=pytest.main(['-q','--basetemp='+str(base),'--junitxml='+str(base)+'.xml','tests/test_browser_reuse.py'],plugins=[Observe()])
for trace in listeners.values():
    thread=trace.pop('thread',None)
    trace['alive']=bool(thread and thread.is_alive())
with Path(str(base)+'.json').open('x',encoding='utf-8') as out:
    json.dump(dict(reports=reports,listeners=listeners),out)
print('servers',len(listeners),'tests',len(reports))
sys.exit(result)
'@ | & $tv - "$z/$name" *> "$z/$name.log"
$rc=$LASTEXITCODE
Get-Content "$z/$name.log" -Tail 6
if ($rc) {throw 'pytest'}
    Get-Date -Format o
}finally{$lock.Dispose()}
```

Пересчёт по сохранённой четвёрке на опытной редакции. Сохранены
проверки целостности PID и рабочих процессов, следов выполнения,
видео, изоляции и ожидаемых отказов вложенного проекта.

```powershell
@'
import ast,json,re,subprocess,sys
from pathlib import Path
from statistics import median
from xml.etree import ElementTree
z=Path(sys.argv[1])
file="tests/test_browser_reuse.py"
def checks(text):
 tree=ast.parse(text)
 return sorted(ast.dump(n) for n in ast.walk(tree) if isinstance(n,ast.Assert)
               or (isinstance(n,ast.Call) and ast.unparse(n.func) in
                 ("pytest.raises","pytest.skip","pytest.xfail","pytest.fail"))
               or (isinstance(n,ast.Constant) and isinstance(n.value,str) and "def test_" in n.value))
original=checks(subprocess.check_output(["git","show","da9b5d5:"+file]))
assert original==checks(Path(file).read_bytes())
print("unchanged",len(original))
series={}
for tag in sys.argv[2:]:
 path=z/f"fixture353-{tag}"
 data=json.loads(path.with_suffix(".json").read_bytes())
 tests=data["reports"]
 servers=data["listeners"]
 cases=ElementTree.parse(path.with_suffix(".xml")).findall(".//testcase")
 output=path.with_suffix(".log").read_text(encoding="utf-8-sig")
 assert "29 passed in " in output
 assert not re.search("Traceback|Exception occurred|UnhandledThread|BrokenPipeError|ConnectionAbortedError",output)
 assert len(tests)==len(cases)==29 and len(servers)==13
 assert all(not any(c.find(key) is not None for key in ("failure","error","skipped")) for c in cases)
 assert [c.attrib["name"] for c in cases]==[name.split("::")[-1] for name in tests]
 assert list(servers)==[name for name in tests if name in servers]
 assert all(list(row)==["setup","call","teardown"] and
            all(state=="passed" and ns>=0 for state,ns in row.values()) for row in tests.values())
 assert all(t["closed"] and not t["alive"] and not t["errors"] for t in servers.values())
 assert all((t["accepted"]==0)==("test_reuse_refuses_incompatible" in n) for n,t in servers.items())
 total=float(re.search(r"29 passed in ([0-9.]+)s",output)[1])
 stop={name:tests[name]["teardown"][1] for name in servers}
 groups={
  "teardown":sum(stop.values()),"median":median(stop.values()),
  "early":sum(t for n,t in stop.items() if "test_reuse_refuses_incompatible" in n),
  "video":sum(t for n,t in stop.items() if "video" in n or "test_reuse_preserves" in n or "test_wrapped" in n),
  "xdist":sum(t for n,t in stop.items() if "test_parallel_reuse" in n),
  "server_s":sum(t["elapsed"] for t in servers.values())/1e9,
  "cpu_ms":sum(t.get("cpu",0) for t in servers.values())/1e6,
  "idle_ticks":sum(t["ticks"]-t["accepted"] for t in servers.values()),
  "accepted":sum(t["accepted"] for t in servers.values()),
  "total":total}
 print(tag, {k:round(v,5) for k,v in groups.items()})
 series[tag]=(list(tests),stop,groups)
if len(series)==4:
 for a,b in (("a","b"),("d","c")):
  before,x,_=series[a]
  after,y,_=series[b]
  assert before==after==series["a"][0] and list(x)==list(y)
  print(a,b,"wins",sum(x[k]>y[k] for k in x),"out of",len(x))
  for k in x:
   if x[k]<=y[k]:
    print("regression",k,round(x[k],5),round(y[k],5))
  left,right=[json.loads((z/f"fixture353-{key}.json").read_bytes())["listeners"] for key in (a,b)]
  assert all(left[k]["accepted"]==right[k]["accepted"] for k in x)
 for name in series["a"][2]:
  base=sum(series[t][2][name] for t in "ad")
  changed=sum(series[t][2][name] for t in "bc")
  print(name,*[round(x,4) for x in (base/2,changed/2,(base-changed)/2,100*(1-changed/base) if base else 0)])
'@ | & $tv - $z a b c d
uv run --no-sync ruff format --check tests/test_browser_reuse.py
uv run --no-sync ruff check --no-fix tests/test_browser_reuse.py
git diff --check -- tests/test_browser_reuse.py
```
