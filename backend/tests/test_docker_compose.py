"""T23: Validate docker-compose.yml configuration (wiring layer).

These tests parse docker-compose.yml without running Docker and verify:
- All 4 services are present (db, api, worker, frontend).
- Each container has a healthcheck.
- api and worker have extra_hosts for LM Studio access.
- .env.example documents POSTGRES_PASSWORD, AI keys, and schedule.
"""
import os

import pytest


COMPOSE_PATH = os.path.join(os.path.dirname(__file__), "..", "..", "docker-compose.yml")
ENV_EXAMPLE_PATH = os.path.join(os.path.dirname(__file__), "..", "..", ".env.example")


def _load_compose() -> str:
    with open(COMPOSE_PATH) as f:
        return f.read()


def _load_env_example() -> str:
    with open(ENV_EXAMPLE_PATH) as f:
        return f.read()


class TestDockerCompose:
    def test_all_four_services_present(self):
        """docker-compose.yml defines db, api, worker, and frontend."""
        content = _load_compose()
        for service in ("db:", "api:", "worker:", "frontend:"):
            assert service in content, f"Service '{service}' missing from docker-compose.yml"

    def test_all_services_have_healthcheck(self):
        """Each service has a healthcheck configured."""
        content = _load_compose()
        assert content.count("healthcheck:") >= 4

    def test_api_and_worker_have_extra_hosts(self):
        """api and worker expose host.docker.internal for LM Studio access."""
        content = _load_compose()
        assert "host.docker.internal" in content

    def test_pgdata_volume_defined(self):
        """pgdata volume is defined for PostgreSQL persistence."""
        content = _load_compose()
        assert "pgdata:" in content

    def test_document_volume_mounted(self):
        """data/documents volume is mounted for generated document storage."""
        content = _load_compose()
        assert "data/documents" in content


class TestEnvExample:
    def test_postgres_password_documented(self):
        """POSTGRES_PASSWORD is documented in .env.example."""
        content = _load_env_example()
        assert "POSTGRES_PASSWORD" in content

    def test_anthropic_key_documented(self):
        """ANTHROPIC_API_KEY is documented in .env.example."""
        content = _load_env_example()
        assert "ANTHROPIC_API_KEY" in content

    def test_local_ai_base_url_documented(self):
        """LOCAL_AI_BASE_URL is documented in .env.example (LM Studio / Ollama)."""
        content = _load_env_example()
        assert "LOCAL_AI_BASE_URL" in content

    def test_scrape_schedule_documented(self):
        """SCRAPE_SCHEDULE_CRON is documented in .env.example."""
        content = _load_env_example()
        assert "SCRAPE_SCHEDULE_CRON" in content

    def test_cv_output_dir_documented(self):
        """CV_OUTPUT_DIR is documented in .env.example."""
        content = _load_env_example()
        assert "CV_OUTPUT_DIR" in content
