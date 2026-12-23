"""A temporary JobNavigator for case_apply.py. It never touches the running app.

It starts a new PostgreSQL container, a backend with the built dashboard, one `submitter`, local
Employer Forms and a local AI Provider (Ollama protocol, fixed replies). All addresses are
127.0.0.1 with a free port. The end of the `with` block removes everything.
"""
import contextlib
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import apply_process

ROOT = apply_process.ROOT
PROCESS = Path(apply_process.__file__)
_KEPT_ENV = ("PATH", "HOME", "TMPDIR", "LANG", "PLAYWRIGHT_BROWSERS_PATH")   # no secret
_START_SECONDS = 90


def wait_for(check, what, seconds=60, step=0.25):
    """The first true value of `check()`."""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        found = check()
        if found:
            return found
        time.sleep(step)
    raise AssertionError(f"{what}: not after {seconds} s")


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


# ── the local AI Provider ────────────────────────────────────────────────────

class LocalAI:
    """The two calls of Ollama that the backend uses. `prompts` has each text it received."""

    def __init__(self):
        self.reply, self.prompts = {}, []   # `reply`: the JSON that the model writes
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["content-length"])))
                answer = {}
                if self.path == "/api/generate":
                    outer.prompts.append(body["prompt"])
                    answer = {"response": json.dumps(outer.reply), "done": True,
                              "prompt_eval_count": 1, "eval_count": 1}
                data = json.dumps(answer).encode()
                self.send_response(200)
                self.send_header("content-type", "application/json")
                self.send_header("content-length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        self._httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._httpd.daemon_threads = True
        threading.Thread(target=self._httpd.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self._httpd.server_address[1]}"

    def close(self):
        self._httpd.shutdown()
        self._httpd.server_close()


# ── PostgreSQL ───────────────────────────────────────────────────────────────

def _docker(*args) -> str:
    return subprocess.run(["docker", *args], capture_output=True, text=True, check=True,
                          timeout=120).stdout.strip()


@contextlib.contextmanager
def _postgres():
    """The URL of a new, empty database. The container goes away at the end."""
    name, password = f"jn-apply-test-e2e-{os.getpid()}", secrets.token_hex(12)
    _docker("run", "-d", "--rm", "--name", name, "-e", f"POSTGRES_PASSWORD={password}",
            "-p", "127.0.0.1::5432", "postgres:16-alpine")
    try:
        port = _docker("port", name, "5432").splitlines()[0].rsplit(":", 1)[1]

        def ready():
            return subprocess.run(["docker", "exec", name, "pg_isready", "-h", "127.0.0.1", "-q"],
                                  timeout=20).returncode == 0

        wait_for(ready, "PostgreSQL is ready")
        yield f"postgresql://postgres:{password}@127.0.0.1:{port}/postgres"
    finally:
        _docker("rm", "-f", name)


# ── the stack ────────────────────────────────────────────────────────────────

class Stack:
    def __init__(self, folder: Path, database_url: str, ai: LocalAI):
        self.folder, self.database_url, self.ai = folder, database_url, ai
        self.key = secrets.token_hex(16)
        self.port = _free_port()
        self.url = f"http://127.0.0.1:{self.port}"
        self._env = {
            **{name: os.environ[name] for name in _KEPT_ENV if name in os.environ},
            "DATABASE_URL": database_url, "INITIAL_API_KEY": self.key, "OLLAMA_BASE_URL": ai.url,
            "JN_SCHEDULER_DISABLED": "1", "JN_SKIP_UPGRADE_BACKUP": "1", "PYTHONUNBUFFERED": "1"}
        self._processes = []
        self._clock = 0
        self.move_clock(0)

    def move_clock(self, seconds: float) -> None:
        """The clock of the worker only. One write is atomic, so the worker reads no empty file."""
        self._clock += seconds
        new = self.folder / "clock.new"
        new.write_text(str(self._clock))
        new.replace(self.folder / "clock")

    def start(self, role: str, *args) -> None:
        with open(self.folder / f"{role}.log", "wb") as log:
            self._processes.append(subprocess.Popen(
                [sys.executable, str(PROCESS), role, *map(str, args), str(self.folder)],
                cwd=self.folder, env=self._env, stdout=log, stderr=subprocess.STDOUT))

    def healthy(self) -> bool:
        if any(process.poll() is not None for process in self._processes):
            raise AssertionError(f"a process stopped:\n{self.logs()}")
        try:
            with urllib.request.urlopen(f"{self.url}/health", timeout=2) as reply:
                return reply.status == 200
        except OSError:
            return False

    def refused_hosts(self) -> set:
        file = self.folder / "refused"
        return set(file.read_text().split()) if file.exists() else set()

    def logs(self) -> str:
        return "\n".join(f"── {file.name}\n{file.read_text()[-3000:]}"
                         for file in sorted(self.folder.glob("*.log")))

    def stop(self) -> None:
        for process in self._processes:
            process.terminate()
        for process in self._processes:
            try:
                process.wait(timeout=15)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=10)


def _build_dashboard(target: Path) -> None:
    """`vite build` only. The dev server of vite sends /api to localhost:8000, the real app."""
    done = subprocess.run(["npx", "--no-install", "vite", "build", "--outDir", str(target)],
                          cwd=ROOT / "frontend", capture_output=True, text=True, timeout=300)
    if done.returncode:
        raise AssertionError(f"the dashboard build failed:\n{done.stderr[-2000:]}")


@contextlib.contextmanager
def apply_stack():
    folder = Path(tempfile.mkdtemp(prefix="jn-apply-e2e-")).resolve()
    ai = LocalAI()
    try:
        _build_dashboard(folder / "dist")
        with _postgres() as database_url:
            stack = Stack(folder, database_url, ai)
            try:
                stack.start("backend", stack.port, folder / "dist")
                wait_for(stack.healthy, "the backend answers", _START_SECONDS)
                stack.start("submitter")
                os.environ["DATABASE_URL"] = database_url   # for the seed data of the case
                yield stack
            finally:
                stack.stop()
    finally:
        ai.close()
        shutil.rmtree(folder, ignore_errors=True)
