# S8-371. Первое открытие банкетов и обнаружение заголовка

26 декабря 2026 года. Testence от `bba6c18`, ветка `codex/outcome-scopes`.
Изолированный NextDish на `135437be8b459b826ef19cc776fbc177b5686580`.
Windows 11, Python 3.13.11, локальный Playwright 1.62.0. Приложение,
планы, ядро и CI/CD без изменений.

## Где искать задержку

В [S8-370](repeated-steps.md) группировка по точным меткам показала
23 перехода. В CORE-460 s10 другая подпись того же действия. Для сравнения
сверены метод, точная цель из `test_banquet_template.py` и `banquet_first.py`,
вариант default и порядковый номер шага. CORE-455 и CORE-460 используют
s10, остальные s8. Нельзя автоматически отождествлять действия только
по адресу ссылки.

Из 22 архивов с записями драйвера 20 содержат по 2 450 завершённых шагов.
В [r](click-boundary.md) ошибка наблюдателя вложенности прервала измерение
на CORE-460 s5, 96 завершённых шагов и ноль нужных переходов.
В [w](port-ready.md) на CORE-446 s44 прервалось чтение DevToolsActivePort,
2 396 шагов и все 24 перехода. Оба архива исключены из сравнения целых
серий. Последний рассмотренный журнал `s8295-chad-pairedcss`.

| Позиция | Наблюдений | Медиана шага, мс | p95, мс |
|---|---:|---:|---:|
| Первый, всегда CORE-460 | 20 | 444,7 | 905,1 |
| Последующие | 460 | 279,7 | 476,9 |

Во всех 480 переходах зарегистрировано по одной отправке ввода,
повторных попыток клика нет. В 19 сериях первый переход медленнее
медианы остальных 23. Исключение p, где 186,2 мс против 330,6.
В j, k, l, n, z, ab и ac от начала Frame.click до первой попытки
прошло 832,9–863,3 мс. Это время включает поиск и ожидание приложения.
В локальном `coreBundle.js` метод `retryWithProgressAndBackoff` допускает
интервал 500 мс при бюджете от 2 500 мс. По длительности задержки нельзя
установить её причину.

Архивы включают разные сборки Chromium, загрузку машины и режимы
наблюдения, включая внесённые задержки [в двух других шагах t](click-boundary.md).
Первое место и конкретный сценарий совпадают. Для оценки холодного старта
нужен отдельный опыт с перестановкой на изолированном стенде. Эталонный
порядок операций в `channel_module.py` сохранён. Экономия не измерена.

В [последних шести сериях](reader-clock.md) 24 успешных s6 в каждом
журнале потребовали двух или трёх вызовов wait_for. В y, z, aa, ab, ac, ad
ровно три вызова были у 19, 17, 18, 20, 22 и 22 шагов соответственно.
Не добавлять ещё одно ожидание перед кликом. В [S8-311](click-cost.md)
первый цикл на собранной странице уже замедлился в двух сериях.
Не переносить `omitReturnValue` из ожидания кандидата текста на проверку
видимости, где отсутствует [отдельное подтверждение](../../2026-12-19/assertion-costs/README.md).
В локальном драйвере эта опция возвращает результат до переноса элемента
в основной контекст и обработки его потери.

## Как измерять

[Плагин](bundle_plugin.py) включает [сбор](dashboard_clock.py) только по
`S8371_DASHBOARD=1` в отдельном режиме pairedcss с одним воркером.
[Наблюдатель](dashboard_watch.js) ограничен двумя локальными документами.
Во время перехода Page.goto временно установлен init script.
После записи step.end один дополнительный запрос считывает числовой результат.
В файле остаются номер синтетического сценария, номер события, числовые
интервалы, вид замера и счётчик. Ошибка чтения помечает запись непригодной.
Страница не может этим подтвердить требование.

- Заголовок измеряется от доверенного нажатия «Войти» в документе 15158
  до первой регистрации нужного видимого узла и дальше до чтения после s6.
  Последний интервал включает возврат Playwright, отпечаток, запись шага
  и доставку запроса. Для полного перезапуска документа данных не будет.
- Для меню используются начало документа 15166, первое обнаружение ссылки
  с ненулевой геометрией и доверенный клик по тому же узлу. Учитывается
  ожидание стабильности, попадания указателя и возможная работа приложения.
  Момент обнаружения доступной геометрии не гарантирует завершённую отрисовку.
