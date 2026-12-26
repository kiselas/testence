# S8-346. Приёмник загрузок и два сервера перенаправления

26 декабря 2026 года, Windows 11, Python 3.13.11, pytest 9.1.1.
Исходная копия Testence `72b8e5f62d43660dd45651f8aecf912e52388dc1`.
Перенесены две группы первой очереди из [S8-336](loopback.md).

**Оба модуля вместе заняли на 2,53 с меньше, или на 3,68%.**
У 11 затронутых тестов сумма времени JUnit уменьшилась на 3,385 с.
В остальных тестах и между фазами часть этого выигрыша потерялась.

## Изменение

В [test_debug_cycle.py](../../../../tests/test_debug_cycle.py) десять
тестов используют приёмник загрузок `receiver` напрямую или через
`ex`. Для каждого приёмника создаётся собственный сервер на свободном
порту и собственный список загрузок. При выходе из `ex` закрываются
браузер и журнал, затем контекст `serving_fixture()` останавливает поток
приёма и закрывает сервер. Проверки числа и содержимого загрузок, XHR,
авторизации, неоднозначных результатов и отсутствия повторного действия
остались прежними.

В [test_auth.py](../../../../tests/test_auth.py) тест
`test_http_json_refuses_cross_origin_redirect_before_forwarding_credentials`
запускает два сервера. Приёмник запускается первым и закрывается последним.
Сохраняются проверка исключения клиента при попытке перехода на другой
origin и требование об отсутствии полученных запросов. Поскольку
контексты открыты внутри теста, изменение проявляется в фазе вызова.

Все три слушателя используют штатную проверку остановки каждые 25 мс
для коротких фикстур. В общей реализации и длительном сервере MockApp
изменений нет. Серверы `consumer` с несколькими процессами и записью видео
требуют отдельной оценки цены простоя.

## Парная проверка

Исходный запуск `pilot346-a` шёл с 18:01:04,121 до 18:02:13,610 UTC+3.
После переноса `pilot346-b` шёл с 18:06:34,676 до 18:07:41,742 UTC+3.
Время ожидания общей блокировки в измерения не входит.

| Срез | До, с | После, с | Сокращение |
|---|---:|---:|---:|
| Весь набор, длительность pytest | 68,76 | 66,23 | 3,68% |
| 11 затронутых тестов, сумма времени JUnit | 15,105 | 11,720 | 22,41% |
| 10 тестов с receiver, сумма teardown | 3,82 | 1,95 | 48,95% |
| Перенаправление между двумя серверами, фаза call | 1,03 | 0,07 | 93,20% |

Десять из десяти пар с `receiver` показали сокращение teardown,
медиана фазы изменилась с 0,42 до 0,18 с. В неё входят также закрытие
браузера и запись журнала. У перенаправления в фазу call входят и
сам запрос, и проверка отказа. Время фаз округлено до сотых секунды.
Строки таблицы частично пересекаются. Складывать их нельзя.
Пара состоит из двух свежих процессов, исходная версия запущена первой.
Независимые изменения нагрузки не исключены.

Оба раза прошли все 78 тестов. Совпадают упорядоченные адреса JUnit и
состав 234 фаз setup, call и teardown. В журналах нет traceback или
предупреждений о необработанных исключениях потоков. Дополнительно
с исходной редакцией сравнены деревья синтаксиса обычных `assert` и
вызовов `pytest.raises`, `skip`, `xfail`. Совпало 102 узла в
`test_debug_cycle.py` и 77 в `test_auth.py`. Ruff и проверка пробелов
в diff прошли.

## Повторение

Рабочая копия `D:/Projects/testence-s873`. Сначала выполнить команду
на исходной редакции с именем `pilot346-a`, затем после переноса обеих
фикстур с именем `pilot346-b`. Для новых прогонов выбрать свободные имена,
включая `--basetemp`. Файлы `.log` и `.xml` лежат рядом с временными
каталогами под `$z`.

