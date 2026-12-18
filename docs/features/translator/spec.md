---
status: Draft
owner: "Job Seeker (Rostyslav Dobryanskyy)"
reviewers: ["Tech Lead"]
updated_at: "2026-12-18"
clarify_pass: true
feature_size: "S"
---

# Spec — translator

> **Glossary:** [CONTEXT](./CONTEXT.md)
> **Reference module / docs / channels used:** None — only the interview + competitive research + failure-mode analysis.

## 1. Context

Job Seeker переглядає вакансії у фіді JobNavigator. Платформа збирає вакансії з 28 німецьких job boards, і більшість описів написані німецькою. Job Seeker, який не володіє німецькою на достатньому рівні, мусить копіювати текст у зовнішній перекладач. Це створює зайве тертя і уповільнює перегляд вакансій.

Проблема актуальна: у фіді може бути 400+ вакансій, і більшість з них — німецькою. Без вбудованого перекладу Job Seeker або пропускає вакансії, або витрачає час на копіювання-вставку.

Обраний підхід: кнопка "Translate" на кожному описі вакансії. Job Seeker натискає кнопку, обирає цільову мову з випадаючого списку, і система замінює оригінальний опис перекладеним текстом. Перемикач "Show original" повертає оригінал. Переклад виконується через безкоштовний сервіс (без API-ключа, без оплати). При throttling Job Seeker бачить повідомлення про помилку. Конкурентний аналіз показує, що жодна існуюча платформа не дає вбудований безкоштовний переклад з вибором мови всередині стороннього фіда вакансій.

## 2. Goals

- Дати Job Seeker змогу читати описи вакансій на бажаній мові, не залишаючи додаток.
- Прибрати тертя копіювання-вставки при перегляді вакансій іноземною мовою.

## 3. Non-goals

- Не використовуємо платний API перекладу. Тільки безкоштовний сервіс без API-ключа.
- Не перекладаємо весь лістинг (заголовок, назва компанії, локація). Тільки тіло опису.
- Не зберігаємо мовні налаштування або історію перекладів. Кожен переклад — разова дія.
- Не виконуємо автоматичний переклад без дії Job Seeker. Переклад запускається тільки після натискання кнопки.
- Не визначаємо мову оригіналу. Текст надсилається до сервісу перекладу без аналізу мови джерела.
- Не обмежуємо кількість запитів на переклад для автентифікованого Job Seeker. Зовнішній трафік без автентифікації блокується існуючим middleware.

## 4. User stories

### US-01: Перекласти опис вакансії

**As a** Job Seeker
**I want** натиснути кнопку "Translate" на описі вакансії і побачити переклад на обрану мову
**So that** я міг зрозуміти зміст вакансії, яка написана мовою, якою я не володію

### US-02: Обрати цільову мову

**As a** Job Seeker
**I want** обрати цільову мову з випадаючого списку перед перекладом
**So that** я отримав переклад саме на ту мову, яка мені потрібна

### US-03: Повернутися до оригіналу

**As a** Job Seeker
**I want** натиснути "Show original" і побачити оригінальний текст опису
**So that** я міг звірити переклад з оригіналом

### US-04: Побачити зрозумілу помилку

**As a** Job Seeker
**I want** побачити зрозуміле повідомлення, коли переклад не вдався
**So that** я розумів, що це тимчасова проблема, і я можу спробувати пізніше

### US-05: Перекласти на іншу мову

**As a** Job Seeker
**I want** перекласти той самий опис на іншу мову
**So that** я міг порівняти переклади або прочитати опис зручнішою мовою

## 5. Acceptance criteria

### AC-01 (US-01) — happy path

**Given** Job Seeker переглядає вакансію з описом
**When** Job Seeker натискає "Translate" і обирає цільову мову
**Then** система показує індикатор завантаження на кнопці, блокує повторне натискання, і після отримання відповіді замінює оригінальний опис перекладеним текстом і показує мітку обраної мови

### AC-02 (US-03) — happy path