- Разности вычисляются только внутри одного документа. Время обмена
  с хостом показывается отдельно. Наблюдение мутаций, чтение геометрии
  и управление скриптом могут менять время, поэтому нужны обе стороны
  сравнения. Отдельно проверять долю отсутствующих образцов.

После текстового ревью Claude регистрация геометрии прекращается при
первом совпадении. Затем отслеживается удаление узла вплоть до клика
или чтения заголовка. При чтении повторно проверяется идентичность.
У входа отсчёт 30 с начинается в момент клика. Эта граница отбрасывает
запоздалые образцы, на бюджет проверки не влияет. Возможны краткие
смены стиля между наблюдениями. Не делаем выводов о пикселях,
непрерывной видимости и доступности по одной геометрии.

[Анализатор](dashboard_report.py) требует ровно 48 наблюдений, адреса
шагов и неизменные привязки к попытке, варианту и proof_id. Проверяет
[часы хоста](step-clock.md), [данные клика](click-cost.md), а также 21
подмену квитанций и журнала в памяти. [Локальный контроль](dashboard_lab.py)
создаёт десять пар документов на синтетических маршрутах. Проверяет норму,
невидимый, чужой, прежний, заменённый и повторно вставленный заголовки,
дубликат ссылки, программное, отсутствующее и двойное нажатия. События
фикстуры служат только входами наблюдателя и не засчитываются как тесты
приложения.

## Выполнено

Выполнены статические проверки и пересчёт архивов. Ошибка в первом
черновике подсчёта по неполной r выявила необходимость явно разделять
составы. При сборке итоговой команды исправлен отступ перед continue.
Новые тесты, Chromium и стенд не запускались. На основном ноутбуке
фоновые тесты запрещены. Не считать скрипт подтверждённым. Последний
полный прогон ядра до текущей серии см. в [S8-365](reader-schedule.md).

```powershell
Set-Location D:/Projects/testence-s873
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
$files=@("$p/bundle_plugin.py","$p/dashboard_clock.py","$p/dashboard_report.py","$p/dashboard_lab.py")
& .venv/Scripts/ruff.exe format --no-cache @files
& .venv/Scripts/ruff.exe check --no-cache @files
& .venv/Scripts/ruff.exe format --check --no-cache @files
node --check "$p/dashboard_watch.js"
git diff --check
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
def files(t):
    key="s8295-ch"+t
    return z/key/(key+"-pairedcss"),suite/"runs"/(key+"-pairedcss")/"run.jsonl"
root,log=files("ac")
from statistics import median
from math import ceil
first,other,waits=[],[],[]
for tag in "h i j k l n o p q r s t u v w x y z aa ab ac ad".split():
    root,log=files(tag)
    host=json.loads((root/'click-host.json').read_text())
    driver={r["id"]:r["events"] for r in json.loads((root/'click-driver.json').read_text())}
    events=list(map(json.loads,log.open(encoding='utf-8')))
    ends=[e for e in events if e['kind']=='step.end']
    calls=[e for e in ends if (e.get('operation') or {}).get('method')=='click']
    clicks={e["seq"]:driver[h["ids"][0]] for e,h in zip(calls,host,strict=True)}
    menus=[e for e in ends if e["step"]==("s10" if e["case_id"][-3:] in ("455","460") else "s8")]
    if len(ends)!=2450:
        assert tag in ("r","w")
        print(tag,"incomplete",len(ends),len(menus))
        continue
    assert len({e['case_id'] for e in menus})==24 and menus[0]['case_id'].endswith('460')
    starts={(e['proof_id'],e['step']):e for e in events if e['kind']=='step.start'}
    for e in menus:
        st=starts[e["proof_id"],e["step"]]
        assert st['target']=="""css='a[href="/banquets"]'""" and not st['weakenings']
        assert e["operation"]["dispatch"]=='returned'
    assert all(len(h['ids'])==1 and h['ok'] and not h['fast'] for h in host)
    ids={h['ids'][0] for h in host}
    assert len(ids)==len(host) and [h['ids'][0] for h in host]==sorted(ids)
    assert all(d['safe'] for d in json.loads((root/'click-driver.json').read_text()) if d['id'] in ids)
    times = [e["duration_ms"] for e in menus]
    before = [e["duration_ms"] for e in ends if e["step"]==("s9" if e["case_id"].endswith("455") else "s8" if e["case_id"].endswith("460") else "s7")]
    until=[(clicks[e['seq']][1][1]-clicks[e['seq']][0][1])/1e6 for e in menus]
    assert len(menus)==24 and all(e['status']=='ok' and e['variant_id']=='default' for e in menus)
    assert all([s for s,_ in clicks[e["seq"]]][:2]==["begin","attempt"] for e in menus)
    assert all([k for k,_ in clicks[e["seq"]]].count("input")==1 and [k for k,_ in clicks[e["seq"]]].count("retry")==0 for e in menus)
    first.append(times[0])
    other.extend(times[1:])
    waits.append(until[0])
    print(tag,menus[0]["case_id"][-3:],round(before[0],1),round(median(before[1:]),1),
          times[0],round(median(times[1:]),1),max(times[1:]),round(until[0],1),round(sum(until),1),
          sum(sum(k=="input" for k,_ in clicks[e["seq"]]) for e in menus),
          sum(sum(k=="retry" for k,_ in clicks[e["seq"]]) for e in menus),
          len(menus))
for times in (first,other,waits):
    print(len(times),round(median(times),1),round(sorted(times)[ceil(.95*len(times))-1],1))
print("first above median",sum(v>median(other[i*23:i*23+23]) for i,v in enumerate(first)))
'@ | & $tv - $suite $z $p
```

