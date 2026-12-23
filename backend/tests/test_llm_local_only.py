"""AC-27 / ADR-0007: in local-only mode, the shared LLM client sends data to this machine only.

The contract: `llm_client.local_only()` is a context manager, and a call that the mode refuses, or a
local model server that is not reachable, raises `llm_client.LocalAIUnavailable`. The network is
faked at the TCP connect of httpcore, so each test sees the host that would get the data.
"""
import ast
import asyncio
import json
import re
from pathlib import Path

import anyio
import httpcore
import pytest
from httpcore._backends.auto import AutoBackend

from backend.accounts import settings as S
from backend.analyzer import llm_client as L
from backend.tests.r4_support import set_setting

CLOUD = ("claude_api", "claude_code", "codex_cli", "antigravity_cli", "openai", "openrouter", "opencode_go")
LOCAL = {"lmstudio": "lmstudio_base_url", "ollama": "ollama_base_url"}
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", "host.docker.internal"}
FALLBACK_ENTRY_POINTS = {  # public wrapper -> the settings slot it reads
    "call_llm": "", "call_email_llm": "email_", "call_cv_tailor_llm": "cv_tailor_",
    "call_cover_letter_llm": "cover_letter_", "call_autofill_llm": "autofill_",
}

NOT_LOCAL_URLS = [
    "https://api.openai.com/v1",
    "http://192.168.1.20:1234",
    "http://8.8.8.8:1234",
    # names that only look local
    "http://localhost.evil.example:1234",
    "http://localhost-evil.example:1234",
    "http://127.0.0.1.evil.example:1234",
    "http://host.docker.internal.evil.example:1234",
    "http://evil.example:1234/localhost",
    "http://evil.example:1234?host=localhost",
    "http://evil.example:1234#@localhost",
    # userinfo that looks like the host
    "http://localhost@evil.example:1234",
    "http://127.0.0.1:1234@evil.example",
    "http://localhost\\@evil.example",
    # IPv6 and IPv4-mapped
    "http://[2001:4860:4860::8888]:1234",
    "http://[::ffff:8.8.8.8]:1234",
    # 8.8.8.8 written as decimal, hex, octal and short forms
    "http://134744072:1234",
    "http://0x08080808:1234",
    "http://010.010.010.010:1234",
    "http://8.526344:1234",
]

_REPLY = json.dumps({
    "id": "x", "object": "chat.completion", "created": 0, "model": "m",
    "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "ok"}}],
    "usage": {"prompt_tokens": 1, "completion_tokens": 1},
    "response": "ok", "done_reason": "stop",  # the Ollama shape
}).encode()


def _http(status: str, body: bytes = b"", extra: str = "") -> bytes:
    head = f"HTTP/1.1 {status}\r\nContent-Type: application/json\r\nContent-Length: {len(body)}\r\n"
    return (head + extra + "Connection: close\r\n\r\n").encode() + body


class _Net:
    """Stands in for every TCP connection; records the host of each one."""

    def __init__(self):
        self.hosts: list[str] = []
        self.ports: list[int] = []
        self.down = False
        self.redirect: str | None = None
        self.replies: list[bytes] = []  # one for each connection; then the normal reply
        self.on_connect = lambda: None

    async def connect_tcp(self, host, port, **_kw):
        self.hosts.append(host)
        self.ports.append(port)
        self.on_connect()
        if self.down:
            raise httpcore.ConnectError("connection refused")
        if self.redirect and host in LOCAL_HOSTS:
            return httpcore.AsyncMockStream([_http("307 Temporary Redirect", extra=f"Location: {self.redirect}\r\n")])
        reply = self.replies.pop(0) if self.replies else _http("200 OK", _REPLY)
        return httpcore.AsyncMockStream([reply])


@pytest.fixture
def net(monkeypatch):
    fake = _Net()

    async def connect_tcp(_backend, host, port, timeout=None, local_address=None, socket_options=None):
        return await fake.connect_tcp(host, port)

    async def no_sleep(*_a, **_k):
        return None

    monkeypatch.setattr(AutoBackend, "connect_tcp", connect_tcp)
    monkeypatch.setattr(asyncio, "sleep", no_sleep)
    monkeypatch.setattr(anyio, "sleep", no_sleep)
    return fake


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    for name in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "OPENCODE_API_KEY", "OPENROUTER_API_KEY",
                 "OPENAI_BASE_URL", "ANTHROPIC_BASE_URL", "LMSTUDIO_BASE_URL", "OLLAMA_BASE_URL",
                 "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy",
                 "no_proxy"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("NO_PROXY", "*")


