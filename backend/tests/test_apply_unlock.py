"""automatic-application T9: the PIN unlock for human-only commands (ADR-0006, AC-33).

`GET/POST /api/apply/unlock` and the `require_human` dependency of `backend.api.apply_guard`.
The routes that use the dependency come with later tasks, so these tests add one probe
route. The imports of the new modules are inside the helpers: each test fails on its own.
"""
import asyncio
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import Depends

from backend.tests.r4_support import ACT_AS, API_KEY, account_token, client  # noqa: F401 (fixture)
from backend.tests.test_mt_auth import _member, _set_pin, _switch, owner  # noqa: F401 (fixture)

PROBE = "/api/apply/_t9_probe"
UNLOCK = "/api/apply/unlock"
OWNER_PIN = "9999"
MEMBER_PIN = "1111"
UNLOCK_SECONDS = 15 * 60


@pytest.fixture(autouse=True)
def _remove_probe():
    yield
    main = sys.modules.get("backend.main")
    if main is not None:
        routes = main.app.router.routes
        routes[:] = [r for r in routes if getattr(r, "path", None) != PROBE]


def _add_probe():
    """One human-only command, guarded the same way as the routes of the later tasks."""
    from backend.api.apply_guard import require_human
    from backend.main import app
    if not any(getattr(r, "path", None) == PROBE for r in app.router.routes):
        app.add_api_route(PROBE, lambda: {"done": True}, methods=["POST"],
                          dependencies=[Depends(require_human)])


@pytest.fixture
def browser(client):
    """An install with a password: the dashboard sends cookies only."""
    client.headers.pop("X-API-Key", None)
    client.headers.pop(ACT_AS, None)
    client.cookies.clear()
    client.cookies.set("jn_session", API_KEY)
    return client


@pytest.fixture
def open_install(api_client, monkeypatch):
    """An install with no password: the middleware lets every request pass."""
    import backend.main as main_mod
    monkeypatch.setattr(main_mod, "INITIAL_API_KEY", "")
    return api_client


def _act(c, **kw):
    _add_probe()
    return c.post(PROBE, **kw)


def _as(c, cookie, method="POST", path=PROBE, headers=None, **kw):
    """A request from a browser that holds exactly this jn_account value."""
    if path == PROBE:
        _add_probe()
    sent = {"Cookie": f"jn_session={API_KEY}; jn_account={cookie}", **(headers or {})}
    return c.request(method, path, headers=sent, **kw)


def _unlock(c, pin, **kw):
    return c.post(UNLOCK, json={"pin": pin}, **kw)


def _unlocked(c, pin=OWNER_PIN):
    """Unlock and return the new jn_account value."""
    r = _unlock(c, pin)
    assert r.status_code == 200, r.text
    return r.cookies.get("jn_account")


def _refused(r, code):
    assert r.status_code == 403, f"expected 403 {code}, got {r.status_code}: {r.text}"
    assert r.json()["code"] == code, r.text
    assert r.json()["message"], "AC-33: the refusal names the reason"


def _done(r):
    assert r.status_code == 200, r.text
    assert r.json() == {"done": True}


# ── each way to send a request ───────────────────────────────────────────────

def test_cookie_without_unlock_is_pin_required(browser, test_db, owner):
    _set_pin(test_db, owner, OWNER_PIN)
    assert _switch(browser, owner.id, OWNER_PIN).status_code == 200
    _refused(_act(browser), "apply.pin_required")


def test_cookie_after_correct_pin_runs_the_command(browser, test_db, owner):
    _set_pin(test_db, owner, OWNER_PIN)
    assert _switch(browser, owner.id, OWNER_PIN).status_code == 200
    _unlocked(browser)
    _done(_act(browser))


def test_password_session_without_account_cookie_is_pin_required(browser, test_db, owner):
    _set_pin(test_db, owner, OWNER_PIN)
    _refused(_act(browser), "apply.pin_required")


def test_account_without_pin_is_pin_not_set(browser, test_db, owner):
    _refused(_act(browser), "apply.pin_not_set")
    _refused(_unlock(browser, "0000"), "apply.pin_not_set")


@pytest.mark.parametrize("credential", ["api_key", "account_token"])
def test_api_credential_is_human_only_even_with_an_unlocked_cookie(
        browser, test_db, owner, credential):
    _set_pin(test_db, owner, OWNER_PIN)
    cookie = _unlocked(browser)
    headers = ({"X-API-Key": API_KEY} if credential == "api_key"
               else {"X-Account-Token": account_token(owner.id)})
    _refused(_as(browser, cookie, headers=headers), "apply.human_only")
    _done(_as(browser, cookie))


