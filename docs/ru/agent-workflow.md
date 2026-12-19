# Рабочий процесс агента

Этот документ определяет публичный workflow Testence. PlanSpec, привязка claim'ов к
pytest, их перенос в ledger/evidence pack, валидация verdict и переносимый skill-pack
уже работают. CLI bootstrap, безопасная установка skills и сохранение verdict тоже
реализованы. Визуальное исследование выполняет агент по packaged reference;
узкий MCP-сервер поставляется ([MCP](mcp.md)); управляемый discovery service остаётся будущей работой.

## Прозрачный конвейер

```text
намерение человека / PR / риск
          │
          ▼
   PlanSpec (проверяемые утверждения и сценарии)
          │
          ▼
   управляемое исследование UI ──► детерминированный Python-тест + ActionMap
          │                                  │
          └──────── журнал исследования      ▼
                                      runner Testence (без LLM)
                                              │
                                              ▼
                                  run.jsonl + evidence pack
                                              │
                                              ▼
                                   типизированный вердикт агента
                                              │
                            ┌─────────────────┴────────────────┐
                            ▼                                  ▼
                    продуктовый дефект               предложение сопровождения
                                                               │
                                                               ▼
                                                    review + целевой перезапуск
```

Правило простое: каждая стрелка пересекает файл или версионированный протокол.
Пользователь может остановиться после любой фазы, проверить результат и продолжить
работу с другим совместимым агентом.

## Участники и полномочия

Человек определяет задачу, приемлемый риск и политику разрешений. Coding agent
координирует workflow. Testence отвечает за детерминированное исполнение и целостность
доказательств. CI воспроизводит уже принятые тесты.

Агент может работать автономно внутри согласованной границы, но он никогда не является
источником истины о том, выполнился ли браузерный шаг или прошёл oracle. Источник истины —
журнал.

## Полный жизненный цикл

| Фаза | Действие агента | Долговечный артефакт | Gate по умолчанию |
|---|---|---|---|
| 0. Bootstrap | обнаруживает проект, проверяет окружение и загружает workflow Testence | конфигурация проекта, инструкции агента, результат doctor | пользователь согласует установку и запись конфигурации |
| 1. Plan | превращает функцию или риск в явные утверждения, сценарии, данные и oracles | PlanSpec `specs/<feature>.md` | review плана для нового покрытия |
| 2. Prepare | проверяет auth, изоляцию seed, безопасность target и политику артефактов | результат preflight и ссылки на seed | разрушительные записи и общее окружение требуют согласования |
| 3. Discover | исследует управляемый браузер, узнаёт реальный UI и проверяет действия-кандидаты | ограниченный журнал исследования и fingerprints | навигация и действия внутри согласованного target автоматичны |
| 4. Compile | пишет детерминированный pytest/DSL-код и изменения ActionMap проекта | diff исходников с ID плана и утверждений | изменения исходников остаются проверяемыми |
| 5. Prove | запускает новый тест и проверяет селекторы, assertions и независимые oracles | журнал, доказательства и отчёт генерации | тест не принимается только на основании факта генерации кода |
| 6. Replay | выполняет принятые тесты локально или в CI без LLM | `run.jsonl`, summary и отчёты | обычные разрешения на запуск тестов |
| 7. Judge | читает ограниченный отредактированный failure pack и классифицирует результат | `verdict.json` | по умолчанию read-only; неопределённость допустима |
| 8. Propose | готовит изменение локатора, assertion или теста, когда доказательства указывают на drift | объяснение, patch и область перезапуска | никогда не применяется скрыто |
| 9. Review | применяет принятое предложение и запускает минимальную доказательную область | решение review и связанный запуск | решает человек или политика репозитория |
| 10. Learn | обновляет трассируемость, fingerprints и агрегированные метрики качества | история покрытия и сопровождения | без зависимости от непрозрачной памяти модели |

## 1. Bootstrap

Встроенные skills ставятся для одного или нескольких клиентов и затем проверяются
побайтово:

```bash
testence agent install --project . --client codex --client claude --json
testence agent verify --project . --json
```

Installer не копирует секреты в конфигурацию агента. Ранее установленный файл он
обновляет, только если тот не изменён, а о локальных правках сообщает как о конфликтах.

`testence agent install` пишет четыре skill в один корень на клиента:

