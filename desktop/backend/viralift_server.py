"""Entry point of the frozen backend the desktop app starts (PyInstaller).

Same as `python -m web`; the desktop app passes --port, --exact-port and
--watch-stdin, and puts its bundled BLAST+ on PATH.
"""
import multiprocessing
import sys

from web.__main__ import main

if __name__ == "__main__":
    multiprocessing.freeze_support()
    sys.exit(main())
