"""The web API end to end on the PRRSV test data: setup → names → run →
results → gene actions → export, plus the alias manager. Runs in a fresh
per-user data folder, so the repo's configs are never touched."""
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "app" / "data" / "PRRS"
QUERY = DATA / "PRRSV_test.gb"
REFERENCE = DATA / "PRRS_ref_test.gb"

pytestmark = pytest.mark.skipif(not (QUERY.exists() and REFERENCE.exists()), reason="PRRSV test data not present")

SCRIPT = r'''
import json, sys, time
from app.src.paths import ensure_data_dir
ensure_data_dir()
from fastapi.testclient import TestClient
from web.api import app
c = TestClient(app, base_url="http://127.0.0.1")  # web/security.py answers to this computer only
out = {}
def ok(r):
    assert r.status_code < 300, (r.status_code, r.text[:400])
    return r.json()
def wait(job):
    for _ in range(600):
        j = ok(c.get(f"/api/jobs/{job}"))
        if j["state"] != "running":
            return j
        time.sleep(0.2)
    raise AssertionError("job did not finish")
query, reference = sys.argv[1], sys.argv[2]
run = ok(c.post("/api/runs", json={}))["id"]
s = ok(c.post(f"/api/runs/{run}/query", files={"file": ("q.gb", open(query, "rb"))}))
out["query"] = s["query"]
s = ok(c.post(f"/api/runs/{run}/references", files={"files": ("ref.gb", open(reference, "rb"))}))
out["preview_genes"] = len(s["preview"]["genes"])
out["ready"] = s["ready"]
st = ok(c.post(f"/api/runs/{run}/continue"))
out["after_setup"] = st["stage"]
if st["stage"] == "names":
    n = ok(c.get(f"/api/runs/{run}/names"))
    if n["job"]:
        wait(n["job"])
    n = ok(c.get(f"/api/runs/{run}/names"))
    out["rows"] = len(n["rows"])
    ok(c.post(f"/api/runs/{run}/names/apply", json={"decisions": {r["key"]: r["suggestion"] for r in n["rows"]}, "save": {}}))
st = ok(c.post(f"/api/runs/{run}/run"))
out["run"] = wait(st["run_job"])["state"]
res = ok(c.get(f"/api/runs/{run}/results"))
out["numbers"] = res["numbers"]
out["genes"] = [g["name"] for g in res["genes"]]
rid = res["records"][0]["id"]
rec = ok(c.get(f"/api/runs/{run}/records/{rid}"))
gene = next(f["name"] for f in rec["features"] if f["ref_start"] is not None)
g = ok(c.get(f"/api/runs/{run}/records/{rid}/genes/{gene}"))
out["gene_has_protein"] = bool(g["aa"])
a = ok(c.post(f"/api/runs/{run}/records/{rid}/genes/{gene}/keep"))
out["kept"] = a["gene"]["approved"]
e = ok(c.put(f"/api/runs/{run}/export", json={"genes": ["ORF5"]}))
out["orf5"] = e["per_gene"].get("ORF5", 0)
fasta = c.get(f"/api/runs/{run}/export/fasta", params={"gene": "ORF5"})
out["fasta_records"] = fasta.text.count(">")
tsv = c.get(f"/api/runs/{run}/export/tsv")
out["tsv_lines"] = len(tsv.text.splitlines())
v = ok(c.get("/api/aliases"))
out["viruses"] = [x["virus"] for x in v]
d = ok(c.post("/api/aliases/PRRSV/add_canonical", json={"canonical": "TEST_GENE", "names": ["test alias"]}))
out["added"] = any(x["name"] == "TEST_GENE" for x in d["detail"]["canonicals"])
# web/security.py is wired in: a rebound name and a change from another site are refused.
out["foreign_host"] = c.get("/api/app", headers={"host": "evil.example"}).status_code
out["cross_site"] = c.delete(f"/api/runs/{run}", headers={"origin": "https://evil.example"}).status_code
out["run_kept"] = c.get(f"/api/runs/{run}").status_code
print(json.dumps(out))
'''


def test_full_run(tmp_path):
    env = {**os.environ, "VIRALIFT_DATA_DIR": str(tmp_path / "data"), "PYTHONPATH": str(ROOT)}
    proc = subprocess.run([sys.executable, "-c", SCRIPT, str(QUERY), str(REFERENCE)], cwd=ROOT, env=env,
                          capture_output=True, text=True, timeout=600)
    assert proc.returncode == 0, proc.stderr[-2000:]
    import json
    out = json.loads(proc.stdout.strip().splitlines()[-1])
    assert out["query"]["records"] == 20
    assert out["query"]["virus"]["name"] == "PRRSV"
    assert out["preview_genes"] == 9 and out["ready"]
    assert out["after_setup"] in ("names", "running")
    assert out["run"] == "done"
    assert out["numbers"]["records"] == 20
    assert out["genes"][:2] == ["ORF1a", "ORF1b"]
    assert out["gene_has_protein"] and out["kept"]
    assert out["tsv_lines"] > 20
    assert "PRRSV" in out["viruses"] and out["added"]
    assert (out["foreign_host"], out["cross_site"], out["run_kept"]) == (400, 403, 200)
    if shutil.which("tblastn"):
        # With BLAST+ every record is placed, and ORF5 exports from each one.
        assert out["numbers"]["failed"] == 0
        assert out["orf5"] == 20 and out["fasta_records"] == 20
    # The repo's own config was not touched: edits went to the data folder.
    assert "TEST_GENE" not in (ROOT / "app" / "config" / "prrsv_alias.json").read_text()
