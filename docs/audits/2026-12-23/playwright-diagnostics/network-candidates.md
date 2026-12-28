# S8-404. Сетевой журнал и ожидание записи после действия

27 декабря 2026 года, Windows 11, CPython 3.13.11, Playwright 1.62.0.
Testence `codex/outcome-scopes` от `5ca10848906788bc84b3c026457eaa7cde8e76ad`.
[Архивы S8-401](step-sources.md) получены на Testence от `72b8e5f`,
NextDish `135437be8b459b826ef19cc776fbc177b5686580`, один воркер,
синтетический Chromium Headless Shell. Нового браузерного запуска нет.
Тесты NextDish и CI/CD сохранены.

## Что удалось установить

В установленном `.venv/Lib/site-packages/playwright/_impl/_sync_base.py`
успешный выход из EventContextManager сам читает EventInfo.value.
Пока future не завершён, чтение передаёт управление диспетчеру.
Повторное обращение к готовому результату тоже попадает в счётчик.
В 144 шагах входа было 288 обращений за 11 656,269 мс. В 138 шагах
создания листа было ещё 276 за 8 343,157 мс. В каждом шаге один дочерний
шаг. По агрегатам неизвестно, сколько обращений действительно ждали ответа.
Для прямого измерения разделить обращения по EventInfo.is_done() при входе.
По [S8-383](network-window.md) в 144 записях test.waits нет явных
wait_for_response или wait_for_request. Поэтому изменения в фильтре Testence
нельзя считать ускорением этих шагов NextDish.

В каждом из шести журналов 24 сводки net без признака утраты запросов.
По 204 изменения и 662 чтения. В [формате сводки](../../../../src/testence/oracle_suggest.py)
reads_after содержит до пяти различных путей GET между изменениями.
Это верхняя граница размера поля. Полный порядок и время ответов утрачены.

| Число путей GET | 0 | 1 | 2 | 3 | 4 | 5 |
|---|---:|---:|---:|---:|---:|---:|
| Изменений, шесть архивов | 558 | 336 | 162 | 6 | 0 | 162 |

**Расчёт объёма работы.** Для каждой записи моделируем ожидание по методу
и фрагменту URL. На первом просмотре в журнале уже есть эта запись и по
одному GET из reads_after. На последнем просмотре первый ответ готов.
При одном просмотре обе версии останавливаются на первом ответе. При k > 1
старая проверяла URL (k − 1) × (1 + число путей) + 1 раз, новая проверяет
1 + число путей. Обе проверяют состояние ожидаемого ответа k раз.

| Просмотров | Сравнений URL до | После | Разница |
|---|---:|---:|---:|
| 1 | 1 224 | 1 224 | 0 |
| 2 | 3 936 | 2 712 | 1 224 |
| 5 | 12 072 | 2 712 | 9 360 |
| 10 | 25 632 | 2 712 | 22 920 |

SHA-256 сводки `05d39b68dfbb283dbd7d671eb9fc3ce6271d18fd0f48196078d400878deb27cb`.
Расчёт не измеряет длительность и не учитывает стоимость создания генератора
и хранения ссылок. Проверить отдельно частый случай уже готового ответа.
Для зачёта нужны идентичные порядок и число вызовов предиката, один клик,
сохранённые ошибки, общий срок и отсутствие регрессии p50 и p95 в браузере.

## Изменения и границы

- [Движок](../../../../src/testence/engine/playwright_cdp.py) проверяет
  неизменные URL и метод каждой записи один раз за ожидание. У совпавших
  записей повторно проверяются живое состояние и предикат, включая отказ
  по ещё не полученному телу. Новые записи идут после прежних. Лимит журнала
  2 000, при переполнении движок отмечает потерю. Записи в начале не вытесняются.
  Интервал 10 мс и общий срок сохранены. Для ожидания отправки убрано копирование среза.
- [Фильтры](../../../../src/testence/engine/conditions.py) и
  [контракт метки](../../../../src/testence/engine/protocol.py) отвергают пустой
  адрес, метод вместо URL, неверный таймаут, отрицательную или будущую позицию.
  Числовые позиции действуют внутри одного журнала. После сброса совпадение
  номеров не позволяет установить поколение.
