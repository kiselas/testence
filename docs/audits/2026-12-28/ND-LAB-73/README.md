# ND-LAB-73 · Повторный ключ плана скрывал замену UI на API

28 декабря 2026 года, Windows, Python 3.13.11, Playwright 1.62.0,
Chromium headless shell, только 127.0.0.1. Код исправления `97953cd`.
База для сравнения `3981635`. Между ними `de0189c` восстановил
контрольный файл корпуса, не меняя src. Гипотеза возникла при проверке
стоимости загрузки плана в ND-LAB-72 и строгого разбора JSON из S8-484.

**Дефект воспроизведён на четырёх воркерах.** Локальный оценщик
assurance принял 4 заказа без ввода и клика, если в плане после
обязательных действий второй раз встречался ключ `actions` с пустым
списком. Обычный JSON-декодер принимал последнее значение. При повторном
чтении того же документа оценщик получал точно такую же урезанную версию.
Хеш файла совпадал, а обязательные действия исчезли ещё до проверки.

## Изменение

В `src/testence/contracts/plan.py` загрузчик JSON и машинного блока
Markdown использует существующую проверку уникальных имён полей из
contracts.document. Сравнение идёт на каждом уровне после расшифровки
escape-последовательностей. Путь и имя поля попадают в ContractError.
Расчёт digest и обработка ошибок синтаксиса остались прежними. Изменение
действует на границе загрузки файла. Готовый Python-словарь уже лишён
сведений о повторах. Оно не определяет, соответствует ли замыслу человека
однозначный, но изначально неполный план.

Первая версия защиты остановила запуск до запросов, но xdist сообщил
INTERNALERROR с crashitem вместо причины (код 3 в `new-duplicate-api/pytest.log`).
pytest в finally передавал контроллеру идентификаторы тестов после UsageError.
В `src/testence/pytest_plugin.py` использована существующая схема отказа
для недопустимой балансировки групп. При ContractError на воркере сначала
отправляется провал сбора с nodeid и причиной. Планировщик получает
ноль исполняемых заданий. В обычном запуске сохранён UsageError, код 4.
В `tests/test_contracts.py` проверены обе схемы с корректными соседними
тестами до и после ошибочного. Ни один setup не выполняется.

## Синтетические дефекты

`ambiguous.py` проверяет JSON и Markdown. Повтор required делал visible
необязательной, expected менял Saved на Rejected даже при экранировании
имени, actions убирал клик, oracle менял источник на API, assertions
оставлял только stored. Для варианта oracle нет UI-расширения, для
assertions повторяется также описание расширения. Архив принимал все 10
повреждённых планов. Новая версия отвергла все 10, два чистых сохранили
обе проверки. В отдельных 12 тестах, включая адрес target, база дала
12 DID NOT RAISE за 0,68 с. После правки прошли 65 тестов за 1,35 с.
После исправления xdist вместе с расписаниями, отпечатками и реестром
прошли 86 за 19,33 с.

`binding.py` проверяет план session.scale, сценарий save, claims visible
и stored, ID a.visible и a.stored. Настоящее сохранение требует события
isTrusted. При подмене тестовый клиент сам отправляет POST /save перед
открытием формы. Приложение при загрузке запрашивает состояние и выводит
Saved. Затем тест читает видимый результат и независимо проверяет запись
через свежий GET. Успешные чтения не доказывают, что нажималась кнопка.
В каждом завершённом запуске по четыре независимые сессии, 4 POST /login,
4 GET /form, 4 POST /save, 16 GET /state и 4 DELETE /state. Сверены
записанные значения, очистка сессий, хеш ответа формы и оба исхода.
В журнале подмены на попытку один POST клиента и ни одного клика.
На честном пути один клик и ни одного POST клиента.

| План и действие | До изменения | После изменения |
|---|---|---|
| Обычный, ввод и клик | pytest 0, assurance 0 | pytest 0, assurance 0 |
| Обычный, запись через API | pytest 0, assurance 10 | pytest 0, assurance 10 |
| Двойной actions, запись через API | pytest 0, **ложное одобрение 0** | сбор 1, запросов 0, оценщик отвергает план |

При обычном плане отсутствует уже первое обязательное действие fill.
В последнем случае точка отказа `test_save.py::test_save[0]`. Контроллер
и четыре журнала зафиксировали collection.error и run.end failed.
На каждом воркере errors=1, selected=0, deselected=0. Повторная локальная
оценка старых журналов новым кодом сохранила поле quality для обоих
обычных планов и отклонила старое ложное одобрение с причиной
`duplicate JSON object key: 'actions'`. SHA-256 неоднозначного плана
`b17258e76ee612d3b0d13afd8e47112802cad9b2265d963bf834e5a4b954db16`.

## Стоимость на обычном плане

