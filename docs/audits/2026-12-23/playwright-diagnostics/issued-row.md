# S8-388. ID из списка после выдачи

27 декабря 2026 года. Testence от `7c2b5470424d02edb535fb1345722420826ee45d`,
ветка `codex/outcome-scopes`. Windows, Python 3.13.11, Playwright 1.62.0.
NextDish `135437be8b459b826ef19cc776fbc177b5686580` прочитан локально.
Изменений приложения, его тестов и CI/CD нет.

## Сценарий и границы

В [S8-385](collection-transition.md) среди шести сохранённых серий
насчитали 84 отзыва приглашений. Для них ID ещё неизвестен при сборе
pytest. В NextDish `tests_e2e/testence/banquet_invitation.py:55–91`
после нажатия «Создать приглашение» проверяются ссылка, QR, число
приглашений и активность записи. После этого автор получает ID из
ответа второго процесса. Отзыв на строках 172–183 проверяет DELETE
и видимое «Отозвано». Сервер сохраняет запись с `revoked_at`.

Решение дополняет [row_id для параметров pytest](collection-proof.md).
В [плане](../../../ru/ui-quality.md) укажите `row_from` для записи
из одного обязательного чтения. Источник доступен только в той же
попытке. Подход требует изначально пустой изолированной коллекции.
Без такого условия одна строка после выдачи может оказаться старой.
Смысл предиката и изоляцию данных по-прежнему проверяет автор.

- [Разбор плана и проверка событий](../../../../src/testence/persistence.py)
  требуют двух отдельных видимых результатов. POST, его GET и родительский
  путь DELETE используют один шаблон. Зарезервировано окончание `/{row.id}`.
  Число и строка с теми же цифрами различаются. Между проверками хранятся
  только ID строки и события. Не передавайте секрет или саму ссылку как ID.
- [Запись результата](../../../../src/testence/oracle.py) разрешает привязку
  только после успешной проверки свежего GET. Без подходящего источника
  помощник блокирует отзыв до первого запроса. Для ответа из нескольких
  записей запрещён выбор первой попавшейся. Итоговое чтение при повторном
  опросе должно быть зарегистрировано. Потеря записи исключает использование
  более раннего ответа.
- До клика отзыва помощник независимо проверяет текущее состояние.
  В `oracle.operation.preflight.source_read_id` хранится ссылка на GET выдачи.
  При разборе журнала сверяются обе проверки выдачи до этого чтения,
  идентичность попытки, адреса, тела списков и типы значений. После
  DELETE 204 требуются изменение именно выбранной строки и видимый результат.
  Контроль наличия UI при разборе журнала не блокирует выполнение сценария
  во время прогона. Для внешней проверки сохраняйте защищённый план.
- В NextDish отдельно нужны запись наблюдения от второго сервера, строгий
  параметр `?staff=1` и привязка динамического ID родительского банкета.
  Для S8-388 действует только один сервер без параметров запроса.
  Проверки прав, участников через PostgreSQL, ссылки и QR остаются на месте.

## Критерии

[Стенд](../../../../bench/issued_row_proof.py) использует сценарий `revoke`,
claims `visible`, `stored`. Две пары утверждений связывают `a.active`
с `a.issued` и `a.visible` с `a.stored`. Варианты `reference` и `text`
проверяют 7 и «007». При POST 201 сервер возвращает пустой объект.
Для каждого варианта при немедленной согласованности ожидаются ровно
два клика, один POST, один DELETE, три GET и результат `verified`.
Проверить это на четырёх воркерах с кодом качества 0. Привязка использует
уже выполняемый GET выдачи. Экономия времени пока не измерялась.

[58 проверок](../../../../tests/test_issued_row.py) включают 15 случаев
разбора и выбора плана, 23 проверки источника до отзыва, два положительных
варианта, 17 повреждений журнала и одну сверку с внешним планом.
Даже при пересчёте контрольной суммы тип ID, адрес, собственник попытки
и порядок событий должны сохраниться. Каждый повреждённый вариант должен
дать `unverified` с причиной по `a.stored`. Два положительных варианта
используют общую фикстуру для разбора журнала.

## Выполнено