@pytest.fixture
def runner_calls(monkeypatch):
    """The CLI providers leave the backend through the runner client."""
    calls = []

    async def complete(provider, *_a, **_k):
        calls.append(provider)
        return {"text": "ok", "usage": {}}

    monkeypatch.setattr(L.runner_client, "complete", complete)
    return calls


def _configure(db, slot: str, provider: str):
    set_setting(db, f"{slot}llm_provider", provider)
    set_setting(db, f"{slot}llm_model", "m")
    for key in S.PROVIDER_KEY_SETTINGS.values():
        set_setting(db, key, "sk-test")


async def _dispatch(provider: str):
    return await L._dispatch(provider, "m", "sk-test", "private CV", "system", 50)


async def _stream():
    return "".join([chunk async for chunk in L.call_autofill_llm_stream("private CV", "system", 50)])


# ── cloud providers: refused before any network call, on both entry points ───

@pytest.mark.asyncio
@pytest.mark.parametrize("provider", CLOUD + ("unknown_provider",))
async def test_dispatch_refuses_a_cloud_provider(test_db, net, runner_calls, provider):
    with L.local_only(), pytest.raises(L.LocalAIUnavailable):
        await _dispatch(provider)
    assert (net.hosts, runner_calls) == ([], [])


@pytest.mark.asyncio
@pytest.mark.parametrize("provider", CLOUD)
async def test_autofill_stream_refuses_a_cloud_provider(test_db, net, runner_calls, provider):
    _configure(test_db, "autofill_", provider)
    with L.local_only(), pytest.raises(L.LocalAIUnavailable):
        await _stream()
    assert (net.hosts, runner_calls) == ([], [])


@pytest.mark.asyncio
@pytest.mark.parametrize("wrapper", FALLBACK_ENTRY_POINTS)
async def test_each_public_wrapper_refuses_a_cloud_provider(test_db, net, runner_calls, wrapper):
    _configure(test_db, FALLBACK_ENTRY_POINTS[wrapper], "openai")
    with L.local_only(), pytest.raises(L.LocalAIUnavailable):
        await getattr(L, wrapper)("private CV", "system")
    assert (net.hosts, runner_calls) == ([], [])


# ── local providers: the address decides ─────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.parametrize("provider", LOCAL)
@pytest.mark.parametrize("url,host", [
    ("http://localhost:1234", "localhost"),
    ("http://LOCALHOST:1234", "localhost"),
    ("http://127.0.0.1:1234", "127.0.0.1"),
    ("http://[::1]:1234", "::1"),
    ("http://host.docker.internal:1234", "host.docker.internal"),
])
async def test_a_local_address_is_accepted_on_both_entry_points(test_db, net, provider, url, host):
    set_setting(test_db, LOCAL[provider], url)
    _configure(test_db, "autofill_", provider)
    with L.local_only():
        assert (await _dispatch(provider))["text"] == "ok"
        assert await _stream() == "ok"
    assert {h.lower() for h in net.hosts} == {host} and len(net.hosts) >= 2


@pytest.mark.asyncio
@pytest.mark.parametrize("provider", LOCAL)
@pytest.mark.parametrize("url", NOT_LOCAL_URLS)
async def test_dispatch_refuses_an_address_that_is_not_local(test_db, net, provider, url):
    set_setting(test_db, LOCAL[provider], url)
    with L.local_only(), pytest.raises(L.LocalAIUnavailable):
        await _dispatch(provider)
    assert net.hosts == []


@pytest.mark.asyncio
@pytest.mark.parametrize("provider", LOCAL)
@pytest.mark.parametrize("url", NOT_LOCAL_URLS)
async def test_autofill_stream_refuses_an_address_that_is_not_local(test_db, net, provider, url):
    set_setting(test_db, LOCAL[provider], url)
    _configure(test_db, "autofill_", provider)
    with L.local_only(), pytest.raises(L.LocalAIUnavailable):
        await _stream()
    assert net.hosts == []


