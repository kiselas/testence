# S8-387. Проверка строки списка после отзыва

27 декабря 2026 года. Testence от `2b22b39ecf400a83ac2f86120ceb3b702df1d419`.
Windows, Python 3.13.11, Playwright 1.62.0. NextDish
`135437be8b459b826ef19cc776fbc177b5686580` прочитан локально.
Изменения затрагивают Testence и его синтетическую проверку. Планы
NextDish, приложение и CI/CD не менялись. Выполнены статические проверки.
Для этой правки нового прогона и замеров времени ещё нет.

## От сценария к проверке

В [S8-385](collection-transition.md) все 14 DELETE 204 в каждом
из шести архивов относятся к отзыву приглашений. Адрес записи
заканчивается ID приглашения, GET читает список. Базовое правило
приёмки отвергает разные наборы параметров пути. Это защищает
от подмены объекта. Чтобы проверять список, автор теперь может задать
[явное правило row_id](../../../ru/ui-quality.md) для параметра pytest.

Граница применимости важна. В NextDish `tests_e2e/testence/banquet_invitation.py:55–91`
после нажатия «Создать приглашение» проверяются ссылка и QR.
Второй процесс читает список с `?staff=1`. Только после проверки одной
действующей записи тест берёт её ID. Это динамическое значение.
До появления проверяемой связи с этим чтением оставляем независимый
контроль участников через PostgreSQL, прав и видимого отзыва.
Ни один сценарий NextDish по новому правилу пока не принимался.

## Что должно быть в доказательстве

1. [Разбор плана](../../../../src/testence/persistence.py) допускает
   `row_id` только при DELETE с отдельным последним параметром.
   Родительский шаблон совпадает с GET до подстановки значений.
   В декларацию попадает имя параметра. Для правил без `row_id`
   сохранено равенство наборов параметров.
2. [Помощник](../../../../src/testence/oracle.py) до первого GET
   проверяет адрес, тип и значение ID с учётом варианта. Требуется
   поле `id` верхнего уровня. Один свежий GET должен вернуть исходный
   ответ без перенаправления. При отсутствии регистрации клика не будет.
3. В `oracle.operation.preflight` сохраняются ID записи GET и контрольная
   сумма её замаскированных полей. Дополнительного HTTP-запроса нет.
   После клика нужны ровно один подходящий DELETE 204, новый GET
   и отдельное видимое подтверждение того же действия. У каждого
   повторного чтения остаются требования к происхождению ответа.
4. При анализе записи сверяются порядок событий, попытка, типизированный
   отпечаток параметра и уникальность строки в обоих сохранённых массивах.
   Выбранная строка должна совпасть с данными oracle и assertion, включая
   вложенные типы. Для успеха она должна отличаться от исходной.
   Структуры сравниваются напрямую без повторной сериализации строк.
   Счётчик вызовов не принимает логическое значение вместо единицы.
5. Если нужный массив обрезан или изменение скрыто маскированием,
   результат нельзя подтвердить. Не отключать защиту данных.
   Проверка связи не устанавливает смысл произвольного предиката.
   Изменение постороннего поля тоже меняет строку. Сверяйте ожидания
   с планом и проверяйте дефекты отдельных полей.

## Контроли

[Стенд](../../../../bench/collection_proof.py) использует локальную
форму, четыре воркера и отдельные пути каждого варианта. Сценарий
`revoke`, требования `visible` и `stored`, проверки `a.visible`
и `a.stored`. Сервер считает отправки. В каждом варианте нужен один
DELETE из браузера и видимый переход Active → Revoked.

| Вариант | Отличие | Ожидается при приёмке |
|---|---|---|
| reference | Изменение нужного пропуска | verified |
| stable | То же, с окном стабильности и повторными GET | verified |
| manual | Проверяется соседняя строка, которая уже была отозвана | unverified |
| stateful | Предикат даёт успех со второго вызова, строка не меняется | unverified |
| clipped | Нужная строка изменена, сохранённый ответ обрезан | unverified |
| lost | Сервер изменил только соседний пропуск | violated |
| offline | Чтение после отзыва вернуло 503 | inconclusive |

[49 случаев](../../../../tests/test_collection_persistence.py) по синтаксису
параметризации, включая проверку семи вариантов и 18 изменений журнала.
Подменяются время и источник первого чтения, воркер, параметры, тип ID,
вложенный флаг, адрес, событие записи, результат и связь с правилом.
Отдельно проверяется удаление параметра из декларации при сравнении
с защищённым планом. Семь вариантов запускаются общей фикстурой.

## Выполнено

Ruff по 490 файлам, mypy по 152 исходным файлам с [отдельным кэшем](network-taps.md).
Встроенный исходный текст проверен синтаксическим анализатором Python 3.10.
Это не результат сбора или исполнения pytest. Команды из корня рабочей копии.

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

$files=@('src/testence/persistence.py','src/testence/oracle.py','tests/test_collection_transition.py','bench/collection_proof.py','tests/test_collection_persistence.py')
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
bench=ast.parse(Path("bench/collection_proof.py").read_text(encoding="utf-8"),feature_version=(3,10))
values={s.targets[0].id:ast.literal_eval(s.value) for s in bench.body
        if isinstance(s,ast.Assign) and isinstance(s.targets[0],ast.Name) and s.targets[0].id in ("TEST","EXPECTED")}
script=values["TEST"].replace("VARIANTS",repr(list(values["EXPECTED"])))
tree=ast.parse(script,feature_version=(3,10))
print("Embedded test parsed",len(values["EXPECTED"]),collections.Counter(values["EXPECTED"].values()))
source=ast.parse(Path("tests/test_collection_persistence.py").read_text(encoding="utf-8"),feature_version=(3,10))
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

В интерактивном окружении с переменными первого блока. Два положительных
варианта должны дать код качества 0. Для полной матрицы ожидаем внутренний
код pytest 1 из-за lost и offline, код качества 10 и прохождение внешнего
теста только при точном соответствии таблице. Проверить начальный
и итоговый GET, единственность отправки и идентификаторы попыток.
Порядок важен для проверки до запуска тяжёлой серии.

```powershell
$out="$z/s387-$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    & $tv -B -m pytest -q --testence-headless tests/test_release_corpus.py tests/test_collection_transition.py tests/test_delete_oracle.py tests/test_expected_state.py --basetemp="$out/controls" --tb=short *> "$out/controls.log"
    if($LASTEXITCODE){throw 'helper and corpus'}
    & $tv -B -u bench/collection_proof.py --valid --out "$out/valid" *> "$out/valid.log"
    if($LASTEXITCODE){throw 'reviewed positive controls'}
    & $tv -B -m pytest -q --testence-headless tests/test_collection_persistence.py --basetemp="$out/replay" --tb=short *> "$out/replay.log"
    if($LASTEXITCODE){throw 'collection proof and corruption matrix'}
    & $tv -B -m pytest -q --testence-headless tests/test_persistence.py tests/test_ui_policy.py tests/test_assurance.py tests/test_agent_skills.py tests/test_api_request_evidence.py --basetemp="$out/regression" --tb=short *> "$out/regression.log"
    if($LASTEXITCODE){throw 'evidence regression'}
} finally {
    $lock.Dispose()
}
```

При расхождении сохранить ID из `result.json`, шаг и причину в
`$out/valid` или `$out/replay/row-proof*/cases`. Рядом с журналами
серий лежат `pytest.log` и `ci.json`. Последняя [полная серия](reader-schedule.md)
до этих правок имела ID `r-20261226-192432-415196`. Остаётся
[общая регрессия](../../../../CONTRIBUTING.md).
