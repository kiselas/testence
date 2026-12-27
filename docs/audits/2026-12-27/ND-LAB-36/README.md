# ND-LAB-36 · Повторное соединение при сохранении формы

27 декабря 2026 года, `codex/nextdish-observation-lab`, база `6bfed5e`.
Windows 11 build 26300, CPython 3.13.11, Playwright 1.62.0, один воркер,
синтетическая форма в локальном Chromium headless, сервер на 127.0.0.1.
В [ND-LAB-35](../ND-LAB-35/README.md) 46 из 160 подтверждений
сохранения на 100 строках заняли от 300 мс. Соседняя S8-401
(`a39ed75`) распределяет время шагов из архивов. Здесь источник
задержек исследован на контролируемых локальных запросах.

## Условия

В [transport.py](transport.py) используется тот же обработчик формы
из [ND-LAB-16](../../2026-12-26/ND-LAB-16/form.py). Сервер
`LoopbackHTTPServer` запускается один раз на серию. У каждого
сценария свой путь, введённое через UI значение и известный полный
набор полей. Версия ответа выбирается для этого пути до измерения
POST. На сервере сохраняется прежний `Content-Length` ответа. Время
между проверками и сроки ожиданий не меняются.

- `pair`. У A ответы на документ и POST по HTTP/1.0, как в исходной
  форме. У B — по HTTP/1.1. Браузер может использовать соединение
  документа при отправке формы. После POST сервер соединение закрывает,
  чтобы следующий сценарий не наследовал его. Отдельный клиент
  проверки состояния получает прежний ответ HTTP/1.0.
- `close`. Обе стороны получают HTTP/1.1. На A сервер дополнительно
  отправляет `Connection: close` в ответе на загрузку страницы.
  На B соединение остаётся открытым для POST. Для диагностики в обеих
  ветвях измерено чтение тела. Обработчик по-прежнему читает ровно
  объявленное число байтов и разбирает тот же JSON.
- `pad`. Проверка влияния длины тела на форме из двух строк в исходном
  режиме HTTP/1.0. Для каждого из 48 сценариев длина JSON на 100 строках
  в `pair` была на 1560 байтов больше, чем на двух строках. Вставляем
  в обе страницы одинаковое выражение добавления пробелов после JSON.
  Вариант A добавляет ноль, B — 1560 пробелов. В обоих случаях
  `FormData` берётся с той же формы после настоящего клика. Сервер
  проверяет длину всего тела, число конечных пробелов и все значения.
  Вариант B не имитирует заполнение ста строк. Это контроль размера
  передачи при постоянном DOM.

Два направления назначения на каждое условие. В каждом 4 разогрева,
20 измеренных пар и 4 отрицательных контроля. Назначение по номеру
стороны меняется на обратное, порядок внутри пар сбалансирован.
Каталоги `aa…Wire` относятся к двум идентичным скриптам получения
отпечатка из ND-LAB-35. Здесь варьируются только условия транспорта.

## Границы измерений

[network.cjs](network.cjs) сохраняет метки `Network.requestWillBeSent`
и `Network.responseReceived`, ID соединений, `connectionReused`,
протокол, статус и фазы передачи. В записи нет адресов, заголовков
и тел. На сервере каждому принятому сокету присваивается номер,
каждому запросу — его позиция на сокете. При повторном использовании
сравниваются и серверные номера, и `connectionId` браузера. Одного
`connectionReused` недостаточно. Chromium может использовать заранее
созданное соединение при первой загрузке страницы.

[delays.py](delays.py) проверяет порядок и допустимый диапазон
смещения часов на всех 48 документах и 48 POST каждой серии. Шаг
начался до запроса. Чтение строки не предшествовало началу отправки.
Разбор заголовков на сервере предшествовал получению ответа в Chromium.
В `close` и `pad` также известен момент начала ответа. События CDP
не могли прийти в Node раньше своих меток. Часы Node и Python
связаны по всем номерам команд как в ND-LAB-25. Для разностей между
сервером и браузером берём середину пересечения допустимых смещений.