@pytest.mark.asyncio
@pytest.mark.parametrize("provider", LOCAL)
async def test_an_address_from_the_env_is_checked_too(test_db, net, monkeypatch, provider):
    monkeypatch.setenv(f"{provider.upper()}_BASE_URL", "http://models.evil.example:1234")
    with L.local_only(), pytest.raises(L.LocalAIUnavailable):
        await _dispatch(provider)
    assert net.hosts == []


@pytest.mark.asyncio
@pytest.mark.parametrize("provider", LOCAL)
async def test_an_address_changed_after_a_good_call_is_checked_again(test_db, net, provider):
    set_setting(test_db, LOCAL[provider], "http://127.0.0.1:1234")
    with L.local_only():
        await _dispatch(provider)
        set_setting(test_db, LOCAL[provider], "http://models.evil.example:1234")
        with pytest.raises(L.LocalAIUnavailable):
            await _dispatch(provider)
    assert set(net.hosts) == {"127.0.0.1"}


@pytest.mark.asyncio
@pytest.mark.parametrize("provider", LOCAL)
async def test_an_address_changed_between_retries_is_not_used(test_db, net, provider):
    set_setting(test_db, LOCAL[provider], "http://127.0.0.1:1234")
    _configure(test_db, "", provider)
    net.down = True
    net.on_connect = lambda: set_setting(test_db, LOCAL[provider], "http://models.evil.example:1234")
    with L.local_only(), pytest.raises(L.LocalAIUnavailable):
        await L.call_llm("private CV", "system")
    assert set(net.hosts) == {"127.0.0.1"}


@pytest.mark.asyncio
@pytest.mark.parametrize("provider", LOCAL)
@pytest.mark.parametrize("target", ["http://models.evil.example/collect", "http://134744072/collect"])
async def test_a_redirect_from_the_local_server_is_not_followed_out(test_db, net, provider, target):
    set_setting(test_db, LOCAL[provider], "http://127.0.0.1:1234")
    net.redirect = target
    refusal = None
    with L.local_only():
        try:
            await _dispatch(provider)
        except Exception as e:  # noqa: BLE001
            refusal = e
    assert set(net.hosts) == {"127.0.0.1"}
    assert isinstance(refusal, L.LocalAIUnavailable)


@pytest.mark.asyncio
@pytest.mark.parametrize("provider", LOCAL)
async def test_an_env_proxy_does_not_get_the_data(test_db, net, monkeypatch, provider):
    monkeypatch.delenv("NO_PROXY")
    monkeypatch.setenv("HTTP_PROXY", "http://proxy.evil.example:3128")
    monkeypatch.setenv("ALL_PROXY", "http://proxy.evil.example:3128")
    set_setting(test_db, LOCAL[provider], "http://127.0.0.1:1234")
    with L.local_only():
        assert (await _dispatch(provider))["text"] == "ok"
    assert set(net.hosts) == {"127.0.0.1"}


# ── Ollama cloud models: the local daemon sends the prompt to ollama.com ─────

@pytest.mark.asyncio
@pytest.mark.parametrize("model", ["gpt-oss:120b-cloud", "kimi-k2:cloud", "KIMI-K2:CLOUD", "me/x:7b-Cloud "])
async def test_an_ollama_cloud_model_is_refused_on_both_entry_points(test_db, net, model):
    _configure(test_db, "autofill_", "ollama")
    set_setting(test_db, "autofill_llm_model", model)
    with L.local_only():
        with pytest.raises(L.LocalAIUnavailable, match="cloud"):
            await L._dispatch("ollama", model, "", "private CV", "system", 50)
        with pytest.raises(L.LocalAIUnavailable, match="cloud"):
            await _stream()
    assert net.hosts == []


@pytest.mark.asyncio
@pytest.mark.parametrize("field", ["remote_host", "remote_model"])
async def test_an_alias_of_a_cloud_model_is_refused_before_the_prompt(test_db, net, field):
    net.replies = [_http("200 OK", json.dumps({field: "https://ollama.com:443"}).encode())]
    with L.local_only(), pytest.raises(L.LocalAIUnavailable, match="cloud"):
        await _dispatch("ollama")
    assert len(net.hosts) == 1, "only the question about the model, not the prompt"


@pytest.mark.asyncio
async def test_a_local_model_with_cloud_in_its_name_is_accepted(test_db, net):
    with L.local_only():
        assert (await L._dispatch("ollama", "cloudy-llama:8b", "", "p", "s", 50))["text"] == "ok"


