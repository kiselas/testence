# S8-264 · Схема событий выбора

23 декабря 2026 года. При добавлении нового типа шага для таблиц обнаружили
пробел в [S8-258](README.md). Python и проверка порядка уже понимали
`select`. В `evidence.schema.json` не были объявлены метод и поле
`by`. Потребитель схемы отклонял корректные журналы.

Сравнили изолированные события типизированных шагов в трёх локальных
журналах NextDish `135437be` на Windows 11 с Python 3.13.11. План
`nextdish.academy-launch-probe.ru`, требование `training-admin.ru.core-336.launch`.
В каждом журнале 88 событий с operation. На Testence от `feae5ec`
при добавлении только expect_table схема отклоняла по 16 событий
выбора, включая обе границы каждого действия. Исправленная схема принимает
все 264 события. Данные и итог violated не менялись.

В [тесте](../../../../tests/test_ui_select.py) проверены восемь событий
выбора в Chromium, оба режима. Каждую копию проверили без режима,
с неизвестным режимом, булевым значением, методом click вместо select,
добавленным полем together или текстом варианта. Все 48 нарушений
отклонены. Схема проверяет форму события. Проверка порядка и принадлежности
попытке остаётся в UI-политике.

Из `D:/Projects/ai_rest_gid_nd058/tests_e2e/testence`

```powershell
$fw='D:/Projects/testence-s873'
$tv="$fw/.venv/Scripts/python.exe"
$env:PYTHONUTF8='1'
$env:PYTHONPATH="$fw/src"
@'
from testence.evidence import read_serial_ledger
from testence.contracts import validate_document
from collections import Counter
from pathlib import Path
for n in (516,517,518):
 events=read_serial_ledger(Path(f'stand/launch/runs/nd058-{n}'))
 issues=Counter()
 counts=Counter()
 for e in events:
  method=e.get('operation',{}).get('method')
  if method:
   counts[method]+=1
   try:
    validate_document(e,"evidence.schema.json")
   except Exception as exc:
    issues[(method,type(exc).__name__)]+=1
 print(n, dict(counts),dict(issues))
'@|&$tv -
```

Из каталога Testence с теми же путями. Журнал положительного контроля
из [S8-261](../failed-actions/README.md).

```powershell
$z="$fw/outputs/s8155-20261221"
$env:PYTHONPATH="$fw/src"
@'
import runpy,sys
from pathlib import Path
ns=runpy.run_path("tests/test_ui_select.py")
p=Path(sys.argv[1])
r=p/"runs/r-20261223-134131-c824cb"
ns["test_evidence_schema_requires_select_mode_only_on_selections"]((p/"plan.json", {"run_dir":str(r)}))
print("8 select edges, 48 controls OK")
'@|&$tv - "$z/pytest-select261a/select-policy0"
```

Для свежего запуска с новым каталогом выполнить
`uv run --no-sync pytest -q tests/test_ui_select.py -p no:cacheprovider`.
Контроль входит в полную регрессию следующего изменения таблиц.