- `wait` — от конца отправки POST до начала получения заголовков,
  обе метки из CDP. Это не время работы процессора браузера.
- `pending` — от более поздней из двух меток (конец отправки по CDP,
  вход сервера в обработку очередного запроса) до чтения строки
  запроса. При повторном использовании соединения обработчик уже
  мог ожидать данные во время работы с формой.
- `server` — от получения строки до выхода из `do_POST`. Включает
  получение остальной части запроса, чтение тела, обработку и запись.
  Для `read_body` отдельно измерен вызов `rfile.read`. Буфер мог
  получить часть тела ещё при разборе заголовков.
- `saved` — внутри s35, от завершения записи начала шага до начала
  записи его конца. POST инициируется при клике s34. Интервалы
  `saved`, `wait`, `pending` и `server` частично перекрываются.

Максимальная полуширина допустимого сдвига часов Chromium и Python
3,98 мс. Разницу меньше этой величины между часами не интерпретируем.
Для `wait` и `read_body` сдвиг не нужен.

## Результаты

В измеренных циклах `pair` и `close` все 160 POST в ветвях B прошли
по соединению документа. В A совпадений не было. При прогреве и
намеренных дефектах факт повторного использования также проверяется,
но не является условием отбора. Все измеренные пары сохранены.
Время полного цикла до результата независимого чтения, мс.
В двух средних столбцах медиана и p95. Далее медиана разностей
B−A в парах и изменение суммы по всем 40 парам.

| Условие | Строк | A | B | Δ пары | B быстрее из 40 | Δ суммы |
|---|---:|---:|---:|---:|---:|---:|
| pair | 2 | 539,91 / 920,35 | 537,41 / 899,73 | +2,36 | 18 | +3,51% |
| pair | 100 | 847,48 / 1923,47 | 837,20 / 1865,80 | +9,48 | 19 | +0,02% |
| close | 2 | 533,21 / 952,62 | 541,37 / 935,97 | −2,75 | 20 | −3,83% |
| close | 100 | 903,69 / 1730,98 | 917,65 / 1735,47 | −44,89 | 21 | +0,89% |
| pad | 2 | 533,85 / 998,00 | 529,81 / 652,48 | +1,88 | 19 | −5,81% |

На 100 строках для анализа длинных пауз условие отбора здесь
`wait ≥ 300 мс`. В ND-LAB-35 отбор был по длительности всего s35.
Числа ниже относятся только к этим длинным ожиданиям.
Все времена в мс, приведены медианы.

| Условие | Соединение | Число из 40 | До запуска обработчика после accept | pending | server | wait |
|---|---|---:|---:|---:|---:|---:|
| pair | новое | 10 | 1,13 | 1065,18 | 0,63 | 1079,58 |
| pair | прежнее | 10 | 1,07 | 940,53 | 13,12 | 1057,66 |
| close | новое | 13 | 1,14 | 781,40 | 0,71 | 798,16 |
| close | прежнее | 12 | 1,20 | 785,74 | 7,83 | 806,04 |

Для прежнего соединения запуск обработчика происходит ещё до POST.
В `close` медиана входа в чтение очередного запроса для этих 12 строк
на 676,72 мс раньше конца отправки. Для новых соединений у 13 долгих
POST соответствующая разность +4,80 мс. Длинные паузы видны после
входа в обработчик в обеих группах.

При прежнем соединении выросла и часть интервала после чтения строки.
В `close` на 100 строках за все 40 сохранений в B чтение тела заняло
962,80 мс из 998,05 мс серверного интервала, медиана 6,51 мс.
Два чтения превысили 50 мс, максимум 564,47 мс. В A медиана 0,01 мс,
максимум 9,08 мс. После получения тела подготовка ответа занимала
в обеих группах до 0,30 мс и запись до 1,23 мс.