| Клиент | Корень skills |
|---|---|
| `codex` | `.agents/skills/` |
| `opencode` | `.agents/skills/` |
| `claude` | `.claude/skills/` |

Codex и OpenCode делят каталог, поэтому при установке для обоих каждый файл пишется
один раз. Внутри корня:

```text
testence-author/SKILL.md
testence-author/agents/openai.yaml
testence-author/references/parallel-safety.md
testence-author/references/proof-gates.md
testence-author/references/visual-discovery.md
testence-author/references/visual-regression.md
testence-plan/SKILL.md
testence-plan/agents/openai.yaml
testence-plan/references/planspec-v2.md
testence-repair/SKILL.md
testence-repair/agents/openai.yaml
testence-repair/references/repair-gates.md
testence-triage/SKILL.md
testence-triage/agents/openai.yaml
testence-triage/references/verdict-v2.md
```

`agents/openai.yaml` — метаданные интерфейса Codex, другие клиенты его не читают. Кроме
skills, команда пишет `.testence/agents.json` — receipt с digest набора и каждого
принятого файла — и оставляет `.testence/quality-operation.lock`, общую блокировку
записей Testence в проект. Receipt `--json` перечисляет по каждому клиенту записанные
файлы, уже совпадающие и конфликты.

Больше она ничего не пишет. Остальное в bootstrap дают другие команды или вы сами:

- `testence init` пишет `testence.json`, онбординг-план и примеры тестов;
- `testence doctor` проверяет Python, доступ к браузеру, запись артефактов, выбор
  профиля и настройки чувствительных данных;
- MCP-сервер регистрируется в конфигурации самого клиента ([MCP](mcp.md));
- строка в `AGENTS.md` или `CLAUDE.md` не пишется. Когда загрузить skill, клиенту
  говорит его описание; инструкцию репозитория при желании добавьте сами.

## 2. Планирование до открытия браузера

PlanSpec — понятный человеку Markdown с машиночитаемыми идентификаторами. Он фиксирует:

- функцию, пользователя и бизнес-риск;
- проверяемые утверждения и их приоритет;
- предусловия и детерминированные seed-данные;
- позитивные, негативные и permission-сценарии;
- ожидаемое наблюдение в UI;
- независимый oracle, когда он доступен;
- исключения, неопределённость и требуемые согласования.

В v2 машиночитаемый контракт стабилизирует `project_id`, metadata plan, claims с типами
oracle и scenarios, чьи ID являются логическими case ID. Preconditions, seed/cleanup и approvals пока
остаются в окружающем Markdown; расширять schema будем после проверки authoring corpus,
а не заранее.

Markdown-файл содержит ровно один JSON-блок `testence-planspec`; остальной текст
остаётся свободным контекстом для человека и агента:

```testence-planspec
{
  "schema": "testence/planspec/2",
  "project_id": "checkout",
  "id": "checkout.discount",
  "title": "Apply an eligible discount",
  "claims": [
    {
      "id": "checkout.discount.total",
      "statement": "The UI and cart API expose the same discounted total.",
      "oracles": ["ui", "api"],
      "required": true
    }
  ],
  "assertions": [
    {
      "id": "assert.discount.total",
      "claim_id": "checkout.discount.total",
      "oracle": "api",
      "required": true,
      "expected": "Cart API и UI показывают одинаковую итоговую сумму."
    }
  ],
  "scenarios": [
    {
      "id": "eligible-code",
      "title": "Apply an eligible code",
      "claims": ["checkout.discount.total"],
      "risk": "false green from an optimistic UI"
    }
  ]
}
```

План проверяется до запуска, а тест привязывается только к объявленным claim ID:

```bash
testence plan validate specs/checkout-discount.md --json
testence plan prepare specs/checkout-discount.md --project . --json
```

Запускайте `plan prepare` до открытия браузера; `--profile <name>` выбирает профиль,
объявленный в `profiles` файла `testence.json` ([конфигурация](configuration.md)). Объект
`readiness`
связывает сценарии с переиспользуемыми проверками `env`, проектного `file` и read-only
`http`, а также объявляет подключённые oracle-адаптеры `api`, `custom`, `a11y` и
`visual`. Команда сверяет возможности backend и обязательные oracle из assertions,
выполняет каждое общее предусловие один раз и возвращает блокеры по сценариям и время
стадий. Код 3 означает корректный отчёт с заблокированными сценариями, код 2 — ошибку
плана или конфигурации. Нельзя авторить заблокированный сценарий и превращать отсутствие
фикстуры или oracle в skip.

