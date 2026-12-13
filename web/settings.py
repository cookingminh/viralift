"""App settings the user enters once: NCBI email and API key, the LLM review.

They live in ``settings.json`` in the per-user data folder (never in the
repo, even with ``--repo-data``), readable by this user only. Saved values
are put into the environment the rest of ViraLift already reads
(``OPENAI_API_KEY``, ``VIRALIFT_LLM_ENABLED``, ...), so the pipeline, the LLM
review and the crawler need no changes. A value left empty here falls back
to whatever the environment had when the app started (``.env``, Docker).

Keys are never sent back to the page in full: the page sees whether one is
set, where it comes from, and its last four characters.
"""
from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict, Optional

from app.src.paths import DATA_DIR, default_user_data_dir

SECRET_FIELDS = ("ncbi_api_key", "openai_api_key")
TEXT_FIELDS = ("ncbi_email", "llm_model")
BOOL_FIELDS = ("llm_enabled",)

# settings field -> environment variable it drives
ENV = {
    "openai_api_key": "OPENAI_API_KEY",
    "llm_enabled": "VIRALIFT_LLM_ENABLED",
    "llm_model": "VIRALIFT_LLM_MODEL",
    "ncbi_email": "NCBI_EMAIL",
    "ncbi_api_key": "NCBI_API_KEY",
}
DEFAULT_MODEL = "gpt-5.4-mini"
# What the environment held before any saved setting was applied.
_STARTUP_ENV = {var: os.environ.get(var) for var in ENV.values()}

UPDATE_URL = "https://github.com/cookingminh/viralift/releases/latest/download/latest.json"
RELEASES_URL = "https://github.com/cookingminh/viralift/releases/latest"


def settings_path() -> Path:
    return (DATA_DIR or default_user_data_dir()) / "settings.json"