На двух строках ни в одном из 240 измеренных сохранений `wait`
не достиг 300 мс. В `pad` POST с 37–38 байтами и POST с 1597–1598
байтами дали медианы ожиданий 21,78 и 20,89 мс соответственно.
Время чтения тела выросло с менее 0,01 до 5,96 мс по медиане.
Одна длина сообщения не воспроизвела длинную паузу. Вариант
с пробелами не эквивалентен большой форме по числу полей,
содержимому JSON, размеру документа или моменту отправки.

**Решение.** Не менять поведение сервера Testence, клиента API
или ожиданий Playwright на основании этого опыта. Повторное
использование соединения с документом не устранило задержку.
Метки ограничивают интервал, но не отделяют планирование потока,
доставку байтов и работу браузера или ОС. Главный результат —
способ проверить эти различия, без заявления об ускорении продукта.

## Целостность и проверки

[Контроль параметров ND-LAB-35](../ND-LAB-35/witness.py) и сверка
двух трасс подтвердили 33 384 команды. Сохранены `unit/updated`,
`unit/preview.0` … `unit/preview.29`, клик s34, видимое подтверждение
`unit/saved` s35 и `unit/persisted` по отдельному GET без кэша.
В каждом сценарии проверяются доверенный ввод, клик и отправка,
единственный POST всех полей, а также порядок операций. В каждой
серии два случая `wrong-ui` останавливаются на s35 без GET, два
`neighbor` падают на независимом чтении. Сверены проекции всех
4988 событий с 1582 утверждениями между шестью сериями на двух
строках и четырьмя на ста. Включены ID, операции, привязки к
исходнику, цели после перехода, отпечатки, ожидаемые значения,
наблюдения успешных проверок и исходы. Различающиеся порты,
времена и тексты исключений не сравниваются побайтно.

Поверх ранее проверяемых повреждений в каждом `pair` отклонены
14 искажений сетевой трассы, в `close` — 15, в `pad` — 16.
Проверены пропуск, смена варианта и длины, неверные связи сокетов,
порядок, метод, сдвиг часов, тип флага, подмена отдельного GET,
несовпадающие метки CDP, номер запроса и интервалы соединения.
В `close` и `pad` добавлен неверный порядок чтения тела, в `pad`
также подмена числа пробелов.

Профильная регрессия в `focus.log`, 60 тестов прошли за 23,58 с.
Ruff проверил 437 файлов, mypy — 141. Исходники и тесты не менялись,
полный набор и примеры повторно не запускались. Последние полные
результаты в [ND-LAB-34](../ND-LAB-34/README.md).

## Воспроизведение

Игнорируемый каталог `outputs/nd-lab36`. Для повторения использовать
новый пустой каталог. Сводки `timing-pair.log`, `timing-close.log`,
`timing-pad.log`, `equality.log`. Последний запуск матрицы
`pad/aa2-1Wire`, ID `source`, журнал `source/run.jsonl`. В каждом
каталоге серии также `cycles.jsonl`, `server.json`, `network.json`,
`python.json`, `driver.json`, `validated.json` и `spans.json`.
Метками чтения тела дополнили прибор после `pair`, режимом `pad`
после `close`. В финальном скрипте условия включения меток те же.
Первый анализ `pair` повторён после расширения проверок на тех же
данных без нового браузерного запуска.

