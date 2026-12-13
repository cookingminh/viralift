"""web/security.py: the local app answers only to its own names, and only its
own pages may change anything. Worked examples of each rule."""
import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi import FastAPI
from fastapi.testclient import TestClient

from web.__main__ import _allowed_hosts
from web.security import ENV, LOOPBACK, LocalOnly, allowed_from_env, hostname, refusal

APP_PAGE = "http://127.0.0.1:8765"


def client(allowed=None):
    app = FastAPI()

    @app.get("/api/app")
    def info():
        return {"ok": True}

    @app.post("/api/settings")
    def change():
        return {"changed": True}

    app.add_middleware(LocalOnly, allowed=allowed)
    return TestClient(app, base_url=APP_PAGE)


@pytest.mark.parametrize("value, name", [
    ("127.0.0.1:8765", "127.0.0.1"),
    ("[::1]:8765", "::1"),
    ("LocalHost", "localhost"),
    ("http://localhost:5173", "localhost"),
    ("null", "null"),
    ("", None),
    (None, None),
])
def test_hostname(value, name):
    assert hostname(value) == name


def test_the_app_itself_reads_and_changes():
    c = client()
    assert c.get("/api/app").json() == {"ok": True}
    # The desktop window and `python -m web` pages: same origin as the API.
    r = c.post("/api/settings", headers={"origin": APP_PAGE, "sec-fetch-site": "same-origin"})
    assert r.status_code == 200
    # Scripts and curl send no Origin: not a browser, not a forged request.
    assert c.post("/api/settings").status_code == 200


def test_vite_dev_server_is_allowed():
    # `npm run dev` proxies /api with changeOrigin: Host is rewritten to the
    # backend, the browser's Origin stays http://localhost:5173.
    r = client().post("/api/settings", headers={"origin": "http://localhost:5173"})
    assert r.status_code == 200


def test_dns_rebinding_is_refused():
    # evil.example now resolves to 127.0.0.1; the browser still says so in Host.
    r = client().get("/api/app", headers={"host": "evil.example:8765"})
    assert r.status_code == 400
    assert "--allowed-host evil.example" in r.json()["error"]


@pytest.mark.parametrize("headers", [
    {"origin": "https://evil.example"},
    {"origin": "null"},                     # sandboxed frame or file:// page
    {"sec-fetch-site": "cross-site"},
])
def test_changes_from_another_site_are_refused(headers):
    r = client().post("/api/settings", headers=headers)
    assert r.status_code == 403
    assert r.json() == {"error": "Changes must come from the ViraLift app itself."}


def test_reads_from_another_site_pass_the_origin_check():
    # The browser does not let that page read the answer (no CORS headers);
    # only changes need the Origin check.
    r = client().get("/api/app", headers={"origin": "https://evil.example"})
    assert r.status_code == 200


def test_named_server_on_the_network():
    c = client(allowed=list(LOOPBACK) + ["lab-server"])
    page = {"host": "lab-server:8765", "origin": "http://lab-server:8765"}
    assert c.post("/api/settings", headers=page).status_code == 200
    assert c.get("/api/app", headers={"host": "192.168.1.5:8765"}).status_code == 400


def test_any_name_still_checks_origin():
    c = client(allowed=["*"])
    lab = {"host": "192.168.1.5:8765", "origin": "http://192.168.1.5:8765"}
    assert c.post("/api/settings", headers=lab).status_code == 200
    forged = {"host": "192.168.1.5:8765", "origin": "https://evil.example"}
    assert c.post("/api/settings", headers=forged).status_code == 403


def test_allowed_hosts_from_the_command_line():
    assert _allowed_hosts("127.0.0.1", []) == list(LOOPBACK) + ["127.0.0.1"]
    assert _allowed_hosts("0.0.0.0", []) == ["*"]
    assert _allowed_hosts("0.0.0.0", ["lab-server"]) == list(LOOPBACK) + ["lab-server"]
    assert _allowed_hosts("192.168.1.5", []) == list(LOOPBACK) + ["192.168.1.5"]


def test_allowed_hosts_from_the_environment(monkeypatch):
    monkeypatch.delenv(ENV, raising=False)
    assert allowed_from_env() == frozenset(LOOPBACK)
    monkeypatch.setenv(ENV, "127.0.0.1, [::1], Lab-Server")
    assert allowed_from_env() == frozenset({"127.0.0.1", "::1", "lab-server"})
    # Read on every request, so `--reload` workers get it too.
    c = client()
    assert c.get("/api/app", headers={"host": "lab-server:8765"}).status_code == 200
    assert c.get("/api/app", headers={"host": "localhost:8765"}).status_code == 400


def test_refusal_is_a_pure_rule():
    assert refusal("GET", "127.0.0.1:8765", None, None, LOOPBACK) is None
    assert refusal("PUT", "127.0.0.1:8765", "http://127.0.0.1:8765", "same-origin", LOOPBACK) is None
    assert refusal("DELETE", "127.0.0.1:8765", "https://evil.example", None, LOOPBACK)[0] == 403
    assert refusal("GET", None, None, None, LOOPBACK)[0] == 400
