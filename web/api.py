"""HTTP API for the React UI. Every route is a thin call into web/core.py,
web/results.py or web/library.py."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import Body, FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles

from app.src.paths import DATA_DIR, REGISTRY_PATH
from ui.reference_library import list_references
from web import __version__, core, jobs, library, results
from web import feedback
from web import settings as app_settings
from web.core import StepError
from web.security import LocalOnly

FRONTEND_DIST = Path(__file__).resolve().parents[1] / "frontend" / "dist"

app = FastAPI(title="ViraLift", version=__version__)
app.add_middleware(LocalOnly)  # Host / Origin checks: web/security.py
app_settings.apply()  # saved NCBI / LLM settings into the environment


@app.exception_handler(StepError)
async def _step_error(_: Request, exc: StepError):
    return JSONResponse({"error": str(exc)}, status_code=400)


@app.exception_handler(KeyError)
async def _not_found(_: Request, exc: KeyError):
    return JSONResponse({"error": f"Not found: {exc.args[0] if exc.args else ''}"}, status_code=404)


@app.exception_handler(ValueError)
async def _value_error(_: Request, exc: ValueError):
    return JSONResponse({"error": str(exc)}, status_code=400)


def _run(run_id: str) -> core.Run:
    try:
        return core.get_run(run_id)
    except KeyError:
        raise HTTPException(404, "This run is gone (the app was restarted). Start a new run.")


def _state(run: core.Run) -> Dict[str, Any]:
    return {"id": run.id, "stage": run.stage, "context": run.context_label(), "several": run.several,
            "run_job": run.run_job, "review_job": run.review_job}


def _download(text: str, name: str, mime: str = "text/plain") -> Response:
    return Response(text, media_type=mime, headers={"Content-Disposition": f'attachment; filename="{name}"'})


# ── app ───────────────────────────────────────────────────────────────────

@app.get("/api/app")
def app_info() -> Dict[str, Any]:
    return {
        "version": _version(),
        "commit": os.environ.get("VIRALIFT_COMMIT"),
        "data_dir": str(DATA_DIR) if DATA_DIR else None,
        "registry": str(REGISTRY_PATH),
        "blast": core.blast_available(),
        "llm": core.llm_available(),
        "desktop": os.environ.get("VIRALIFT_DESKTOP") == "1",
        "feedback": feedback.configured(),
    }


def _version() -> str:
    return os.environ.get("VIRALIFT_VERSION") or __version__


@app.get("/api/settings")
def get_settings() -> Dict[str, Any]:
    return app_settings.view()


@app.put("/api/settings")
def put_settings(body: Dict[str, Any] = Body(...)) -> Dict[str, Any]:
    return app_settings.update(body)


@app.post("/api/settings/test")
def test_settings_key(body: Dict[str, Any] = Body(...)) -> Dict[str, Any]:
    return app_settings.test_key(body)


@app.post("/api/feedback")
def send_feedback(body: Dict[str, Any] = Body(...)) -> Dict[str, Any]:
    return feedback.send(body, _version())


@app.get("/api/update")
def update_check() -> Dict[str, Any]:
    return app_settings.check_update(_version())


@app.get("/api/jobs/{job_id}")
def job(job_id: str) -> Dict[str, Any]:
    j = jobs.get(job_id)
    if j is None:
        raise HTTPException(404, "No such job.")
    return j.view()


# ── runs · setup ─────────────────────────────────────────────────────────

@app.post("/api/runs")
def create_run(body: Dict[str, Any] = Body(default={})) -> Dict[str, Any]:
    run = core.new_run()
    if body.get("crawler_file"):
        path = library.crawl_file(body["crawler_file"])
        core.set_query_file(run, path, path.name)
    return _state(run)


@app.get("/api/runs/{run_id}")
def run_state(run_id: str) -> Dict[str, Any]:
    return _state(_run(run_id))


@app.delete("/api/runs/{run_id}")
def delete_run(run_id: str) -> Dict[str, Any]:
    core.drop_run(run_id)
    return {"ok": True}


@app.get("/api/runs/{run_id}/setup")
def get_setup(run_id: str) -> Dict[str, Any]:
    run = _run(run_id)
    return {**core.setup_view(run), **_state(run)}


@app.put("/api/runs/{run_id}/setup")
def put_setup(run_id: str, body: Dict[str, Any] = Body(...)) -> Dict[str, Any]:
    run = _run(run_id)
    with run.lock:
        core.update_setup(run, body)
        return {**core.setup_view(run), **_state(run)}


@app.post("/api/runs/{run_id}/query")
async def upload_query(run_id: str, file: UploadFile = File(...)) -> Dict[str, Any]:
    run = _run(run_id)
    upload = core.save_upload(run, file.filename or "query.gb", await file.read())
    run.uploads.pop(upload["id"], None)   # a query is not offered as a reference
    with run.lock:
        core.set_query_file(run, Path(upload["path"]), upload["name"])
        return {**core.setup_view(run), **_state(run)}


@app.post("/api/runs/{run_id}/references")
async def upload_references(run_id: str, files: List[UploadFile] = File(...)) -> Dict[str, Any]:
    run = _run(run_id)
    payload = [(f.filename or "reference.gb", await f.read()) for f in files]
    with run.lock:
        core.add_reference_files(run, payload)
        return {**core.setup_view(run), **_state(run)}


@app.post("/api/runs/{run_id}/continue")
def continue_setup(run_id: str) -> Dict[str, Any]:
    run = _run(run_id)
    with run.lock:
        core.continue_setup(run)
        return _state(run)


@app.post("/api/runs/{run_id}/back")
def back(run_id: str) -> Dict[str, Any]:
    run = _run(run_id)
    run.stage = "setup"
    return _state(run)


# ── runs · which virus / new virus ───────────────────────────────────────

@app.get("/api/runs/{run_id}/virus")
def get_virus(run_id: str) -> Dict[str, Any]:
    run = _run(run_id)
    return {**core.virus_view(run), **_state(run)}


@app.post("/api/runs/{run_id}/virus/use")
def use_virus(run_id: str, body: Dict[str, Any] = Body(...)) -> Dict[str, Any]:
    run = _run(run_id)
    with run.lock:
        core.use_existing_virus(run, body["alias_config"], body.get("keywords") or [])
        return _state(run)


@app.post("/api/runs/{run_id}/virus/new")
def new_virus(run_id: str) -> Dict[str, Any]:
    run = _run(run_id)
    run.stage = "bootstrap"
    return _state(run)


@app.post("/api/runs/{run_id}/bootstrap/suggest")
def bootstrap_suggest(run_id: str, body: Dict[str, Any] = Body(...)) -> Dict[str, Any]:
    run = _run(run_id)
    canonicals = body.get("canonicals") or sorted((run.seed_config or {}).get("canonical_names", {}))
    j = jobs.start("bootstrap", lambda report: core.bootstrap_suggest(run, canonicals, body.get("virus") or run.virus_guess, report))
    return {"job": j.id}


@app.post("/api/runs/{run_id}/bootstrap/save")
def bootstrap_save(run_id: str, body: Dict[str, Any] = Body(...)) -> Dict[str, Any]:
    run = _run(run_id)
    with run.lock:
        core.bootstrap_save(run, body.get("virus"), body.get("keywords") or [], body.get("canonicals") or [], body.get("rows") or [])
        return _state(run)


# ── runs · review names ──────────────────────────────────────────────────

@app.get("/api/runs/{run_id}/names")
def get_names(run_id: str) -> Dict[str, Any]:
    run = _run(run_id)
    if run.review is None and run.unknown_names and (run.review_job is None or (jobs.get(run.review_job) and jobs.get(run.review_job).state != "running")):
        run.review_job = jobs.start("positions", lambda report: core.review_compute(run, report)).id
    elif not run.unknown_names and run.review is None:
        run.review = {"evidence": {}, "lifted": {}, "patterns": [], "status": "ok"}
    return {**core.names_view(run), **_state(run)}


@app.post("/api/runs/{run_id}/names/canonical")
def add_canonical(run_id: str, body: Dict[str, Any] = Body(...)) -> Dict[str, Any]:
    run = _run(run_id)
    with run.lock:
        added = core.add_canonicals(run, body.get("names") or [])
        return {"added": added, **core.names_view(run), **_state(run)}


@app.post("/api/runs/{run_id}/names/llm")
def llm(run_id: str) -> Dict[str, Any]:
    run = _run(run_id)
    if not core.llm_available():
        raise StepError("LLM review is off. Set VIRALIFT_LLM_ENABLED=1 and OPENAI_API_KEY to use it.")
    diagnostics = core.llm_review(run)
    return {"diagnostics": diagnostics, **core.names_view(run), **_state(run)}


@app.post("/api/runs/{run_id}/names/apply")
def apply_names(run_id: str, body: Dict[str, Any] = Body(...)) -> Dict[str, Any]:
    run = _run(run_id)
    with run.lock:
        out = core.apply_names(run, body.get("decisions") or {}, body.get("save") or {})
        return {**out, **_state(run)}


# ── runs · running ───────────────────────────────────────────────────────

@app.post("/api/runs/{run_id}/run")
def start(run_id: str) -> Dict[str, Any]:
    run = _run(run_id)
    if run.stage not in ("running", "results"):
        raise StepError("Finish the earlier steps first.")
    current = jobs.get(run.run_job) if run.run_job else None
    if current is None or current.state != "running":
        run.stage = "running"
        run.run_job = jobs.start("run", lambda report: results.execute(run, report)).id
    return _state(run)


# ── runs · results ───────────────────────────────────────────────────────

@app.get("/api/runs/{run_id}/results")
def get_results(run_id: str) -> Dict[str, Any]:
    run = _run(run_id)
    if run.stage != "results":
        raise StepError("The run has not finished.")
    return {**results.results_view(run), **_state(run)}


@app.get("/api/runs/{run_id}/records/{record_id}")
def get_record(run_id: str, record_id: str) -> Dict[str, Any]:
    return results.record_view(_run(run_id), record_id)


@app.get("/api/runs/{run_id}/records/{record_id}/genes/{gene}")
def get_gene(run_id: str, record_id: str, gene: str) -> Dict[str, Any]:
    return results.gene_view(_run(run_id), record_id, gene)


@app.get("/api/runs/{run_id}/records/{record_id}/genes/{gene}/variants")
def get_variants(run_id: str, record_id: str, gene: str) -> Dict[str, Any]:
    return results.variants_view(_run(run_id), record_id, gene)


@app.post("/api/runs/{run_id}/records/{record_id}/genes/{gene}/{action}")
def gene_action(run_id: str, record_id: str, gene: str, action: str) -> Dict[str, Any]:
    run = _run(run_id)
    with run.lock:
        out = results.gene_action(run, record_id, gene, action)
        return {**out, "gene": results.gene_view(run, record_id, gene)}


@app.get("/api/runs/{run_id}/export")
def get_export(run_id: str) -> Dict[str, Any]:
    return results.export_view(_run(run_id))


@app.put("/api/runs/{run_id}/export")
def put_export(run_id: str, body: Dict[str, Any] = Body(...)) -> Dict[str, Any]:
    run = _run(run_id)
    with run.lock:
        results.update_export(run, body)
        return results.export_view(run)


@app.get("/api/runs/{run_id}/export/fasta")
def fasta(run_id: str, gene: Optional[str] = None) -> Response:
    name, text, n = results.fasta_text(_run(run_id), gene)
    if not n:
        raise StepError(f"No sequence of {gene or 'the picked genes'} passes these filters.")
    return _download(text, name)


@app.get("/api/runs/{run_id}/export/tsv")
def tsv(run_id: str, names: str = "display") -> Response:
    raw = names == "raw"
    return _download(results.results_tsv(_run(run_id), raw), "viralift_raw.tsv" if raw else "viralift_canonical.tsv",
                     "text/tab-separated-values")


@app.get("/api/runs/{run_id}/export/variants")
def variants(run_id: str) -> Response:
    text, _ = results.variants_tsv(_run(run_id))
    return _download(text, "viralift_variants.tsv", "text/tab-separated-values")


@app.get("/api/runs/{run_id}/export/left-out")
def left_out(run_id: str) -> Response:
    return _download(results.left_out_tsv(_run(run_id)), "left_out.tsv", "text/tab-separated-values")


# ── references (library) ─────────────────────────────────────────────────

@app.get("/api/references")
def references() -> List[Dict[str, Any]]:
    return list_references()


@app.delete("/api/references/{ref_id}")
def forget_reference(ref_id: str) -> Dict[str, Any]:
    from ui.reference_library import remove_reference
    library.reference_path(ref_id)   # 400 when it is not saved
    remove_reference(ref_id)
    return {"ok": True}


@app.get("/api/references/{ref_id}/file")
def reference_download(ref_id: str) -> FileResponse:
    path = library.reference_path(ref_id)
    return FileResponse(path, filename=path.name)


# ── alias manager ────────────────────────────────────────────────────────

@app.get("/api/aliases")
def aliases() -> List[Dict[str, Any]]:
    return library.viruses()


@app.get("/api/aliases/{virus}")
def alias_detail(virus: str) -> Dict[str, Any]:
    return library.virus_detail(virus)


@app.post("/api/aliases/{virus}/{op}")
def alias_edit(virus: str, op: str, body: Dict[str, Any] = Body(default={})) -> Dict[str, Any]:
    message = library.edit_virus(virus, op, body)
    target = body.get("name") if op == "rename" else virus
    detail = None if op == "delete" else library.virus_detail(target)
    return {"message": message, "detail": detail, "viruses": library.viruses()}


@app.post("/api/aliases/{virus}/references/upload")
async def alias_reference(virus: str, file: UploadFile = File(...)) -> Dict[str, Any]:
    import tempfile
    folder = Path(tempfile.mkdtemp(prefix="viralift-ref-"))
    path = folder / Path(file.filename or "reference.gb").name
    path.write_bytes(await file.read())
    message = library.add_reference(virus, path)
    return {"message": message, "detail": library.virus_detail(virus), "viruses": library.viruses()}


@app.get("/api/aliases/{virus}/config")
def alias_config_file(virus: str) -> FileResponse:
    path = library.raw_config(virus)
    return FileResponse(path, filename=path.name, media_type="application/json")


# ── sequence crawler ─────────────────────────────────────────────────────────

@app.get("/api/crawler")
def crawler() -> Dict[str, Any]:
    return {"viruses": library.crawler_viruses()}


@app.post("/api/crawler/query")
def crawler_query(body: Dict[str, Any] = Body(...)) -> Dict[str, Any]:
    return {"query": library.build_query(body)}


@app.post("/api/crawler/count")
def crawler_count(body: Dict[str, Any] = Body(...)) -> Dict[str, Any]:
    return library.count(body)


@app.post("/api/crawler/crawl")
def crawler_crawl(body: Dict[str, Any] = Body(...)) -> Dict[str, Any]:
    return {"job": jobs.start("crawl", lambda report: library.crawl(body, report)).id}


@app.post("/api/crawler/resplit")
def crawler_resplit(body: Dict[str, Any] = Body(...)) -> Dict[str, Any]:
    return library.resplit(body)


@app.get("/api/crawler/file")
def crawler_file(path: str) -> FileResponse:
    target = library.crawl_file(path)
    return FileResponse(target, filename=target.name)


# ── the React app ────────────────────────────────────────────────────────

class _HashedAssets(StaticFiles):
    """Vite names every asset by its content hash: a file never changes, so
    browsers may keep it for good."""

    async def get_response(self, path, scope):
        response = await super().get_response(path, scope)
        if response.status_code == 200:
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        return response


# index.html names the current assets, so it must be checked every time:
# without this a browser (or the desktop app's webview) can keep showing the
# previous version after an update.
NO_CACHE = {"Cache-Control": "no-cache"}

if (FRONTEND_DIST / "index.html").exists():
    app.mount("/assets", _HashedAssets(directory=FRONTEND_DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str) -> FileResponse:
        if path == "api" or path.startswith("api/"):
            # an API path this backend does not have (e.g. a newer UI against an
            # older backend): a JSON 404, not the page
            raise HTTPException(404, "This backend does not know this request. Restart it (python -m web).")
        target = (FRONTEND_DIST / path).resolve()
        if path and target.is_file() and FRONTEND_DIST.resolve() in target.parents:
            return FileResponse(target, headers=NO_CACHE)
        return FileResponse(FRONTEND_DIST / "index.html", headers=NO_CACHE)
