"""Start the frozen backend the way the desktop app does and check it answers.

    python desktop/scripts/smoke_backend.py

Checks: the server starts within three minutes, finds the bundled tblastn, seeds a
fresh data folder with the bundled alias configs, serves the UI, and can verify
HTTPS certificates (the update check reaches GitHub).
"""
from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

BUILD = Path(__file__).resolve().parents[1] / "build"


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def get(url: str):
    with urllib.request.urlopen(url, timeout=5) as response:
        body = response.read()
        return json.loads(body) if response.headers.get_content_type() == "application/json" else body.decode()


def main() -> None:
    exe = BUILD / "backend" / ("viralift-server.exe" if os.name == "nt" else "viralift-server")
    port = free_port()
    env = {**os.environ, "PATH": str(BUILD / "blast") + os.pathsep + os.environ.get("PATH", "")}
    with tempfile.TemporaryDirectory() as data:
        process = subprocess.Popen(
            [str(exe), "--port", str(port), "--exact-port", "--watch-stdin", "--data-dir", data],
            stdin=subprocess.PIPE, env=env,
        )
        try:
            base = f"http://127.0.0.1:{port}"
            info = None
            started = time.monotonic()
            for _ in range(360):
                try:
                    info = get(base + "/api/app")
                    break
                except Exception:
                    if process.poll() is not None:
                        raise SystemExit(f"backend exited with {process.returncode}")
                    time.sleep(0.5)
            if info is None:
                raise SystemExit("backend did not answer in 180 s")
            print(f"answered after {time.monotonic() - started:.1f} s")
            print("app:", info)
            assert info["blast"], "bundled tblastn not found on PATH"
            viruses = get(base + "/api/aliases")
            print("viruses:", [v["virus"] for v in viruses])
            assert viruses, "no alias configs were seeded"
            page = get(base + "/")
            assert "<div id=\"root\">" in page, "UI not served"
            update = get(base + "/api/update")
            print("update:", update)
            # A network hiccup is not the build's fault; a certificate error is.
            assert "CERTIFICATE" not in str(update.get("error") or ""), "HTTPS certificates not found"
            print("smoke test passed")
        finally:
            process.stdin.close()   # the backend exits when its stdin closes
            try:
                process.wait(timeout=15)
            except subprocess.TimeoutExpired:
                process.kill()
                raise SystemExit("backend did not exit when stdin closed")


if __name__ == "__main__":
    sys.exit(main())