def load() -> Dict[str, Any]:
    try:
        data = json.loads(settings_path().read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _write(data: Dict[str, Any]) -> None:
    path = settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    # Created readable by this user only: the file holds API keys.
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
    os.replace(tmp, path)


def apply(data: Optional[Dict[str, Any]] = None) -> None:
    """Put saved settings into the environment; empty ones fall back to startup."""
    data = load() if data is None else data
    for field, var in ENV.items():
        value = data.get(field)
        if field in BOOL_FIELDS:
            value = None if value is None else ("1" if value else "0")
        if value in (None, ""):
            if _STARTUP_ENV[var] is None:
                os.environ.pop(var, None)
            else:
                os.environ[var] = _STARTUP_ENV[var]
        else:
            os.environ[var] = str(value)


def _secret_view(field: str, data: Dict[str, Any]) -> Dict[str, Any]:
    saved = data.get(field) or ""
    env = _STARTUP_ENV[ENV[field]] or ""
    value = saved or env
    return {
        "set": bool(value),
        "source": "settings" if saved else ("environment" if env else None),
        "last4": value[-4:] if len(value) >= 8 else "",
    }


def view() -> Dict[str, Any]:
    data = load()
    llm_env = _STARTUP_ENV["VIRALIFT_LLM_ENABLED"]
    return {
        "path": str(settings_path()),
        "ncbi_email": data.get("ncbi_email") or _STARTUP_ENV["NCBI_EMAIL"] or "",
        "ncbi_api_key": _secret_view("ncbi_api_key", data),
        "llm_enabled": bool(data["llm_enabled"]) if "llm_enabled" in data
        else str(llm_env or "").strip().lower() in {"1", "true", "yes", "on"},
        "openai_api_key": _secret_view("openai_api_key", data),
        "llm_model": data.get("llm_model") or _STARTUP_ENV["VIRALIFT_LLM_MODEL"] or DEFAULT_MODEL,
    }


EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def update(body: Dict[str, Any]) -> Dict[str, Any]:
    """Change the fields present in ``body``. A secret sent as "" is removed."""
    data = load()
    for field in TEXT_FIELDS + SECRET_FIELDS:
        if field not in body:
            continue
        value = str(body[field] or "").strip()
        if field == "ncbi_email" and value and not EMAIL.match(value):
            raise ValueError("That does not look like an email address.")
        if value:
            data[field] = value
        else:
            data.pop(field, None)
    for field in BOOL_FIELDS:
        if field in body:
            data[field] = bool(body[field])
    _write(data)
    apply(data)
    return view()


def ncbi() -> Dict[str, Optional[str]]:
    """The NCBI email and key a crawler request falls back to."""
    return {
        "email": os.environ.get("NCBI_EMAIL") or None,
        "api_key": os.environ.get("NCBI_API_KEY") or None,
    }


# ── updates ──────────────────────────────────────────────────────────────

def _version(text: str):
    parts = re.findall(r"\d+", str(text or ""))[:3]
    return tuple(int(p) for p in parts + ["0"] * (3 - len(parts)))


def check_update(current: str) -> Dict[str, Any]:
    """Compare this version with the newest published release (latest.json)."""
    result: Dict[str, Any] = {"current": current, "latest": None, "available": False, "url": RELEASES_URL}
    request = urllib.request.Request(UPDATE_URL, headers={"User-Agent": f"ViraLift/{current}"})
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            info = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        # 404: nothing published yet, so this version is the newest there is.
        if error.code != 404:
            result["error"] = f"GitHub answered {error.code}."
        return result
    except (urllib.error.URLError, OSError, ValueError) as error:
        result["error"] = f"Could not reach GitHub ({getattr(error, 'reason', error)})."
        return result
    latest = str(info.get("version") or "").lstrip("v")
    result["latest"] = latest or None
    result["notes"] = info.get("notes") or ""
    result["published"] = info.get("pub_date")
    result["available"] = bool(latest) and _version(latest) > _version(current)
    return result


# ── key tests ────────────────────────────────────────────────────────────

NCBI_EINFO = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/einfo.fcgi"


def _error_text(error: urllib.error.HTTPError) -> str:
    """The message a service puts in its JSON error body, if any."""
    try:
        body = json.loads(error.read().decode("utf-8", "replace") or "{}")
    except (OSError, ValueError):
        return ""
    detail = body.get("error")
    if isinstance(detail, dict):
        detail = detail.get("message")
    return str(detail or "")[:160]


def test_key(body: Dict[str, Any]) -> Dict[str, Any]:
    """Check an NCBI or OpenAI key: the one typed (not saved yet) or the saved one."""
    service = body.get("service")
    typed = str(body.get("key") or "").strip()
    if service == "ncbi":
        key = typed or os.environ.get("NCBI_API_KEY") or ""
        if not key:
            return {"ok": False, "message": "No API key to test."}
        query = urllib.parse.urlencode({"db": "nuccore", "retmode": "json", "tool": "viralift", "api_key": key,
                                        **({"email": os.environ["NCBI_EMAIL"]} if os.environ.get("NCBI_EMAIL") else {})})
        request = urllib.request.Request(f"{NCBI_EINFO}?{query}", headers={"User-Agent": "ViraLift"})
        name = "NCBI"
    elif service == "openai":
        key = typed or os.environ.get("OPENAI_API_KEY") or ""
        if not key:
            return {"ok": False, "message": "No API key to test."}
        model = str(body.get("model") or os.environ.get("VIRALIFT_LLM_MODEL") or DEFAULT_MODEL)
        endpoint = os.environ.get("VIRALIFT_LLM_ENDPOINT", "https://api.openai.com/v1/responses")
        base = endpoint.rsplit("/", 1)[0]
        request = urllib.request.Request(f"{base}/models/{urllib.parse.quote(model)}",
                                         headers={"Authorization": f"Bearer {key}", "User-Agent": "ViraLift"})
        name = "OpenAI"
    else:
        raise ValueError("Unknown service.")
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            data = json.loads(response.read().decode("utf-8", "replace") or "{}")
    except urllib.error.HTTPError as error:
        text = _error_text(error)
        if error.code in (400, 401, 403) and service == "ncbi":
            return {"ok": False, "message": "NCBI rejected the key."}
        if error.code in (401, 403):
            return {"ok": False, "message": "OpenAI rejected the key."}
        if error.code == 404 and service == "openai":
            return {"ok": False, "message": f"Key works, but model {model} was not found."}
        if error.code == 429:
            return {"ok": True, "message": f"Key works ({text or 'rate limited'})."}
        return {"ok": False, "message": f"{name} answered {error.code}" + (f": {text}" if text else ".")}
    except (urllib.error.URLError, OSError, ValueError) as error:
        return {"ok": False, "message": f"Could not reach {name}. Check the internet connection."}
    if service == "ncbi" and isinstance(data, dict) and data.get("error"):
        return {"ok": False, "message": "NCBI rejected the key."}
    return {"ok": True, "message": "Key works." if service == "ncbi" else f"Key works · {model} available."}
