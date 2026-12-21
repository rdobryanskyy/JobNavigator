---
status: Accepted
owner: "Tech Lead (Rostyslav Dobryanskyy)"
reviewers: []
updated_at: "2026-12-21"
feature_size: "S"
ticket: ""
---

# 0001 — Use deep-translator with Google Translate as free translation backend

- **Status:** Accepted
- **Date:** 2026-12-21
- **Deciders:** Tech Lead (Rostyslav Dobryanskyy)

## Context

JobNavigator збирає вакансії з 28 німецьких job boards. Більшість описів — німецькою. Job Seeker потребує вбудованого перекладу на бажану мову. Spec §3 вимагає безкоштовний сервіс без API-ключа і без оплати. Spec §6 NFR встановлює p95 ≤ 3000 ms і success rate ≥ 80 %.

## Decision drivers

- Безкоштовний сервіс без API-ключа (spec §3 non-goal: "Не використовуємо платний API перекладу")
- p95 ≤ 3000 ms (spec §6 NFR)
- ≥ 80 % success rate (spec §6 NFR, hard SLO floor)
- Підтримка ≥ 10 мов (spec AC-07)
- Мінімальна інфраструктурна складність (S feature, 1 розробник)

## Considered options

1. **deep-translator + Google Translate** — Python-бібліотека, що обгортає безкоштовний Google Translate API. 100+ мов, без API-ключа, p95 ~500–1500 ms. Unofficial wrapper — Google може обмежити доступ.
2. **Argos Translate (offline)** — Open-source Neural MT на базі OpenNMT. Локальний запуск, без зовнішніх залежностей. ~500 MB на мовну пару, нижча якість перекладу, p95 ~2–5 s на CPU.
3. **LibreTranslate (self-hosted)** — Self-hosted API через Docker-контейнер. Argos-моделі під капотом. Додатковий контейнер ~2 GB RAM, потребує налаштування docker-compose.

## Decision outcome

**Chosen:** Option 1 — deep-translator + Google Translate. Найпростіший варіант, що задовольняє всі вимоги spec: безкоштовний, без API-ключа, 100+ мов, p95 у межах NFR. Не потребує додаткової інфраструктури (на відміну від LibreTranslate) і не займає дисковий простір моделями (на відміну від Argos).

## Consequences

**Positive**
- Безкоштовний переклад 100+ мов без API-ключа — задовольняє spec §3
- p95 ~500–1500 ms — з запасом у межах NFR ≤ 3000 ms
- Один pip-пакет, жодних додаткових контейнерів або моделей
- Висока якість перекладу (Google Neural MT)

**Negative**
- Unofficial wrapper — Google може змінити API або обмежити доступ
- Ризик throttling при інтенсивному використанні
- Залежність від зовнішнього сервісу (не працює offline)

**Neutral**
- Якщо Google блокує, перехід на Argos Translate або LibreTranslate можливий без зміни API-контракту (потрібна заміна тільки в `translator.py`)

## Links

- Spec: [[../spec.md]]
- SAD: [[../sad.md]] §4