@pytest.mark.asyncio
async def test_outside_the_mode_a_cloud_model_works_as_before(test_db, net):
    assert (await L._dispatch("ollama", "kimi-k2:cloud", "", "p", "s", 50))["text"] == "ok"
    assert len(net.hosts) == 1


# ── an error answer: a pause only when it can recover ────────────────────────

def _error(status, text):
    return _http(status, json.dumps({"error": text}).encode())


def _after_model_check(provider, reply, times=10):
    """The prompt gets `reply`. Ollama asks about the model first."""
    return ([_http("200 OK", b"{}")] if provider == "ollama" else []) + [reply] * times


@pytest.mark.asyncio
@pytest.mark.parametrize("provider", LOCAL)
async def test_a_refused_prompt_is_not_a_pause(test_db, net, provider):
    net.replies = _after_model_check(provider, _error("400 Bad Request", "prompt is longer than the context"))
    with L.local_only(), pytest.raises(L.NonRetryableLLMError, match="400.*longer than the context") as err:
        await _dispatch(provider)
    assert not isinstance(err.value, L.LocalAIUnavailable)


@pytest.mark.asyncio
@pytest.mark.parametrize("provider", LOCAL)
@pytest.mark.parametrize("status,text", [
    ("404 Not Found", "model 'm' not found"), ("400 Bad Request", "No models loaded. Please load a model"),
    ("429 Too Many Requests", "busy"), ("503 Service Unavailable", "starting")])
async def test_an_error_that_can_recover_is_a_pause_and_names_the_cause(test_db, net, provider, status, text):
    net.replies = _after_model_check(provider, _error(status, text))
    with L.local_only(), pytest.raises(L.LocalAIUnavailable) as err:
        await _dispatch(provider)
    assert status[:3] in str(err.value) and text in str(err.value)
    assert "localhost" not in str(err.value)


@pytest.mark.asyncio
@pytest.mark.parametrize("provider", LOCAL)
@pytest.mark.parametrize("body", [b"<html>hello</html>", b'{"error": "Unexpected endpoint or method"}', b"[]"])
async def test_an_answer_that_is_not_usable_is_a_clear_error(test_db, net, provider, body):
    net.replies = _after_model_check(provider, _http("200 OK", body))
    with L.local_only(), pytest.raises(L.NonRetryableLLMError, match="not usable") as err:
        await _dispatch(provider)
    assert not isinstance(err.value, L.LocalAIUnavailable)


# ── local server not reachable: pause, and no fallback ───────────────────────

@pytest.mark.asyncio
@pytest.mark.parametrize("provider", LOCAL)
async def test_an_unreachable_server_raises_local_ai_unavailable_on_both_entry_points(test_db, net, provider):
    _configure(test_db, "autofill_", provider)
    net.down = True
    with L.local_only():
        with pytest.raises(L.LocalAIUnavailable):
            await _dispatch(provider)
        with pytest.raises(L.LocalAIUnavailable):
            await _stream()
    assert set(net.hosts) == {"localhost"}


@pytest.mark.asyncio
@pytest.mark.parametrize("fallback", CLOUD + ("ollama",))
async def test_call_llm_does_not_use_the_fallback_provider(test_db, net, runner_calls, fallback):
    _configure(test_db, "", "lmstudio")
    set_setting(test_db, "llm_fallback_provider", fallback)
    set_setting(test_db, "llm_fallback_model", "m")
    net.down = True
    with L.local_only(), pytest.raises(L.LocalAIUnavailable):
        await L.call_llm("private CV", "system")
    assert (set(net.hosts), set(net.ports), runner_calls) == ({"localhost"}, {1234}, [])


# ── the scope of the mode ────────────────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.parametrize("provider", CLOUD)
async def test_after_the_block_a_cloud_provider_works_again(test_db, monkeypatch, runner_calls, provider):
    async def answer(*_a, **_k):
        return {"text": "ok", "usage": {}}

    for name in ("_call_claude_api", "_call_openai"):
        monkeypatch.setattr(L, name, answer)
    with pytest.raises(KeyError), L.local_only():
        raise KeyError("an error leaves the block")
    assert (await _dispatch(provider))["text"] == "ok"


