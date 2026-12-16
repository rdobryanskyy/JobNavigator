# T23 — Docker Compose wiring: all containers, env vars, health checks, and volume mounts

**Layer:** `wiring`
**Owner:** Rostyslav Dobryanskyy
**Estimate:** M (4-8 hours)
**Deps:** T18, T22
**ACs:** none (operational foundation; no spec AC is directly satisfied here)

## Goal

Finalize the Docker Compose configuration so the full system starts with one command (`docker compose up --build`) and is ready to use. This task combines the skeleton from T1 with the final container configurations required by the completed backend (T18) and frontend (T19-T21). All environment variables, health checks, volume mounts, and the LM Studio host bridge are correctly configured.

## Implementation notes

**Four containers:**

| Service | Base image | Port | Description |
|---|---|---|---|
| `postgres` | `postgres:16` | 5432 (internal) | PostgreSQL 16 database |
| `api` | `backend/Dockerfile` | 8000 | FastAPI REST API |
| `worker` | `backend/Dockerfile` | — | APScheduler background worker; no exposed port |
| `frontend` | `frontend/Dockerfile` | 3000 | React SPA served by nginx |

**Health checks:**
- `postgres`: `pg_isready -U $POSTGRES_USER -d $POSTGRES_DB` every 10 s; 5 retries.
- `api`: `GET /health` → HTTP 200 every 15 s; depends on `postgres` healthy.
- `worker`: no HTTP health check — log-based; depends on `postgres` healthy.
- `frontend`: nginx default healthcheck every 30 s.

**Volume mounts:**
- `postgres_data:/var/lib/postgresql/data` — persistent database storage.
- `./backend:/app/backend` — source mount for development hot-reload (not used in production profile).
- `./master_cv_uploads:/app/uploads` — persistent file storage for uploaded Master CVs.

**Environment variables** (documented in `.env.example`):
- `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `DATABASE_URL`
- `CLAUDE_API_KEY`, `OPENAI_API_KEY` (at least one required for cloud scoring)
- `LOCAL_AI_URL` — defaults to `http://host.docker.internal:1234` (LM Studio)
- `LOCAL_AI_MODEL` — model name for LM Studio / Ollama
- `CLOUD_AI_PROVIDER` — `claude` / `openai` / `gemini` (default: `claude`)

**LM Studio bridge:** the worker and api containers reach LM Studio on the host via `host.docker.internal:1234`. Add `extra_hosts: ["host.docker.internal:host-gateway"]` to the api and worker services for Linux compatibility.

**Makefile targets:**
- `make up` → `docker compose up --build -d`
- `make down` → `docker compose down`
- `make migrate` → `docker compose exec api alembic upgrade head`
- `make test` → `docker compose exec api pytest -x`
- `make logs` → `docker compose logs -f`

## DoD

- `docker compose up --build` starts all four containers; all health checks pass within 60 seconds.
- `make migrate` applies all 8 Alembic migrations without error on a fresh database.
- `docker compose down` removes all containers and no data is left in Docker volumes unless `--volumes` is specified.
- `.env.example` documents every required environment variable with a description and example value.
- LM Studio on the host machine is reachable from inside the api and worker containers at `http://host.docker.internal:1234` (tested with `curl` from inside the container).
- The `master_cv_uploads` volume persists uploaded CV files across container restarts.
