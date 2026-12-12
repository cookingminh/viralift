"""Put NCBI BLAST+'s tblastn into desktop/build/blast/ for the desktop bundle.

The pipeline runs one BLAST+ program, `tblastn -subject …`, so only that binary
(plus the DLLs it needs on Windows) is bundled, from NCBI's official release —
the same version the Docker image pins (2.16.0), so results match.

    python desktop/scripts/fetch_blast.py                  # this machine's platform
    python desktop/scripts/fetch_blast.py --target windows-x64
    python desktop/scripts/fetch_blast.py --from /usr/local/bin/tblastn   # copy one you have
"""
from __future__ import annotations

import argparse
import io
import platform
import shutil
import stat
import subprocess
import sys
import tarfile
import urllib.request
from pathlib import Path

VERSION = "2.16.0"
BASE = f"https://ftp.ncbi.nlm.nih.gov/blast/executables/blast+/{VERSION}/"
OUT = Path(__file__).resolve().parents[1] / "build" / "blast"

# Archive names to try per target, the native one first. NCBI names macOS
# archives "macosx"; the Intel one also runs on Apple silicon under Rosetta.
ARCHIVES = {
    "macos-arm64": [f"ncbi-blast-{VERSION}+-aarch64-macosx.tar.gz", f"ncbi-blast-{VERSION}+-x64-macosx.tar.gz"],
    "macos-x64": [f"ncbi-blast-{VERSION}+-x64-macosx.tar.gz"],
    "windows-x64": [f"ncbi-blast-{VERSION}+-x64-win64.tar.gz"],
    "linux-x64": [f"ncbi-blast-{VERSION}+-x64-linux.tar.gz"],
    "linux-arm64": [f"ncbi-blast-{VERSION}+-aarch64-linux.tar.gz"],
}


def host_target() -> str:
    machine = platform.machine().lower()
    arch = "arm64" if machine in ("arm64", "aarch64") else "x64"
    system = {"darwin": "macos", "win32": "windows"}.get(sys.platform, "linux")
    return f"{system}-{arch}"


def wanted(name: str, windows: bool) -> bool:
    base = Path(name).name.lower()
    if "/bin/" not in name.replace("\\", "/"):
        return False
    return base in ("tblastn", "tblastn.exe") or (windows and base.endswith(".dll"))


def download(target: str) -> None:
    errors = []
    for archive in ARCHIVES[target]:
        url = BASE + archive
        try:
            print(f"Downloading {url}", flush=True)
            with urllib.request.urlopen(url, timeout=600) as response:
                data = response.read()
        except Exception as exc:  # try the next name
            errors.append(f"{archive}: {exc}")
            continue
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
            members = [m for m in tar.getmembers() if m.isfile() and wanted(m.name, target.startswith("windows"))]
            if not any(Path(m.name).name.lower().startswith("tblastn") for m in members):
                errors.append(f"{archive}: no tblastn inside")
                continue
            for member in members:
                source = tar.extractfile(member)
                target_path = OUT / Path(member.name).name
                target_path.write_bytes(source.read())
                target_path.chmod(0o755)
        print(f"BLAST+ {VERSION} ({archive}) -> {OUT}", flush=True)
        return
    raise SystemExit("Could not get tblastn:\n  " + "\n  ".join(errors))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--target", choices=sorted(ARCHIVES), default=host_target())
    parser.add_argument("--from", dest="source", help="Copy this tblastn instead of downloading.")
    args = parser.parse_args()

    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir(parents=True)
    if args.source:
        target = OUT / Path(args.source).name
        shutil.copy2(args.source, target)
        target.chmod(target.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        print(f"Copied {args.source} -> {target}")
    else:
        download(args.target)

    exe = OUT / ("tblastn.exe" if args.target.startswith("windows") else "tblastn")
    if args.target == host_target() or args.source:
        version = subprocess.run([str(exe), "-version"], capture_output=True, text=True, check=True).stdout.splitlines()[0]
        print(f"Checked: {version}")


if __name__ == "__main__":
    main()
