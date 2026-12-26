# S8-358. Остановка сервера фикстуры по сигналу

26 декабря 2026 года, Windows 11, CPython 3.13.11, pytest 9.1.1.
База `7ad3e70a6427959410b3b64b7514656b2025eb2c`. Продолжение
[замеров S8-353](fixture-next.md). Целевая фикстура
[`consumer`](../../../../tests/test_browser_reuse.py) создаёт 13
отдельных серверов за проход модуля.

**На запуске и завершении 13 фикстур сэкономлено 0,6902 с за проход,
или 89,91%.** Остановка ускорилась во всех 13 тестах в обеих парах.
Для модуля в целом ускорение не доказано. В первой паре весь модуль
ускорился на 1,30 с, в обратной замедлился на 1,27 с.

| Проход | Механизм | Setup, с | Teardown, с | Обе фазы, с | Пустые возвраты select | Весь pytest, с |
|---|---|---:|---:|---:|---:|---:|
| a | A, 100 мс | 0,05833 | 0,66406 | 0,72238 | 471 | 57,88 |
| b | B, сигнал | 0,05981 | 0,01405 | 0,07386 | 0 | 56,58 |
| c | B, сигнал | 0,06689 | 0,01414 | 0,08103 | 1 | 57,70 |
| d | A, 100 мс | 0,05651 | 0,75644 | 0,81295 | 457 | 56,43 |

AB выполнялась с 21:05:53 по 21:07:49, BA с 21:16:17 по 21:18:13
по Москве. В таблице приведены суммы фаз pytest у 13 тестов, где
применяется фикстура. Они включают сопутствующую работу pytest.
Округление выполнено после суммирования.

- Запуск подорожал в среднем на 5,9 мс за 13 серверов. Завершение
  сократилось с 0,7102 до 0,0141 с, на 98,02%. Только в пяти ранних
  отказах без соединений оно сократилось с 0,2867 до 0,0052 с.
- Каждый из четырёх проходов дал 29 успешных тестов в одном порядке,
  для каждого прошли все три фазы. Сверены JUnit и отчёты pytest,
  совпали 75 контрольных узлов AST, в том числе исходные проверки
  и строки со вложенным тестовым кодом.
- В каждом проходе принято 153 соединения с полным совпадением числа
  по каждому тесту. На пяти ранних отказах принято ноль. В B все 13
  серверов каждого прохода зарегистрировали по одному сигналу.
  Ошибок обработчиков и оставшихся потоков приёма нет. Все серверы
  закрыты. Счётчик соединений сам по себе не доказывает результат
  действия в UI, для этого сохранены исходные проверки.
- Число пустых пробуждений сократилось в среднем с 464 до 0,5.
  Экономия процессорного времени не установлена. Наблюдатель измерял
  время потока между первым и последним `service_actions`, что
  исключает часть работы и даёт разные границы в двух режимах.
  На Windows при шаге 15,625 мс суммы этих отрезков составили
  в среднем 109,375 и 132,8125 мс соответственно.
- Среднее время всего модуля составило 57,155 и 57,140 с.
  Эти четыре прохода на одном компьютере не дают основания переносить
  локальный выигрыш на полный набор, другие платформы или 1000 сценариев.

Решение — оставить перенос только в `consumer`. Для следующего замера
подходят короткие приёмники из [S8-346](fixture-pilot.md) при условии,
что клиент и все обработчики завершаются в границах теста. Проверять
следует обе фазы вместе, поскольку отдельный канал удорожает создание
сервера.

## Предварительная проверка

В изолированной пробе под общей блокировкой с 21:02:48 до 21:02:58
каждый новый сервер принял один настоящий GET с проверкой кода 200
и тела ответа. Порядок трёх вариантов чередовался с обратным.
Медианы остановки по 20 повторам для интервала 100 мс, интервала
25 мс и отдельного сигнала составили 106,120 / 28,799 / 0,301 мс.
Медианы создания и запуска составили 0,976 / 0,709 / 1,080 мс.
Ещё по два повтора с паузой 1,2 с после GET дали соответственно
21 / 76 / 0 пустых срабатываний `service_actions` суммарно.
Ошибок обработки не было. Локальный журнал `$z/wake358-proto.log`.

В этой пробе проверялся сам механизм пробуждения. Итоговый контекст
дополнительно проверяет ошибки, присоединяет обработчики и применяет
страховочный таймаут. Решение о переносе основано на проверке
итогового контекста в `consumer`.

## Граница применения

```python
from testence.loopback import serving_port

with serving_port(Handler) as port:
    run_consumer(f"http://127.0.0.1:{port}")
```

Контекст владеет новым сервером, двумя концами отдельного канала,
селектором и потоком приёма. Возвращается только порт. Владелец должен
закрыть клиентов и отпустить обработчики, ожидающие внешних событий,
до выхода из блока. Браузеры в `consumer` завершаются внутри блока.
Порт, проект, обработчик и состояние по-прежнему отдельные для каждого
теста.