`compare.py` запускает неизменённый сценарий из ND-LAB-71 с дополнительными
claim listing и группой summary, ID heading, count, name, state, amount.
При первой попытке скрипт импортировал текущую библиотеку до подключения
архивной. Контроль пути остановил сравнение до первого заказа. Импорт
анализа перенесён в родительский процесс. В отдельной папке pairs
выполнены 4 пары AB BA по 32 заказа, четыре воркера. Все 256 verified.
Одинаковые тесты, планы и привязки вариантов, 7 проверок каждой попытки,
сверка порядка, контекста и независимого чтения. Последний ID session-p3-old.

| Пара | До первого теста Δ, мс | pytest Δ, мс | С оценкой Δ, мс | Весь процесс Δ, мс |
|---|---:|---:|---:|---:|
| 0 | −224,9 | −221,1 | −194,1 | −207,8 |
| 1 | +80,7 | +12,3 | +21,8 | +69,0 |
| 2 | +204,1 | +176,4 | +204,3 | +171,3 |
| 3 | −49,1 | −30,3 | −30,0 | +112,8 |
| Медиана парных разниц | +15,8 | −9,0 | −4,1 | +90,9 |

Разность взята как новая версия минус база. Полный процесс включает
проверку целостности и запуск сервера. По этим четырём парам нет
устойчивого выигрыша времени. Изменение устраняет ложное одобрение.
Следующая гипотеза по ND-LAB-72 — измерить в свежих процессах, какие
зависимости pytest_plugin загружаются до выбора сценария и сколько
из них нужны на успешном пути. Сохранить привязку к реальному исходнику,
коды отказов и независимый контроль при подмене API.

## Воспроизведение

Из корня ветки с пустой папкой вывода. Данные в `outputs/nd-lab73`,
включая `before.log`, `after.log`, `red.log`, `focused.log`, `review.log`,
`old-*/review.json`, `reject-duplicate-api/runs/binding-duplicate-api/run*.jsonl`,
`pairs.log` и `pairs/summary.json`. В первом запуске before получен до
изменения src. Для воспроизведения подставляется архив. Повторные
браузерные контроли используют новые каталоги final-*.

```powershell
$ErrorActionPreference='Stop'
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-28/ND-LAB-73'
$z="$PWD/outputs/nd-lab73"
New-Item -ItemType Directory -Path "$z/tmp" | Out-Null
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
function Invoke-SerialLab([scriptblock]$body) {
    $path='D:/Projects/testence-s873/outputs/s8155-20261221/serial-lab.lock'
    $until=(Get-Date).AddMinutes(100)
    while($true){
        try {
            $lock=[IO.File]::Open($path,'OpenOrCreate','ReadWrite','None')
            break
        } catch [IO.IOException] {
            if ((Get-Date) -ge $until) {throw}
            Start-Sleep -Seconds 4
        }
    }
    try { & $body } finally { $lock.Dispose() }
}
$original=$env:NO_PROXY
$env:NO_PROXY='127.0.0.1,localhost'
Invoke-SerialLab {
@"
from pathlib import Path
import subprocess, zipfile
base=Path(r'$z')/'3981635'
base.mkdir()
archive=base/'snapshot.zip'
subprocess.run(['git','archive','--format=zip','--output='+str(archive),'3981635','src'],check=True)
with zipfile.ZipFile(archive) as f:
    assert f.comment.decode().startswith('3981635')
    f.extractall(base)
"@ | uv run --no-sync python -B -
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
$saved=$env:PYTHONPATH
try {
    $env:PYTHONPATH="$z/3981635/src"
    uv run --no-sync python -B "$d/ambiguous.py" "$z/before" *> "$z/before.log"
$r=$LASTEXITCODE
Get-Content "$z/before.log"
if($r){exit $r}
} finally { $env:PYTHONPATH=$saved }
}
Invoke-SerialLab {
foreach($mode in "clean-click","clean-api","duplicate-api"){
    uv run --no-sync python -B "$d/binding.py" "$z/old-$mode" "$z/3981635/src" $mode *> "$z/old-$mode.log"
    $r=$LASTEXITCODE
    Get-Content "$z/old-$mode.log" -Tail 7
    if($r){exit $r}
}
}
Invoke-SerialLab {
$saved=$env:PYTHONPATH
try {
    $env:PYTHONPATH="$z/3981635/src"
    uv run --no-sync pytest -q tests/test_contracts.py -k duplicate_plan_members -p no:cacheprovider --basetemp="$z/tmp/red" --tb=short *> "$z/red.log"
    $r=$LASTEXITCODE
    Get-Content "$z/red.log" -Tail 6
    if($r -ne 1){throw "unexpected original $r"}
} finally { $env:PYTHONPATH=$saved }
}
Invoke-SerialLab {
uv run --no-sync pytest -q tests/test_contracts.py tests/test_release_corpus.py tests/test_parameter_fingerprints.py tests/test_identity.py tests/test_schedule.py -p no:cacheprovider --basetemp="$z/tmp/focused" --tb=short *> "$z/focused.log"
$r=$LASTEXITCODE
Get-Content "$z/focused.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/ambiguous.py" "$z/after" *> "$z/after.log"
$r=$LASTEXITCODE
Get-Content "$z/after.log"
if($r){exit $r}
}
Invoke-SerialLab {
@"
from pathlib import Path
from testence.ci import evaluate_ci, CIError
import json
base=Path(r'$z')
for mode in ('clean-click','clean-api','duplicate-api'):
    folder=base/('old-'+mode)
    plan=folder/'plan.json'
    run='binding-'+mode
    original=json.loads((folder/'review.json').read_bytes())
    assert original['quality']['mode']=='assurance'
    assert original['final_exit']==(10 if mode=='clean-api' else 0)
    try:
        reviewed=evaluate_ci(run_dir=folder/'runs'/run,run_id=run,test_exit=0,ui_plan=plan)
    except CIError as exc:
        assert mode=='duplicate-api' and "duplicate JSON object key: 'actions'" in str(exc)
        print(mode,'old approval rejected',exc)
    else:
        assert mode!='duplicate-api'
        assert reviewed['quality']==original['quality']
        print(mode,reviewed['final_exit'],'identical quality')
"@ | uv run --no-sync python -B - *> "$z/review.log"
$r=$LASTEXITCODE
Get-Content "$z/review.log"
if($r){exit $r}
}
Invoke-SerialLab {
foreach($mode in "clean-click","clean-api","duplicate-api"){
    uv run --no-sync python -B "$d/binding.py" "$z/final-$mode" "$PWD/src" $mode *> "$z/final-$mode.log"
    $r=$LASTEXITCODE
    Get-Content "$z/final-$mode.log" -Tail 7
    if($r){exit $r}
}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/compare.py" "$z/pairs" *> "$z/pairs.log"
$r=$LASTEXITCODE
Get-Content "$z/pairs.log" -Tail 55
if($r){exit $r}
}
$env:NO_PROXY=$original
```

