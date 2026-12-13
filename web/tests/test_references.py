"""Setup with one list of references: one reference or several, from files
or the saved library, without a mode switch. Runs in a fresh data folder."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "app" / "data" / "PRRS"
QUERY = DATA / "PRRSV_test.gb"
REF_A = DATA / "PRRS_ref_test.gb"
REF_B = DATA / "PRRS_MT746146_Anno.gb"

pytestmark = pytest.mark.skipif(not all(p.exists() for p in (QUERY, REF_A, REF_B)), reason="PRRSV test data not present")

SCRIPT = r'''
import json, sys
from app.src.paths import ensure_data_dir
ensure_data_dir()
from fastapi.testclient import TestClient
from web.api import app
c = TestClient(app, base_url="http://127.0.0.1")  # web/security.py answers to this computer only
query, ref_a, ref_b = sys.argv[1:4]
out = {}
def ok(r):
    assert r.status_code < 300, (r.status_code, r.text[:400])
    return r.json()
def refs(s):
    return [r["name"] for r in s["refs"]]
run = ok(c.post("/api/runs", json={}))["id"]
s = ok(c.post(f"/api/runs/{run}/query", files={"file": ("q.gb", open(query, "rb"))}))
out["empty"] = [s["mode"], refs(s), s["ready"]]

s = ok(c.post(f"/api/runs/{run}/references", files={"files": ("a.gb", open(ref_a, "rb"))}))
out["one"] = [s["mode"], refs(s), s["ready"], len(s["preview"]["genes"])]

s = ok(c.post(f"/api/runs/{run}/references", files={"files": ("b.gb", open(ref_b, "rb"))}))
out["two"] = [s["mode"], refs(s), s["ready"], len(s["multi"]["cards"]), s["problems"]]

second = s["refs"][1]["key"]
s = ok(c.put(f"/api/runs/{run}/setup", json={"main": second}))
out["main"] = refs(s)

s = ok(c.put(f"/api/runs/{run}/setup", json={"ref_keys": [second]}))
out["removed"] = [s["mode"], refs(s), s["ready"]]

# one file holding two records gives two references
both = open(ref_a).read().rstrip() + "\n" + open(ref_b).read()
s = ok(c.put(f"/api/runs/{run}/setup", json={"ref_keys": []}))
s = ok(c.post(f"/api/runs/{run}/references", files={"files": ("both.gb", both.encode())}))
out["split"] = [s["mode"], len(s["refs"])]

# a query file dropped as a reference is refused
r = c.post(f"/api/runs/{run}/references", files={"files": ("q.gb", open(query, "rb"))})
out["query_as_ref"] = [r.status_code, r.json().get("detail") or r.json().get("message") or r.text]

st = ok(c.post(f"/api/runs/{run}/continue"))
out["continue"] = [st["stage"], st["several"]]
print(json.dumps(out))
'''


def test_references_one_list(tmp_path):
    env = {**os.environ, "VIRALIFT_DATA_DIR": str(tmp_path / "data"), "PYTHONPATH": str(ROOT)}
    proc = subprocess.run([sys.executable, "-c", SCRIPT, str(QUERY), str(REF_A), str(REF_B)], cwd=ROOT, env=env,
                          capture_output=True, text=True, timeout=600)
    assert proc.returncode == 0, proc.stderr[-2000:]
    out = json.loads(proc.stdout.strip().splitlines()[-1])
    assert out["empty"] == ["one", [], False]
    mode, names, ready, genes = out["one"]
    assert (mode, len(names), ready, genes) == ("one", 1, True, 9)
    mode, names, ready, cards, problems = out["two"]
    assert (mode, len(names), cards, problems, ready) == ("several", 2, 2, [], True)
    assert out["main"] == [names[1], names[0]]
    assert out["removed"] == ["one", [names[1]], True]
    assert out["split"] == ["several", 2]
    status, message = out["query_as_ref"]
    assert status == 400 and "query file" in str(message)
    assert out["continue"][1] is True
