"""Feedback goes to the service the way Apps Script expects: a POST with the
key, answered by a redirect to the result."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from web import feedback

PNG = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="


@pytest.fixture
def service(monkeypatch):
    seen = {}
    key = feedback.FEEDBACK_KEY      # what the deployed script expects

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            seen["body"] = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            seen["type"] = self.headers["Content-Type"]
            self.send_response(302)
            self.send_header("Location", "/result")
            self.end_headers()

        def do_GET(self):
            ok = seen["body"].get("key") == key
            out = json.dumps({"ok": True, "id": "r1"} if ok else {"ok": False, "error": "Not accepted."}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(out)

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("VIRALIFT_FEEDBACK_URL", f"http://127.0.0.1:{server.server_port}/exec")
    yield seen
    server.shutdown()


def test_feedback_is_forwarded(service):
    out = feedback.send({"type": "alias", "message": "Add GP5b", "email": "a@b.org", "images": [PNG, "not an image"], "page": "#/aliases/PRRSV"}, "0.4.0")
    assert out == {"ok": True, "id": "r1"}
    body = service["body"]
    assert body["type"] == "alias" and body["message"] == "Add GP5b" and body["email"] == "a@b.org"
    assert body["images"] == [{"data": PNG}]                  # the bad one is dropped
    assert body["app"]["version"] == "0.4.0" and body["app"]["page"] == "#/aliases/PRRSV" and body["log"] == ""
    assert service["type"].startswith("text/plain")


def test_refusals_and_off(service, monkeypatch):
    with pytest.raises(ValueError, match="Write a message"):
        feedback.send({"message": "  "}, "0.4.0")
    monkeypatch.setattr(feedback, "FEEDBACK_KEY", "wrong")
    with pytest.raises(ValueError, match="Not accepted"):
        feedback.send({"message": "hi"}, "0.4.0")
    monkeypatch.setenv("VIRALIFT_FEEDBACK_URL", "")         # off
    assert not feedback.configured()
    with pytest.raises(ValueError, match="not set up"):
        feedback.send({"message": "hi"}, "0.4.0")
