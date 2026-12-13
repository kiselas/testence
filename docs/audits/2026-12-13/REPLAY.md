# Как воспроизвести аудит

PowerShell 7, корень Testence. Исходный запуск использовал `outputs/audit-20261213`. Для повтора нужен новый каталог, так как утилиты Testence могут перезаписать старые run ID. Не запускать измерения задержек одновременно с другими нагрузочными задачами, если нужна оценка свободного хоста.

## Окружение и цель

```powershell
$doc = 'docs/audits/2026-12-13'
$d = 'outputs/audit-' + (Get-Date -Format yyyyMMdd-HHmmss)
New-Item -ItemType Directory $d -ErrorAction Stop
$env:TESTENCE_DEBUG_PORT='0'
uv sync --locked --extra dev --extra parallel --extra visual
uv run playwright install chromium
$python = '.venv/Scripts/python'
$old = 'd2f9895d2dd0487877e6a569374679759589c29e'
$new = '0dee9532f153dbbd8a7eb211596d903f8a895c5c'
git archive -o "$d/target.tar" $new bench/sut/app bench/sut/server.py bench/sut/defects.json
tar -xf "$d/target.tar" -C $d
npm.cmd ci --prefix "$d/bench/sut/app" --no-fund --no-audit --fetch-retries=1
npm.cmd run build --prefix "$d/bench/sut/app"
foreach ($arm in 'old','new') {
    $revision = if ($arm -eq 'old') { $old } else { $new }
    git archive -o "$d/$arm.tar" $revision src bench/corpus bench/react_latency.py bench/budgets bench/warm_runner_latency.py
    New-Item -ItemType Directory "$d/$arm"
    tar -xf "$d/$arm.tar" -C "$d/$arm"
    Copy-Item -Recurse "$d/bench/sut/static" "$d/$arm/bench/sut/static"
    Copy-Item "$d/bench/sut/server.py","$d/bench/sut/defects.json" "$d/$arm/bench/sut/"
}
```

В исходном запуске для old экспортировали только первые четыре пути, `defects.json` копировали из того же HEAD. Код продукта берётся из архивов через PYTHONPATH сценария, установленный entry point pytest общий. В uv.lock изменился только номер Testence. Не подменять сборку содержимым старого `bench/sut/static`. Перед стартом освободить указанные loopback-порты или выбрать другие.

## React и Koobiq

```powershell
foreach ($arm in 'old','new') {
    $port = if ($arm -eq 'old') { 18850 } else { 18851 }
    & $python "$d/$arm/bench/corpus/run.py" --repeats 3 --port $port --runs-root "$d/$arm/runs/corpus" --output "$d/$arm/result.json" *> "$d/$arm/corpus.log"
}
& $python "$doc/corpus_check.py" $d > "$d/checked.json"
& $python "$doc/score_probe.py" > "$d/probe.json"
& $python "$doc/react_pair.py" $d 18852 *> "$d/paired.log"
& $python "$d/new/bench/warm_runner_latency.py" --port 18853 --cdp-port 19333 --repeats 7 --check --output "$d/warm.json" *> "$d/warm.log"
& $python bench/kits_latency.py --repeats 10 --check --output "$d/kits.json" *> "$d/kits.log"
& $python bench/browser_lifecycle_latency.py --cases 8 --workers 1 --check > "$d/lifecycle.json"
```

В исходном запуске два процесса corpus работали параллельно, каждый с собственным сервером и хранилищем. Параллельно шла часть проверок pytest. Сохранять коды выхода всех команд. `score_probe.py` подаёт функции оценки искусственные события в памяти. Он не запускает тесты продукта, не меняет их и не исправляет реальные журналы.

## Матрица UI и подсказки

```powershell
$p="$d/matrix"
New-Item -ItemType Directory $p
'{"name":"testence-ui-audit","private":true}' | Set-Content -Encoding ascii "$p/package.json"
npm.cmd install --prefix $p --ignore-scripts --save-exact --no-fund --no-audit --fetch-retries=1 vue@3.5.13 @angular/core@19.2.14 @angular/compiler@19.2.14 @angular/platform-browser@19.2.14 @angular/common@19.2.14 zone.js@0.15.0 rxjs@7.8.2 tslib@2.8.1
Copy-Item "$doc/matrix/*" $p
& "$d/bench/sut/app/node_modules/.bin/vite.cmd" build $p --base ./
Copy-Item -Recurse bench/sut/koobiq/dist "$p/dist/stand"
uv run testence plan validate "$p/plan.json" --json
uv run testence plan prepare "$p/plan.json" --project $p --json
```