```powershell
$z='D:/Projects/testence-s873/outputs/s8155-20261221'
$tv='.venv/Scripts/python.exe'
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$targets=@('tests/test_debug_cycle.py','tests/test_auth.py')
$name='pilot346-b'
if ((Test-Path "$z/$name") -or (Test-Path "$z/$name.log") -or (Test-Path "$z/$name.xml")) {
    throw 'choose fresh names'
}
$deadline=(Get-Date).AddMinutes(55)
$lock=$null
while (!$lock -and (Get-Date) -lt $deadline) {
    try { $lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None") }
    catch [IO.IOException] { Start-Sleep -Milliseconds 500 }
}
if (!$lock) { throw 'busy' }
try {
    & $tv -m pytest -q --basetemp="$z/$name" --durations=0 --durations-min=0 --junitxml="$z/$name.xml" @targets *> "$z/$name.log"
    if ($LASTEXITCODE) { throw 'pytest' }
} finally { $lock.Dispose() }
uv run --no-sync ruff format --check @targets
uv run --no-sync ruff check --no-fix @targets
git diff --check -- @targets
```

Пересчёт по сохранённой паре при тех же переменных.

```powershell
@'
import ast,sys,re
from collections import Counter
from pathlib import Path
from statistics import median
from xml.etree import ElementTree
z=Path(sys.argv[1])
source=ast.parse(Path("tests/test_debug_cycle.py").read_text(encoding="utf-8"))
chosen={f.name for f in source.body if isinstance(f,ast.FunctionDef)
        and f.name.startswith("test_") and {"ex","receiver"}&{p.arg for p in f.args.args}}
auth="test_http_json_refuses_cross_origin_redirect_before_forwarding_credentials"
print("receiver users",len(chosen))
rows={}
for key in sys.argv[2:]:
    path=z/f"pilot346-{key}"
    log=path.with_suffix(".log").read_text(encoding="utf-8")
    assert not re.search(r"Traceback|Exception occurred|ConnectionAbortedError|BrokenPipeError|PytestUnhandledThreadExceptionWarning",log)
    root=ElementTree.parse(path.with_suffix(".xml"))
    cases=root.findall(".//testcase")
    assert len(cases)==78 and "78 passed" in log
    assert all(not any(c.find(bad) is not None for bad in ("failure","error","skipped")) for c in cases)
    ids=[(e.attrib["classname"],e.attrib["name"]) for e in cases]
    assert len(set(ids))==78
    assert {name for _,name in ids if name in chosen}==chosen
    assert sum(name==auth for _,name in ids)==1
    reverse={}
    for seconds,phase,module,name in re.findall(r"(?m)^(\d+\.\d+)s (setup|teardown|call) +tests[/\\](\w+)\.py::([^\r\n]+)",log):
        name=name.strip()
        target=("tests."+module,name,phase)
        assert target not in reverse
        reverse[target]=float(seconds)
    assert set(reverse)=={(mod,name,phase) for mod,name in ids for phase in ("setup","call","teardown")}
    chosen_td=[reverse[m,n,"teardown"] for m,n in ids if n in chosen]
    both=[float(e.attrib["time"]) for e in cases if e.attrib["name"] in chosen|{auth}]
    single=[v for (m,n,p),v in reverse.items() if n==auth and p=="call"]
    print(key,"total",log.splitlines()[-1],"phases",len(reverse))
    print("teardown receiver",round(sum(chosen_td),3),"median",median(chosen_td),"auth call",single,"affected JUnit s",round(sum(both),3))
    rows[key]=(ids,reverse)
if len(rows)==2:
    ids,before=rows["a"]
    ids2,after=rows["b"]
    assert ids==ids2
    for label,addresses in (("receiver",[(m,n,"teardown") for m,n in ids if n in chosen]),("auth",[(m,n,"call") for m,n in ids if n==auth])):
        print(label,"wins",sum(before[q]>after[q] for q in addresses),"of",len(addresses))
'@ | & $tv - $z a b
```

Сверка выражений проверок на диске с исходной редакцией.

```powershell
@'
import ast,sys,subprocess
from pathlib import Path
for f in sys.argv[1:]:
 def oracles(text):
  tree=ast.parse(text)
  return sorted(ast.dump(node) for node in ast.walk(tree) if isinstance(node,ast.Assert)
                or (isinstance(node,ast.Call) and ast.unparse(node.func) in ("pytest.raises","pytest.skip","pytest.xfail")))
 old=oracles(subprocess.check_output(["git","show","72b8e5f:"+f]))
 assert old==oracles(Path(f).read_bytes())
 print(f,len(old),"unchanged checks")
'@ | & $tv - @targets
```