- При остановке поток получает сигнал через закрытие одного конца
  `socket.socketpair()`. Сокет HTTP не используется для сигнала.
  В Windows Python может реализовать пару через локальное TCP-соединение.
  Для TCP сверяются адреса обоих концов.
- Селектор наблюдает за портом HTTP и контрольным каналом. Решение
  об остановке принимает `threading.Event`. Посторонний сигнал вызывает
  ошибку. Таймаут 5 с страхует от потери сигнала при ошибке закрытия.
  Для `accept` задан предел 100 мс на случай исчезновения готовности
  между ожиданием и приёмом. Он не ограничивает обработчик.
- При отсутствии `socketpair` или `NotImplementedError` до запуска
  потока используется штатный цикл со 100 мс. Ошибки выделения
  ресурсов, неожиданный адрес пары и сбои селектора не приводят
  к повторному запуску.
- Завершение прекращает приём и присоединяет поток. `server_close()`
  дожидается принятых обработчиков. Обработчик может сам вызвать
  `self.server.shutdown()`. Обычное исключение обработчика попадает
  в стандартный `handle_error`. При успешном выходе из тела блока
  первая сохранённая ошибка обработки или слушателя поднимается
  в потоке владельца. Если тело блока само упало, ошибка обработки
  видна в стандартном журнале.
- Заблокированный навсегда пользовательский код нельзя завершить
  этим сигналом. Произвольные подклассы, периодические
  `service_actions`, особые правила закрытия и длительные серверы
  остаются на прежних `serving_fixture` и `serve_forever`.
  Поведение этих методов и CLI не менялось.

## Проверки

`tests/test_loopback.py` с `-W error` прошёл на каждом этапе.
Сначала 23 теста за 1,38 с, затем 25 за 1,22 с, 27 за 1,44 с и 28 за 1,35 с.
Проверены отсутствие HTTP-соединения при отмене, сохранение ответа
уже принятого обработчика, остановка из него в обоих режимах, ошибка
запроса, ошибки создания пары, регистрации, запуска, чтения, ложный
сигнал и сбой закрытия канала. Проверка сбоя закрытия имитирует истечение
страховочного таймаута без пятисекундного сна. Дополнительные контроли
проверяют одновременный вызов `shutdown()` из обработчика и владельца
через барьер перед `join()`, а также готовность порта, исчезнувшую
к моменту приёма. Второй `select` в `handle_request` использует
`min(0.1, 0)`, после пустого чтения сервер принимает следующий настоящий
запрос. Артефакты `$z/wake358-unit-{a,b,c,d}.log`.

В первом варианте mypy отклонил пример с `partial(SimpleHTTPRequestHandler,
directory=...)` из справки из-за слишком узкой аннотации
`type[BaseHTTPRequestHandler]`. Новый тип принимает фабрику обработчика.
Добавлена реальная отдача файла из временной папки. Ruff, mypy
по модулю и примеру, а также `git diff --check` прошли.

## Повторение

Браузерные пары запускаются в свежих процессах под общей эксклюзивной
блокировкой. Между парами блокировка освобождается. Время ожидания
исключено. Текущие версии файлов в порядке `git hash-object` ниже —
`e772caa0627b1216831d4c12e968641d6a8dfe06`,
`6e8cc8ebe3de5178d0f3607771fa8857e920153c`,
`733a9f2d7953f78b9be77400ec33eff5abe8b807`.

Первая пара AB запускалась с аннотацией до этой правки,
`src/testence/loopback.py` на момент AB имел идентификатор
`a48f0fe82baa205c6fb8637802431e24441ad39e`. Поведение цикла между
парами не менялось.

В A только в родительском процессе pytest перед импортом теста
подставляется прежний жизненный цикл из S8-353 с интервалом 100 мс.
В B вызывается `serving_port`. Оба используют один и тот же обработчик,
тесты, проект и исходную логику вложенных запусков. Наблюдатель считает
реальные возвраты селектора с пустым результатом, включая последнюю
проверку остановки A, и отдельные сигналы B. Приватный
`socketserver._ServerSelector` используется только наблюдателем
для измерения A. В библиотеке зависимости от него нет.

Для повтора выбрать свободный префикс вместо `wake358-`.
Каждому запуску соответствуют в `$z` одноимённый каталог pytest
и файлы `.log`, `.xml`, `.json`. Наблюдатель сохраняет статусы, адреса
тестов, времена и счётчики без содержимого HTTP.