Продолжать при 4 ready. Сверить хеши сборки и lock-файла, транзитивные зависимости npm при новой установке могут отличаться. Рабочий каталог должен быть копией под outputs. Если в оболочке уже задан PYTHONPATH, сохранить и восстановить его.

```powershell
$previous = $env:PYTHONPATH
try {
    foreach ($arm in 'new','old') {
        $env:PYTHONPATH=(Resolve-Path "$d/$arm/src").Path
        & $python "$p/discover.py" $arm *> "$p/$arm.log"
    }
} finally { $env:PYTHONPATH=$previous }
& $python "$p/compare_limits.py" limits.json *> "$p/limits.log"
& $python "$doc/check_hints.py" "$p/new" > "$d/hints.json"
& $python "$doc/agent_map.py" "$p/new/en-US-0.json"
& $python "$p/run.py" proof2 *> "$p/proof2.log"
```

`run.py` выполняет в новом процессе pytest с `--testence-headless --testence-browser-reuse` по четыре теста. Проверяет имена и сообщения падений JUnit, число проверенных и нарушенных утверждений, целостность через inspect_run. Вмешательство только в ответы локального стенда. Код и данные upstream не меняются. Повторы начинаются с чистых контекстов. `discover.py` сохраняет снимки синтетического интерфейса 1280×900, измеряет вызов Python snapshot без запуска браузера, перехода и снимка экрана. В CLI explore дополнительно есть rows. Времена первой и второй карт одной страницы считать раздельно.

## Генератор и внешний контроль

```powershell
foreach ($kind in 'table','sections') {
    $p="$d/skeleton/$kind"
    New-Item -ItemType Directory $p -Force
    $file="cases_$kind.md"
    Copy-Item "tests/fixtures/skeleton/$file" $p
    $sw=[Diagnostics.Stopwatch]::StartNew()
    .venv/Scripts/testence plan skeleton "$p/$file" --plan "$p/plan.json" --tests "$p/tests_e2e" --root $p --json > "$p/result.json"
    "$kind rc=$LASTEXITCODE ms=$($sw.Elapsed.TotalMilliseconds)"
}
uv run testence plan validate bench/oss/plan.md --json
$p="$d/ready"; New-Item -ItemType Directory $p -ErrorAction Stop; Copy-Item .tmp/oss-adminlte/dist/forms/elements.html,.tmp/oss-tabler/preview/dist/sign-in.html,bench/oss/plan.md $p -ErrorAction Stop
@'
{"project_id":"oss-panels","readiness":{"schema":"testence/readiness/1","checks":[{"id":"admin","type":"file","path":"elements.html"},{"id":"tabler","type":"file","path":"sign-in.html"}],"scenarios":{"admin-checkbox":["admin"],"admin-radio":["admin"],"tabler-password":["tabler"],"tabler-recovery":["tabler"]}}}
'@ | Set-Content "$p/testence.json" -Encoding ascii
uv run testence plan prepare "$p/plan.md" --project $p --json
uv run python bench/oss/run.py --repeats 3 --output "$d/oss" *> "$d/oss.log"
```

Требуются чистые checkout и сборки из [инструкции внешнего корпуса](../../../bench/oss/README.md). Профиль готовности использует копии двух реальных HTML и неизменённого плана. Исходный prepare из корня сообщил о другом project_id, с TESTENCE_PROJECT_ID=oss-panels сообщил о четырёх отсутствующих привязках readiness. После проверки файлов готовы 4/4. Сам runner независимо проверяет фактические ревизии, чистоту, сборки и печатает хеши лицензий.

## Обязательные проверки

```powershell
uv run ruff format --check src tests bench scripts examples
uv run ruff check src tests bench scripts examples
uv run mypy src scripts
uv run ruff format --check $doc
uv run ruff check $doc
$env:TEMP=(New-Item -ItemType Directory "$d/temp" -ErrorAction Stop).FullName
$env:TMP=$env:TEMP
uv run pytest -q --basetemp=".tmp-pytest-$([guid]::NewGuid())"
uv run pytest examples -q --testence-headless --basetemp=".tmp-pytest-$([guid]::NewGuid())"
```

Каждый basetemp выбирается заново. Исходные команды и отклонения на Windows перечислены в [аудите](README.md).