## Команды следующей проверки

В разрешённом окружении с параметрами из первого блока. В свежем процессе
поочерёдно выполнить контроль и пары без измерителя и с ним. Каталоги и теги
должны быть свободны. После каждого запуска проверить целостность через
[сверку модуля](channel-module.md), включая исходы, 1 063 привязанных
результата, 408 oracle и последовательность 1 783 операций. В ad
нарушения начинаются с CORE-455 s131, CORE-463 s45, CORE-458 s82,
CORE-464 s142. При любом изменении разобрать исходы до сравнения времени.

```powershell
$lab="$z/dashboard371-$([guid]::NewGuid().ToString('N'))"
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    & $tv -B -u "$p/dashboard_lab.py" $lab *> "$lab.log"
    if($LASTEXITCODE){throw 'dashboard controls'}
    $env:S8348_EARLY='1'
    $env:S8344_PORT='normal'
    $env:S8345_READER='session'
    $env:S8339_DETAIL='1'
    $env:S8335_CLOCK='1'
    $env:S8307_CHANNEL='1'
    $env:S8301_CHANNELS='1'
    $env:S8310_CLICK='1'
    $env:S8315_FINGERPRINT='1'
    $env:S8316_SCAN='1'
    $env:S8305_ARM='shell-port'
    $env:TESTENCE_BROWSER_CHANNEL='chromium-headless-shell'
    foreach($tag in 'ae','af','ag','ah'){
        $out="$z/s8295-ch$tag"
        $run="s8295-ch$tag-pairedcss"
        if((Test-Path $out) -or (Test-Path "$suite/runs/$run")){throw 'choose unused tags'}
        $env:S8371_DASHBOARD=if($tag -in 'af','ag'){'1'}else{$null}
        pwsh -NoProfile -File "$p/late_field.ps1" -Replay -ModuleMode pairedcss -ReadinessWorkers 2 -Suite $suite -RunnerPython $tv -Out $out *> "$z/field371-$tag.log"
        $rc=$LASTEXITCODE
        if($rc -ne 1 -or !(Test-Path "$out/completed.json") -or (Get-Content "$out/completed.json" -Raw |ConvertFrom-Json).pairedcss -ne 1){throw "inspect $tag exit $rc"}
        & $tv -B -u "$p/channel_module.py" $suite $z "shell:$tag" *> "$z/compare371-$tag.log"
        if($LASTEXITCODE){throw "module $tag"}
        if($env:S8371_DASHBOARD){
            & $tv -B -u "$p/dashboard_report.py" $suite "$out/$run" *> "$z/report371-$tag.log"
            if($LASTEXITCODE){throw "observer $tag"}
        } elseif(Test-Path "$out/$run/dashboard-clock.json"){throw "unexpected observer $tag"}
    }
} finally {
    $env:S8371_DASHBOARD=$null
    $lock.Dispose()
}
```

Сопоставить результаты с контрольными сериями, включая общую длительность,
первый шаг и p50/p95 последующих шагов. Не выбирать расписание опроса
по одному запуску. Если расположение первой задержки воспроизводится,
следующим отдельным контролем измерить ту же пару экранов в ином порядке.
Сохранить полную проверку приложения и требования [CONTRIBUTING](../../../../CONTRIBUTING.md).
