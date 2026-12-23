"""T23: Validate docker-compose.yml configuration (wiring layer).

These tests parse docker-compose.yml without running Docker and verify:
- All 4 services are present (db, api, worker, frontend).
- Each container has a healthcheck.
- api and worker have extra_hosts for LM Studio access.
- .env.example documents POSTGRES_PASSWORD, AI keys, and schedule.
"""
import os
import re
from importlib.util import find_spec

import pytest
import yaml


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


# automatic-application T25: the submitter (ADR-0001) runs the same image as the backend, but it
# opens pages of other companies. Thus it gets no keys, no port and no root user.

DOCKERFILE_PATH = os.path.join(os.path.dirname(__file__), "..", "..", "Dockerfile.backend")
LINKEDIN_SESSION = "/app/backend/.linkedin_api"


def _services() -> dict:
    return yaml.safe_load(_load_compose())["services"]


def _dockerfile() -> str:
    with open(DOCKERFILE_PATH) as f:
        return f.read()


class TestSubmitter:
    def test_it_runs_the_worker_in_the_image_of_the_backend(self):
        services = _services()
        submitter, backend = services["submitter"], services["backend"]
        assert submitter["image"] == backend["image"]
        assert submitter["build"] == backend["build"]
        assert submitter["command"] == ["python", "-m", "backend.apply.worker"]
        assert find_spec("backend.apply.worker")

    def test_it_starts_again_after_a_lost_lock_and_has_one_replica(self):
        submitter = _services()["submitter"]
        assert submitter["restart"] == "unless-stopped"
        assert submitter.get("deploy", {}).get("replicas", 1) == 1 and "scale" not in submitter

    def test_it_waits_for_the_database_and_for_the_backend_that_changes_the_schema(self):
        assert _services()["submitter"]["depends_on"] == {
            "db": {"condition": "service_healthy"}, "backend": {"condition": "service_started"}}

    def test_it_gets_only_the_database_url(self):
        services = _services()
        submitter = services["submitter"]
        assert "env_file" not in submitter and "secrets" not in submitter
        assert submitter["environment"] == {
            "DATABASE_URL": services["backend"]["environment"]["DATABASE_URL"]}

    def test_it_has_no_port_and_no_way_to_the_runners(self):
        submitter = _services()["submitter"]
        assert "ports" not in submitter and "expose" not in submitter
        assert submitter.get("networks", ["default"]) == ["default"]

    def test_it_reads_only_the_code_and_not_the_linkedin_session(self):
        submitter = _services()["submitter"]
        assert submitter["volumes"] == ["./backend:/app/backend:ro"]
        assert submitter["tmpfs"] == [LINKEDIN_SESSION]

    def test_it_is_not_root_and_gets_no_more_rights(self):
        submitter = _services()["submitter"]
        assert submitter["user"] == "submitter"
        assert "useradd" in _dockerfile() and " submitter" in _dockerfile()
        assert submitter["cap_drop"] == ["ALL"]
        assert submitter["security_opt"] == ["no-new-privileges:true"]
        assert "privileged" not in submitter and "cap_add" not in submitter


def test_each_user_of_the_image_finds_chromium():
    """The variable comes before the installation, and the folder is not in /root."""
    text = _dockerfile()
    path = re.search(r"^ENV PLAYWRIGHT_BROWSERS_PATH=(\S+)$", text, re.M)
    assert path and not path[1].startswith("/root")
    assert path.start() < text.index("RUN playwright install chromium")


def test_the_backend_stays_the_default_command_of_the_image():
    text = _dockerfile()
    assert not re.search(r"^USER ", text, re.M), "the backend writes to volumes in /root"
    assert "backend.main:app" in text.splitlines()[-1]
