"""Entry point of the frozen backend the desktop app starts (PyInstaller).

Same as `python -m web`; the desktop app passes --port, --exact-port and
--watch-stdin, and puts its bundled BLAST+ on PATH.
"""
import multiprocessing
import os
import sys

import certifi

from web.__main__ import main

if __name__ == "__main__":
    multiprocessing.freeze_support()
    # The bundled Python has no CA store of its own (on macOS it looks for one
    # that only exists on the build machine), so HTTPS to GitHub, NCBI and the
    # LLM API failed with CERTIFICATE_VERIFY_FAILED. Use certifi's bundle.
    os.environ.setdefault("SSL_CERT_FILE", certifi.where())
    # Windows consoles and pipes default to a legacy code page; never let a
    # log line with a non-ASCII character (gene names, paths) crash the server.
    for stream in (sys.stdout, sys.stderr):
        if stream is not None and hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