@pytest.mark.parametrize("has_pin", [True, False])
def test_api_client_is_human_only(client, test_db, owner, has_pin):
    if has_pin:
        _set_pin(test_db, owner, OWNER_PIN)
    # `client` sends X-API-Key and X-Account-Token
    _refused(_act(client), "apply.human_only")


@pytest.mark.parametrize("credential", ["api_key", "account_token"])
def test_api_client_cannot_unlock_with_the_correct_pin(browser, test_db, owner, credential):
    _set_pin(test_db, owner, OWNER_PIN)
    headers = ({"X-API-Key": API_KEY} if credential == "api_key"
               else {"X-Account-Token": account_token(owner.id)})
    r = _unlock(browser, OWNER_PIN, headers=headers)
    _refused(r, "apply.human_only")
    assert "jn_account" not in r.cookies


@pytest.mark.parametrize("sent", ["both", "api_key", "account_token", "locked_cookie",
                                  "unlocked_cookie", "nothing"])
def test_mcp_request_is_refused(browser, test_db, owner, sent):
    """An MCP tool forwards the headers of its caller to the REST API (mcp_server)."""
    _set_pin(test_db, owner, OWNER_PIN)
    assert _switch(browser, owner.id, OWNER_PIN).status_code == 200
    locked = browser.cookies.get("jn_account")
    unlocked = _unlocked(browser)
    token = account_token(owner.id)
    headers = {
        "both": {"x-api-key": API_KEY, "x-account-token": token},
        "api_key": {"x-api-key": API_KEY},
        "account_token": {"x-account-token": token},
        "locked_cookie": {"cookie": f"jn_session={API_KEY}; jn_account={locked}"},
        "unlocked_cookie": {"cookie": f"jn_session={API_KEY}; jn_account={unlocked}"},
        "nothing": {},
    }[sent]
    _add_probe()
    from mcp.server.mcpserver.exceptions import ToolError
    from backend import mcp_server

    for path, body in ((PROBE, None), (UNLOCK, {"pin": OWNER_PIN})):
        with pytest.raises(ToolError) as err:
            asyncio.run(mcp_server._request(SimpleNamespace(headers=headers), "POST", path, body=body))
        # without the password session, the middleware answers 401 before the route
        expected = "returned 401" if sent in ("account_token", "nothing") else "returned 403"
        assert expected in str(err.value), str(err.value)


def test_mcp_with_an_unlocked_cookie_is_human_only(browser, test_db, owner):
    """AC-33: the cookie of a signed-in tab does not make an AI client a person."""
    _set_pin(test_db, owner, OWNER_PIN)
    cookie = _unlocked(browser)
    _add_probe()
    from mcp.server.mcpserver.exceptions import ToolError
    from backend import mcp_server
    ctx = SimpleNamespace(headers={"cookie": f"jn_session={API_KEY}; jn_account={cookie}"})
    with pytest.raises(ToolError, match="apply.human_only"):
        asyncio.run(mcp_server._request(ctx, "POST", PROBE))
    assert asyncio.run(mcp_server._request(ctx, "GET", "/api/stats"))
    _done(_as(browser, cookie))


def test_no_credentials_on_a_password_install_is_rejected(browser, test_db, owner):
    _set_pin(test_db, owner, OWNER_PIN)
    _unlocked(browser)
    browser.cookies.clear()
    assert _act(browser).status_code == 401
    assert _unlock(browser, OWNER_PIN).status_code == 401


# ── install with no password ─────────────────────────────────────────────────

def test_open_install_request_with_no_data_is_refused(open_install, test_db, owner):
    _set_pin(test_db, owner, OWNER_PIN)
    _refused(_act(open_install), "apply.pin_required")
    # an unlock in a browser does not open the command for a client with no cookie
    _unlocked(open_install)
    _done(_act(open_install))
    open_install.cookies.clear()
    _refused(_act(open_install), "apply.pin_required")


def test_open_install_without_pin_is_pin_not_set(open_install, test_db, owner):
    _refused(_act(open_install), "apply.pin_not_set")


def test_open_install_any_api_key_header_is_human_only(open_install, test_db, owner):
    _set_pin(test_db, owner, OWNER_PIN)
    _unlocked(open_install)
    _refused(_act(open_install, headers={"X-API-Key": "anything"}), "apply.human_only")


# ── the unlock route, 15 minutes, one browser ────────────────────────────────

def _until(state):
    value = datetime.fromisoformat(state["unlocked_until"])
    assert value.tzinfo is not None, "date-time with a time zone"
    return value.timestamp()


