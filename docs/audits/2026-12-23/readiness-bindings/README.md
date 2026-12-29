# S8-262 · Проверить привязки до обращения к стенду

23 декабря 2026 года. Testence от `3c5b11d` с S8-261, NextDish от
`f38c06cc`, рабочий план `stand/launch/launch.md` для
`training-admin.ru.core-336.launch`. Windows 11, Python 3.13.11, pytest 9.1.1.

## Потерянное предусловие

В локальном проекте с одним обязательным файлом его отсутствие даёт
неуспех проверки. При потере всех ссылок на эту проверку в исходной
версии статус сценария зависел от формы записи.

| Привязка checkout | Раньше | Теперь |
|---|---|---|
| Нет записи | blocked, configuration | blocked, configuration |
| Пустой список | ready | blocked, configuration |
| Указан отсутствующий seed | blocked, check | blocked, check |

При строгой подготовке список должен содержать как минимум одну
известную проверку. Ранее настроенные проекты с пустыми списками
теперь получают код 3. Восстановите реальные зависимости. Явно
отключённое требование сопоставления не меняли. Команда
`plan validate --check-bindings PROJECT` проверяет полный список
сценариев плана даже в таком проекте. Сверяет идентификатор проекта
и разрешает профиль. Результат с `bindings_valid` не является отчётом
готовности. Для допуска по-прежнему нужен `plan prepare`.
Проверка сопоставлений не может определить, достаточно ли одной привязки.

## Откуда взялось ожидание

Проверка структуры плана для CORE-336 прошла, но в основном проекте
для отдельной диагностической пробы нет сопоставления. На выключенном
локальном стенде `plan prepare` сначала выполнил все запросы проекта
и за 53 413 мс сообщил об отсутствии привязки. На сами проверки ушло
53 314,6 мс. Это наблюдение об ошибке конфигурации, не прогноз
скорости работающего стенда. У отдельной пробы свой каталог проекта
и единственный GET стартовой страницы демо. При остановленном
стенде этот проект корректно вернул blocked за 2 257,8 мс.
Локальные отчёты NextDish в `.local/nd058-515-prepare.json`
и `.local/nd058-515b-prepare.json`. Основной реестр не меняли.

Для одного и того же плана трижды запустили каждую команду в новом
процессе, включая uv. Полный путь к локальному проекту заменяли на
`.` или `stand/launch` из каталога набора.

| Вариант validate | Код | Время процесса, мс |
|---|---:|---|
| Обычная проверка | 0 | 335, 276, 360 |
| --check-bindings . | 2 | 351, 350, 336 |
| --check-bindings stand/launch | 0 | 301, 361, 329 |

Так можно получить ошибку за 350 мс до первого обращения к стенду.
Запросы к серверу остаются обязательными для полного допуска. Отдельно
проверены запрет обращения к движку, проверкам и исправлениям в этом режиме,
неизменность обычного JSON, неизвестный ID и чужой профиль.

## Воспроизведение

Из каталога Testence. На родительской версии первая команда воспроизводит
ложную готовность, на исправленной все три варианта заблокированы.

```powershell
$fw='D:/Projects/testence-s873'
$tv="$fw/.venv/Scripts/python.exe"
$ruff="$fw/.venv/Scripts/ruff.exe"
$z="$fw/outputs/s8155-20261221"
$env:PYTHONUTF8='1'
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$env:PYTHONPATH="$fw/src"
@'
import runpy,tempfile
from pathlib import Path
ns=runpy.run_path("tests/test_readiness.py")
with tempfile.TemporaryDirectory() as tmp:
 root=Path(tmp)
 plan=ns["_write_plan"](root/"plan.json")
 for refs in (None,[],["seed"]):
  ns["_write_settings"](root/"testence.json", {"schema":"testence/readiness/1","oracle_adapters":["api"],"checks":[{"id":"seed","type":"file","path":"absent"}],"scenarios":{} if refs is None else {"checkout":refs}})
  r=ns["prepare_plan"](plan,root)
  print(refs,r["checks"][0]["ok"],r["status"],r["scenarios"][0]["blockers"][0]["kind"] if r["scenarios"][0]["blockers"] else "-")
'@|&$tv -
```

В свежем процессе из каталога Testence с такими же переменными для путей.

```powershell
& $ruff format --check tests/test_readiness.py src/testence/readiness.py src/testence/cli.py
& $ruff check --no-fix tests/test_readiness.py src/testence/readiness.py src/testence/cli.py --output-format concise
uv run --no-sync pytest -q tests/test_readiness.py --tb=short -p no:cacheprovider --basetemp="$z/pytest-ready262c" *> "$z/ready262c.log"
```

Первая версия контроля `ready262a.log` не передала имя схемы в проверку
документа. После исправления `ready262b.log` содержит 58 успешных
проверок за 1,10 с, после объединения проверки проекта `ready262c.log`
содержит 58 за 0,85 с. Ruff прошёл. Включено в общий
[регрессионный прогон S8-261](../failed-actions/README.md).

Из `D:/Projects/ai_rest_gid_nd058/tests_e2e/testence` с теми же переменными.
При повторе задать другой префикс журналов, чтобы сохранить исходные.

```powershell
$env:PYTHONPATH="$fw/src;."
foreach($i in 1..3){
 foreach($pair in @(@("plain",""),@("unmapped","."),@("bound","stand/launch"))){
  $tag=$pair[0]
  $argsList=@(if($pair[1]){'--check-bindings';$pair[1]})
  $out="$z/validate262-$tag-$i.log"
  if(Test-Path $out){throw 'used'}
  $sw=[Diagnostics.Stopwatch]::StartNew()
  uv run --no-project --python $tv testence plan validate stand/launch/launch.md @argsList --json *> $out
  $rc=$LASTEXITCODE
  $sw.Stop()
  if($tag -eq 'unmapped'){
   if($rc -ne 2 -or !(Select-String -Quiet -SimpleMatch 'missing or empty readiness mapping for training-admin.ru.core-336.launch' -Path $out)){throw 'unmapped'}
  }else{
   $r=Get-Content $out -Raw|ConvertFrom-Json
   if($rc -or !$r.valid -or $r.status -or (($tag -eq 'bound') -ne [bool]$r.bindings_valid)){throw 'summary'}
  }
  "$tag rc=$rc ms=$($sw.ElapsedMilliseconds)"
 }
};Get-Date -Format o
```

В каталоге NextDish `stand/launch` на работающем демо сверили оба отчёта.
Для `nd058-516` получены корректные привязки и ready за 196 мс на одном
локальном GET. Успешная подготовка не скрыла отсутствие нового зачисления
на шаге s52. В `runs/nd058-516` все 32 наблюдения, 25 UI. Ошибок порядка
или целостности нет. Проверка структуры документации повторена после
обновления обеих инструкций, 19 успешно за 0,51 с.

```powershell
# Из каталога NextDish stand/launch, только на выделенном стенде
uv run --no-project --python $tv testence plan validate launch.md --check-bindings . --json
uv run --no-project --python $tv testence plan prepare launch.md --json
# Из корня Testence
uv run --no-sync pytest -q tests/test_documentation.py tests/test_reference_and_timing.py -p no:cacheprovider --basetemp="$z/pytest-doc262" --tb=short *> "$z/doc262.log"
```

Следующий риск — формально непустая привязка к неверному условию.
Проверять его отдельно по утверждённому перечню условий.