Для нескольких файлов воспользуйтесь [примером подготовки в одном процессе](../audits/2026-12-19/serial-readiness/README.md).
Он вызывает те же функции валидации и проверки готовности и сохраняет оба
отчёта для каждого плана. Для каждого окружения запускайте отдельный процесс.
Даже при общем стенде каждый план проверяет условия заново.

Для **независимых GET-запросов без побочных эффектов** команда
`testence plan prepare plan.md --http-workers 2` допускает два одновременных
запроса внутри каждой группы соседних HTTP-проверок. В Python передайте
`http_workers=2` в `prepare_plan`. Порядок результатов в отчёте сохраняется.
Проверки файлов и окружения выполняются между завершёнными группами.
Если порядок важен, у сервиса есть лимит запросов или нужен `--apply-fixes`,
оставьте один обработчик по умолчанию. Параметр действует только при подготовке.
Каждый план выполняет все проверки заново. При одновременных запросах
измеряйте время группы по `timings.checks_ms`. Сумма длительностей отдельных
проверок может превышать это время.

Readiness-проверка может содержать `fix: {"argv": [...], "cwd": ".", "timeout_ms":
120000}`. После проверки blocked-отчёта и разрешения проектного рецепта повторите команду
с `--apply-fixes`. Testence запускает массив аргументов напрямую без shell, не сохраняет
вывод команды в отчёте и повторно проверяет предусловие. Рецепты могут готовить зависимости,
запускать изолированный target или создавать синтетический seed; они не должны ослаблять
assertion или повторять браузерное взаимодействие.

```python
@pytest.mark.testence(
    plan="specs/checkout-discount.md",
    case_id="eligible-code",
    claims=["checkout.discount.total"],
)
def test_discount_total(ex):
    ...
```

PlanSpec — семантический якорь. Pytest отклоняет неверный путь или неизвестный claim на
collection, а Testence добавляет `plan` и `claims` ко всем событиям связанного теста,
failure pack и HTML-отчёту.

## 3. Сначала исследование, затем компиляция

Исследование UI происходит во время authoring. Агент может использовать браузер или
другой discovery backend, чтобы изучить приложение и проверить селекторы, действия и
assertions. Затем результат компилируется в обычный Python и DSL Testence, сохраняющий
намерение.

Решения исследования должны быть проверяемыми: кандидаты целей, выбранная доступная
идентичность, отклонённые неоднозначности и существенные fingerprints. Сырые действия
под управлением модели не являются артефактом, продвигаемым в CI.

## 4. Доказательство сгенерированных тестов

Для UI-oracle привязывайте проверку состояния:
`ex.expect_visible(..., assertion_id="...", claim_id="...")`.
Проверяйте `testence inspect <run-dir> --json`: зелёного pytest недостаточно,
для принятого здорового сценария нужны `verified` и отсутствие integrity errors.

Сгенерированный код — только гипотеза. До предложения принять его агент обязан:

1. выполнить точный сгенерированный код на объявленном target;
2. подтвердить, что у каждого утверждения плана есть assertion или oracle;
3. подтвердить изолированность и повторяемость seed-данных;
4. воспроизвести ожидаемое падение, если доступен seeded defect или negative control;
5. повторно получить зелёный результат на чистом seed;
6. сообщить о непокрытых утверждениях и неразрешённой неоднозначности.

Так правдоподобно выглядящий тест не будет принят за проверенное покрытие.

## 5. Воспроизведение без агента

После принятия тест выполняется текущим Testence/pytest runner. Обычный CI не зависит от
модели. Его стабильные результаты — версионированный журнал и производные
представления; агент вызывается позже, только когда требуется суждение.

Такое разделение делает стоимость предсказуемой, а результат — воспроизводимым.

## 6. Вердикт по доказательствам

При падении агент получает минимальный отредактированный pack, достаточный для решения,
и заполняет находящийся в нём `verdict.template.json`. Контракт вердикта:

