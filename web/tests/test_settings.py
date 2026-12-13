"""Settings: saved keys drive the environment, are masked, are private to the
user, and an empty value falls back to what the environment had at start."""
import io
import json
import os
import stat
import urllib.error

import pytest

from web import settings


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "settings_path", lambda: tmp_path / "settings.json")
    startup = {var: None for var in settings.ENV.values()}
    monkeypatch.setattr(settings, "_STARTUP_ENV", startup)
    for var in settings.ENV.values():
        monkeypatch.delenv(var, raising=False)
    return tmp_path / "settings.json", startup


def test_saved_keys_go_into_the_environment_and_are_masked(store):
    path, _ = store
    view = settings.update({"ncbi_email": "a@b.org", "openai_api_key": "sk-abcdef123456", "llm_enabled": True})
    assert os.environ["OPENAI_API_KEY"] == "sk-abcdef123456"
    assert os.environ["VIRALIFT_LLM_ENABLED"] == "1"
    assert os.environ["NCBI_EMAIL"] == "a@b.org"
    assert view["openai_api_key"] == {"set": True, "source": "settings", "last4": "3456"}
    assert "sk-abcdef123456" not in json.dumps(view)
    if os.name != "nt":
        assert stat.S_IMODE(path.stat().st_mode) == 0o600


def test_removing_a_key_falls_back_to_the_startup_environment(store):
    _, startup = store
    startup["OPENAI_API_KEY"] = "sk-from-dotenv-9999"
    settings.update({"openai_api_key": "sk-saved-12345678"})
    assert os.environ["OPENAI_API_KEY"] == "sk-saved-12345678"
    view = settings.update({"openai_api_key": ""})
    assert os.environ["OPENAI_API_KEY"] == "sk-from-dotenv-9999"
    assert view["openai_api_key"]["source"] == "environment"


def test_fields_not_sent_are_kept_and_bad_email_is_refused(store):
    settings.update({"ncbi_email": "a@b.org", "ncbi_api_key": "key-12345678"})
    settings.update({"llm_model": "gpt-x"})
    assert settings.load()["ncbi_api_key"] == "key-12345678"
    with pytest.raises(ValueError):
        settings.update({"ncbi_email": "not-an-email"})
    assert settings.ncbi() == {"email": "a@b.org", "api_key": "key-12345678"}


def _answer(monkeypatch, payload=None, error=None):
    def fake(request, timeout=0):
        if error:
            raise error
        return io.BytesIO(json.dumps(payload).encode())
    monkeypatch.setattr(settings.urllib.request, "urlopen", fake)


def test_update_check(monkeypatch):
    _answer(monkeypatch, {"version": "0.10.0", "notes": "n", "pub_date": "2027-01-01"})
    assert settings.check_update("0.9.3")["available"] is True
    _answer(monkeypatch, {"version": "v0.4.0"})
    out = settings.check_update("0.4.0")
    assert out["available"] is False and out["latest"] == "0.4.0"
    _answer(monkeypatch, error=urllib.error.HTTPError("u", 404, "nf", {}, None))
    out = settings.check_update("0.4.0")
    assert out["available"] is False and "error" not in out


def test_key_test_uses_the_typed_key_and_reads_errors(store, monkeypatch):
    seen = {}

    def fake(request, timeout=0):
        seen["url"], seen["auth"] = request.full_url, request.headers.get("Authorization")
        if "bad" in (seen["auth"] or seen["url"]):
            raise urllib.error.HTTPError(request.full_url, 401, "no", {}, io.BytesIO(b'{"error": {"message": "Incorrect API key"}}'))
        return io.BytesIO(b'{"id": "gpt-5.4-mini"}')

    monkeypatch.setattr(settings.urllib.request, "urlopen", fake)
    out = settings.test_key({"service": "openai", "key": "sk-good-123456"})
    assert out["ok"] and seen["auth"] == "Bearer sk-good-123456" and seen["url"].endswith("/v1/models/gpt-5.4-mini")
    assert settings.test_key({"service": "openai", "key": "sk-bad-123456"}) == {"ok": False, "message": "OpenAI rejected the key."}
    assert settings.test_key({"service": "ncbi"})["message"] == "No API key to test."
    settings.update({"ncbi_api_key": "saved-key-1234"})
    assert settings.test_key({"service": "ncbi"})["ok"] and "api_key=saved-key-1234" in seen["url"]
