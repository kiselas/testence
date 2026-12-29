# S8-368 и S8-369. Чтение списка и окно наблюдения

26 декабря 2026 года. Testence от `8b88dfc8d3651157536fcb2229267baea70902f6`,
ветка `codex/outcome-scopes`. Windows 11, CPython 3.13.11, установленный
Playwright 1.62.0. Изменены [Playwright](../../../../src/testence/engine/playwright_cdp.py),
[DSL](../../../../src/testence/dsl/steps.py) и
[общие проверки компонентов](../../../../src/testence/kits/_support.py).
В [документации чтений](../../../ru/engine-capabilities.md) и
[проверок компонентов](../../../ru/kits.md) описаны границы.

**Статус.** Код и 26 проверок подготовлены. Выполнены Ruff, проверка
пробелов и синтаксиса четырёх фрагментов JavaScript. Фоновые тесты
на основном ноутбуке исключены. Ни pytest, ни Chromium, ни измерение
времени этих изменений не запускались. Не выдавать число вызовов
в исходнике за экономию времени прогона.

## Зачем

В [S8-339](step-clock.md) 17,805 с пауз и 395 чтений атрибута за
2,174 с относятся к двум неуспешным группам CORE-463 s45 и s92.
Это не основание уменьшать тайм-ауты. Проверки NextDish не менялись.
В доступной копии `135437be` нет прямых вызовов `.texts(` в файлах
Python набора Testence. Для этого приложения выигрыш от списков
не установлен. Последний полный запуск до этих изменений и ограничения
дальнейшей проверки описаны в [S8-365](reader-schedule.md). Открытая
проверка очередей с заменой процессов приведена в [S8-367](../collection-guard/each-handoff.md).

## S8-368. Минимум относится к прочитанным строкам

Раньше для положительного минимума `Actions.texts` ждал присоединения
нужной строки, запрашивал число совпадений, игнорировал его и читал
тексты. При перерисовке последняя операция могла вернуть пустой список.

В локальном `playwright/_impl/_locator.py` методы `all_inner_texts`
и `evaluate_all` используют один и тот же `eval_on_selector_all`.
Готовый список теперь требует одной выборки вместо трёх обращений
к локатору. Строки по-прежнему читаются через `innerText` в порядке
совпадений, затем применяется Python `strip`. Если элементов ещё мало,
первая выборка возвращает null без чтения текста. Далее следует одно
штатное ожидание в пределах остатка бюджета и полное свежее чтение.
Повторная нехватка строк или опоздание завершают шаг ошибкой.
Дедлайн проверяется при получении результата. Синхронный вызов
`evaluate_all` нельзя прервать этим сравнением, поэтому занятой процесс
может задержать ошибку. Нулевой минимум сохраняет немедленное чтение.
У старых адаптеров сохранены оба метода и проверяется итоговая длина.

[10 регрессий](../../../../tests/test_list_sample.py) включают точную
границу, опоздание на 1 мс, исчезновение строк и независимость соседних
чтений. Claude на Laptop-2 предложил шесть случаев по снимку двух
методов. При интеграции добавлены настоящая инициализация движка,
отдельная имитация первой выборки и проверки старого адаптера.
Код со второго устройства рассмотрен до включения. Тестов там не выполняли.

[Парное измерение](list_reads.py) сравнивает прежние методы и новое
чтение в одном браузере. На каждом размере две разогревочные и 32
учитываемые пары в чередующемся порядке. Перед **каждым** чтением
меняется последняя строка, сверяется весь массив. Измерять медианы,
число выигранных пар и разброс. Время подготовки, запись шага и отпечаток
не входят в замер. Нужен также замер на медленной загрузке списка.

## S8-369. Уведомление между проверками

В старом пути одинаковый False обозначал и тайм-аут, и исключение.
Поздний ответ мог превратить отказ в успех. Однократная ошибка
JavaScript при проверке отсутствия могла исчезнуть до финального чтения.
Теперь штатный движок различает эти исходы. У старых расширений остаётся
прежний интерфейс, для них строгий контракт без нового метода не гарантирован.

