# ND-LAB-70 · Сбор параметров pytest и прототип проверки списка

28 декабря 2026, Windows, Python 3.13.11, Playwright 1.62.0, Chromium
151.0.7922.34. Ветка `codex/nextdish-observation-lab`, база `1e26d57`.
Снимки S8-474, 477 и 478 из `codex/outcome-scopes` получены локально по SHA
из блока ниже. Только синтетическая страница, один браузер, порт 0.
Никаких правок в рабочих папках соседней сессии.

## Дефект, который останавливал весь набор

Сбор десяти файлов на `87e6c4c` оборвался до первого теста с кодом 3.
Параметр `test_special_literals_keep_playwright_escaping` в
`tests/test_text_candidate.py:56` содержит одиночный суррогат U+D800.
При вычислении `parameter_fingerprints` JSON с ensure_ascii=False не удалось
перевести в UTF-8. Это повторилось на собственной базе с новыми тестами
`tests/test_identity.py` (код 3, 0,21 с). В `c16b5c0` изменён только вход
хеширования в `src/testence/identity.py`. Режим surrogatepass различает
кодовые единицы, буквальную запись escape, U+FFFD и целый символ.
Корректный UTF-8 сохранил прежние байты. В события по-прежнему идут
шестнадцатеричные отпечатки. Проверка допустимости текста для браузера
осталась прежней. 14 тестов прошли за 0,26 с, Ruff и mypy прошли,
14 проверок документации за 0,74 с. Полный прогон и отдельная проверка
32 параметров с четырьмя воркерами описаны в ND-LAB-71.

В отдельную копию `87e6c4c-id` перенесена одна функция после проверки
совпадения её исходника. С добавлением identity и wire_encoding получено
538 passed и 5 failed за 58,42 с. В семи тестах на исходных `74cb7ab`
и `87e6c4c` было соответственно 3 и 5 отказов.

* Два новых случая `test_collection_setup_exhaustion_never_dispatches_zero_timeout`
  переводят часы в `Locator.or_`. На новом пути этот вызов отсутствует.
  В копии теста исчерпал те же 250 мс после фактического `text_collection`.
* Два `test_observed_conflict_survives_interrupted_confirmation` используют
  подменённые часы в playwright_cdp и реальные в outcome_snapshot. Реальные
  часы уже за искусственным сроком и до отказа чтения дело не доходит.
  В копии подключил один источник времени к обеим частям.
* После этих правок только в тестовой копии остались 542 passed, 1 failed
  за 57,47 с. Шаг `test_trace_nested_frame_keeps_semantic_scope_without_dom_changes[True]`,
  `tests/test_outcome_snapshot.py:663`, ожидал saved. Селекторы p и div во
  вложенном фрейме нашли одновременно Saved в секции Order и Rejected вне неё.
  CSS-вариант не ограничил div этой секцией. Конфликт сохранён. Этот набор
  остаётся красным. Следующая проверка требует уточнить область CSS с автором
  теста. Для воспроизведения см. subset и row-tests-clocks ниже.

## Цена проверки списка

На каждом из `fca5a45` и `87e6c4c` исходный `bench/test_row_count_scan.py`
дал 60 passed и 10 failed (12,06 и 11,97 с). В каждом отказе пять записей
были на месте, но `plan_digest` был unknown после PlanSpec.from_dict.
Статус unverified обоснован. В `fixture.py` отдельная копия читает записанный
план через load_plan и использует отпечаток фактического теста. Ожидания
не менялись. Первая версия диагностического скрипта считала и неуспешные
проверки в observed_required_assertions. Исправлен счётчик скрипта, отдельно
сверены все пять событий и число прошедших. Затем 70 passed на каждой
ревизии (11,62 и 11,57 с), включая 2 verified и 8 violated. План orders,
сценарий list, claim listing, шаг s1, группа summary, ID heading, count,
doc, state, sum. SHA-256 плана
`4b8b146620773b3d60ba090fe21cb93ad6ae62597895c7692c727e558639fcbb`.

Три серии по 200 пар на каждую форму и ревизию, 10 прогревочных пар
перед каждой серией. 6000 измеренных пар. Проверялось точное совпадение
флагов в обоих чтениях. Медианы трёх медиан и трёх p95, мс.