```json
{
  "schema": "testence/verdict/2",
  "project_id": "checkout",
  "case_id": "discount-total",
  "variant_id": "default",
  "attempt_id": "attempt-controller-1",
  "run_id": "r-20260906-120000-abc123",
  "proof_id": "proof-0123456789abcdef0123",
  "plan_digest": "sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "test_digest": "sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
  "policy_digest": "sha256:cccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc",
  "pack_digest": "sha256:dddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddd",
  "plan_id": "checkout.discount",
  "test_id": "tests/test_checkout.py::test_discount_total",
  "verdict": "real_bug",
  "confidence": 0.91,
  "summary": "UI показал скидку, но cart API вернул прежнюю сумму.",
  "claim_results": [
    {
      "claim_id": "checkout.discount.total",
      "status": "failed",
      "reason": "UI и authoritative API расходятся.",
      "evidence": ["oracle.json#/0", "network.jsonl"]
    }
  ],
  "blocked_on": []
}
```

Допустимые значения `verdict`: `real_bug`, `test_bug`, `behaviour_change`,
`ui_change`, `flaky_timing` и `environment`. `test_bug` означает, что продукт и
актуальный PlanSpec согласованы, а реализация теста противоречит им. `blocked_on` —
явный канал воздержания: он
называет недостающее доказательство вместо изобретения шестого класса причин. Вердикт
с `null` требует хотя бы один blocker; `passed`/`failed` claim требует ссылки на реально
существующие файлы pack. Проверка связывает verdict с точными plan, test и claims,
проверяет digests plan/test/policy/pack, каждый artifact manifest и каждый JSON Pointer
на принадлежность той же попытке:

```bash
testence verdict validate runs/<run>/<test>/pack/verdict.json \
  --plan specs/checkout-discount.md --json
```

## 7. Предлагать, но никогда не исправлять скрыто

Когда доказательства указывают на `ui_change` или принятое `behaviour_change`, агент
может создать предложение сопровождения. Оно включает:

- затронутые утверждение и шаг;
- старую и предлагаемую цель или assertion;
- доказательства fingerprint и кандидатов;
- объяснение причины и уверенность;
- точный diff исходников;
- минимальный перезапуск, способный подтвердить изменение.

Source proposal использует `testence/repair-proposal/1` и связывает файл verdict,
защищённую семантику PlanSpec и исходное состояние source через SHA-256. Он действителен
только с одним verified healthy run, одним violated defect control и одним verified
harmless control:

```bash
testence repair validate repair.json --verdict <pack>/verdict.json \
  --plan specs/checkout-discount.md --base tests/test_checkout.py \
  --pack <pack> --evidence-root proof-runs --json
```

Применение patch — отдельное действие с разрешением. Принятие или отклонение хранится
как обратная связь о качестве, но никогда как скрытое runtime-поведение.

## Контракт интеграции

Переносимое ядро должно следовать открытому соглашению Agent Skills и оставаться
доступным через CLI. Клиентская упаковка намеренно тонкая:

| Клиент | Поверхность обнаружения и инструкций | Интеграция Testence |
|---|---|---|
| Codex / ChatGPT | проектный `AGENTS.md`, skills и необязательный plugin/MCP server | универсальные skills и типизированные инструменты Testence |
| Claude Code | `CLAUDE.md`, Agent Skills, plugins и MCP | те же skills и тот же MCP-контракт |
| OpenCode | `AGENTS.md`, `.agents/skills` и MCP | те же skills и MCP-контракт |
| другие агенты | Agent Skills при поддержке, иначе документация репозитория и CLI | без fork runner или формата артефактов |

Skills определяют, **когда и в каком порядке** использовать Testence. Инструменты MCP
или CLI выполняют **ограниченные действия** и возвращают структурированные данные. Они
не должны дублировать бизнес-логику runner.

Поставляемая поверхность уже и отличается от замысла ниже: см. [MCP](mcp.md).
Первоначальный замысел был небольшим и ориентированным на задачи:

- `project_status` — проверить конфигурацию, возможности и состояние безопасности;
- `plan_validate` — проверить PlanSpec и ID трассируемости;
- `session_start` — создать управляемую authoring-сессию;
- `run` — выполнить объявленную область и вернуть ссылки на запуск и артефакты;
- `failure_pack_get` — вернуть ограниченный pack упавшего теста;
- `verdict_submit` — проверить и сохранить типизированный вердикт;
- `repair_propose` — подготовить проверяемое предложение и область целевого перезапуска.