* Подтверждение после тайм-аута служит только диагностике. Время ответа
  фиксируется перед освобождением JSHandle. Общее ожидание готовности
  `wait_for_predicate_js` сохраняет логический тип и освобождает результат.
* Каждая отрицательная проверка получает отдельный объект аргумента.
  В установленном `playwright/driver/package/lib/coreBundle.js`,
  `waitForFunctionExpression`, Playwright повторно передаёт этот объект
  функции на кадрах анимации. В нём хранится начало наблюдения.
  Окно подтверждается как в документе, так и по монотонным часам хоста.
  Входная выборка выполняется до отсчёта. В конце свежая проверка идёт
  через полученный JSHandle. Смена `performance.timeOrigin`, отсутствие
  ответа, сбой контекста или неизвестный результат не дают успеха.
* Инженерный выбор для драйвера — дополнительно 250 мс на получение
  последнего кадра. Это не сокращает интервал наблюдения и может
  удлинить отрицательную проверку. Появление и исчезновение уведомления
  между двумя кадрами могут остаться незамеченными. Для произвольного
  асинхронного JS этот метод не предназначен.

[16 проверок](../../../../tests/test_kit_observation.py) включают отказ
драйвера, поздний ответ, отказ промежуточного чтения, смену документа,
одно чтение при немедленном нарушении, освобождение результата и отдельный
сценарий в iframe. Измерить стоимость вызова dispose и расхождение
скорости на загруженном хосте. Считать отказом любой пропущенный
положительный сигнал в наблюдаемом кадре.

## Статическая проверка

```powershell
$p='docs/audits/2026-12-23/playwright-diagnostics'
$files=@('src/testence/engine/playwright_cdp.py','src/testence/dsl/steps.py','src/testence/kits/_support.py','tests/test_kit_observation.py','tests/test_list_sample.py',"$p/list_reads.py")
& .venv/Scripts/ruff.exe check --no-cache @files
& .venv/Scripts/ruff.exe format --check --no-cache @files
git diff --check
$tv="$PWD/.venv/Scripts/python.exe"
@'
import ast, pathlib
tree=ast.parse(pathlib.Path("src/testence/engine/playwright_cdp.py").read_text(encoding="utf-8"))
snippets=[]
for fn in ast.walk(tree):
    if not isinstance(fn,ast.FunctionDef):
        continue
    if fn.name=="_observe_kit_window":
        for node in ast.walk(fn):
            if isinstance(node,ast.JoinedStr):
                snippets.append("".join(c.value if isinstance(c,ast.Constant) else "(() => false)()" for c in node.values))
    if fn.name=="read_texts_at_least":
        snippets.extend(n.value for n in ast.walk(fn) if isinstance(n,ast.Constant) and isinstance(n.value,str) and "=>" in n.value)
assert len(snippets)==4
for s in snippets:
    print("("+s+");")
'@ | & $tv -I -B - | node --check -
if($LASTEXITCODE){throw 'JS syntax'}
```

## Команды следующего прогона

Выполнять последовательно в разрешённом окружении. Для сравнения
необходим именно Playwright из проверяемой установки.

```powershell
$ErrorActionPreference='Stop'
Set-Location D:/Projects/testence-s873
$z="$PWD/outputs/s8155-20261221"
$tv="$PWD/.venv/Scripts/python.exe"
$p='docs/audits/2026-12-23/playwright-diagnostics'
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$out="$z/s368-$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    & $tv -m pytest -q tests/test_list_sample.py tests/test_kit_observation.py tests/test_kits_support.py tests/test_dsl_readers.py tests/test_dsl_actions.py tests/test_kits_koobiq.py tests/test_capabilities.py tests/test_save_and_verify.py tests/test_release_corpus.py --basetemp="$out/pytest" --tb=short *> "$out/pytest.log"
    if($LASTEXITCODE){throw 'read and kit regression'}
    & $tv -B -u "$p/list_reads.py" *> "$out/lists.log"
    if($LASTEXITCODE){throw 'paired list benchmark'}
} finally {
    $lock.Dispose()
}
```

Следом выполнить все обязательные проверки [CONTRIBUTING](../../../../CONTRIBUTING.md)
и регрессию предыдущих двух серий. Подтверждения внешнего релиза нет.