- [expect_request](../../../../src/testence/dsl/steps.py) принимает только
  завершённый ответ нужного запроса. Для структурного фильтра результат
  сверяется с объектом и снимком, принятым предикатом. Ответ из старой части
  журнала, копия, подмена и неполный захват исключают успешный исход.
  На успешном пути пользовательский фильтр ради проверки не повторяется.
  Ответы 4xx и помеченные mock остаются доступны для явных проверок.
  [Описание адаптеров](../../../ru/testing-a-feature.md) уточняет ограничение
  старых движков без журнала. Для них принадлежность записи независимо не доказана.
- [Проверка сохранения](../../../../src/testence/oracle.py) с expect_request
  и журналом требует одно подходящее изменение. GET, HEAD, OPTIONS и TRACE
  исключены. Диагностика отсутствия использует тот же журнал. У старых
  адаптеров без журнала оставлен второй запрос к движку при таймауте.
  Сравнение видимого результата и свежего чтения остаётся обязательным.
- [SPA](../../../../bench/spa_latency.py) раньше отбрасывал результат
  wait_for_response. В [прошлой таблице](../../../../bench/results/spa_latency.md)
  116,39 мс показывают длительность вызова. Новый замер требует статус 201,
  ровно один POST, точное тело на сервере, успешный фоновый GET, отражённое
  поле и видимое подтверждение. Время сверки записывается отдельно.
  Это локальная квитанция получения, долговременное хранение она не проверяет.

## Выполнено

[Проверка подписей](step_sources.py) и расчёт выше для y, z, aa, ab, ac, ad.
Пути журналов `$suite/runs/s8295-ch{tag}-pairedcss/run.jsonl`, часы
`$z/s8295-ch{tag}/s8295-ch{tag}-pairedcss/{step-clock,fingerprints-cost,scan-results}.json`.
Последний ID `s8295-chad-pairedcss`. В каждом архиве 1 063 утверждения, 408 oracle,
1 783 операции. Первые нарушения CORE-455 s131, CORE-463 s45, CORE-458 s82,
CORE-464 s142. Синтаксис JS проверен Node из Playwright, Python через AST.
Ruff проверил 502 файла, mypy 153. git diff --check без замечаний.

