---
id: T25
title: "Додати контейнер submitter"
layer: "wiring"
deps: ["T22"]
acs: ["AC-15", "AC-30"]
files_hint: ["docker-compose.yml", "Dockerfile.backend", "backend/tests/test_docker_compose.py"]
owner: "Rostyslav Dobryanskyy (Tech Lead)"
estimate: "S"
status: "done"
---

# T25 — Додати контейнер submitter

## Why

Джерела: [ADR-0001](../adr/0001-run-submissions-in-separate-worker-container.md); [sad.md](../sad.md) §7 Deployment view.
Критерії: [AC-15, AC-30](../spec.md#5-acceptance-criteria).

## What

- Сервіс `submitter`: образ backend, команда `python -m backend.apply.worker`, одна репліка, без портів.
- Тільки `DATABASE_URL`; без `env_file`.
- Chromium у спільному каталозі образу; процес не від `root`.

Файли:

- `docker-compose.yml`
- `Dockerfile.backend`
- `backend/tests/test_docker_compose.py`

## Definition of Done

- [ ] Тест compose-файлу проходить.
- [ ] Ручна перевірка: `docker compose build backend && docker compose up -d submitter`, потім `last_seen_at` свіжий.
- [ ] Скрапери backend і далі знаходять Chromium.
- [ ] Lint і наявні тести цього шару проходять.

## Notes

- Готовий образ `ghcr.io/vesaias/...` не містить цих змін: потрібна локальна збірка.
- Змінювати `Dockerfile.backend` обережно: той самий образ використовує backend.
