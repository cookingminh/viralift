"""Where ViraLift keeps the files a user changes.

Two layouts:

* **Repo / Docker / CLI (default).** Nothing is set: alias configs, the
  registry and saved references stay in ``app/config``, results in
  ``output/`` and logs in ``logs/`` at the repo root, exactly as before. The
  Docker image bind-mounts those folders, and validation reads the committed
  configs, so neither changes.

* **Desktop / web app.** ``VIRALIFT_DATA_DIR`` points at a per-user folder
  (the web server sets it to :func:`default_user_data_dir` unless told
  otherwise). Everything the user edits lives there, outside the installed
  app, so an update that replaces the app folder never touches it:

      <data>/config/      alias configs, virus_alias_registry.json,
                          references/, backups/, export_settings.json
      <data>/output/      crawler downloads, exports
      <data>/logs/        viralift.log

  :func:`ensure_data_dir` seeds ``config/`` from the configs bundled with the
  app on first start, and on later starts adds viruses a new version ships
  without overwriting anything the user already has.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path
from typing import Dict, List, Optional

APP_DIR = Path(__file__).resolve().parents[1]          # app/
REPO_ROOT = APP_DIR.parent
BUNDLED_CONFIG_DIR = APP_DIR / "config"
REGISTRY_NAME = "virus_alias_registry.json"
ENV_VAR = "VIRALIFT_DATA_DIR"

# Bundled files that are not a user's working configs and are never seeded.
_NOT_SEEDED = ("gold_frozen",)


def default_user_data_dir(app_name: str = "ViraLift") -> Path:
    """The usual per-user application-data folder on each OS."""
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / app_name
    if os.name == "nt":
        base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
        return Path(base) / app_name
    base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(base) / app_name.lower()


def data_dir() -> Optional[Path]:
    value = os.environ.get(ENV_VAR, "").strip()
    return Path(value).expanduser().resolve() if value else None


DATA_DIR = data_dir()
if DATA_DIR is not None:
    CONFIG_DIR = DATA_DIR / "config"
    OUTPUT_DIR = DATA_DIR / "output"
    LOG_DIR = DATA_DIR / "logs"
else:
    CONFIG_DIR = BUNDLED_CONFIG_DIR
    OUTPUT_DIR = REPO_ROOT / "output"
    LOG_DIR = REPO_ROOT / "logs"

REGISTRY_PATH = CONFIG_DIR / REGISTRY_NAME
REFERENCE_DIR = CONFIG_DIR / "references"


def _read_registry(path: Path) -> Dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"viruses": []}


def _portable(entry: Dict) -> Dict:
    """A registry entry whose alias_config is a bare file name, resolved next
    to the registry wherever the data folder is."""
    entry = dict(entry)
    if entry.get("alias_config"):
        entry["alias_config"] = Path(entry["alias_config"]).name
    return entry


def ensure_data_dir(version: str = "") -> List[str]:
    """Create the per-user data folder and seed it. Returns what was added.

    Only acts when ``VIRALIFT_DATA_DIR`` is set. Existing files are never
    overwritten wholesale: a newer bundled alias pack is merged into the
    user's configs by app/src/alias/alias_pack.py, which keeps every change
    the user made and records conflicts for the Alias manager.
    """
    if DATA_DIR is None:
        return []
    added: List[str] = []
    for folder in (CONFIG_DIR, OUTPUT_DIR, LOG_DIR, REFERENCE_DIR):
        folder.mkdir(parents=True, exist_ok=True)

    for source in sorted(BUNDLED_CONFIG_DIR.glob("*.json")):
        if source.name == REGISTRY_NAME or any(tag in source.name for tag in _NOT_SEEDED):
            continue
        target = CONFIG_DIR / source.name
        if not target.exists():
            shutil.copyfile(source, target)
            added.append(source.name)

    # Saved references from a repo checkout come along on first start only.
    bundled_refs = BUNDLED_CONFIG_DIR / "references"
    if bundled_refs.is_dir() and not any(REFERENCE_DIR.iterdir()):
        for source in bundled_refs.iterdir():
            if source.is_file():
                shutil.copyfile(source, REFERENCE_DIR / source.name)
                added.append(f"references/{source.name}")

    bundled = _read_registry(BUNDLED_CONFIG_DIR / REGISTRY_NAME)
    if REGISTRY_PATH.exists():
        registry = _read_registry(REGISTRY_PATH)
        known = {str(e.get("virus_name", "")).lower() for e in registry.get("viruses", [])}
        new = [_portable(e) for e in bundled.get("viruses", []) if str(e.get("virus_name", "")).lower() not in known]
        if new:
            registry.setdefault("viruses", []).extend(new)
            REGISTRY_PATH.write_text(json.dumps(registry, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            added += [f"registry:{e.get('virus_name')}" for e in new]
    else:
        registry = {**bundled, "viruses": [_portable(e) for e in bundled.get("viruses", [])]}
        REGISTRY_PATH.write_text(json.dumps(registry, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        added.append(REGISTRY_NAME)

    _sync_alias_pack(bundled, version, seeded=[a for a in added if a.endswith(".json") and "/" not in a])
    return added


def _sync_alias_pack(bundled_registry: Dict, version: str, seeded: List[str]) -> None:
    """Merge a newer bundled alias pack into the user's configs and keywords."""
    from app.src.alias import alias_pack
    from app.src.alias.alias_manager import save_validated_alias_config

    files = [p.name for p in sorted(BUNDLED_CONFIG_DIR.glob("*.json"))
             if p.name != REGISTRY_NAME and not any(tag in p.name for tag in _NOT_SEEDED)]
    try:
        alias_pack.sync(BUNDLED_CONFIG_DIR, CONFIG_DIR, files, seeded, version, save_validated_alias_config)
    except Exception as error:  # never block start-up on the merge
        print(f"Alias pack merge skipped: {error}", flush=True)
        return

    # Registry keywords: the pack's additions and removals, matched by config file.
    base_path = alias_pack.pack_dir(CONFIG_DIR) / REGISTRY_NAME
    base = {Path(str(e.get("alias_config", ""))).name: e for e in _read_registry(base_path).get("viruses", [])} if base_path.exists() else None
    registry = _read_registry(REGISTRY_PATH)
    changed = False
    for entry in bundled_registry.get("viruses", []):
        file = Path(str(entry.get("alias_config", ""))).name
        mine = next((e for e in registry.get("viruses", []) if Path(str(e.get("alias_config", ""))).name == file), None)
        if mine is None:
            continue
        old = None if base is None else (base.get(file) or {}).get("keywords")
        if base is not None and file not in base:
            old = []
        merged = alias_pack.merge_keywords(old, entry.get("keywords", []), mine.get("keywords", []))
        if merged != mine.get("keywords", []):
            mine["keywords"] = merged
            changed = True
    if changed:
        REGISTRY_PATH.write_text(json.dumps(registry, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    alias_pack.write_json(base_path, bundled_registry)