| Разметка | S8-474 обычно → прототип | p95 | S8-478 обычно → прототип | p95 |
|---|---:|---:|---:|---:|
| Готово | 7,301 → 5,781 | 10,178 → 8,038 | 7,204 → 5,722 | 9,385 → 7,475 |
| Пусто | 6,574 → 5,068 | 8,811 → 6,995 | 6,718 → 5,205 | 8,877 → 7,411 |
| Ошибка текста | 6,546 → 5,265 | 9,286 → 7,588 | 6,808 → 5,519 | 8,849 → 7,411 |
| Дубль | 6,720 → 5,364 | 9,250 → 7,814 | 7,039 → 5,661 | 9,669 → 7,614 |
| 32 строки | 10,036 → 8,524 | 14,102 → 12,897 | 10,005 → 8,597 | 14,889 → 12,133 |

Ещё 440 пар на S8-478, 1–512 строк, в том числе пустые скрытые дубли.
На 512 заполненных медиана 62,336 → 57,817 мс, p95 108,034 → 102,383.
На одной полной и 511 скрытых медиана 9,566 → 7,924, p95 12,562 → 9,920.
Разбор флагов оставляет неоднозначным сам счётчик. Связанные поля
блокируются на уровне движка.

Сборка запроса вне транспорта занимает на S8-474/477/478 соответственно
291,14 / 202,23 / 98,36 мкс для исходного и 252,79 / 160,94 / 151,32 мкс
для прототипа. 20 пар пакетов по 100 после двух прогревочных пар.
Сериализация одинакова на трёх снимках, 1255 и 949 байт. Экономия S8-478
на подготовке относится к одной операции, повторные чтения используют
тот же локатор. Гипотеза ND-LAB-71 проверяет подсчёт перед фильтрами
в общем селекторе Testence и весь путь заказа с независимым чтением.

## Воспроизведение

Чистый каталог `outputs/nd-lab70`, из корня этой ветки.
Файлы `before.log`, `row-tests*.log`, `subset-*.log`, `hashed-*.log`,
`pairs-*.log`, `build-*.json`, `wide-87e6c4c.json` и `totals.log` сохранены
локально. Последний ID синтетической записи списка `orders`, журналы
`tmp/{counted,fixed}-<rev>/test_bound_group_keeps_every_p{0..9}/orders/run.jsonl`.
Для следующего прогона использовать новую папку. Проверки с ожидаемым
ненулевым кодом приведены отдельно от проверки собственной ветки.