Изменение исходников на первом этапе остаётся обычной правкой агента под контролем
permissions клиентского приложения. Testence не нужен привилегированный универсальный
инструмент редактирования файлов.

## Модель разрешений

| Класс действия | Рекомендуемое значение по умолчанию |
|---|---|
| чтение конфигурации проекта, планов и отредактированных доказательств | разрешить |
| проверка плана или статуса проекта | разрешить |
| исследование и запуск на явно согласованном локальном или тестовом target | разрешить для этого target |
| создание изолированных seed-данных через объявленный адаптер | разрешить, если обратимо |
| запись планов или сгенерированных тестов | создавать видимый diff |
| изменение принятого assertion или локатора | требовать предложение и доказательный перезапуск |
| работа с общими/production-данными, ослабление oracle или раскрытие неотредактированных доказательств | явное согласование или запрет |

Политика хранится в конфигурации репозитория, чтобы границы сохранялись при смене
агентского клиента.

## Что существует сегодня

| Возможность | Состояние рабочего процесса агента |
|---|---|
| детерминированное исполнение pytest/Playwright | реализовано |
| шаги с намерением и fingerprints элементов | реализовано |
| версионированный журнал событий и evidence packs | реализовано |
| API-oracles в той же сессии | реализовано |
| таксономия вердиктов и проверяемые примитивы heal proposal | реализовано |
| рендеринг HTML, Allure и CTRF из журнала | реализовано |
| схема PlanSpec, pytest binding и трассируемость до ledger/pack/report | реализовано |
| переносимые skills `plan`, `author`, `triage` и `repair` | реализованы и включены в пакет |
| CLI bootstrap и безопасное обновление Codex/Claude skills | реализовано; независимая приёмка клиентов ожидается |
| verdict schema, pack template и CLI-валидация | реализовано |
| управляемое сохранение verdict | реализовано через CLI |
| MCP для агента | узкий сервер реализован (`testence mcp`) |
| управляемый discovery service | будущая работа; доступен host-agent workflow |
| редактирование чувствительных данных и permission policy | меры реализованы; независимая security-приёмка ожидается |

Для приёмки работы агента хотя бы один поддерживаемый агент должен
пройти весь golden path от запроса функции до результата с доказательствами по
этому контракту.

## Почему эта форма переносима

Основные экосистемы coding agents уже разделяют постоянные workflow-инструкции и
вызываемые инструменты. OpenAI описывает skills как повторяемые workflows, а MCP — как
типизированный доступ к инструментам; Claude Code предоставляет ту же комбинацию
инструкций, Agent Skills и MCP; OpenCode обнаруживает переносимые skills и инструкции
проекта. Поэтому Testence может поставить один workflow и один протокол инструментов
вместо встроенного собственного агента.

Источники:

- [Архитектура plugins OpenAI](https://developers.openai.com/plugins/concepts/plugins)
- [Skills OpenAI](https://developers.openai.com/plugins/concepts/skills)
- [MCP servers OpenAI](https://developers.openai.com/plugins/concepts/mcp-server)
- [Инструкции проекта AGENTS.md в OpenAI](https://learn.chatgpt.com/docs/agent-configuration/agents-md)
- [Обзор расширений Claude Code](https://code.claude.com/docs/en/features-overview)
- [Skills OpenCode](https://opencode.ai/docs/skills)
- [Инструкции проекта OpenCode](https://opencode.ai/v2/docs/instructions)
- [Playwright Test Agents](https://playwright.dev/docs/test-agents)

## Автономная визуальная регрессия

Опциональный `testence[visual]` добавляет `ex.expect_screenshot`: сравнение viewport
с проверенным эталоном, закреплённым по SHA-256. Требуются явное разрешение захвата
и привязка UI assertion к PlanSpec. Пропавший или подменённый эталон, нестабильный
кадр и другой профиль дают `inconclusive`; визуальное расхождение даёт нарушение.
Эталон не обновляется при повторном прогоне.

[Клиентская эмуляция](../../bench/client_simulation/README.md) устанавливает wheel
в изолированные проекты, проверяет форматы Codex/Claude и выполняет визуальные
контроли с передачей пакета скриптовому судье. Это один скриптовый исполнитель,
а не независимые запуски моделей. Подробнее: [ADR-0023](adr/0023-visual-baseline-proof.md).