В первом проходе mypy отклонил присваивание вложенному полю
`oracle.py:1031` с неопределённым типом. Теперь ссылка собирается отдельно.
Повторно прошли Ruff по 492 файлам и mypy по 152 исходным файлам
с [отдельным кэшем](network-taps.md). Синтаксический разбор с грамматикой
Python 3.10 дал группы 14, 1, 13, 9, 1, 2, 17, 1. Сбора и исполнения
pytest не было. Для нового кода нет ID прогона, времени и подтверждённого
результата. Команды из корня рабочей копии.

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

$files=@('src/testence/persistence.py','src/testence/oracle.py','bench/issued_row_proof.py','tests/test_issued_row.py')
& .venv/Scripts/ruff.exe format --no-cache @files
& .venv/Scripts/ruff.exe check --no-cache @files
git diff --check
Get-Date -Format o
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast
bench=ast.parse(Path("bench/issued_row_proof.py").read_text(encoding="utf-8"),feature_version=(3,10))
values={s.targets[0].id:ast.literal_eval(s.value) for s in bench.body
        if isinstance(s,ast.Assign) and isinstance(s.targets[0],ast.Name) and s.targets[0].id in ("TEST","EXPECTED")}
script=values["TEST"].replace("VARIANTS",repr(list(values["EXPECTED"])))
tree=ast.parse(script,feature_version=(3,10))
print("Embedded test parsed",len(values["EXPECTED"]),collections.Counter(values["EXPECTED"].values()))
source=ast.parse(Path("tests/test_issued_row.py").read_text(encoding="utf-8"),feature_version=(3,10))
counts=[next((len(d.args[1].elts) for d in s.decorator_list if isinstance(d,ast.Call)
              and isinstance(d.func,ast.Attribute) and d.func.attr=="parametrize"),1)
        for s in source.body if isinstance(s,ast.FunctionDef) and s.name.startswith("test_")]
print(counts,sum(counts))
'@ | & $tv - $suite $z $p
& .venv/Scripts/ruff.exe format --check --no-cache src tests bench scripts examples
& .venv/Scripts/ruff.exe check --no-cache src tests bench scripts examples
& .venv/Scripts/mypy.exe --cache-dir "$z/mypy381-fc898120cdaf4547a9f8fc8e71d0fa15" src scripts
git diff --check
```

## Ближайшая последовательная проверка

В интерактивном окружении с переменными первого блока. Удерживать
общую блокировку до завершения серии. Отдельно запустить обе исправные
версии перед проверкой повреждений.

```powershell
$out="$z/s388-$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    & $tv -B -m pytest -q --testence-headless tests/test_release_corpus.py tests/test_collection_transition.py tests/test_delete_oracle.py tests/test_expected_state.py --basetemp="$out/controls" --tb=short *> "$out/controls.log"
    if($LASTEXITCODE){throw 'helper and corpus'}
    & $tv -B -u bench/issued_row_proof.py --out "$out/valid" *> "$out/valid.log"
    if($LASTEXITCODE){throw 'reviewed positive controls'}
    & $tv -B -m pytest -q --testence-headless tests/test_issued_row.py tests/test_collection_persistence.py --basetemp="$out/replay" --tb=short *> "$out/replay.log"
    if($LASTEXITCODE){throw 'collection proof and corruption matrix'}
    & $tv -B -m pytest -q --testence-headless tests/test_persistence.py tests/test_ui_policy.py tests/test_assurance.py tests/test_agent_skills.py tests/test_api_request_evidence.py --basetemp="$out/regression" --tb=short *> "$out/regression.log"
    if($LASTEXITCODE){throw 'evidence regression'}
} finally {
    $lock.Dispose()
}
```

При расхождении записать ID, первый сбойный шаг и причину из
`$out/valid` или `$out/replay/issued*/valid`. Рядом с `result.json`
должны быть `ci.json`, `pytest.log` и каталог `runs`. Проверить
`$out/replay.log` и `$out/regression.log`. Последняя [полная серия](reader-schedule.md)
до изменений имела ID `r-20261226-192432-415196`. Остаётся
[общая регрессия](../../../../CONTRIBUTING.md) и [замер ожиданий Playwright](visibility-probes.md).