def test_unlock_state_before_and_after(browser, test_db, owner):
    r = browser.get(UNLOCK)
    assert r.status_code == 200, r.text
    assert r.json() == {"has_pin": False, "unlocked_until": None}

    _set_pin(test_db, owner, OWNER_PIN)
    assert browser.get(UNLOCK).json() == {"has_pin": True, "unlocked_until": None}

    before = time.time()
    r = _unlock(browser, OWNER_PIN)
    assert r.status_code == 200, r.text
    assert set(r.json()) == {"has_pin", "unlocked_until"} and r.json()["has_pin"] is True
    assert before + UNLOCK_SECONDS - 2 <= _until(r.json()) <= time.time() + UNLOCK_SECONDS + 2
    assert _until(browser.get(UNLOCK).json()) == pytest.approx(_until(r.json()), abs=1)


def test_unlock_lasts_fifteen_minutes(browser, test_db, owner, monkeypatch):
    _set_pin(test_db, owner, OWNER_PIN)
    cookie = _unlocked(browser)
    real = time.time
    shift = [UNLOCK_SECONDS - 5]
    monkeypatch.setattr(time, "time", lambda: real() + shift[0])
    _done(_as(browser, cookie))
    shift[0] = UNLOCK_SECONDS + 5
    _refused(_as(browser, cookie), "apply.pin_required")
    assert _as(browser, cookie, "GET", UNLOCK).json()["unlocked_until"] is None


def test_unlock_opens_one_browser_only(browser, test_db, owner):
    _set_pin(test_db, owner, OWNER_PIN)
    other = _switch(browser, owner.id, OWNER_PIN).cookies.get("jn_account")
    first = _unlocked(browser)
    _done(_as(browser, first))
    _refused(_as(browser, other), "apply.pin_required")
    assert _as(browser, other, "GET", UNLOCK).json()["unlocked_until"] is None


# ── one account only ─────────────────────────────────────────────────────────

@pytest.fixture
def two_pins(browser, test_db, owner):
    _set_pin(test_db, owner, OWNER_PIN)
    return browser, _member(test_db, pin=MEMBER_PIN)


def test_owner_pin_does_not_unlock_a_member(two_pins):
    c, member = two_pins
    assert _switch(c, member.id, MEMBER_PIN).status_code == 200
    r = _unlock(c, OWNER_PIN)
    assert r.status_code == 401, r.text
    assert r.json()["code"] == "apply.wrong_pin"
    _refused(_act(c), "apply.pin_required")

    _unlocked(c, MEMBER_PIN)
    _done(_act(c))


def test_owner_pin_does_not_unlock_a_member_without_pin(browser, test_db, owner):
    _set_pin(test_db, owner, OWNER_PIN)
    member = _member(test_db)
    assert _switch(browser, member.id).status_code == 200
    _refused(_unlock(browser, OWNER_PIN), "apply.pin_not_set")
    _refused(_act(browser), "apply.pin_not_set")


def test_owner_unlock_is_not_an_apply_unlock(two_pins):
    c, member = two_pins
    assert _switch(c, member.id, MEMBER_PIN).status_code == 200
    r = c.post("/api/auth/verify-owner-pin", json={"pin": OWNER_PIN})
    assert r.status_code == 200, r.text
    _refused(_act(c), "apply.pin_required")
    assert c.get(UNLOCK).json()["unlocked_until"] is None


def test_apply_unlock_is_not_an_owner_unlock(two_pins):
    c, member = two_pins
    assert _switch(c, member.id, MEMBER_PIN).status_code == 200
    _unlocked(c, MEMBER_PIN)
    assert c.get("/api/auth/me").json()["owner_unlocked_until"] is None
    assert c.patch("/api/settings", json={"proxy_url": "socks5://x"}).status_code == 403


# ── the unlock ends ──────────────────────────────────────────────────────────

@pytest.mark.parametrize("path", ["/api/auth/owner-lock", "/api/auth/logout"])
def test_lock_and_logout_end_the_unlock_also_for_a_copied_cookie(browser, test_db, owner, path):
    _set_pin(test_db, owner, OWNER_PIN)
    cookie = _unlocked(browser)
    _done(_as(browser, cookie))
    assert _as(browser, cookie, path=path).status_code == 200
    _refused(_as(browser, cookie), "apply.pin_required")


def test_lock_ends_the_unlock_after_an_owner_unlock(browser, test_db, owner):
    """The owner unlock issues a new cookie; it keeps the apply unlock, so Lock can revoke it."""
    _set_pin(test_db, owner, OWNER_PIN)
    old = _unlocked(browser)
    r = browser.post("/api/auth/verify-owner-pin", json={"pin": OWNER_PIN})
    assert r.status_code == 200, r.text
    new = r.cookies.get("jn_account")
    assert new != old
    _done(_as(browser, new))
    assert _as(browser, new, path="/api/auth/owner-lock").status_code == 200
    for cookie in (old, new):
        _refused(_as(browser, cookie), "apply.pin_required")


