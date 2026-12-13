"""Keep the local web app local.

The backend listens on 127.0.0.1, but any web page the user has open can still
make their browser send requests to it:

- DNS rebinding: a page on evil.example points its own name at 127.0.0.1 and
  then reads our API as if it were same-origin. The browser still sends
  Host: evil.example, so answering only to the names this app is served
  under stops it.
- Cross-site requests: a page can post a form, or fetch() without reading the
  answer, to http://127.0.0.1:8765/api/... to change settings or delete a
  saved reference. Browsers send Origin (and Sec-Fetch-Site) with those, so
  changes are refused unless they come from the app's own pages.

Allowed host names come from VIRALIFT_ALLOWED_HOSTS (comma-separated), which
`python -m web` sets from --host and --allowed-host; unset means this computer
only. "*" switches the Host check off (serving on the network without naming
the host); the Origin check stays on.
"""
from __future__ import annotations

import json
import os
from typing import Iterable, Optional, Tuple
from urllib.parse import urlsplit

ENV = "VIRALIFT_ALLOWED_HOSTS"
LOOPBACK = ("127.0.0.1", "localhost", "::1")
ANY = "*"
UNSAFE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})


def hostname(value: Optional[str]) -> Optional[str]:
    """The bare, lower-case host name of a Host header, an Origin or a name.

    '127.0.0.1:8765' → '127.0.0.1', '[::1]:8765' → '::1',
    'http://localhost:5173' → 'localhost', 'null' or '' → None.
    """
    if not value:
        return None
    value = value.strip()
    if value == ANY:
        return ANY
    try:
        parts = urlsplit(value if "//" in value else "//" + value)
        return parts.hostname or None
    except ValueError:
        return None


def allowed_from_env() -> frozenset:
    raw = os.environ.get(ENV, "")
    names = {hostname(part) for part in raw.split(",")} - {None}
    return frozenset(names or LOOPBACK)


def refusal(method: str, host: Optional[str], origin: Optional[str],
            fetch_site: Optional[str], allowed: Iterable[str]) -> Optional[Tuple[int, str]]:
    """(status, message) when the request must be refused, else None."""
    allowed = frozenset(allowed)
    host_name = hostname(host)
    if ANY not in allowed and host_name not in allowed:
        return 400, (f"ViraLift is not served under the name {host_name or '(none)'!r}. "
                     f"Start it with --allowed-host {host_name or 'NAME'} to allow it.")
    if method.upper() not in UNSAFE_METHODS:
        return None
    if (fetch_site or "").lower() == "cross-site":
        return 403, "Changes must come from the ViraLift app itself."
    if origin is not None:
        origin_name = hostname(origin)
        if origin_name is None or (origin_name != host_name and origin_name not in allowed):
            return 403, "Changes must come from the ViraLift app itself."
    return None


class LocalOnly:
    """ASGI middleware applying refusal() to every HTTP and websocket request.

    allowed=None reads VIRALIFT_ALLOWED_HOSTS on each request, so the setting
    also reaches the worker process `python -m web --reload` starts.
    """

    def __init__(self, app, allowed: Optional[Iterable[str]] = None) -> None:
        self.app = app
        self.allowed = frozenset(allowed) if allowed is not None else None

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return
        headers = {}
        for key, value in scope.get("headers") or ():
            headers.setdefault(key.decode("latin-1").lower(), value.decode("latin-1"))
        # A websocket handshake is a GET that CORS does not protect: check its
        # Origin as for a change.
        method = "POST" if scope["type"] == "websocket" else scope.get("method", "GET")
        refused = refusal(method, headers.get("host"), headers.get("origin"),
                          headers.get("sec-fetch-site"),
                          self.allowed if self.allowed is not None else allowed_from_env())
        if refused is None:
            await self.app(scope, receive, send)
        elif scope["type"] == "websocket":
            await send({"type": "websocket.close", "code": 1008})
        else:
            status, message = refused
            body = json.dumps({"error": message}).encode()
            await send({"type": "http.response.start", "status": status,
                        "headers": [(b"content-type", b"application/json"),
                                    (b"content-length", str(len(body)).encode())]})
            await send({"type": "http.response.body", "body": body})
