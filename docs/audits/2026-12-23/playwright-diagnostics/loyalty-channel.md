# S8-360. Как отличить старый ответ от нового чтения

26 декабря 2026 года. Windows 11, Python 3.13.11, рабочая копия Testence
от `7ad3e70`, изолированный NextDish `135437be`. В [первом опыте](loyalty-pipe.md)
повтор старого ответа вместе с потерей нового позволял получить устаревшее
значение и успешно завершить проверку. Такую ошибку нельзя исправить
сравнением соседних значений. Два независимых чтения могут совпадать.

[Прототип](loyalty_channel.py) выделяет процесс одному тесту. Обе стороны
проверяют случайный идентификатор сеанса, последовательный целый номер и
команду, включая открытие и подтверждение деактивации. Процесс можно запустить
до выбора гостя. До команды `open` нет номера телефона и подключения к БД.
Только синтетические номера. В дочернем процессе адаптер меняет ввод и вывод
исходной корутины `stand.loyalty_db.main`. Каждое чтение по-прежнему открывает
свою транзакцию. Метод чтения закреплён за тестом. Проверка не доказывает
свежесть произвольного содержимого, если сам поставщик вернул старые данные
с новым номером. Для этого нужны независимый источник и контрольная запись.

Каждое сообщение ограничено 1 МиБ. Повторы ключей, бесконечные числа,
неполный кадр, `true` вместо номера и `1` вместо подтверждения отклоняются.
После ошибки следующий вызов запрещён. Ровно одна попытка. При зависании
[владелец процесса](owned_decoder.py) завершает всю группу до ожидания
читающего потока. Добавлен именованный параметр `cwd` для каталога приложения.
При сбое нельзя считать деактивацию подтверждённой. Поэтому стенд одноразовый.
Нельзя использовать прототип с живыми гостями, в общем пуле или в двух
одновременных запросах. Группа процессов на POSIX здесь не проверялась.

## Проверка

[Опыт с независимым счётчиком](loyalty_faults.py) отработал за 17,33 с
(20:51:08–20:51:26, UTC+3). 11 проверок входа и формата, затем по 15
отдельных процессов на `read`, `spend`, `privacy`. В штатном случае прочитаны
1 и 2. При подмене нового ответа повтором принят только 1, хотя второй запрос
дошёл и прочёл 2. Проверены чужой сеанс, смещение номера, другая команда,
существующий гость, авария, зависание, лишняя строка после закрытия,
отказ при деактивации, ошибки в теле и при очистке. При лимите чтения
650 мс три зависания завершились через 905–927 мс с запуском и очисткой.
Поздних записей через 2,1 с нет.

В первой серии из 42 опытов (`fault360.log`) отсутствовал контроль
аварии до открытия. При отмене подготовки можно было потерять ненулевой
код процесса. Теперь штатный конец ввода до открытия обрабатывается
отдельно, а ошибка подготовки и авария сохраняются вместе в группе исключений.
Все 45 опытов новой серии прошли. Дополнительно на штатной команде uv
в обоих режимах проверена отмена до передачи номера. До возврата управления
прошло 139,73 и 122,16 мс. Это время старта, без ожидания готовности БД.

```powershell
Set-Location D:/Projects/testence-s873
$z="$PWD/outputs/s8155-20261221"
$tv="$PWD/.venv/Scripts/python.exe"
$d='docs/audits/2026-12-23/collection-guard'
$p='docs/audits/2026-12-23/playwright-diagnostics'
$suite='D:/Projects/ai_rest_gid_nd058/tests_e2e/testence'
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
Get-Date -Format o
& $tv -B "$p/loyalty_faults.py" *> "$z/fault360b.log"
$rc=$LASTEXITCODE;Get-Content "$z/fault360b.log" -Tail 16;Get-Date -Format o;if($rc){throw $rc}
```

Отдельный процесс PowerShell с теми же переменными для проверки отмены
на локальном окружении ND-058 без вывода секретов.

```powershell
$helper=(Resolve-Path $p).Path
$s=(Resolve-Path $suite).Path
. "$s/stand/local.ps1"
. "$s/stand/credentials.ps1" -AppRoot $Root -RunnerPython $tv
$env:PYTHONDONTWRITEBYTECODE="1"
$env:PYTHONPATH="$helper;$s/.local/qr"
Set-Location $s
@'
import time,os
from pathlib import Path
from loyalty_channel import channel
from loyalty_guard import guest_command
from stand.service_environment import require_local_services
from stand.loyalty_scope import check_dependencies
from stand.readiness_scope import validate
from testence.config import Settings
from testence.controls import declared_controls
from loyalty_replay import CASES, FAULTS
import preflight
suite=Path.cwd()
cfg=preflight.readiness_config(suite)
settings=Settings.load(suite)
assert settings.extra["readiness"]==cfg
validate(settings.base_url,tuple(cfg["checks"]))
check_dependencies(cfg,set(CASES.values()))
assert set(FAULTS)<=declared_controls(settings.extra).keys()
require_local_services()
for mode in ("spend","reward"):
    root,cmd=guest_command(spend=mode=="spend",reward=mode=="reward")
    args=cmd[:cmd.index("-m")+1]+["loyalty_channel",mode]
    stats={}
    with channel(root,args,"read" if mode=="reward" else "spend",stats) as start:
        time.sleep(0.1)
    assert stats["closed"]=="new" and not stats.get("exchanges")
    print(mode,round(stats["launch_ns"]/1e6,2),"closed without guest")
'@ | & $tv -B -
if($LASTEXITCODE){throw 'idle failure'}
```

[Следующий этап](loyalty-field.md) проверяет на исходных UI-сценариях, окупится ли запуск
во время подготовки браузера. Интерфейс ядра и файлы NextDish не менялись.
