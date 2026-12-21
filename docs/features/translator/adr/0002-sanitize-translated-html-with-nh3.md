---
status: Accepted
owner: "Tech Lead (Rostyslav Dobryanskyy)"
reviewers: []
updated_at: "2026-12-21"
feature_size: "S"
ticket: ""
---

# 0002 — Sanitize translated HTML with nh3 before returning to frontend

- **Status:** Accepted
- **Date:** 2026-12-21
- **Deciders:** Tech Lead (Rostyslav Dobryanskyy)

## Context

Описи вакансій містять HTML (форматування, списки, посилання). Spec §6.1 вимагає: "the system sends the description as-is (HTML tags included) to the translation service. The returned HTML is sanitized before the frontend renders it." Spec §6 NFR вимагає 0 XSS-вразливостей у перекладеному HTML. Google Translate може повернути HTML з вбудованими тегами, яких не було в оригіналі.

## Decision drivers

- 0 XSS-вразливостей у перекладеному HTML (spec §6 NFR)
- Збереження HTML-форматування (списки, bold, посилання) у перекладеному тексті
- Spec §6.1: "HTML sanitization of the response before the frontend renders it"
- Мінімальна latency overhead (не збільшувати p95 вище 3000 ms)

## Considered options

1. **nh3 (ammonia binding)** — Rust-бібліотека ammonia з Python-binding. Швидкий whitelist-based sanitizer. Видаляє `<script>`, `<iframe>`, event handlers. Зберігає форматування (`<p>`, `<ul>`, `<a>`, `<strong>`). ~0.1 ms на документ.
2. **bleach** — Python HTML sanitizer на базі html5lib. Whitelist-based. Deprecated з 2023 року, але ще працює. Повільніший за nh3 (~10x).
3. **Strip all HTML before translation** — Видалити весь HTML перед надсиланням до Google Translate. Повернути plain text. 0 XSS за визначенням, але втрачається все форматування.

## Decision outcome

**Chosen:** Option 1 — nh3. Задовольняє вимогу 0 XSS з мінімальною latency (~0.1 ms). Зберігає HTML-форматування, що важливо для читабельності перекладених описів. nh3 — активно підтримуваний проєкт (на відміну від deprecated bleach). Strip-all підхід (option 3) занадто обмежувальний — втрата форматування погіршує UX.

## Consequences

**Positive**
- 0 XSS-вразливостей — whitelist дозволяє тільки безпечні теги
- Збереження форматування (`<p>`, `<ul>`, `<li>`, `<a>`, `<strong>`, `<em>`)
- Мінімальна latency overhead (~0.1 ms)
- Активно підтримуваний проєкт (Rust-бібліотека ammonia)

**Negative**
- Нова залежність (nh3 pip-пакет)
- Whitelist може видалити легітимні нестандартні теги з описів вакансій

**Neutral**
- Якщо nh3 перестане підтримуватися, перехід на інший sanitizer простий (одна точка виклику в `translator.py`)

## Links

- Spec: [[../spec.md]]
- SAD: [[../sad.md]] §8