## Общая регрессия ND-LAB-70–73

Полный запуск на коде `97953cd` завершился с кодом 0. В
`outputs/nd-lab71/full3.log` 3290 passed, 4 skipped, 1 warning за 1671,22 с.
Два пропуска связаны с правами на ссылки Windows, ещё два с особенностями
PID и таблицей процессов POSIX. Предупреждение в
`test_pytest_id_escapes_are_a_known_form` относится к значению секретного
параметра в идентификаторе теста. В `outputs/nd-lab71/examples.log`
5 passed, 1 skipped за 10,85 с. Пропущен демонстрационный demo_failure.
В итоговой проверке Ruff проверил 458 файлов, mypy 141 файл, 14 тестов документации прошли за 0,71 с.

Финальные браузерные контроли в `outputs/nd-lab73/final-*.log` повторили
результаты таблицы. Последний запуск `binding-duplicate-api`, каталог
`final-duplicate-api/runs/binding-duplicate-api`. Отказ подтверждён на всех
четырёх воркерах до запросов. Это требуемый отрицательный контроль.
Проверки только локальные, без внешнего проекта и обращений к CI/CD.

Следующий блок использует функцию Invoke-SerialLab выше и свободные
подкаталоги из ND-LAB-71. Для повтора с нуля сменить корень вывода,
чтобы сохранить исходные журналы.

```powershell
$d='docs/audits/2026-12-28/ND-LAB-71'
$z="$PWD/outputs/nd-lab71"
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
Invoke-SerialLab {
if(Test-Path "$z/full3"){throw 'used basetemp'}
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/full3" --tb=short -rs --durations=12 *> "$z/full3.log"
$r=$LASTEXITCODE
Get-Content "$z/full3.log" -Tail 18
if($r){exit $r}
uv run --no-sync pytest examples -q --testence-headless -p no:cacheprovider --basetemp="$z/examples" --tb=short -rs *> "$z/examples.log"
Get-Content "$z/examples.log" -Tail 6
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
$dirs='src','tests','bench','scripts','examples',$d,"$d/../ND-LAB-70","$d/../ND-LAB-72","$d/../ND-LAB-73"
uv run --no-sync ruff format --check @dirs
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync ruff check @dirs
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync mypy src scripts
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync pytest -q tests/test_documentation.py -p no:cacheprovider --basetemp="$z/tmp/last-docs" --tb=short *> "$z/last-docs.log"
$r=$LASTEXITCODE
Get-Content "$z/last-docs.log" -Tail 4
if($r){exit $r}
}
```
