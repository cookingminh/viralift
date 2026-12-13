"""Start the ViraLift web app:  python -m web  [--port 8765] [--data-dir PATH] [--open]

User data (alias configs, saved references, exports, logs) lives in a per-user
folder outside the app (app/src/paths.py), unless --data-dir points elsewhere
or --repo-data keeps the old in-repo layout.

The desktop app (desktop/) runs this same entry point, frozen with PyInstaller,
with --watch-stdin: the backend exits as soon as the desktop app is gone.
"""
from __future__ import annotations

import argparse
import importlib
import os
import socket
import sys
import threading
import webbrowser


def _free_port(host: str, preferred: int) -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        if sock.connect_ex(("127.0.0.1", preferred)) != 0:
            return preferred
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((host if host not in ("0.0.0.0", "::") else "127.0.0.1", 0))
        return sock.getsockname()[1]


WILDCARD_HOSTS = ("0.0.0.0", "::", "")


def _allowed_hosts(host: str, extra) -> list:
    """Host names the app answers to (web/security.py): this computer, the
    address it listens on, and --allowed-host. Listening on every address with
    no --allowed-host answers to any name, as the lab reaches it by IP."""
    from web.security import ANY, LOOPBACK
    if host in WILDCARD_HOSTS and not extra:
        return [ANY]
    names = list(LOOPBACK)
    if host not in WILDCARD_HOSTS:
        names.append(host)
    return names + list(extra)


def _windows_stdin_pipe_handle():
    """The Win32 handle of stdin when it is an anonymous pipe, else None."""
    try:
        import ctypes
        import msvcrt
        handle = msvcrt.get_osfhandle(sys.stdin.fileno())
        FILE_TYPE_PIPE = 3
        if ctypes.windll.kernel32.GetFileType(ctypes.c_void_p(handle)) == FILE_TYPE_PIPE:
            return handle
    except Exception:
        pass
    return None


def _exit_when_stdin_closes() -> None:
    """The desktop app holds our stdin open; EOF means it quit or crashed.

    On Windows a thread blocked in ReadFile on a synchronous pipe stalls other
    threads that touch the same handle, so there the pipe is polled with
    PeekNamedPipe instead of read; it fails once the writing end is gone.
    """
    handle = _windows_stdin_pipe_handle() if os.name == "nt" else None

    def watch_blocking() -> None:
        try:
            while sys.stdin.read(1024):
                pass
        except Exception:
            pass
        os._exit(0)

    def watch_windows_pipe() -> None:
        import ctypes
        import time
        from ctypes import wintypes
        peek = ctypes.windll.kernel32.PeekNamedPipe
        fd = sys.stdin.fileno()
        while True:
            available = wintypes.DWORD(0)
            if not peek(ctypes.c_void_p(handle), None, 0, None, ctypes.byref(available), None):
                os._exit(0)                     # broken pipe: the app is gone
            if available.value:
                os.read(fd, available.value)    # never blocks: the bytes are there
            time.sleep(0.5)

    target = watch_windows_pipe if handle is not None else watch_blocking
    threading.Thread(target=target, name="viralift-parent-watch", daemon=True).start()


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(prog="python -m web", description="Run the ViraLift web app.")
    parser.add_argument("--host", default="127.0.0.1", help="Address to listen on (default: this computer only).")
    parser.add_argument("--allowed-host", action="append", default=[], metavar="NAME",
                        help="Also answer to this host name, e.g. the server's name on the network (repeatable).")
    parser.add_argument("--port", type=int, default=8765, help="Port; a free one is picked if it is taken.")
    parser.add_argument("--data-dir", help="Folder for your alias configs, references, exports and logs.")
    parser.add_argument("--repo-data", action="store_true", help="Keep data in app/config, output/ and logs/ as before.")
    parser.add_argument("--open", action="store_true", help="Open the app in the browser.")
    parser.add_argument("--reload", action="store_true", help="Restart on code changes (development).")
    parser.add_argument("--exact-port", action="store_true", help="Fail instead of picking another port (desktop app).")
    parser.add_argument("--watch-stdin", action="store_true", help="Exit when stdin closes (desktop app).")
    args = parser.parse_args(argv)

    if args.watch_stdin:
        _exit_when_stdin_closes()

    # app/src/paths.py reads VIRALIFT_DATA_DIR once, at import: settle it first,
    # then reload, before anything else under app/ is imported.
    from app.src import paths
    if args.data_dir:
        os.environ["VIRALIFT_DATA_DIR"] = args.data_dir
    elif not args.repo_data and not os.environ.get("VIRALIFT_DATA_DIR"):
        os.environ["VIRALIFT_DATA_DIR"] = str(paths.default_user_data_dir())
    paths = importlib.reload(paths)

    from web import __version__
    from web.security import ANY, ENV
    allowed = _allowed_hosts(args.host, args.allowed_host)
    os.environ[ENV] = ",".join(allowed)
    added = paths.ensure_data_dir(os.environ.get("VIRALIFT_VERSION") or __version__)
    port = args.port if args.exact_port else _free_port(args.host, args.port)
    url = f"http://{'127.0.0.1' if args.host in ('0.0.0.0', '::') else args.host}:{port}"
    print(f"ViraLift · {url}", flush=True)
    print(f"Data folder: {paths.DATA_DIR or 'app/config (in the repo)'}" + (f" · seeded {len(added)} file(s)" if added else ""), flush=True)
    if allowed == [ANY]:
        print("Answering to any host name: add --allowed-host NAME to limit it to this server's names.", flush=True)
    if args.open:
        threading.Timer(1.2, lambda: webbrowser.open(url)).start()

    import uvicorn
    if args.reload:
        uvicorn.run("web.api:app", host=args.host, port=port, reload=True, log_level="warning")
    else:
        from web.api import app
        uvicorn.run(app, host=args.host, port=port, log_level="warning")


if __name__ == "__main__":
    sys.exit(main())