**Given** Job Seeker переглядає перекладений опис вакансії
**When** Job Seeker натискає "Show original"
**Then** система повертає оригінальний текст опису на місце перекладу

### AC-03 (US-04) — error

**Given** Job Seeker натиснув "Translate" і обрав мову
**When** сервіс перекладу недоступний або обмежив кількість запитів
**Then** система показує Job Seeker повідомлення: "Переклад тимчасово недоступний, спробуйте пізніше"

### AC-04 (US-01) — authorization

**Given** запит на переклад надходить без автентифікації
**When** хтось намагається отримати переклад
**Then** система відхиляє запит і не виконує переклад

### AC-05 (US-01) — domain invariant

**Given** Job Seeker переглядає вакансію, де опис відсутній або порожній
**When** Job Seeker намагається перекласти цю вакансію
**Then** система вимикає кнопку "Translate" і показує підказку "Немає тексту для перекладу"

### AC-06 (US-01) — cross-context

**Given** Job Seeker переглядає вакансію, опис якої ще не завантажено повністю (скрапер ще працює)
**When** Job Seeker намагається перекласти цю вакансію
**Then** система повідомляє Job Seeker, що опис ще завантажується, і пропонує повторити пізніше

### AC-07 (US-02) — happy path

**Given** Job Seeker натиснув "Translate"
**When** відкривається випадаючий список мов
**Then** список містить щонайменше 10 поширених мов (English, German, Ukrainian, Spanish, French, Polish, Turkish, Arabic, Chinese, Portuguese) і Job Seeker може обрати одну

### AC-08 (US-05) — happy path

**Given** Job Seeker переглядає опис, який вже перекладений на одну мову
**When** Job Seeker натискає "Translate" знову і обирає іншу мову
**Then** система перекладає оригінальний опис (не поточний переклад) на обрану мову і замінює поточний текст

## 6. Non-functional requirements

| Aspect | Target | Measurement |
|---|---|---|
| Latency p95 (translation request) | ≤ 3000 ms | Backend logs on the translate route |
| Input size limit | ≤ 5000 characters per request | Backend validation before the call to the external service |
| Availability (success rate) | ≥ 80% of translation requests succeed (hard SLO floor; §7 KPI target 90% — aspirational) | Error rate on the translate route, measured over 14-day windows |
| Security — XSS | 0 XSS vectors from translated HTML | HTML sanitization of the response before the frontend renders it |

## 6.1 Security / privacy

- **Translation input format:** the system sends the description as-is (HTML tags included) to the translation service. The returned HTML is sanitized before the frontend renders it (see NFR "XSS" row).
- **Data classification:** public — job descriptions are scraped from public job boards.
- **Personal data touched:** none — no user data in translation requests, only public job description text.
- **AuthZ/AuthN impact:** the translation capability uses the same authentication as the existing API. No new permission boundary.
- **Abuse cases:**
  - Rate-abuse: an external actor sends many translation requests to consume the free service quota → the existing API authentication blocks unauthenticated callers.
  - XSS via translated HTML: the translation service returns HTML that contains injected script tags → the system sanitizes all translated HTML before the frontend renders it.
  - Proxy abuse: an external actor uses the translation endpoint as a free translation proxy → authentication blocks external callers.
- **Security review:** N/A — no new PII, no new authorization boundary, no regulated data.

## 7. Metrics / KPIs

- **Translation button click rate** — baseline: 0, target: ≥30% of job views include a translate click within 14 days.
- **Successful translation rate** — baseline: 0, target: ≥90% of translation attempts succeed within 14 days.
- **Show-original toggle rate** — baseline: 0, target: ≥20% of translated descriptions get a "Show original" click within 14 days.

## 8. Open questions

- [ ] Яку конкретну бібліотеку або сервіс перекладу використовувати на бекенді? Default: вирішити на етапі design. — owner: Tech Lead, due: before sdd:design
- [ ] Чи потрібно кешувати переклади для зменшення навантаження на зовнішній сервіс? Default: ні, MVP без кешування. — owner: Tech Lead, due: before sdd:design
