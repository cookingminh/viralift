"""In-app feedback: the Feedback dialog posts here, and this forwards it to
the ViraLift feedback service (a Google Apps Script web app, feedback/Code.gs),
which emails it to the team with its images and logs it in a Google Sheet.

Only what the user sees in the dialog is sent: their message, an optional
reply address, the images they kept, the app version and OS, the page they
were on and, if they ticked it, the end of the app log. Never sequences or
GenBank files.
"""
from __future__ import annotations

import json
import os
import platform
import re
import urllib.error
import urllib.request
from typing import Any, Dict

# The deployed Apps Script web app (".../exec"). Empty: feedback is off and the
# button is hidden. VIRALIFT_FEEDBACK_URL overrides it (set it empty to turn
# feedback off, or to another deployment to test).
FEEDBACK_URL = "https://script.google.com/macros/s/AKfycbw5SzPNgJsKwAFKgZBV9D33XwcPg_n-DIRJ987_x-S6he50zSmvWfe6ZbKGX_Qn3blLaw/exec"
# Must match APP_KEY in feedback/Code.gs. Ships inside the app, so not a secret.
FEEDBACK_KEY = "vlfb_hykP3ueCtb9HgED9lbEkdmij"

TYPES = {"bug", "alias", "idea"}
MAX_IMAGES = 4
MAX_IMAGE_CHARS = 6_000_000            # base64 of ~4.5 MB
DATA_URL = re.compile(r"^data:image/(png|jpeg|webp);base64,[A-Za-z0-9+/=]+$")


def url() -> str:
    value = os.environ.get("VIRALIFT_FEEDBACK_URL")
    return (FEEDBACK_URL if value is None else value).strip()


def configured() -> bool:
    return bool(url())


def _log_tail(lines: int = 300) -> str:
    from app.src.paths import LOG_DIR
    path = LOG_DIR / "viralift.log"
    try:
        return "\n".join(path.read_text(encoding="utf-8", errors="replace").splitlines()[-lines:])
    except OSError:
        return ""


def send(body: Dict[str, Any], version: str) -> Dict[str, Any]:
    if not configured():
        raise ValueError("Feedback is not set up in this build.")
    message = str(body.get("message") or "").strip()
    if not message:
        raise ValueError("Write a message first.")
    images = [str(i) for i in (body.get("images") or [])][:MAX_IMAGES]
    images = [i for i in images if len(i) <= MAX_IMAGE_CHARS and DATA_URL.match(i)]
    payload = {
        "key": FEEDBACK_KEY,
        "type": body.get("type") if body.get("type") in TYPES else "bug",
        "message": message[:5000],
        "email": str(body.get("email") or "").strip()[:200],
        "app": {
            "version": version,
            "os": f"{platform.system()} {platform.release()} ({platform.machine()})",
            "desktop": os.environ.get("VIRALIFT_DESKTOP") == "1",
            "page": str(body.get("page") or "")[:200],
        },
        "images": [{"data": i} for i in images],
        "log": _log_tail() if body.get("include_log") else "",
    }
    request = urllib.request.Request(
        url(),
        data=json.dumps(payload).encode("utf-8"),
        # text/plain keeps Apps Script from needing a CORS preflight and reads
        # the same through e.postData.contents.
        headers={"Content-Type": "text/plain;charset=utf-8", "User-Agent": f"ViraLift/{version}"},
        method="POST",
    )
    try:
        # Apps Script answers a POST with a redirect to the result, which
        # urllib follows with a GET.
        with urllib.request.urlopen(request, timeout=45) as response:
            answer = json.loads(response.read().decode("utf-8", "replace") or "{}")
    except urllib.error.HTTPError as error:
        raise ValueError(f"The feedback service answered {error.code}. Try again later.") from None
    except (urllib.error.URLError, OSError):
        raise ValueError("Could not reach the feedback service. Check the internet connection.") from None
    except ValueError:
        raise ValueError("The feedback service gave an unexpected answer.") from None
    if not answer.get("ok"):
        raise ValueError(answer.get("error") or "The feedback service refused the report.")
    return {"ok": True, "id": answer.get("id")}
