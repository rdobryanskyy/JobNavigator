# CONTEXT — job-navigator

## Glossary

### Roles

| Role | Definition |
|---|---|
| Job Seeker | Єдиний користувач системи. IT-фахівець рівня Technical Lead / Solution Architect, який шукає роботу в Німеччині. |

### Domain terms

| Term | Definition |
|---|---|
| Job Source | Зовнішня платформа з вакансіями (job board або агрегатор). Приклади: Arbeitsagentur, Indeed, StepStone. |
| Job Source Adapter | Модуль коду, який збирає або запитує вакансії з одного Job Source. Кожен адаптер має єдиний контракт. |
| Source Registry | Сховище конфігурації всіх Job Source: URL, тип адаптера, розклад, статус. |
| Job | Нормалізована вакансія з будь-якого джерела. Має єдину структуру незалежно від джерела. |
| Search Profile | Структурований набір фільтрів пошуку: назви посад, навички, географія, зарплата, мова, рівень. |
| Master CV | Канонічний резюме-документ, який підтримує тільки Job Seeker. AI ніколи не редагує Master CV. |
| Tailored CV | Копія Master CV, адаптована AI для конкретної вакансії. Зберігає джерело кожного факту. |
| Cover Letter | Супровідний лист (Anschreiben), згенерований AI для конкретної вакансії. |
| Application | Пакет документів (Tailored CV + Cover Letter + відповіді на питання), підготовлений для однієї вакансії. |
| Approval | Людська перевірка Application перед подачею. Автоматичне відправлення вимкнене. **Замінено 2026-12-23 для Employer Form:** визначення дає [CONTEXT automatic-application](../automatic-application/CONTEXT.md). |
| Content Hash | SHA-хеш тексту вакансії для визначення дублікатів та відстеження змін. |
| AI Provider | Сервіс для обробки тексту: хмарний (Claude, ChatGPT, Gemini) або локальний (LM Studio, Ollama). |
| Browser Autofill | Chrome-розширення, яке заповнює форми на зовнішніх job-board сайтах даними зі схваленої Application. Не є частиною MVP. |
