"""Per-user data folder (app/src/paths.py): seeded once, never overwritten."""
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def _run(data_dir: Path, code: str) -> str:
    env = {**os.environ, "VIRALIFT_DATA_DIR": str(data_dir), "PYTHONPATH": str(ROOT)}
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True, check=True)
    return out.stdout.strip()


def test_seeds_configs_and_portable_registry(tmp_path):
    data = tmp_path / "data"
    added = json.loads(_run(data, "import json; from app.src.paths import ensure_data_dir; print(json.dumps(ensure_data_dir()))"))
    assert "virus_alias_registry.json" in added
    assert (data / "config" / "prrsv_alias.json").is_file()
    assert not any("gold_frozen" in name for name in added)
    registry = json.loads((data / "config" / "virus_alias_registry.json").read_text())
    assert all("/" not in e["alias_config"] for e in registry["viruses"])
    for folder in ("output", "logs", "config/references"):
        assert (data / folder).is_dir()


def test_user_edits_survive_a_restart(tmp_path):
    data = tmp_path / "data"
    _run(data, "from app.src.paths import ensure_data_dir; ensure_data_dir()")
    config = data / "config" / "prrsv_alias.json"
    config.write_text('{"edited": true}')
    registry_path = data / "config" / "virus_alias_registry.json"
    registry = json.loads(registry_path.read_text())
    registry["viruses"] = [e for e in registry["viruses"] if e["virus_name"] != "JEV"]
    registry_path.write_text(json.dumps(registry))

    added = _run(data, "from app.src.paths import ensure_data_dir; print(ensure_data_dir())")
    assert config.read_text() == '{"edited": true}'
    # A virus the app ships but the user's registry lacks comes back.
    assert "registry:JEV" in added


def test_registry_resolves_to_the_users_copy(tmp_path):
    data = tmp_path / "data"
    path = _run(data, (
        "from app.src.paths import ensure_data_dir, REGISTRY_PATH; ensure_data_dir();"
        "from app.src.alias.alias_registry import load_alias_registry, get_alias_config_path_from_entry;"
        "e = load_alias_registry(REGISTRY_PATH)['viruses'][0];"
        "print(get_alias_config_path_from_entry(e, REGISTRY_PATH))"
    ))
    assert Path(path).parent == (data / "config").resolve()


def test_without_the_variable_nothing_moves():
    out = _run_plain("from app.src import paths; print(paths.CONFIG_DIR, paths.LOG_DIR, paths.ensure_data_dir())")
    config_dir, log_dir, added = out.split(" ", 2)
    assert Path(config_dir) == ROOT / "app" / "config"
    assert Path(log_dir) == ROOT / "logs"
    assert added == "[]"


def _run_plain(code: str) -> str:
    env = {k: v for k, v in os.environ.items() if k != "VIRALIFT_DATA_DIR"}
    env["PYTHONPATH"] = str(ROOT)
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True, check=True)
    return out.stdout.strip()