```powershell
$ErrorActionPreference='Stop'
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-27/ND-LAB-36'
$z="$PWD/outputs/nd-lab36"
New-Item -ItemType Directory -Path "$z/tmp","$z/pair","$z/close","$z/pad" | Out-Null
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
uv run --no-sync python -B "$d/transport.py" "$z" pair 100 0 *> "$z/pair-100-0.log"
Get-Content "$z/pair-100-0.log" -Tail 10
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/transport.py" "$z" pair 2 1 *> "$z/pair-2-1.log"
Get-Content "$z/pair-2-1.log" -Tail 10
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync python -B "$d/transport.py" "$z" pair 2 0 *> "$z/pair-2-0.log"
Get-Content "$z/pair-2-0.log" -Tail 10
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync python -B "$d/transport.py" "$z" pair 100 1 *> "$z/pair-100-1.log"
Get-Content "$z/pair-100-1.log" -Tail 10
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/transport.py" "$z" close 100 1 *> "$z/close-100-1.log"
Get-Content "$z/close-100-1.log" -Tail 10
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync python -B "$d/transport.py" "$z" close 2 0 *> "$z/close-2-0.log"
Get-Content "$z/close-2-0.log" -Tail 10
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync python -B "$d/transport.py" "$z" close 2 1 *> "$z/close-2-1.log"
Get-Content "$z/close-2-1.log" -Tail 10
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync python -B "$d/transport.py" "$z" close 100 0 *> "$z/close-100-0.log"
Get-Content "$z/close-100-0.log" -Tail 10
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/delays.py" "$z/pair" 2 100 *> "$z/timing-pair.log"
Get-Content "$z/timing-pair.log" -Tail 10
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync python -B "$d/delays.py" "$z/close" 2 100 *> "$z/timing-close.log"
Get-Content "$z/timing-close.log" -Tail 10
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync python -B "$d/transport.py" "$z" pad 2 0 *> "$z/pad-2-0.log"
Get-Content "$z/pad-2-0.log" -Tail 10
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync python -B "$d/transport.py" "$z" pad 2 1 *> "$z/pad-2-1.log"
Get-Content "$z/pad-2-1.log" -Tail 10
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync python -B "$d/delays.py" "$z/pad" 2 *> "$z/timing-pad.log"
Get-Content "$z/timing-pad.log" -Tail 10
if($LASTEXITCODE){exit $LASTEXITCODE}
}
$env:NO_PROXY=$original
Invoke-SerialLab {
@"
from pathlib import Path
import sys
sys.path.insert(0,"docs/audits/2026-12-27/ND-LAB-36")
from delays import previous,phases
root=Path("outputs/nd-lab36")
commands=0
for size,policies in [(2,("pair","close","pad")),(100,("pair","close"))]:
    proof=None
    for policy in policies:
        for reverse in (0,1):
            path=root/policy/f"aa{size}-{reverse}Wire"
            snapshot,rows=previous["previous"]["receipt"](path,size,reverse)
            assert proof is None or snapshot==proof
            proof=snapshot
            commands+=sum(len(group) for _,_,group in phases.read(path/"validated.json"))
    print("equal",size,len(proof),2*len(policies))
print("commands",commands)
"@ | uv run --no-sync python -B - *> "$z/equality.log"
Get-Content "$z/equality.log" -Tail 8
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync pytest -q tests/test_loopback.py tests/test_api_keepalive.py tests/test_api_request_evidence.py tests/test_playwright_wait.py -p no:cacheprovider --basetemp="$z/focus" --tb=short *> "$z/focus.log"
Get-Content "$z/focus.log" -Tail 10
if($LASTEXITCODE){exit $LASTEXITCODE}
$dirs='src','tests','bench','scripts','examples','docs/audits/2026-12-27/ND-LAB-36'
uv run --no-sync ruff format --check @dirs
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync ruff check @dirs
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync mypy src scripts
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync pytest -q tests/test_documentation.py -p no:cacheprovider --basetemp=outputs/nd-lab36/tmp/docs --tb=short *> outputs/nd-lab36/docs.log
if($LASTEXITCODE){exit $LASTEXITCODE}
}
```

## Следующая гипотеза

В соседней S8-402 (`79273aa`) изучается чтение заголовка по роли.
Для длительных POST отдельно проверить влияние объёма документа:
на двухстрочной форме при том же POST довести длину HTML до длины
страницы со ста строками инертным комментарием, не менять элементы,
ввод и обработчики. Сравнить время первого перехода и задержку после
`sendEnd` в обоих порядках. Проверить совпадение исходов и отклонение
повреждённых меток. Повторить исходный контроль без изменения HTML

```powershell
Invoke-SerialLab {
    uv run --no-sync python -B "$d/delays.py" "$z/pair" 2 100
}
```
