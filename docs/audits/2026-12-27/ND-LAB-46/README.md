# ND-LAB-46 · Область действия reduced motion

27 декабря 2026 года, `codex/nextdish-observation-lab`, база `d1aa6a6`.
Windows 11 build 26300, CPython 3.13.11, Playwright 1.62.0, локальный
Chromium headless 151. Продолжение [ND-LAB-45](../ND-LAB-45/README.md).
В соседней S8-421 (`e9a965a`) проверяется история воркеров.

**Решение — сохранить настройку на странице.** При переносе
`reduced_motion="reduce"` в `new_context` первая же проверка
`matchMedia` в документе всплывающего окна поменяла результат.
Видимое сообщение изменилось со `Standard` на `Reduced`, поменялся
и `reducedMotion` в профиле визуального сравнения. Та же разница
получилась на Pixel 5 с тёмной темой. Зафиксированное поведение могло
бы изменить ветку приложения до первого действия в окне.

[Опыт](trial.py) создаёт две копии исходников из одной ревизии в
игнорируемом каталоге. Вариант `context` заменяет только установку
свойства на свежих изолированных контекстах. CSS-скрипт сохранён.
[Проба](motion.py) открывает локальный документ, кликает по кнопке
`Open` через `click_and_popup` и считывает первый выбор страницы,
видимый текст, профиль из `visual.PROFILE_JS` и длительность CSS-перехода.
Только доверенный клик вызывает `window.open`. В обеих копиях переход
при включённой настройке занял бы 0 с даже в новом окне. При выключенной
настройке совпали все пять наблюдений (переход 2 с). При включённой
совпадают исходная вкладка, переключение на печать, сброс и новая
навигация. Различаются ровно 2 из 15 сравнений. Наличие разницы
отдельно проверяет [анализатор](results.py). Подключённые и постоянные
профили не переводились на новое поведение и отдельно не запускались.
Дефект воспроизведён в обычном режиме, поэтому код продукта не менялся.

## Цена одного вызова

Шесть пар со сменой порядка, 4 воркера, 12 заказов, новый процесс на
каждую сторону. Сравнение от запуска Python до завершения локального
сервера. Тест [session_scale](../../../../bench/session_scale.py), план
`session.scale/save`, варианты, запросы и требуемые действия одинаковы.
В 12 прогонах подтверждены 144 заказа без повторов и 288 утверждений
`visible/a.visible` и `stored/a.stored`. Каждый запуск включает 12 новых
страниц, 12 нажатий Save, 12 записей и 36 чтений состояния.

| Измерение | Страница | Контекст |
|---|---:|---:|
| Процесс, медиана, с | 8,661 | 8,721 |
| Процесс, сумма, с | 53,0995 | 52,7941 |
| От старта pytest до оценки, сумма, мс | 47 425,6 | 47 147,1 |
| `context.create`, сумма воркеров, мс | 1 739,8 | 1 706,2 |
| `context.configure`, сумма воркеров, мс | 29 741,8 | 30 024,7 |
| В том числе `page.create` | 28 844,0 | 29 602,9 |
| В том числе `page.emulation` | 344,7 | 0,0 |
| Первые 24 клика, медиана, мс | 343,7 | 318,65 |
| Последующие 48 кликов, медиана, мс | 42,25 | 40,15 |

В опытной копии блок `page.emulation` остался пустым, его округлённое
время обнулилось. Вложения и параллельные интервалы не складываются
с длительностью процесса. Кандидат быстрее в 2 парах из 6. При изменении
суммы на −0,575% медиана парной разности составила +46,1 мс.
Устойчивого выигрыша за цикл нет. Первый расчёт завершился
`ZeroDivisionError` из-за отсутствия `context.configure` в выборке
вспомогательного кода ND-LAB-43. Теперь четыре фазы читаются из
`timing.lifecycle` с проверкой количества 12 на фазу. Пересчитаны
исходные журналы без повторного запуска сценария.

Ruff проверил форматирование и код (440 файлов), mypy прошёл по 141 файлу.
14 тестов документации прошли за 0,70 с.

## Воспроизведение

Корень рабочей копии, свежий каталог вывода. Журналы в
`outputs/nd-lab46/`, включая `measure.log`, `report.log`, `times.json`,
`summary.json`, `{page,context}/profile.json` и каталоги
`p{0..5}-{page,context}/runs/`. Последний запуск `session-p5-page`.
Следующая гипотеза из [ND-LAB-42](../ND-LAB-42/README.md) — можно ли
перенести API-запись к другому активному воркеру, изменив одно поле.

```powershell
$ErrorActionPreference='Stop'
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-27/ND-LAB-46'
$z="$PWD/outputs/nd-lab46"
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

$originalPath=$env:PYTHONPATH
$env:NO_PROXY='127.0.0.1,localhost'
Invoke-SerialLab {
uv run --no-sync ruff format "$d"
uv run --no-sync python -B "$d/trial.py" "$z" prepare
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync python -B "$d/trial.py" "$z" measure *> "$z/measure.log"
$r=$LASTEXITCODE
Get-Content "$z/measure.log" -Tail 16
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync ruff format "$d"
foreach($mode in 'page','context'){
    $env:PYTHONPATH="$z/$mode/src"
    uv run --no-sync python -B "$d/motion.py" "$z" $mode *> "$z/$mode.log"
    $r=$LASTEXITCODE
    Get-Content "$z/$mode.log" -Tail 10
    if($r){exit $r}
}
}
$env:NO_PROXY=$original
$env:PYTHONPATH=$originalPath
Invoke-SerialLab {
uv run --no-sync python -B "$d/results.py" "$z" *> "$z/report.log"
$r=$LASTEXITCODE
Get-Content "$z/report.log" -Tail 16
if($r){exit $r}
}
Invoke-SerialLab {
$dirs='src','tests','bench','scripts','examples','docs/audits/2026-12-27/ND-LAB-41/pairs.py','docs/audits/2026-12-27/ND-LAB-46'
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