```powershell
$z='D:/Projects/testence-s873/outputs/s8155-20261221'
$tv='.venv/Scripts/python.exe'
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$f='src/testence/loopback.py','tests/test_loopback.py','tests/test_browser_reuse.py'
uv run --no-sync ruff format --check $f
uv run --no-sync ruff check --no-fix $f
uv run --no-sync mypy src/testence/loopback.py
git diff --check -- $f
git hash-object $f
$check=@'
from functools import partial
from http.server import SimpleHTTPRequestHandler
from testence.loopback import serving_port

with serving_port(partial(SimpleHTTPRequestHandler, directory=".")) as port:
    assert isinstance(port, int)
'@
uv run --no-sync mypy -c $check
$name="wake358-unit-d"
if((Test-Path "$z/$name") -or (Test-Path "$z/$name.*")){throw 'choose fresh names'}
& $tv -m pytest -q -W error tests/test_loopback.py --basetemp="$z/$name" --durations=0 *> "$z/$name.log"
$rc=$LASTEXITCODE
Get-Content "$z/$name.log" -Tail 34
if($rc){throw 'unit tests failed'}

# Пара AB. Для следующей пары повторить блок со строкой "cd" вместо "ab".
$d='docs/audits/2026-12-23/collection-guard'
$target='tests/test_browser_reuse.py'
$deadline=(Get-Date).AddMinutes(55)
$lock=$null
while(!$lock -and (Get-Date) -lt $deadline){try{$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")}catch [IO.IOException]{Start-Sleep -Milliseconds 500}}
if(!$lock){throw 'busy'}
try {
    Get-Date -Format o
    git rev-parse HEAD;git hash-object $target src/testence/loopback.py
$probe=@'
import json,sys,threading,time
from pathlib import Path
import pytest
from testence.loopback import LoopbackHTTPServer

from contextlib import contextmanager
import selectors, socketserver
from testence import loopback

if sys.argv[2] == "poll":
    @contextmanager
    def polling(handler):
        with LoopbackHTTPServer(("127.0.0.1",0),handler).serving_fixture(poll_interval=0.1) as server:
            yield server.server_port
    loopback.serving_port = polling
else:
    assert sys.argv[2] == "wake"

def instrument(cls):
    select = cls.select
    def observe(selector,timeout=None):
        ready = select(selector,timeout)
        if timeout in (0.1,5.0):
            for key in selector.get_map().values():
                if isinstance(key.fileobj, LoopbackHTTPServer):
                    trace = key.fileobj.trace
                    trace["thread"] = threading.current_thread()
                    trace["interval"] = timeout
                    trace["empty"] += int(not ready)
                    trace["signal"] += int(any(k.fileobj is not key.fileobj for k,_ in ready))
        return ready
    cls.select = observe

for cls in {socketserver._ServerSelector,selectors.DefaultSelector}:
    instrument(cls)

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
    server.trace = listeners[active] = dict(start=time.perf_counter_ns(),empty=0,signal=0,ticks=0,accepted=0,errors=0)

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
    json.dump(dict(mode=sys.argv[2],reports=reports,listeners=listeners),out)
print('servers',len(listeners),'tests',len(reports))
sys.exit(result)
'@
foreach($tag in "ab".ToCharArray()) {
    $name="wake358-$tag"
    if((Test-Path "$z/$name") -or (Test-Path "$z/$name.*")){throw 'choose fresh names'}
    $mode=if("ad".Contains($tag)){"poll"}else{"wake"}
    $probe | & $tv - "$z/$name" $mode *> "$z/$name.log"
    $rc=$LASTEXITCODE
    Get-Content "$z/$name.log" -Tail 6
    if ($rc) {throw 'pytest'}
}
    Get-Date -Format o
}finally{$lock.Dispose()}

# После обеих пар.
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
original=checks(subprocess.check_output(["git","show","7ad3e70:"+file]))
assert original==checks(Path(file).read_bytes())
print("unchanged",len(original))
series={}
for tag in sys.argv[2:]:
 path=z/f"wake358-{tag}"
 data=json.loads(path.with_suffix(".json").read_bytes())
 mode="poll" if tag in "ad" else "wake"
 assert data["mode"]==mode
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
 assert all(t["interval"]==(.1 if mode=="poll" else 5.) for t in servers.values())
 assert all(t["signal"]==(0 if mode=="poll" else 1) for t in servers.values())
 counts={k:v["accepted"] for k,v in servers.items()}
 if series:
  assert (list(tests),counts)==reference
 else:
  reference=(list(tests),counts)
 total=float(re.search(r"29 passed in ([0-9.]+)s",output)[1])
 stop={name:tests[name]["teardown"][1] for name in servers}
 groups={
  "setup":sum(tests[n]["setup"][1] for n in servers),
  "both":sum(tests[n]["setup"][1]+stop[n] for n in servers),
  "empty":sum(t["empty"] for t in servers.values()),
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
 for name in series["a"][2]:
  base=sum(series[t][2][name] for t in "ad")
  changed=sum(series[t][2][name] for t in "bc")
  print(name,*[round(x,4) for x in (base/2,changed/2,(base-changed)/2,100*(1-changed/base) if base else 0)])
'@ | & $tv - $z a b c d
```