```powershell
$ErrorActionPreference='Stop'
$fw='D:/Projects/testence-s873'
$z="$fw/outputs/s8155-20261221"
$tv="$fw/.venv/Scripts/python.exe"
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-23/collection-guard'
$nd="D:/Projects/ai_rest_gid_nd058"
$suite="$nd/tests_e2e/testence"
$p='docs/audits/2026-12-23/playwright-diagnostics'
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
from step_sources import CAPTURES, read_capture, signature
from step_clock_check import validate
from collections import Counter
import hashlib
hist=Counter()
timings=Counter()
digest=hashlib.sha256()
for tag in CAPTURES:
    name, events, raw, fp, scans=read_capture(suite,z,tag)
    signature(name,events)
    nets=[e for e in events if e["kind"]=="net"]
    assert len(nets)==len({e["proof_id"] for e in nets})==24
    assert not any(e.get("capture_incomplete") for e in nets)
    cases=Counter()
    for e in nets:
        for record in e["mutations"]:
            paths=record["reads_after"]
            assert record["method"] in {"POST","DELETE"} and len(set(paths))==len(paths)<=5
            cases[len(paths)]+=1
    hist.update(cases)
    starts={(e["proof_id"],e["step"]):e for e in events if e["kind"]=="step.start"}
    login=starts[next(k for k in starts if starts[k]["case_id"].endswith("460") and k[1]=="s4")]["intent"]
    create=starts[next(k for k in starts if starts[k]["case_id"].endswith("442") and k[1]=="s34")]["intent"]
    group=Counter()
    for e,own,costs,rest,_ in validate(events,raw):
        start=starts[e["proof_id"],e["step"]]
        if start["intent"] in {login,create}:
            label="login" if start["intent"]==login else "create"
            count, ns, errors=costs["event"]
            assert count==2 and errors==0 and e["children"]==1 and e["status"]=="ok"
            group[label]+=1
            timings[label]+=ns
    assert group=={"login":24,"create":23}
    reads=sum(r["n"] for e in nets for r in e["reads"])
    digest.update(json.dumps([sorted(cases.items()),reads,dict(group)]).encode()+b"\n")
    print(tag,dict(sorted(cases.items())),reads,dict(group))
print("event ms", {k:round(v/1e6,3) for k,v in timings.items()})
print("distribution",sorted(hist.items()),"sha256",digest.hexdigest())
for turns in (1,2,5,10):
    # First scan sees one pending mutation and its entire grouped GET suffix.
    # The last scan stops on completion of the first matching request.
    before=sum(n*((turns-1)*(1+size)+1) for size,n in hist.items())
    after=sum(n*(1+size if turns>1 else 1) for size,n in hist.items())
    print(turns,before,after,before-after)
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import ast,sys,subprocess
path = Path("bench/spa_latency.py")
tree = ast.parse(path.read_text(encoding="utf-8"))
page = next(ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign) and getattr(n.targets[0],"id",None)=="PAGE")
script = page.split("<script>")[1].split("</script>")[0]
node = Path(sys.executable).parents[1]/"Lib/site-packages/playwright/driver/node.exe"
subprocess.run([str(node),"--check"],input=script,text=True,check=True)
print("SPA JavaScript parsed")
'@ | & $tv -B -
if($LASTEXITCODE){throw 'js syntax'}
$files=@('src/testence/engine/conditions.py','src/testence/engine/playwright_cdp.py','src/testence/engine/protocol.py','src/testence/oracle.py','src/testence/dsl/steps.py','bench/spa_latency.py','tests/test_network_candidates.py')
& .venv/Scripts/ruff.exe format --no-cache @files
if($LASTEXITCODE){throw 'format'}
& .venv/Scripts/ruff.exe check --no-cache @files
if($LASTEXITCODE){throw 'ruff'}
git diff --check
@'
from pathlib import Path
import ast,math,sys
for file in sys.argv[1:]:
    tree=ast.parse(Path(file).read_text(encoding="utf-8"),feature_version=(3,10))
counts=[math.prod(len(d.args[1].elts) for d in s.decorator_list if isinstance(d,ast.Call)
            and isinstance(d.func,ast.Attribute) and d.func.attr=="parametrize")
        for s in tree.body if isinstance(s,ast.FunctionDef) and s.name.startswith("test_")]
print(counts,sum(counts))
'@ | & $tv - @files
if($LASTEXITCODE){throw 'syntax'}
& .venv/Scripts/ruff.exe format --check --no-cache src tests bench scripts examples
if($LASTEXITCODE){throw 'format all'}
& .venv/Scripts/ruff.exe check --no-cache src tests bench scripts examples
if($LASTEXITCODE){throw 'lint all'}
& .venv/Scripts/mypy.exe --cache-dir "$z/mypy381-fc898120cdaf4547a9f8fc8e71d0fa15" src scripts
if($LASTEXITCODE){throw 'mypy'}
git diff --check
```

## Следующий последовательный запуск

[Новые проверки](../../../../tests/test_network_candidates.py) дают 84 варианта
по AST. Сборка pytest, регрессия, SPA и [проверка хранения](../../../../bench/persistence_proof.py)
ещё не запускались. Использовать корень рабочей копии с editable Testence и
переменные из начала первого блока. Сверить логи в новом каталоге `$out`,
затем выполнить [общие проверки](../../../../CONTRIBUTING.md). Предыдущий
[полный запуск](reader-schedule.md) `r-20261226-192432-415196` относится
к старой ревизии.

```powershell
$out="$z/s404-$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    & $tv -B -m pytest -q --testence-headless tests/test_network_candidates.py --basetemp="$out/controls" --tb=short *> "$out/controls.log"
    if($LASTEXITCODE){throw 'network window'}
    & $tv -B -m pytest -q --testence-headless tests/test_speed.py tests/test_network_window.py tests/test_expect_request_and_auth_export.py tests/test_save_and_verify.py tests/test_delete_oracle.py tests/test_expected_state.py tests/test_route_mocking.py tests/test_debug_cycle.py tests/test_persistence.py tests/test_parallel_evidence.py tests/test_release_corpus.py --basetemp="$out/regression" --tb=short *> "$out/regression.log"
    if($LASTEXITCODE){throw 'regression'}
    & $tv -B -u bench/spa_latency.py *> "$out/latency.log"
    if($LASTEXITCODE){throw 'latency'}
    & $tv -B -u bench/persistence_proof.py --group all --out "$out/persistence" *> "$out/persistence.log"
    if($LASTEXITCODE){throw 'persistence'}
} finally {
    $lock.Dispose()
}
```