def test_a_new_account_ends_the_unlock_of_the_old_cookie(browser, test_db, owner):
    """The new cookie has no unlock id, so Lock could not revoke the one of the old cookie."""
    _set_pin(test_db, owner, OWNER_PIN)
    old = _unlocked(browser)
    r = browser.post("/api/accounts", json={"name": "Partner"})
    assert r.status_code == 201, r.text
    _refused(_as(browser, old), "apply.pin_required")


@pytest.mark.parametrize("body", [{"pin": "12"}, {"pin": "secret"}, {}, {"pin": "1234", "x": 1}])
def test_an_invalid_body_obeys_the_error_contract(browser, test_db, owner, body):
    """openapi.yaml: {code, message, details}. The typed PIN does not come back."""
    _set_pin(test_db, owner, OWNER_PIN)
    r = browser.post(UNLOCK, json=body)
    assert r.status_code == 422
    assert set(r.json()) == {"code", "message", "details"}
    assert r.json()["code"] == "apply.invalid_value"
    assert r.json()["details"] == {"field": "x" if "x" in body else "pin"}
    assert "secret" not in r.text and '"12"' not in r.text


def test_other_routes_keep_their_validation_body(browser, test_db, owner):
    r = browser.get("/api/jobs", params={"limit": "many"})
    assert r.status_code == 422 and "detail" in r.json()


def test_account_switch_ends_the_unlock_also_for_a_copied_cookie(two_pins, owner):
    c, member = two_pins
    owner_id = owner.id
    assert _switch(c, owner_id, OWNER_PIN).status_code == 200
    cookie = _unlocked(c)
    _done(_as(c, cookie))

    r = _as(c, cookie, path="/api/auth/switch",
            json={"account_id": str(member.id), "pin": MEMBER_PIN})
    assert r.status_code == 200, r.text
    member_cookie = r.cookies.get("jn_account")
    _refused(_as(c, member_cookie), "apply.pin_required")
    _refused(_as(c, cookie), "apply.pin_required")

    r = _as(c, member_cookie, path="/api/auth/switch",
            json={"account_id": str(owner_id), "pin": OWNER_PIN})
    assert r.status_code == 200, r.text
    _refused(_as(c, r.cookies.get("jn_account")), "apply.pin_required")


@pytest.mark.parametrize("new_pin, code", [("4321", "apply.pin_required"),
                                           (None, "apply.pin_not_set")])
def test_pin_change_ends_the_unlock(browser, test_db, owner, new_pin, code):
    _set_pin(test_db, owner, OWNER_PIN)
    _unlocked(browser)
    _done(_act(browser))
    r = browser.patch(f"/api/accounts/{owner.id}",
                      json={"pin": new_pin, "current_pin": OWNER_PIN})
    assert r.status_code == 200, r.text
    # the response re-signs this browser's cookie: the unlock does not move to it
    _refused(_act(browser), code)


# ── wrong PINs ───────────────────────────────────────────────────────────────

def test_wrong_pins_end_in_429_and_the_correct_pin_waits(browser, test_db, owner):
    _set_pin(test_db, owner, OWNER_PIN)
    for tries_left in (4, 3, 2, 1):
        r = _unlock(browser, "0000")
        assert r.status_code == 401, r.text
        assert r.json()["code"] == "apply.wrong_pin"
        assert r.json()["details"] == {"tries_left": tries_left}
    for pin in ("0000", OWNER_PIN):
        r = _unlock(browser, pin)
        assert r.status_code == 429, r.text
        assert r.json()["code"] == "apply.pin_cooldown"
        assert int(r.headers["Retry-After"]) >= 1
        assert "jn_account" not in r.cookies
    _refused(_act(browser), "apply.pin_required")


# ── the routers that later tasks fill ────────────────────────────────────────

_REGISTERED = """
import importlib
names = ["routes_apply_unlock", "routes_apply", "routes_apply_sending", "routes_apply_settings"]
for name in names:
    router = importlib.import_module("backend.api." + name).router
    router.add_api_route("/_t9_" + name, lambda: None)
from backend.main import app
paths = list(app.openapi()["paths"])
missing = [n for n in names
           if not any(p.startswith("/api/") and p.endswith("/_t9_" + n) for p in paths)]
assert not missing, "not registered in backend.main: %s" % missing
"""


def test_the_apply_routers_are_registered_in_main():
    root = Path(__file__).resolve().parents[2]
    r = subprocess.run([sys.executable, "-c", _REGISTERED], cwd=root, capture_output=True, text=True,
                       env={**os.environ, "DATABASE_URL": "sqlite:///:memory:"})
    assert r.returncode == 0, r.stderr.strip().splitlines()[-1]
