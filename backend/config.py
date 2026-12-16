"""Load environment variables for the API and worker."""
import os

from dotenv import load_dotenv

load_dotenv()

DATABASE_URL: str = os.environ.get(
    "DATABASE_URL",
    "postgresql://jobnavigator:password@db:5432/jobnavigator",
)

# Cloud AI providers — optional; set at least one for scoring.
ANTHROPIC_API_KEY: str = os.environ.get("ANTHROPIC_API_KEY", "")
OPENAI_API_KEY: str = os.environ.get("OPENAI_API_KEY", "")
GOOGLE_AI_API_KEY: str = os.environ.get("GOOGLE_AI_API_KEY", "")

# Local AI provider (LM Studio or Ollama on the host).
# Inside Docker, host.docker.internal resolves to the host machine.
LOCAL_AI_BASE_URL: str = os.environ.get(
    "LOCAL_AI_BASE_URL", "http://host.docker.internal:1234/v1"
)
LOCAL_AI_MODEL: str = os.environ.get("LOCAL_AI_MODEL", "")

# Cloud scoring model.
CLOUD_AI_MODEL: str = os.environ.get("CLOUD_AI_MODEL", "claude-sonnet-4-6")

# Worker schedule (cron expression).
SCRAPE_SCHEDULE_CRON: str = os.environ.get("SCRAPE_SCHEDULE_CRON", "0 */6 * * *")

# Document generation.
CV_OUTPUT_DIR: str = os.environ.get("CV_OUTPUT_DIR", "/app/data/documents")