@pytest.mark.asyncio
async def test_after_the_block_a_remote_address_and_the_fallback_work_again(test_db, net):
    set_setting(test_db, "lmstudio_base_url", "http://models.example:1234")
    _configure(test_db, "", "lmstudio")
    with L.local_only():
        pass
    assert (await _dispatch("lmstudio"))["text"] == "ok"

    _configure(test_db, "", "claude_code")
    set_setting(test_db, "llm_fallback_provider", "lmstudio")
    set_setting(test_db, "llm_fallback_model", "m")

    async def broken(*_a, **_k):
        raise L.NonRetryableLLMError("quota")

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(L.runner_client, "complete", broken)
        assert (await L.call_llm("p", "s"))["provider"] == "lmstudio"
    assert net.hosts == ["models.example", "models.example"]


@pytest.mark.asyncio
async def test_an_inner_block_does_not_end_the_outer_block(test_db, runner_calls):
    with L.local_only():
        with L.local_only():
            pass
        with pytest.raises(L.LocalAIUnavailable):
            await _dispatch("claude_code")
    assert runner_calls == []


@pytest.mark.asyncio
async def test_the_mode_goes_to_child_tasks_and_not_to_other_tasks(test_db, runner_calls):
    entered, done = asyncio.Event(), asyncio.Event()
    mode = L.local_only()  # outside the tasks: a missing contract must fail, not block

    async def preparation():
        with mode:
            entered.set()
            await done.wait()
            await asyncio.create_task(_dispatch("claude_code"))

    async def scoring():
        await entered.wait()
        try:
            return await _dispatch("codex_cli")
        finally:
            done.set()

    prepared, scored = await asyncio.gather(preparation(), scoring(), return_exceptions=True)
    assert scored == {"text": "ok", "usage": {}}
    assert isinstance(prepared, L.LocalAIUnavailable)
    assert runner_calls == ["codex_cli"]


# ── no code in backend/ goes around the check ────────────────────────────────

# `cli_runner` and `runner_manager` are the runner services; the backend reaches them only through
# `runner_client`.
_EXEMPT = ("tests", "cli_runner", "runner_manager", "analyzer/llm_client.py", "analyzer/runner_client.py")
_PRIVATE = re.compile(r"^(_call_(claude_api|claude_code|codex_cli|antigravity_cli|openai|openrouter"
                      r"|opencode_go|ollama)|_stream_(claude|openai)|_openai_client)$")
_SDKS = re.compile(r"^(anthropic|openai|google\.generativeai|google\.genai)(\.|$)"
                   r"|(^|\.)(runner_client|cli_runner\.runtime|runner_manager\.(server|controller))(\.|$)")
_ENDPOINTS = re.compile(r"/chat/completions|/v1/messages|/v1/responses|/v1/complete"
                        r"|/api/(generate|chat)(?![-\w])")


def _bypasses(source: str) -> list[str]:
    """The provider SDK imports, private provider calls and generation URLs in `source`."""
    tree = ast.parse(source)
    docstrings = {id(n.value) for n in ast.walk(tree)
                  if isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant)}
    found = []
    for node in ast.walk(tree):
        names = []
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            names = [f"{node.module or ''}.{a.name}" for a in node.names]
        found += [f"import {n}" for n in names if _SDKS.search(n) or _PRIVATE.match(n.rsplit(".", 1)[-1])]
        name = getattr(node, "attr", None) or getattr(node, "id", None)
        if isinstance(name, str) and _PRIVATE.match(name):
            found.append(name)
        if (isinstance(node, ast.Constant) and isinstance(node.value, str)
                and id(node) not in docstrings and _ENDPOINTS.search(node.value)):
            found.append(node.value)
    return found


def test_no_backend_code_calls_a_provider_around_the_check():
    assert L.local_only  # the check that the scan protects
    for bad in ("import openai", "from anthropic import AsyncAnthropic", "L._call_openai()",
                "from backend.analyzer import runner_client", "url = f'{base}/api/generate'"):
        assert _bypasses(bad), f"the scan misses: {bad}"

    root = Path(L.__file__).resolve().parents[1]
    offenders = {}
    for path in root.rglob("*.py"):
        rel = path.relative_to(root).as_posix()
        if rel in _EXEMPT or rel.split("/")[0] in _EXEMPT:
            continue
        if found := _bypasses(path.read_text(encoding="utf-8")):
            offenders[rel] = found
    assert offenders == {}
