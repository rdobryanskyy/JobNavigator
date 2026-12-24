---
status: Living
updated_at: "2026-12-23"
---

# Domain Context — automatic-application

## Glossary

- Application — пакет для однієї вакансії: Tailored CV, Cover Letter, відповіді на питання форми та згоди. NOT Submission (Submission — це одна спроба передати Application роботодавцю).
- Approval — рішення Job Seeker відправити точно той вміст Application, який він бачить. Після Approval систему можна зупинити, але новий вміст потребує нового Approval. NOT Approval у job-navigator (там система після схвалення нічого не відправляла).
- Blocklist — список компаній, яким система ніколи не відправляє Application. Містить поточного роботодавця, пов'язані з ним компанії та всіх, кого додав Job Seeker. NOT Signal (Signal тільки знижує оцінку).
- Employer Form — форма подачі заявки на сайті роботодавця або кадрової агенції чи в їхній системі добору персоналу. NOT форма job board (LinkedIn, Indeed, StepStone).
- Handoff — передача Application людині, коли система не може або не має права завершити її сама. Містить причину та готові документи. NOT помилка: Handoff — очікуваний результат.
- Job Seeker — людина, яка шукає роботу та від імені якої йде Application. Одна інсталяція може мати кілька акаунтів, кожен зі своїм Job Seeker.
- Send Limits — межі Unattended Mode: мінімальна оцінка вакансії та денний ліміт відправлень.
- Sensitive Answer — відповідь про дозвіл на роботу, зарплату, строк попередження про звільнення, дату початку або рівень мови. Помилка в ній має юридичні або фінансові наслідки. NOT Open Answer.
- Open Answer — відповідь на відкрите питання форми, наприклад про мотивацію. Не містить нових фактів про Job Seeker і діє тільки в одній Application, доки Job Seeker не збереже її як Verified Answer. NOT Sensitive Answer.
- Submission — одна спроба передати Application через Employer Form. Має результат: підтверджено, не підтверджено або не вдалося. NOT Application.
- Trial Run — серія Submission після Approval, яка доводить якість результату перед Unattended Mode. NOT тестова відправка: у Trial Run заявки справжні.
- Unattended Mode — режим, у якому система відправляє Application без окремого Approval, але тільки в межах Send Limits. За замовчуванням вимкнений.
- Verified Answer — відповідь або факт, які Job Seeker сам ввів чи окремо підтвердив і які система може використати знову. NOT чернетка моделі та NOT Open Answer, схвалена разом з Application (Approval не зберігає її для інших заявок).

## Invariants

- Система ніколи не відправляє Application компанії з Blocklist.
- Sensitive Answer завжди походить із Verified Answer і ніколи не є здогадкою моделі.
- Система ніколи не повторює Submission, результат якої не підтверджено.
- Кожен факт про Job Seeker в Application завжди має джерело в Master CV або у Verified Answer.

## Out of scope

- Подача через LinkedIn, Indeed та StepStone · їхні правила обмежують автоматизацію, а ризик несе особистий акаунт Job Seeker.
