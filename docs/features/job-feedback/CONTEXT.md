# CONTEXT — job-feedback

## Glossary

### Domain terms

| Term | Definition |
|---|---|
| Job Feedback | Вільний текст, який Job Seeker пише на конкретну вакансію. Пояснює, чому вакансія не підходить. |
| Signal | Структурована перевага або хард-блокер, який LLM витягує з Job Feedback. Має категорію та значення. Зберігається у Signal Store. |
| Signal Store | Колекція всіх Signal для одного акаунту. Система використовує Signal Store під час скорингу для штрафу вакансій, які мають хард-блокери. |
| Signal Category | Тип сигналу: language_gap, domain_mismatch, seniority_mismatch, location_mismatch, certification_missing, other. |
| Batch Re-score | Періодичний процес, який арифметично перераховує оцінки всіх вакансій зі статусами new/saved з урахуванням накопичених Signal. Бере збережений LLM-бал і віднімає штрафи. Не виконує новий виклик LLM. |
| Active Signal | Signal з прапорцем enabled = true. Скорер використовує тільки активні Signal. Користувач може перемикати Signal між активним та неактивним на екрані "My Signals". |
