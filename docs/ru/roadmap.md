# Дорожная карта

## Измеримые задачи после 0.1.0

1. **Скорость прогона.** В [S8-73/74](../audits/2026-12-19/outcome-scopes/README.md)
   медианная экономия полного времени в парных запусках на четырёх воркерах
   составила 1,82% для смешанных локаторов и 3,10% для фреймов. Учитываем
   и небольшие воспроизводимые улучшения. В [S8-76](../audits/2026-12-19/diagnostic-sources/README.md#s8-76-development-server-versus-local-preview)
   локальная сборка фронтенда снизила медиану одного гостевого пути на 23,42%.
   До выбора режима нужно разобрать общие ошибки, сопоставить результаты
   полного набора и учесть время сборки.
   В [S8-77](../audits/2026-12-19/serial-readiness/README.md) медиана подготовки
   16 планов снизилась с 16,09 до 4,55 с. Все 192 проверки выполняются заново.
   В [эксперименте с повторным использованием соединений](../audits/2026-12-19/assertion-costs/README.md)
   на 96 запросов через Vite открылись 80 соединений. Медиана выросла на
   5,25%. При прямом запросе каталогов ускорения также не обнаружили.
   В [S8-79](../audits/2026-12-19/menu-readiness/README.md) при подготовке
   23 планов HTTP занял 5668 мс, разбор планов — 9 мс. Сохраняем
   исходный адрес приложения и действующий транспорт.
2. **Пропуски дефектов.** Сохраняем контроли устаревших и одновременных
   результатов и потери записи. Переполнение на 1225 пикселей нарушило
   проверку ширины меню, три штатных размера прошли. Повторно появившееся
   блюдо вызвало ошибку проверки меню при правильном ответе каталога.
   В обратном контроле вторая вкладка перезаписала цену. Обе проверки
   экрана прошли, потерю изменения выявило только независимое чтение.
   Подмену картинки при сохранении размера выявила проверка пикселей.
3. **Диагностика и написание тестов.** [S8-75](../audits/2026-12-19/diagnostic-sources/README.md)
   показывает невидимые разделители и источник сравнения.
   [S8-78](../audits/2026-12-19/wait-outcomes/README.md) разделяет время
   вызовов движка по исходам. В меню медиана первой проверки текста составила
   550 мс, после отрисовки — 12 мс. В
   [S8-80](../audits/2026-12-19/assertion-costs/README.md) разница медиан
   адаптера и Actions составила 3,30–4,06 мс. Следующий замер разделит
   стоимость описания элемента и записи результатов. Сохраняем все привязки,
   контроль неоднозначности, проверку видимого текста и таймауты.

Roadmap строит Testence как **agent-native UI verification**: coding agent является
основным оператором, а детерминированное исполнение, проверяемые артефакты и политика
владельца остаются границей доверия. AI должен снижать стоимость написания и триажа,
не превращая каждое действие CI в медленный и недетерминированный вызов модели.

Ближайший порядок исполнения задают три launch-артефакта:
[Launch Thesis](launch-thesis.md) → [DemoSpec](demo-spec.md) →
[Launch Benchmark Protocol](benchmark/launch-protocol.md). До прохождения их gates
P0-функция получает приоритет только если замыкает Trustworthy Proof Loop, усиливает
correctness/security или делает публичное доказательство воспроизводимее.

## P0 — безопасная основа публичной альфы (2–4 недели)

Состояние на 28 сентября 2026: выпущено с `0.1.0a1` и последовавшим укреплением
([история изменений](CHANGELOG.md)), включая узкий MCP-сервер ([MCP](mcp.md)). Действующий план запуска —
[этап 4](../stages/04-public-launch/README.md).

### Безопасность доказательств

- Ввести единый pipeline редактирования URL, query values, cookies, authorization
  fields, form data, JSON bodies, console messages и экспортируемых артефактов.
- По умолчанию запрещать захват body с учётом content type и размера; полный захват
  должен включаться явно.
- Добавить canary-секреты и golden tests, доказывающие, что они не попадают в ledger,
  pack, HTML, Allure или CTRF.
- Сделать кешированные browser sessions opt-in, ограниченными permissions, истекающими
  и явно помеченными как чувствительные. Описать удаление и поведение в CI.
- Добавить `SECURITY.md` и threat model для evidence, CDP endpoints и сохранённых
  браузеров.

### Воспроизводимый релиз

- Сделать pytest, Ruff и mypy зелёными; закрепить явный набор lint rules.
- Добавить CI для Windows/Linux и поддерживаемых версий Python, smoke tests editable
  install и wheel.
- Добавить build metadata, URLs проекта, `py.typed`, changelog/release automation и
  проверку установки пакета в чистом окружении.
- Добавить `CONTRIBUTING.md`, code of conduct и публичную compatibility policy API/схем.
- Добавить `testence doctor` для проверки Python, browser/CDP, профиля, TLS и возможности
  записи артефактов.

### Минимальный агентный продукт

- **Реализовано:** версионированные схемы PlanSpec/verdict и claim ID, проходящие через
  pytest binding, ledger, failure pack и HTML report.
- Поставлять один переносимый пакет Agent Skills для plan, author, triage и repair;
  клиентские инструкции оставить тонкими адаптерами.
- **Реализовано локально:** conflict-safe `testence agent install/verify`, manifest файлов,
  инструкции проекта, синтетический seed-тест и отсутствие копирования секретов.
- **Реализовано локально:** структурированные CLI-операции проверки PlanSpec и verdict,
  ограниченный запуск, поиск pack и управляемое сохранение verdict. JSON-
  контракты станут основой MCP.
- Определить принадлежащую репозиторию permission policy для согласованных targets,
  seed mutations, доступа к evidence и предложений, меняющих исходники.
- Доказать полный golden path хотя бы в одном coding agent: запрос → reviewed plan →
  сгенерированный детерминированный тест → live proof → verdict с доказательствами.

### Честный benchmark

- Сделать синтетический SUT/corpus воспроизводимым в CI одной командой.
- Записывать browser, OS, hardware, revision корпуса, число повторов и confidence
  intervals.
- Публиковать false-green, false-red и right-reason рядом с latency; не переносить
  текущий пооперационный результат 200× на уровень suite.

**Gate для `0.1.0a1`:** очищенное дерево, redaction tests, зелёные quality gates,
чистая установка wheel, публичная benchmark-команда и один локальный end-to-end пример
под управлением агента. Агент может напрямую использовать CLI; MCP server для этого
gate не обязателен.

## P1 — переносимый и полный агентный цикл (4–8 недель)

### Работа с несколькими агентскими клиентами

- Проверить одинаковые переносимые skills в Codex/ChatGPT, Claude Code и OpenCode;
  публиковать тонкие setup adapters только там, где различаются правила обнаружения.
- Добавить необязательный MCP server над стабильными контрактами CLI/application.
  Инструменты должны быть узкими и ориентированными на задачи, а не раскрывать каждый
  внутренний helper.
- Завершить planner → plan review → controlled discovery → generator → live-проверка
  selectors/assertions → детерминированный тестовый код.
- Сохранить трассируемость от requirement и плана через сгенерированный тест до журнала.
- Позволить пользователю остановиться после любой фазы, проверить артефакты и продолжить
  совместимым агентом.

### Агентный триаж

- Группировать связанные падения, отделять продуктовые дефекты от environment/setup и
  показывать неопределённость вместе с `blocked_on`.
- Сохранять provider-neutral runner: model adapters принадлежат необязательному analysis
  package или agent tooling, но не execution core.

### Проверяемый healing

- Превратить fingerprints и оценку кандидатов в полный proposal UX: объяснение,
  confidence, evidence, diff исходников, целевой перезапуск и accept/reject.
- Отслеживать принятые и отклонённые предложения, измерять precision/recall на drift и
  defect controls.
- Никогда не переписывать тест скрыто во время CI.

**Gate для `0.2`:** один проект и те же артефакты проходят golden path через
Codex/ChatGPT, Claude Code и OpenCode, включая структурированный verdict падения и
проверяемый patch локатора.

## P2 — создать защитный ров в UI-тестировании (8–12 недель)

- First-class проекты Chromium, Firefox и WebKit, viewports и device profiles.
- Visual assertions/diffs и accessibility checks с интеграцией в evidence pack.
- Trace/timeline UI, связывающий намерение действия, разрешение локатора, DOM/ARIA,
  network, console, screenshot и API oracle.
- Надёжная работа с iframes, shadow DOM, popups, tabs, dialogs, uploads/downloads и
  websocket flows.
- Multi-user и multi-session сценарии с изолированными seed data.
- Расширения auth для storage state, OIDC/MFA hooks и email/SMS test adapters.
- История flakes, quarantine со сроком/владельцем, repeat policies и clustering падений.

**Gate для `0.3`:** публичный корпус покрывает эти UI-примитивы, а минимум два реальных
open-source приложения работают в cross-browser CI matrix.

## P3 — экосистема и масштабирование

- Стабильные plugin contracts для engines, auth, seed adapters, exporters, evidence
  filters и triage providers.
- Sharding, remote browser providers, Docker image и переиспользуемые CI workflows.
- Change-aware test selection и coverage mapping от поверхности продукта к specs/tests.
- Историческая аналитика flakes, семейств падений и качества evidence.
- Руководства миграции с Playwright/pytest и необязательные адаптеры Stagehand или
  Midscene для discovery; продвигаемым артефактом остаётся детерминированный код.
- Независимо воспроизводимые сравнения benchmark и не менее двух внешних design partners,
  использующих Testence на реальных приложениях.

**Gate для `1.0`:** стабильные public API и evidence schema, документированные
миграции, security review, cross-browser, внешние пользователи и отсутствие известных
критических пробелов корректности или приватности.

## Что пока не следует строить

- Собственное облако браузеров и устройств.
- Универсальную платформу API-тестирования: сначала API должен обслуживать UI-seeding
  и независимые oracles.
- Скрытый self-healing.
- Обязательный hosted dashboard или обязательного model provider.
- Действия на естественном языке в стандартном пути CI.
