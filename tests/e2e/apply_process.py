"""The two processes of the temporary stack for case_apply.py: `backend` and `submitter`.

  python tests/e2e/apply_process.py backend <port> <dist folder> <run folder>
  python tests/e2e/apply_process.py submitter <run folder>

Real parts: the routes, the preparation, PostgreSQL, the worker with its lock, Chromium, the
Greenhouse fill and submit actions. Test parts: the network guard, the local form as a confirmed
system, the structure of this form and the clock of the worker. The production list of confirmed
systems does not change.
"""
import asyncio
import os
import socket
import sys
import threading
import time
from datetime import timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LOCAL = "http://127.0.0.1:"
_PREPARATIONS_SECONDS = 1   # the scheduler of the app does it each minute
_LOCAL_NAMES = ("127.0.0.1", "localhost", None, "")
# as in backend/tests/fixtures/apply_forms/greenhouse/form.html
CONSENTS = [
    {"consent_id": "gdpr_processing_consent_given", "required": True,
     "text": "Process my data for this application."},
    {"consent_id": "gdpr_retention_consent_given", "required": False,
     "text": "Keep my data for future jobs."}]
_CHROMIUM_LOCAL_ONLY = "--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE 127.0.0.1"


def isolate() -> None:
    """Call it before the first import of `backend`. backend.config loads the `.env` of a parent
    folder, and that file has the real secrets of the user."""
    import dotenv
    dotenv.load_dotenv = lambda *args, **kwargs: False
    sys.path.insert(0, str(ROOT))


def _refuse_other_hosts(folder: Path) -> None:
    """No request leaves the computer. The file `refused` names the hosts that code asked for."""
    real = socket.getaddrinfo

    def resolve(host, *args, **kwargs):
        name = host.decode() if isinstance(host, bytes) else host
        if name in _LOCAL_NAMES:
            return real(host, *args, **kwargs)
        with open(folder / "refused", "a", encoding="utf-8") as file:
            file.write(f"{name}\n")
        raise socket.gaierror(socket.EAI_NONAME, "the test permits 127.0.0.1 only")

    socket.getaddrinfo = resolve


def _local_chromium() -> None:
    from playwright.async_api import BrowserType
    real = BrowserType.launch

    async def launch(self, **options):
        options["args"] = [*(options.get("args") or []), _CHROMIUM_LOCAL_ONLY]
        return await real(self, **options)

    BrowserType.launch = launch


def _end_with_the_parent() -> None:
    parent = os.getppid()

    def watch():
        while os.getppid() == parent:
            time.sleep(0.5)
        os._exit(3)

    threading.Thread(target=watch, daemon=True).start()


def _permit_local_pages() -> None:
    """The local form is a public page for this test. All other links keep the real check."""
    import httpx

    from backend.scraper._shared import still_open

    real = still_open._fetch

    async def fetch(url, *args, **kwargs):
        if not url.startswith(LOCAL):
            return await real(url, *args, **kwargs)
        async with httpx.AsyncClient(follow_redirects=True, trust_env=False) as client:
            reply = await client.get(url)
        return reply.status_code, str(reply.url), reply.text

    still_open._fetch = fetch


# ── backend ──────────────────────────────────────────────────────────────────

async def _continue_preparations() -> None:
    """The scheduler is off, thus no other job runs. This one job is necessary for AC-01."""
    from backend.scheduler import run_apply_preparations
    while True:
        await asyncio.sleep(_PREPARATIONS_SECONDS)
        await run_apply_preparations()


def _with_dashboard(app, dist: Path):
    """The API and the built dashboard on one address, as Caddy gives them."""
    tasks = []

    from starlette.responses import FileResponse

    async def serve(scope, receive, send):
        path = scope.get("path", "")
        if scope["type"] == "lifespan":
            tasks.append(asyncio.create_task(_continue_preparations()))
        if scope["type"] != "http" or path.startswith(("/api/", "/health")):
            return await app(scope, receive, send)
        file = (dist / path.lstrip("/")).resolve()
        found = file.is_file() and file.is_relative_to(dist)
        await FileResponse(file if found else dist / "index.html")(scope, receive, send)

    return serve


def _backend(port: str, dist: str) -> None:
    import uvicorn

    from backend.apply import preparation, sources
    from backend.main import app

    _permit_local_pages()
    system_of, checked_target = preparation._system_of, sources._checked_target

    async def target(url):
        return None if url.startswith(LOCAL) else await checked_target(url)

    preparation.CONFIRMED_SYSTEMS = frozenset({"greenhouse"})
    preparation._system_of = lambda url: "greenhouse" if url.startswith(LOCAL) else system_of(url)
    sources._checked_target = target
    uvicorn.run(_with_dashboard(app, Path(dist).resolve()), host="127.0.0.1", port=int(port),
                log_level="warning", loop="asyncio")   # uvloop has its own resolver: no guard


# ── submitter ────────────────────────────────────────────────────────────────

def _submitter(folder: Path) -> None:
    from backend.apply import submit_run, vacancy, worker
    from backend.apply.adapters.greenhouse import GreenhouseAdapter
    from backend.models import db as models
    from backend.scraper._shared.url_safety import UnsafeURLError
    from backend.tests.apply_submit_harness import _structure

    _permit_local_pages()

    class LocalForm(GreenhouseAdapter):
        async def _read_form(self, url):   # the real one asks the job API of Greenhouse
            return {**_structure(), "consents": CONSENTS}

    async def local_only(url):
        if not url.startswith(LOCAL):
            raise UnsafeURLError("the test permits the local form server only")

    def clock():   # the case moves it past the pause of 2 minutes
        return models.utcnow() + timedelta(seconds=float((folder / "clock").read_text()))

    submit_run.assert_public_http_url_async = worker.assert_public_http_url_async = local_only
    runner = worker.Worker(
        worker.AdvisoryLock(models.engine), clock=clock, read_vacancy=vacancy.read_vacancy,
        get_adapter=lambda ats: LocalForm(confirmed=frozenset({"greenhouse"})))
    sys.exit(0 if asyncio.run(worker.serve(runner)) else 1)


def main(role: str, *args: str) -> None:
    folder = Path(args[-1])
    isolate()
    _end_with_the_parent()
    _refuse_other_hosts(folder)
    _local_chromium()
    if role == "backend":
        _backend(*args[:-1])
    else:
        _submitter(folder)


if __name__ == "__main__":
    main(*sys.argv[1:])
