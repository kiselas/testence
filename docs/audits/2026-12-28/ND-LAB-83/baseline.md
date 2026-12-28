# ND-LAB-83 · Как подтвердить, что Save измеряет заданную форму

28 декабря 2026 года. `codex/nextdish-observation-lab`, база `6288850`,
Windows 11, Python 3.13.11, Playwright 1.62.0, Chromium Headless Shell,
четыре воркера, loopback. После [ND-LAB-82](../ND-LAB-82/README.md)
нужно отделить успешный результат сценария от целостности стенда,
в котором получены его измерения.

## До изменения

В `outputs/nd-lab83/preflight-shell.log` обе статические пробы прошли,
тела и DOM совпали. [Изменённый обработчик](changed83.py) для варианта
reference перед отправкой HTML заменил один пробел в теге output на
табуляцию без изменения длины. Остальные три формы прежние. Получено
ровно по одному GET формы и POST сохранения на вариант. Приложение
отработало правильно. На всех четырёх воркерах клик s2 успешен,
проверки `visible/a.visible` и `stored/a.stored` из `audit/save`
пройдены. В `outputs/nd-lab83/before/runs/fresh-before` восемь успешных
утверждений, четыре verified и ни одной сверки формы. В `changed.log`
pytest и assurance вернули 0. Неизменность входного документа не входила
в требования этого сценария. Нельзя вывести её из зелёного результата.

## Предложение и критерии

Добавить в `bench/persistence_proof.py` режим `--check-integrity`,
совместимый с обычными вызовами и существующей обвязкой переходов.
До запуска матрицы выполнить статическую пробу на том же канале.
При несовпадении остановиться до выполнения заказа. При успехе
проверять ответ единственной навигации каждого варианта относительно
заранее заданного HTML. Отсутствие, дубликат, чужой вариант или
неверная запись о сверке не должны дать отчёт об успешном замере.
Не переопределять выводы о приложении и не выпускать тела в отчёты.

Следующий опыт — применить режим к тому же [контролю](changed83.py)
и к группам valid и all на том же числе воркеров. В контроле требуется
отказ именно на reference. У чистой группы valid сохранить 4 verified
и у группы all 22 попытки, 24 POST, причины отказа и блокировку
client-repair. Измерить цену полной проверки и время pytest отдельно.

## Команды воспроизведения

В PowerShell, новый каталог выводов. Вызовы с блокировкой идут
последовательно.

```powershell
$ErrorActionPreference='Stop'
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-28/ND-LAB-83'
$z="$PWD/outputs/nd-lab83"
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
    try { & $body } finally { $lock.Dispose(); $env:NO_PROXY=$original }
}
$original=$env:NO_PROXY
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B bench/loopback_integrity.py --channel chromium-headless-shell *> "$z/preflight-shell.log"
$r=$LASTEXITCODE
Get-Content "$z/preflight-shell.log"
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/changed83.py" "$z/before" *> "$z/changed.log"
$r=$LASTEXITCODE
Get-Content "$z/changed.log" -Tail 10
if($r){exit $r}
}
```