```powershell
$ErrorActionPreference='Stop'
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-28/ND-LAB-70'
$z="$PWD/outputs/nd-lab70"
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
for revision in ('fca5a45a28a1897908669211b390c552eb4f7b69','74cb7ab84f84517b1a69cdf6eb016acc5053ceca','87e6c4cd731640d9848927178506794d6542a7fb'):
    base=Path(r'$z')/revision[:7]
    base.mkdir()
    archive=base/'snapshot.zip'
    subprocess.run(['git','archive','--format=zip','--output='+str(archive),revision,'src','tests','pyproject.toml','bench/test_row_count_scan.py','bench/row_count_scan.py','docs/audits/2026-12-23/together'],check=True)
    with zipfile.ZipFile(archive) as f:
        assert f.comment.decode()==revision
        f.extractall(base)
"@ | uv run --no-sync python -B -
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
foreach($rev in 'fca5a45'){
$base="$z/$rev"
$saved=$env:PYTHONPATH
try {
    $env:PYTHONPATH="$base/src;$base/bench"
@"
from pathlib import Path
import testence, pytest, sys, row_count_scan
assert Path(testence.__file__).resolve().parent.parent == Path(r'$base/src')
assert Path(row_count_scan.__file__).resolve().parent == Path(r'$base/bench')
raise SystemExit(pytest.main(sys.argv[1:]))
"@ | uv run --no-sync python -B - -q "$base/bench/test_row_count_scan.py" --testence-headless --basetemp="$z/tmp/counted-$rev" -p no:cacheprovider --tb=short -rs *> "$z/counted-$rev.log"
    $r=$LASTEXITCODE
    Get-Content "$z/counted-$rev.log" -Tail 10
    if($r -ne 1){throw "unexpected original $r"}
} finally { $env:PYTHONPATH=$saved }
}
}
Invoke-SerialLab {
foreach($rev in '87e6c4c'){
$base="$z/$rev"
$saved=$env:PYTHONPATH
try {
    $env:PYTHONPATH="$base/src;$base/bench"
@"
from pathlib import Path
import testence, pytest, sys, row_count_scan
assert Path(testence.__file__).resolve().parent.parent == Path(r'$base/src')
assert Path(row_count_scan.__file__).resolve().parent == Path(r'$base/bench')
raise SystemExit(pytest.main(sys.argv[1:]))
"@ | uv run --no-sync python -B - -q "$base/bench/test_row_count_scan.py" --testence-headless --basetemp="$z/tmp/counted-$rev" -p no:cacheprovider --tb=short -rs *> "$z/counted-$rev.log"
    $r=$LASTEXITCODE
    Get-Content "$z/counted-$rev.log" -Tail 10
    if($r -ne 1){throw "unexpected original $r"}
} finally { $env:PYTHONPATH=$saved }
}
}
Invoke-SerialLab {
foreach($rev in 'fca5a45','87e6c4c'){
    uv run --no-sync python -B "$d/fixture.py" "$z" $rev *> "$z/hashed-$rev.log"
    $r=$LASTEXITCODE
    Get-Content "$z/hashed-$rev.log" -Tail 10
    if($r){exit $r}
}
}
Invoke-SerialLab {
$saved=$env:PYTHONPATH
try {
    foreach($seed in 474,475,476){
        $order=if($seed -eq 475){'87e6c4c','fca5a45'}else{'fca5a45','87e6c4c'}
        foreach($rev in $order){
            $base="$z/$rev"
            $env:PYTHONPATH="$base/src;$base/bench"
@"
from pathlib import Path
import testence, row_count_scan
assert Path(testence.__file__).resolve().parent.parent == Path(r'$base/src')
assert Path(row_count_scan.__file__).resolve().parent == Path(r'$base/bench')
row_count_scan.main()
"@ | uv run --no-sync python -B - --seed $seed --pairs 200 *> "$z/pairs-$rev-$seed.log"
            $r=$LASTEXITCODE
            Get-Content "$z/pairs-$rev-$seed.log" -Tail 1
            if($r){exit $r}
        }
    }
} finally { $env:PYTHONPATH=$saved }
}
Invoke-SerialLab {
foreach($rev in 'fca5a45','74cb7ab','87e6c4c'){
    uv run --no-sync python -B "$d/build.py" "$z" $rev *> "$z/build-$rev.log"
    $r=$LASTEXITCODE
    Get-Content "$z/build-$rev.log" -Tail 6
    if($r){exit $r}
}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/wide.py" "$z" 87e6c4c *> "$z/wide.log"
$r=$LASTEXITCODE
Get-Content "$z/wide.log" -Tail 15
if($r){exit $r}
}
Invoke-SerialLab {
@"
from pathlib import Path
from statistics import median
import json
root=Path(r'$z')
versions=('fca5a45','74cb7ab','87e6c4c')
builds=[json.loads((root/f'build-{rev}.json').read_bytes()) for rev in versions]
assert all(b["selectors"]==builds[0]["selectors"] for b in builds)
for rev in versions[::2]:
    data=[json.loads(line) for seed in range(474,477) for line in (root/f'pairs-{rev}-{seed}.log').read_bytes().splitlines()]
    assert len(data)==15
    for label in ('ready','empty','wrong','duplicate','many'):
        cells=[c for c in data if c['label']==label]
        assert [c['seed'] for c in cells]==[474,475,476] and all(c['pairs']==200 for c in cells)
        print(rev,label)
        for key in ('median_ms','p95_ms'):
            diffs=[r['compact'][key]-r['current'][key] for r in cells]
            print(key,*[round(median(r[m][key] for r in cells),3) for m in ['current','compact']],round(median(diffs),3),sum(d<0 for d in diffs))
"@ | uv run --no-sync python -B - *> "$z/totals.log"
$r=$LASTEXITCODE
Get-Content "$z/totals.log"
if($r){exit $r}
}
Invoke-SerialLab {
$base="$z/87e6c4c"
$saved=$env:PYTHONPATH
try {
    $env:PYTHONPATH="$base/src"
    $tests='scan_arms','collection_text','text_candidate','outcome_snapshot','playwright_wait','row_cost','row_samples','ui_together','wait_outcomes','inspect_timing' | ForEach-Object {"$base/tests/test_$_.py"}
@"
from pathlib import Path
import testence, pytest, sys
assert Path(testence.__file__).resolve().parent.parent == Path(r'$base/src')
raise SystemExit(pytest.main(sys.argv[1:]))
"@ | uv run --no-sync python -B - -q @tests --testence-headless --basetemp="$z/tmp/row-tests" -p no:cacheprovider --tb=short -rs *> "$z/row-tests.log"
    $r=$LASTEXITCODE
    Get-Content "$z/row-tests.log" -Tail 10
    if($r -ne 3){throw "unexpected original $r"}
} finally { $env:PYTHONPATH=$saved }
}
$env:NO_PROXY=$original
Invoke-SerialLab {
@"
from pathlib import Path
import subprocess, zipfile
base=Path(r'$z')/'1e26d57'
base.mkdir()
archive=base/'snapshot.zip'
subprocess.run(['git','archive','--format=zip','--output='+str(archive),'1e26d57','src'],check=True)
with zipfile.ZipFile(archive) as f:
    assert f.comment.decode().startswith('1e26d57')
    f.extractall(base)
"@ | uv run --no-sync python -B -
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
uv run --no-sync ruff format tests/test_identity.py
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync ruff check tests/test_identity.py
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
$savedPath=$env:PYTHONPATH
try {
$env:PYTHONPATH="$z/1e26d57/src"
@"
import testence, pytest, sys
from pathlib import Path
assert Path(testence.__file__).resolve().parent.parent==Path(r'$z/1e26d57/src')
raise SystemExit(pytest.main(sys.argv[1:]))
"@ | uv run --no-sync python -B - -q tests/test_identity.py --tb=short -p no:cacheprovider --basetemp="$z/tmp/before" *> "$z/before.log"
$r=$LASTEXITCODE
Get-Content "$z/before.log" -Tail 16
if($r -ne 3){throw "Unexpected baseline $r"}
} finally { $env:PYTHONPATH=$savedPath }
}
Invoke-SerialLab {
uv run --no-sync pytest -q tests/test_identity.py --tb=short -p no:cacheprovider --basetemp="$z/tmp/identity" *> "$z/identity.log"
$r=$LASTEXITCODE
Get-Content "$z/identity.log" -Tail 10
if($r){exit $r}
}
Invoke-SerialLab {
@"
from pathlib import Path
import shutil
root=Path(r'$z')
src=root/'87e6c4c/src'
copy=root/'87e6c4c-id/src'
shutil.copytree(src,copy)
target=copy/'testence/identity.py'
old=(root/'1e26d57/src/testence/identity.py').read_text(encoding='utf-8')
new=Path('src/testence/identity.py').read_text(encoding='utf-8')
left='def parameter_fingerprints('
right='def variant_id('
def part(s):
    return s[s.index(left):s.index(right)]
assert old.replace(part(old),part(new))==new
text=target.read_text(encoding='utf-8')
assert part(text)==part(old)
target.write_bytes(text.replace(part(old),part(new)).encode())
"@ | uv run --no-sync python -B -
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
$base="$z/87e6c4c"
$saved=$env:PYTHONPATH
try {
    $env:PYTHONPATH="$z/87e6c4c-id/src"
    $tests='identity','wire_encoding','scan_arms','collection_text','text_candidate','outcome_snapshot','playwright_wait','row_cost','row_samples','ui_together','wait_outcomes','inspect_timing' | ForEach-Object {"$base/tests/test_$_.py"}
@"
from pathlib import Path
import testence, pytest, sys
assert Path(testence.__file__).resolve().parent.parent == Path(r'$z/87e6c4c-id/src')
raise SystemExit(pytest.main(sys.argv[1:]))
"@ | uv run --no-sync python -B - -q @tests --testence-headless --basetemp="$z/tmp/row-tests-id" -p no:cacheprovider --tb=short -rs *> "$z/row-tests-id.log"
    $r=$LASTEXITCODE
    Get-Content "$z/row-tests-id.log" -Tail 10
    if($r -ne 1){throw "unexpected original $r"}
} finally { $env:PYTHONPATH=$saved }
}
Invoke-SerialLab {
foreach($rev in '74cb7ab','87e6c4c'){
$base="$z/$rev"
$saved=$env:PYTHONPATH
try {
    $env:PYTHONPATH="$base/src"
    $tests='collection_text','outcome_snapshot' | ForEach-Object {"$base/tests/test_$_.py"}
@"
from pathlib import Path
import testence, pytest, sys
assert Path(testence.__file__).resolve().parent.parent == Path(r'$base/src')
raise SystemExit(pytest.main(sys.argv[1:]))
"@ | uv run --no-sync python -B - -q @tests -k 'collection_setup_exhaustion or observed_conflict_survives_interrupted_confirmation or trace_nested_frame_keeps_semantic_scope' --testence-headless --basetemp="$z/tmp/subset-$rev" -p no:cacheprovider --tb=short -r f *> "$z/subset-$rev.log"
    $r=$LASTEXITCODE
    Get-Content "$z/subset-$rev.log" -Tail 6
    if($r -ne 1){throw "unexpected controls $r"}
} finally { $env:PYTHONPATH=$saved }
}
}
Invoke-SerialLab {
@"
from pathlib import Path
import shutil
base=Path(r'$z')/'87e6c4c'
tests=Path(r'$z')/'87e6c4c-id/tests'
shutil.copytree(base/'tests',tests)
p=tests/'test_collection_text.py'
s=p.read_text(encoding="utf-8")
a=s.index('    original = Locator.or_',s.index('def test_collection_setup_exhaustion'))
b=s.index('    monkeypatch.setattr(Locator, "wait_for"',a)
s=s[:a]+'''    original = playwright_cdp.text_collection

    def setup(*args, **kwargs):
        result = original(*args, **kwargs)
        assert result is not None
        clock.now = 250
        return result

    monkeypatch.setattr(playwright_cdp, "text_collection", setup)
'''+s[b:]
p.write_bytes(s.encode())
p=tests/'test_outcome_snapshot.py'
s=p.read_text(encoding='utf-8')
a=s.index('    attribute = Locator.get_attribute',s.index('def test_observed_conflict_survives_interrupted_confirmation'))
s=s[:a]+'''    from testence.engine import outcome_snapshot
    monkeypatch.setattr(outcome_snapshot, "time", playwright_cdp.time)
'''+s[a:]
p.write_bytes(s.encode())
"@ | uv run --no-sync python -B -
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
$base="$z/87e6c4c-id"
$saved=$env:PYTHONPATH
try {
    $env:PYTHONPATH="$z/87e6c4c-id/src"
    $tests='identity','wire_encoding','scan_arms','collection_text','text_candidate','outcome_snapshot','playwright_wait','row_cost','row_samples','ui_together','wait_outcomes','inspect_timing' | ForEach-Object {"$base/tests/test_$_.py"}
@"
from pathlib import Path
import testence, pytest, sys
assert Path(testence.__file__).resolve().parent.parent == Path(r'$z/87e6c4c-id/src')
raise SystemExit(pytest.main(sys.argv[1:]))
"@ | uv run --no-sync python -B - -q @tests --testence-headless --basetemp="$z/tmp/row-tests-clocks" -p no:cacheprovider --tb=short -rs *> "$z/row-tests-clocks.log"
    $r=$LASTEXITCODE
    Get-Content "$z/row-tests-clocks.log" -Tail 10
    if($r -ne 1){throw "unexpected controls $r"}
} finally { $env:PYTHONPATH=$saved }
}
Invoke-SerialLab {
$dirs='src','tests','bench','scripts','examples',$d
uv run --no-sync ruff format --check @dirs
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync ruff check @dirs
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync mypy src scripts
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync pytest -q tests/test_documentation.py -p no:cacheprovider --basetemp="$z/tmp/first-docs" --tb=short *> "$z/first-docs.log"
Get-Content "$z/first-docs.log" -Tail 4
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
$dirs='src','tests','bench','scripts','examples',$d
uv run --no-sync ruff format --check @dirs
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync ruff check @dirs
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync mypy src scripts
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync pytest -q tests/test_documentation.py -p no:cacheprovider --basetemp="$z/tmp/docs" --tb=short *> "$z/docs.log"
Get-Content "$z/docs.log" -Tail 4
if($LASTEXITCODE){exit $LASTEXITCODE}
}
```
