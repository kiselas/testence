# ND-058 · Сколько времени занимает обычный клик

Общая часть двух локальных прогонов в NextDish. Приложение `04f436f9`,
ветка `codex/nextdish-testence-local`, Windows 11, Python 3.13.11,
Playwright 1.62.0, Chromium 151.0.7922.34 headless, один воркер.
В `nd058-154` тесты `6c7e6c56` и Testence `c538ad3`. В `nd058-164`
тесты `3f101e0a` и Testence `8b56ad9`. Команды и результаты в NextDish,
`docs/testcases/runs/2026-12-20-testence-ru124.yaml` и
`docs/testcases/runs/2026-12-20-testence-ru125.yaml`. Дополнительный
CORE-443 выполнен в общей серии 164. Из сравнения двух серий он исключён.

В журнале отдельно записаны полные шаги DSL и суммарное время внутри
метода `click` движка по попытке. Туда входят построение локатора
и вызов Playwright с проверкой готовности. Длительности шагов и метода
вложены друг в друга. Разность отражает прочие затраты внутри границ
шагов и округление. В неё могут входить сбор сведений об элементе,
обработка событий и паузы процесса. Данные не позволяют приписать
разность конкретной процедуре, измерить стоимость всего журнала или
обещать соответствующую экономию. Разбор не использует полный текст
шагов, локаторы, имена пользователей или значения полей.

| Прогон | Сценариев с кликами | Кликов | Медиана / p95 шага, мс | Шаги, с | Метод движка, с | Разность, с |
|---|---:|---:|---:|---:|---:|---:|
| 154 | 116 | 783 | 53,7 / 158,7 | 65,994 | 59,053 | 6,941 |
| 164 | 116 | 783 | 53,5 / 196,6 | 61,361 | 54,801 | 6,560 |

В 154 из 783 действий 686 длились меньше 100 мс и вместе заняли 37,407 с.
В 164 под тем же порогом 669 действий на 35,549 с.
Короткие шаги заслуживают отдельной серии даже при малой экономии с
одного вызова. Сравнение этих двух прогонов не измеряет эффект оптимизации.
Нагрузка, сроки жизни сессий и набор данных менялись.

## Воспроизведение

Из `tests_e2e/testence` с локальными полными журналами обеих серий,
после проверки целостности и комплектности. Взять интерпретатор `$tv`
из README набора. Один `attempt_id` может встречаться у разных сценариев.
В первом варианте скрипта это сразу показала проверка уникальности
на CORE-222 (событие 198 прогона 154). Для каждого запуска используем
ключ из четырёх полей. Код прерывается при расхождении числа кликов.
Статистика p95 использует ближайший ранг.

```powershell
@'
import json
from collections import defaultdict
from pathlib import Path
from statistics import median
from math import ceil
for run in (154,164):
    groups=defaultdict(list)
    totals={}
    for line in Path(f"runs/nd058-{run}/run.jsonl").read_text(encoding="utf-8").splitlines():
        e=json.loads(line)
        if e.get("case_id")=="banquets.ru.core-443":
            continue
        if e["kind"]=="test.waits" and "click" in e["by_op"]:
            key=tuple(e[k] for k in ("case_id","variant_id","attempt_id","proof_id"))
            assert key not in totals
            totals[key]=e["by_op"]["click"]
        if e["kind"]=="step.end" and e.get("operation",{}).get("method")=="click":
            assert e["status"]=="ok" and not e["children"]
            groups[tuple(e[k] for k in ("case_id","variant_id","attempt_id","proof_id"))].append(e["duration_ms"])
    assert groups.keys()==totals.keys()
    for key, row in totals.items():
        assert row["n"]==len(groups[key])==row["outcomes"]["ok"]["n"]
    times=sorted(t for group in groups.values() for t in group)
    fast=[t for t in times if t<100]
    inside=sum(r["ms"] for r in totals.values())
    print(run,len(groups),len(times),median(times),times[ceil(.95*len(times))-1],
          len(fast),round(sum(fast),1),round(sum(times),1),round(inside,1),round(sum(times)-inside,1))
'@ | uv run --no-project --python $tv python -
```

## Следующий опыт S8-100

В отдельной диагностике измерить на общей шкале времени построение
локатора, выполнение `locator.click`, получение описания элемента и
формирование отчёта. Включать измерение явно. В каждой паре сравнить
результат действия, привязку, отображение элемента и длительность
до следующего видимого изменения. Проверить перекрытую, отключённую,
движущуюся, исчезнувшую и неоднозначную цель. Не включать `force`,
не сокращать таймаут и не переносить результат между попытками.
Сравнить медианы и p95 отдельно на уже открытом экране и при переходе
к блюдам. Проверить также цену самого измерения с выключенной диагностикой.
