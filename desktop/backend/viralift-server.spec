# PyInstaller spec for the desktop app's backend (one folder, not one file: it
# starts instantly, where a one-file build unpacks itself on every launch).
#   cd <repo> && pyinstaller desktop/backend/viralift-server.spec --distpath desktop/build --workpath desktop/build/.pyi
# Output: desktop/build/backend/viralift-server[.exe] + _internal/
import glob
import os
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

ROOT = os.path.abspath(os.path.join(SPECPATH, "..", ".."))

# Configs bundled as the defaults a new user's data folder is seeded from
# (app/src/paths.py). Saved references are personal: never bundled.
datas = [(path, "app/config") for path in glob.glob(os.path.join(ROOT, "app", "config", "*.json"))]
datas.append((os.path.join(ROOT, "frontend", "dist"), "frontend/dist"))
# Biopython's data files: the BLOSUM62 matrix the annotation check aligns with.
datas += collect_data_files("Bio")
datas += collect_data_files("certifi")   # CA bundle; see viralift_server.py

hiddenimports = (
    collect_submodules("app")
    + collect_submodules("web")
    + collect_submodules("gbcrawler")
    + collect_submodules("uvicorn")
    # The Streamlit-free parts of ui/ the backend uses; ui/ as a whole pulls in Streamlit.
    + ["ui", "ui.name_review", "ui.reference_library", "ui.fasta_names"]
)
hiddenimports = [m for m in hiddenimports if ".tests" not in m]

a = Analysis(
    [os.path.join(SPECPATH, "viralift_server.py")],
    pathex=[ROOT],
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=["streamlit", "pandas", "cryptography", "matplotlib", "tkinter", "IPython", "jupyter", "notebook", "pytest", "pysam"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="viralift-server",
    console=True,          # its window is never shown: the desktop app starts it hidden
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="backend", upx=False)
