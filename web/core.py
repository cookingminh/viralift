"""A run of the pipeline, step by step, for the web UI.

The same steps as the Streamlit app (ui/stages/*), without Streamlit:

    setup  → (virus | bootstrap) → names → running → results

Every step calls the real pipeline and alias functions under app/src; the
helpers below that also exist in ui/services.py are the pure parts of that
module (it imports Streamlit, which this backend does not need).
"""
from __future__ import annotations

import copy
import io
import re
import shutil
import tempfile
import threading
import time
import uuid
import warnings
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from Bio import BiopythonParserWarning, SeqIO
from Bio.SeqRecord import SeqRecord

from app.src.alias.alias_bootstrap import (
    append_alias_registry_entry,
    apply_approved_alias_suggestions,
    build_coordinate_supported_alias_suggestions,
    build_seed_alias_config_from_ref,
    safe_alias_filename,
    write_new_alias_config,
)
from app.src.alias.alias_registry import get_alias_config_path_from_entry
from app.src.alias.alias_manager import (
    add_registry_keyword,
    list_registry_entries,
    load_alias_config,
    resolve_config_path,
    save_validated_alias_config,
)
from app.src.alias.gene_alias import (
    AMBIGUOUS_SENTINEL,
    EXCLUDED_SENTINEL,
    IGNORED_SENTINEL,
    apply_alias_to_features,
    get_excluded_names,
    load_alias_lookup,
    lookup_field_value,
    normalize_text,
)
from app.src.features.annotation_strategy import reference_levels, select_feature_type
from app.src.features.multi_ref import (
    MAX_REFERENCES,
    SWITCH_MARGIN,
    Reference,
    gene_owners,
    letter,
    load_reference,
    merged_features,
    reference_set_problems,
)
from app.src.features.ref_loader import prepare_reference_features
from app.src.features.reference_compare import BOUNDARY_AA, compare_references, describe
from app.src.io.genbank_parser import _LOOKUP_QUALIFIER_KEYS, load_genbank_records, load_single_genbank
from app.src.io.run_logger import (
    log_alias_added,
    log_canonical_added,
    log_error,
    log_run_complete,
    log_run_start,
    log_session_decisions,
)
from app.src.lifting.tblastn_lifter import lift_all_tblastn, translate_feature
from app.src.llm.alias_review import review_uncertain_alias_suggestions, review_unresolved_names
from app.src.llm.config import LLMConfig
from app.src.paths import CONFIG_DIR, REGISTRY_PATH, REPO_ROOT
from ui.name_review import (
    is_specific_name,
    llm_position_context,
    name_patterns,
    names_shared_elsewhere,
    plan_session_lookup,
    position_evidence,
)
from ui.reference_library import (
    DETECT_BYTES,
    detect_virus_in_bytes,
    list_references,
    mark_used,
    reference_file,
    save_reference,
    suggest_reference,
)

# Below this share of the reference length a query record counts as partial.
PARTIAL_SHARE = 0.6
LOCUS_LENGTH = re.compile(rb"^LOCUS\s+\S+\s+(\d+)\s+bp", re.MULTILINE)
DECISIVE = "match"

DEFAULT_OPTIONS = {
    "lift_missing": True,
    "check_annotations": True,
    "use_ref_names": False,
    # Fractions, as PipelineConfig takes them; the UI shows percent.
    "min_coverage": 0.5,
    "min_identity": 0.3,
    "evalue": 1e-5,
    "rescue_window": 200,
}


class StepError(ValueError):
    """A problem the user can fix (shown as an error notice, status 400)."""


# ── the run ──────────────────────────────────────────────────────────────

@dataclass
class Run:
    id: str
    workdir: Path
    stage: str = "setup"                     # setup | virus | bootstrap | names | running | results
    created: float = field(default_factory=time.time)
    lock: threading.RLock = field(default_factory=threading.RLock, repr=False)

    # setup inputs
    query: Optional[Dict[str, Any]] = None   # {path, name, size, records, lengths, virus}
    uploads: Dict[str, Dict[str, Any]] = field(default_factory=dict)   # upload id -> {path, name}
    ref_keys: List[str] = field(default_factory=list)   # "saved:<id>" | "upload:<id>", main first
    ref_suggested: bool = False              # ref_keys were filled in from the query's virus
    mode: str = "one"                        # derived from ref_keys (sync_refs)
    ref_key: Optional[str] = None            # the reference when there is exactly one
    options: Dict[str, Any] = field(default_factory=lambda: dict(DEFAULT_OPTIONS))
    preview_cache: Dict[Any, Any] = field(default_factory=dict, repr=False)

    # loaded on Continue
    ref_record: Optional[SeqRecord] = None
    ref_features: List[Dict] = field(default_factory=list)
    ref_feature_type: Optional[str] = None
    alias_lookup: Dict[str, str] = field(default_factory=dict)
    alias_config_path: Optional[Path] = None
    virus_name: Optional[str] = None
    references: List[Reference] = field(default_factory=list)
    reference_sources: List[Dict[str, Any]] = field(default_factory=list)
    query_records: List[SeqRecord] = field(default_factory=list)
    canonical_list: List[str] = field(default_factory=list)
    unknown_names: Dict[str, Dict] = field(default_factory=dict)
    unknown_ref_names: List[str] = field(default_factory=list)

    # virus not recognised / new virus
    metadata: List[Dict[str, str]] = field(default_factory=list)
    virus_guess: Optional[str] = None
    seed_config: Optional[Dict] = None
    bootstrap_suggestions: List[Dict] = field(default_factory=list)
    bootstrap_diagnostics: Dict = field(default_factory=dict)

    # review names
    review: Optional[Dict[str, Any]] = None   # {evidence, lifted, patterns, status}
    review_job: Optional[str] = None
    llm_reviews: Dict[str, Dict] = field(default_factory=dict)
    llm_diagnostics: Dict = field(default_factory=dict)
    llm_cache: Dict[str, Dict] = field(default_factory=dict, repr=False)
    resolver: Dict[str, str] = field(default_factory=dict)

    # running / results (web/results.py)
    run_job: Optional[str] = None
    progress: Dict[str, Any] = field(default_factory=dict)
    all_results: List[Tuple[str, list]] = field(default_factory=list)
    reference_choices: Dict[str, Any] = field(default_factory=dict)
    reference_errors: List[Dict[str, str]] = field(default_factory=list)
    errors: List[Dict[str, str]] = field(default_factory=list)
    choices: Dict[Tuple[str, str], Any] = field(default_factory=dict)
    manual_lifts: Dict[str, list] = field(default_factory=dict)
    approved: set = field(default_factory=set)
    excluded: set = field(default_factory=set)
    choice_version: int = 0
    views_cache: Optional[Tuple] = field(default=None, repr=False)
    export: Dict[str, Any] = field(default_factory=dict)
    run_number: int = 0

    # ── convenience ──
    @property
    def several(self) -> bool:
        return len(self.references) > 1

    def record(self, record_id: str) -> Optional[SeqRecord]:
        index = getattr(self, "_record_index", None)
        if index is None or len(index) != len(self.query_records):
            index = {r.id: r for r in self.query_records}
            self._record_index = index
        return index.get(record_id)

    def run_features(self) -> List[Dict]:
        """Every gene of the run: the main reference's, then those only another has."""
        return merged_features(self.references) if self.several else list(self.ref_features)

    def context_label(self) -> str:
        parts = []
        if self.virus_name:
            parts.append(self.virus_name)
        if self.ref_record is not None:
            label = self.ref_record.id
            if self.several:
                label += f" +{len(self.references) - 1} ref"
            parts.append(label)
        if self.query_records:
            parts.append(f"{len(self.query_records):,} records")
        elif self.query:
            parts.append(f"{self.query['records']:,} records")
        return " · ".join(parts)


_RUNS: Dict[str, Run] = {}
_RUN_COUNTER = [0]


def new_run() -> Run:
    run_id = uuid.uuid4().hex[:10]
    workdir = Path(tempfile.mkdtemp(prefix=f"viralift-{run_id}-"))
    run = Run(id=run_id, workdir=workdir)
    _RUNS[run_id] = run
    return run


def get_run(run_id: str) -> Run:
    run = _RUNS.get(run_id)
    if run is None:
        raise KeyError(run_id)
    return run


def drop_run(run_id: str) -> None:
    run = _RUNS.pop(run_id, None)
    if run is not None:
        shutil.rmtree(run.workdir, ignore_errors=True)


def llm_available() -> bool:
    return LLMConfig.from_env().available


def blast_available() -> bool:
    return shutil.which("tblastn") is not None


# ── step 1 · setup ───────────────────────────────────────────────────────

def _safe_name(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", Path(name).name) or "file.gb"


def save_upload(run: Run, name: str, data: bytes) -> Dict[str, Any]:
    upload_id = uuid.uuid4().hex[:8]
    folder = run.workdir / "uploads" / upload_id
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / _safe_name(name)
    path.write_bytes(data)
    entry = {"id": upload_id, "path": str(path), "name": Path(name).name, "size": len(data)}
    run.uploads[upload_id] = entry
    return entry


def set_query_file(run: Run, path: Path, name: Optional[str] = None) -> Dict[str, Any]:
    data = Path(path).read_bytes()
    lengths = [int(length) for length in LOCUS_LENGTH.findall(data)]
    if not lengths:
        raise StepError(f"{name or Path(path).name} has no GenBank records (no LOCUS lines).")
    try:
        virus = detect_virus_in_bytes(data[:DETECT_BYTES], REGISTRY_PATH)
    except Exception as exc:  # a convenience only: never block the upload
        log_error("detecting query virus", exc)
        virus = None
    run.query = {
        "path": str(path),
        "name": name or Path(path).name,
        "size": len(data),
        "records": len(lengths),
        "lengths": lengths,
        "virus": {"name": virus[0], "matched": virus[1], "checked": virus[2]} if virus else None,
    }
    run.preview_cache.clear()
    _suggest_references(run)
    return run.query


def sync_refs(run: Run) -> None:
    """One list of references, main first: one reference or several."""
    run.ref_keys = list(dict.fromkeys(k for k in run.ref_keys if k))[:MAX_REFERENCES]
    run.mode = "several" if len(run.ref_keys) > 1 else "one"
    run.ref_key = run.ref_keys[0] if len(run.ref_keys) == 1 else None


def _suggest_references(run: Run) -> None:
    """Pre-select the detected virus's saved reference, unless the user chose."""
    if run.ref_keys and not run.ref_suggested:
        return
    virus = (run.query or {}).get("virus") or {}
    suggestion = suggest_reference(virus.get("name"), list_references())
    if suggestion:
        run.ref_keys, run.ref_suggested = [f"saved:{suggestion['id']}"], True
    elif run.ref_suggested:
        run.ref_keys, run.ref_suggested = [], False
    sync_refs(run)


def add_reference_files(run: Run, files: List[Tuple[str, bytes]]) -> None:
    """Add uploaded reference files. A file with a few records gives one
    reference per record; one with many is a query file, not references."""
    new_keys: List[str] = []
    staged: List[Tuple[str, bytes]] = []
    for name, data in files:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", BiopythonParserWarning)
            try:
                records = list(SeqIO.parse(io.StringIO(data.decode("utf-8", "replace")), "genbank"))
            except Exception as exc:
                raise StepError(f"{name} could not be read as GenBank: {exc}") from exc
        if not records:
            raise StepError(f"{name} has no GenBank records.")
        if len(records) > MAX_REFERENCES:
            raise StepError(f"{name} has {len(records)} records. A reference is one annotated genome: is this the query file?")
        if len(records) == 1:
            staged.append((name, data))
        else:
            for record in records:
                buffer = io.StringIO()
                SeqIO.write(record, buffer, "genbank")
                staged.append((f"{record.id}.gb", buffer.getvalue().encode()))
    kept = 0 if run.ref_suggested else len(run.ref_keys)
    if kept + len(staged) > MAX_REFERENCES:
        raise StepError(f"Up to {MAX_REFERENCES} references. Remove one first.")
    for name, data in staged:
        new_keys.append(f"upload:{save_upload(run, name, data)['id']}")
    # a dropped file replaces the suggested reference rather than joining it
    run.ref_keys = new_keys if run.ref_suggested else run.ref_keys + new_keys
    run.ref_suggested = False
    sync_refs(run)


def _reference_meta(run: Run, key: str) -> Dict[str, Any]:
    """What the reference list shows for one reference."""
    cache_key = ("meta", key)
    if cache_key not in run.preview_cache:
        try:
            source = _source(run, key)
            entry = source["entry"]
            if entry:
                meta = {"name": entry["id"], "virus": entry.get("virus_name"), "length": entry.get("length"),
                        "genes": entry.get("genes"), "default": bool(entry.get("default")), "saved": True}
            else:
                record = _read_one(source["path"], source["name"])
                genes = sum(1 for f in record.features if f.type in ("CDS", "mat_peptide"))
                try:   # the registry's name, as saved references and the query use
                    found = detect_virus_in_bytes(Path(source["path"]).read_bytes()[:DETECT_BYTES], REGISTRY_PATH)
                except Exception:
                    found = None
                virus = found[0] if found else record.annotations.get("organism")
                meta = {"name": record.id, "file": source["name"], "virus": virus,
                        "length": len(record.seq), "genes": genes, "default": False, "saved": False}
        except Exception as exc:
            meta = {"name": key.partition(":")[2], "error": str(exc)}
        run.preview_cache[cache_key] = meta
    return {"key": key, **run.preview_cache[cache_key]}


def _source(run: Run, key: str) -> Dict[str, Any]:
    kind, _, ident = key.partition(":")
    if kind == "saved":
        entry = next((e for e in list_references() if e["id"] == ident), None)
        if entry is None:
            raise StepError(f"Saved reference {ident} no longer exists.")
        return {"key": key, "name": entry["id"], "path": str(reference_file(entry)), "entry": entry}
    if kind == "upload" and ident in run.uploads:
        upload = run.uploads[ident]
        return {"key": key, "name": upload["name"], "path": upload["path"], "entry": None}
    raise StepError(f"Unknown reference {key}.")


def _read_one(path: str, name: str) -> SeqRecord:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", BiopythonParserWarning)
        records = list(SeqIO.parse(path, "genbank"))
    if len(records) != 1:
        raise StepError(f"A reference must be exactly one GenBank record; {name} has {len(records)}.")
    return records[0]


def reference_genes(features: List[Dict]) -> List[Dict]:
    return [
        {
            "name": str(f.get("name") or f.get("raw_name") or "?"),
            "raw": f.get("raw_name") or f.get("name"),
            "start": int(f["start"]),
            "end": int(f["end"]),
            "strand": f.get("strand") or "+",
        }
        for f in sorted(features, key=lambda f: (int(f["start"]), int(f["end"])))
    ]


def _loaded(run: Run, key: str, alias_config: Optional[str]) -> Any:
    """A Reference read with `alias_config` (None: found by the registry), or the error text."""
    cache_key = ("ref", key, alias_config)
    if cache_key not in run.preview_cache:
        try:
            source = _source(run, key)
            run.preview_cache[cache_key] = load_reference(_read_one(source["path"], source["name"]), alias_config, str(REGISTRY_PATH))
        except Exception as exc:
            log_error("loading a reference", exc)
            run.preview_cache[cache_key] = str(exc) or exc.__class__.__name__
    return run.preview_cache[cache_key]


def _reference_set(run: Run, keys: List[str]) -> Tuple[List[Reference], List[str]]:
    """The picked references, main first, named with one alias config, and the
    problems that stop them being used together (ui/stages/upload.py)."""
    problems: List[str] = []
    pairs = []
    for key in keys:
        ref = _loaded(run, key, None)
        if isinstance(ref, str):
            problems.append(f"{key.partition(':')[2]}: {ref}")
        else:
            pairs.append((key, ref))
    lender = next((ref for _, ref in pairs if ref.alias_config_path), None)
    references: List[Reference] = []
    for key, ref in pairs:
        if lender is not None and ref.alias_config_path != lender.alias_config_path:
            if ref.virus_name and lender.virus_name and ref.virus_name != lender.virus_name:
                problems.append(f"{ref.label} is {ref.virus_name}, but {lender.label} is {lender.virus_name}: all references must be the same virus.")
            else:
                again = _loaded(run, key, str(lender.alias_config_path))
                ref = again if not isinstance(again, str) else ref
        references.append(ref)
    for code in reference_set_problems(references):
        kind, _, detail = code.partition(":")
        text = {
            "duplicate": f"The same reference is picked twice ({detail}).",
            "too_many": f"At most {MAX_REFERENCES} references ({detail} picked).",
            "levels": f"The references annotate different levels ({detail}); use references annotated the same way.",
            "configs": f"The references use different alias configs ({detail}).",
        }.get(kind)
        # a reference of another virus explains the other mismatches too
        if text and not (kind in ("configs", "levels") and any("same virus" in p for p in problems)):
            problems.append(text)
    return references, problems


def _query_partial(run: Run, ref_length: int) -> Dict[str, int]:
    lengths = (run.query or {}).get("lengths") or []
    partial = sum(1 for length in lengths if length < PARTIAL_SHARE * ref_length)
    return {"records": len(lengths), "full": len(lengths) - partial, "partial": partial, "share": PARTIAL_SHARE}


def compare_payload(references: List[Reference]) -> Dict[str, Any]:
    comparisons = compare_references([(r.label, r.features, r.record) for r in references], translate_feature)
    letters = {r.label: letter(i) for i, r in enumerate(references)}
    pairs = []
    for (a, b), pair in comparisons.items():
        pairs.append({
            "a": letters[a],
            "b": letters[b],
            "identity": pair.identity,
            "offset": pair.offset,
            "shared": len(pair.shared),
            "boundary": pair.boundary,
            "only_a": pair.only_a,
            "only_b": pair.only_b,
            "divergent": pair.divergent,
            "redundant": pair.redundant,
            "genes": [
                {
                    "name": g.name,
                    "kind": g.kind,
                    "identity": g.identity,
                    "a": list(g.a) if g.a else None,
                    "b": list(g.b) if g.b else None,
                    "start_shift_nt": g.start_shift * 3,
                    "end_shift_nt": g.end_shift * 3,
                    "a_holders": list(g.a_holders),
                    "b_holders": list(g.b_holders),
                    "describe": describe(g, letters[a], letters[b]),
                }
                for g in pair.genes
            ],
        })
    return {"pairs": pairs, "boundary_min_nt": BOUNDARY_AA * 3}


def reference_card(ref: Reference, index: int) -> Dict[str, Any]:
    return {
        "letter": letter(index),
        "label": ref.label,
        "strain": _strain(ref.record),
        "length": ref.length,
        "feature_type": ref.feature_type,
        "genes": reference_genes(ref.features),
        "alias": Path(ref.alias_config_path).name if ref.alias_config_path else None,
        "virus": ref.virus_name,
    }


def _strain(record: SeqRecord) -> str:
    source = next((f for f in record.features if f.type == "source"), None)
    if source is not None:
        for key in ("strain", "isolate"):
            value = source.qualifiers.get(key)
            if value:
                return str(value[0])
    return record.id


def setup_view(run: Run) -> Dict[str, Any]:
    """Everything the Setup screen shows, from the current choices."""
    saved = list_references()
    virus = ((run.query or {}).get("virus") or {}).get("name")
    suggestion = suggest_reference(virus, saved)
    sync_refs(run)
    view: Dict[str, Any] = {
        "mode": run.mode,
        "refs": [_reference_meta(run, k) for k in run.ref_keys],
        "ref_suggested": run.ref_suggested,
        "query": {k: v for k, v in (run.query or {}).items() if k not in ("lengths", "path")} if run.query else None,
        "uploads": [{"id": u["id"], "name": u["name"], "size": u["size"]} for u in run.uploads.values()],
        "saved": saved,
        "suggested": suggestion["id"] if suggestion else None,
        "ref_key": run.ref_key,
        "ref_keys": run.ref_keys,
        "options": run.options,
        "preview": None,
        "multi": None,
        "problems": [],
        "ready": False,
        "switch_margin": SWITCH_MARGIN,
        "max_references": MAX_REFERENCES,
    }
    if run.mode == "several":
        if run.ref_keys:
            references, problems = _reference_set(run, run.ref_keys)
            view["problems"] = problems
            multi: Dict[str, Any] = {"cards": [reference_card(r, i) for i, r in enumerate(references)]}
            if len(references) >= 2 and not problems:
                key = ("compare", tuple(run.ref_keys), tuple(tuple(f["name"] for f in r.features) for r in references))
                if key not in run.preview_cache:
                    run.preview_cache[key] = compare_payload(references)
                multi.update(run.preview_cache[key])
                multi["query"] = _query_partial(run, references[0].length)
            view["multi"] = multi
            view["ready"] = len(references) >= 2 and not problems and run.query is not None
    elif run.ref_key:
        cache_key = ("preview", run.ref_key)
        if cache_key not in run.preview_cache:
            try:
                source = _source(run, run.ref_key)
                record = _read_one(source["path"], source["name"])
                features, feature_type, alias_path, virus_name, _ = prepare_reference_features(
                    ref_record=record, alias_config_arg=None, alias_registry_arg=str(REGISTRY_PATH),
                )
                if not features:
                    raise StepError(f"{source['name']} has no CDS or mat_peptide features.")
                run.preview_cache[cache_key] = {
                    "id": record.id,
                    "strain": _strain(record),
                    "length": len(record.seq),
                    "feature_type": feature_type,
                    "genes": reference_genes(features),
                    "alias": Path(alias_path).name if alias_path else None,
                    "virus": virus_name,
                    "raw": [f.get("raw_name") or f.get("name") for f in features if f.get("name_source") == "raw"],
                    "entry": source.get("entry"),
                }
            except Exception as exc:
                log_error("previewing the reference", exc)
                run.preview_cache[cache_key] = {"error": str(exc)}
        preview = dict(run.preview_cache[cache_key])
        if run.query and not preview.get("error"):
            preview["query"] = _query_partial(run, preview["length"])
            if virus and preview.get("virus") and preview["virus"] != virus:
                preview["mismatch"] = {"ref": preview["virus"], "query": virus}
        view["preview"] = preview
        view["ready"] = run.query is not None and not preview.get("error")
    return view


def update_setup(run: Run, body: Dict[str, Any]) -> None:
    if "ref_key" in body:   # one reference (older clients)
        run.ref_keys, run.ref_suggested = ([body["ref_key"]] if body["ref_key"] else []), False
    if "ref_keys" in body:
        run.ref_keys, run.ref_suggested = list(body["ref_keys"] or []), False
    if "main" in body and body["main"] in run.ref_keys:
        run.ref_keys.sort(key=lambda key: key != body["main"])
    sync_refs(run)
    if "options" in body:
        for key, value in (body["options"] or {}).items():
            if key in DEFAULT_OPTIONS:
                run.options[key] = type(DEFAULT_OPTIONS[key])(value)


def _record_metadata(record: SeqRecord) -> List[Dict[str, str]]:
    """Reference metadata a keyword can be picked from (virus not recognised)."""
    rows = []
    source = next((f for f in record.features if f.type == "source"), None)
    for key in ("organism", "strain", "isolate", "host", "serotype", "mol_type", "db_xref"):
        value = record.annotations.get(key) if key == "organism" else None
        if not value and source is not None and source.qualifiers.get(key):
            value = source.qualifiers[key][0]
        if value:
            rows.append({"field": key, "value": str(value)})
    if record.description:
        rows.insert(min(3, len(rows)), {"field": "definition", "value": record.description})
    seen, unique = set(), []
    for row in rows:
        norm = normalize_text(row["value"])
        if norm and norm not in seen:
            seen.add(norm)
            unique.append(row)
    return unique


def _suggest_virus_name(record: SeqRecord) -> str:
    return record.annotations.get("organism") or record.description or record.id or "new virus"


def continue_setup(run: Run) -> str:
    """Load the files and decide the next step. Returns the new stage."""
    if run.query is None:
        raise StepError("Add a query file first.")
    sync_refs(run)
    if run.mode == "several":
        previewed, problems = _reference_set(run, run.ref_keys)
        if problems or len(previewed) < 2:
            raise StepError(" ".join(problems) or "Pick at least two references.")
        config = next((str(r.alias_config_path) for r in previewed if r.alias_config_path), None)
        references, sources = [], []
        for key in run.ref_keys:
            source = _source(run, key)
            references.append(load_reference(load_single_genbank(Path(source["path"])), config, str(REGISTRY_PATH)))
            sources.append({"path": source["path"], "saved_id": source["entry"]["id"] if source["entry"] else None})
        problems = reference_set_problems(references)
        if problems:
            raise StepError("These references cannot be used together: " + " | ".join(problems))
        main = references[0]
        run.references, run.reference_sources = references, sources
        ref_record, ref_features, ref_feature_type = main.record, main.features, main.feature_type
        alias_config_path, virus_name, alias_lookup = main.alias_config_path, main.virus_name, main.alias_lookup
    else:
        if not run.ref_key:
            raise StepError("Pick or upload a reference first.")
        source = _source(run, run.ref_key)
        ref_record = load_single_genbank(Path(source["path"]))
        ref_features, ref_feature_type, alias_config_path, virus_name, alias_lookup = prepare_reference_features(
            ref_record=ref_record, alias_config_arg=None, alias_registry_arg=str(REGISTRY_PATH),
        )
        run.references = []
        run.reference_sources = [{"path": source["path"], "saved_id": source["entry"]["id"] if source["entry"] else None}]
    query_records = load_genbank_records(Path(run.query["path"]))
    if not query_records:
        raise StepError("The query file has no records.")

    run.ref_record, run.ref_features, run.ref_feature_type = ref_record, ref_features, ref_feature_type
    run.query_records = query_records
    run.review = None
    run.llm_reviews, run.llm_diagnostics, run.resolver = {}, {}, {}

    if alias_config_path is None:
        guess = _suggest_virus_name(ref_record)
        run.seed_config = build_seed_alias_config_from_ref(ref_record=ref_record, ref_features=ref_features, virus_name=guess)
        run.alias_lookup, run.alias_config_path, run.virus_name = {}, None, guess
        run.canonical_list = sorted(run.seed_config["canonical_names"])
        run.unknown_names, run.unknown_ref_names = {}, []
        run.virus_guess = guess
        run.metadata = _record_metadata(ref_record)
        run.bootstrap_suggestions, run.bootstrap_diagnostics = [], {}
        run.stage = "virus"
        return run.stage

    _enter_names(run, alias_lookup, Path(alias_config_path), virus_name)
    return run.stage


def _enter_names(run: Run, alias_lookup: Dict[str, str], config_path: Path, virus_name: Optional[str]) -> None:
    """With an alias config settled: rename the references, find unknown names."""
    if run.references:
        run.references = [
            replace(ref, features=apply_alias_to_features(ref.features, alias_lookup),
                    alias_config_path=config_path, alias_lookup=alias_lookup, virus_name=virus_name)
            for ref in run.references
        ]
        run.ref_features = run.references[0].features
        scan = merged_features(run.references)
    else:
        run.ref_features = apply_alias_to_features(run.ref_features, alias_lookup)
        scan = run.ref_features
    excluded = load_excluded_names(config_path)
    run.alias_lookup, run.alias_config_path, run.virus_name = alias_lookup, config_path, virus_name
    run.canonical_list = sorted(set(alias_lookup.values()))
    run.unknown_names = scan_unknown_names(run.query_records, alias_lookup, excluded, run.ref_feature_type)
    run.unknown_ref_names = scan_unknown_ref_names(scan, excluded)
    run.review = None
    run.stage = "names" if (run.unknown_names or run.unknown_ref_names) else "running"


# ── step 2 · which virus / new virus ─────────────────────────────────────

def virus_view(run: Run) -> Dict[str, Any]:
    entries = list_registry_entries(REGISTRY_PATH)
    viruses = []
    for entry in entries:
        path = get_alias_config_path_from_entry(entry, REGISTRY_PATH)
        count = 0
        try:
            count = len(load_alias_config(path).get("canonical_names", {}))
        except Exception:
            pass
        viruses.append({"virus": entry.get("virus_name"), "config": Path(entry.get("alias_config", "")).name,
                        "alias_config": entry.get("alias_config"), "canonicals": count})
    return {
        "reference": {"id": run.ref_record.id, "length": len(run.ref_record.seq)} if run.ref_record is not None else None,
        "guess": run.virus_guess,
        "metadata": run.metadata,
        "viruses": viruses,
        "seed": {
            "feature_type": run.ref_feature_type,
            "canonicals": sorted((run.seed_config or {}).get("canonical_names", {})),
        },
        "records": len(run.query_records),
        "suggestions": run.bootstrap_suggestions,
        "diagnostics": {k: v for k, v in run.bootstrap_diagnostics.items() if k != "trace"},
        "llm": llm_available(),
        "blast": blast_available(),
    }


def use_existing_virus(run: Run, alias_config: str, keywords: List[str]) -> str:
    entry = next((e for e in list_registry_entries(REGISTRY_PATH) if e.get("alias_config") == alias_config), None)
    if entry is None:
        raise StepError("That virus is no longer in the registry.")
    for keyword in keywords:
        if keyword.strip():
            add_registry_keyword(REGISTRY_PATH, alias_config, keyword.strip())
    path = get_alias_config_path_from_entry(entry, REGISTRY_PATH)
    if path is None or not path.exists():
        raise StepError(f"The alias config of {entry.get('virus_name')} is missing ({alias_config}).")
    _enter_names(run, load_alias_lookup(path), path, entry.get("virus_name"))
    return run.stage


def bootstrap_suggest(run: Run, canonicals: List[str], virus_name: str, report: Callable) -> Dict:
    """Coordinate-supported alias suggestions for a new virus (tblastn + IoU)."""
    seed = run.seed_config or {}
    diagnostics: Dict[str, Any] = {}
    opts = run.options
    suggestions = build_coordinate_supported_alias_suggestions(
        ref_record=run.ref_record,
        query_records=run.query_records,
        ref_features=run.ref_features,
        ref_feature_type=run.ref_feature_type,
        min_iou=0.90,
        min_coverage=opts["min_coverage"],
        min_identity=opts["min_identity"],
        evalue=opts["evalue"],
        rescue_window=opts["rescue_window"],
        seed_canonical_names=canonicals,
        diagnostics=diagnostics,
        progress_callback=lambda done, total, message: report(done, total, message),
    )
    suggestions, llm_diagnostics = review_uncertain_alias_suggestions(
        suggestions,
        virus_name=virus_name,
        canonical_names=canonicals,
        excluded_names=seed.get("excluded_names", []),
        cache=run.llm_cache,
    )
    diagnostics["llm_review"] = llm_diagnostics
    for row in suggestions:
        row["default_action"] = _default_suggestion_action(row, canonicals)
        if row["default_action"] == "save" and row.get("llm_reviewed") and row.get("llm_action") == "save_alias":
            row["canonical_name"] = row.get("llm_canonical_name") or row.get("canonical_name")
    run.bootstrap_suggestions = [_jsonable(row) for row in suggestions]
    run.bootstrap_diagnostics = _jsonable(diagnostics)
    return {"count": len(suggestions)}


def _default_suggestion_action(row: Dict, canonical_names: List[str]) -> str:
    """Same precedence as ui/stages/bootstrap_alias.py."""
    reviewed, action, confidence = bool(row.get("llm_reviewed")), row.get("llm_action"), row.get("llm_confidence")
    if reviewed and action == "skip":
        return "skip"
    if reviewed and confidence in {"medium", "high"}:
        if action == "save_alias" and row.get("llm_canonical_name") in canonical_names:
            return "save"
        if action in ("move_to_ambiguous", "ignore"):
            return "ignore"
    if bool(row.get("default_save")) or row.get("suggested_action") == "save_alias":
        return "save"
    if row.get("suggested_action") == "ignore":
        return "ignore"
    return "skip"


def _jsonable(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_jsonable(v) for v in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if hasattr(value, "item"):
        return value.item()
    return str(value)


def _split_keywords(values: List[str], virus_name: str) -> List[str]:
    out, seen = [], set()
    for item in [virus_name, *values]:
        for part in re.split(r"[,\n]+", item or ""):
            part = part.strip()
            key = normalize_text(part)
            if key and key not in seen:
                seen.add(key)
                out.append(part)
    return out


def bootstrap_save(run: Run, virus_name: str, keywords: List[str], canonicals: List[str], rows: List[Dict]) -> str:
    """Write the new virus's alias config and registry entry, then go on."""
    virus_name = (virus_name or "").strip() or run.virus_guess or "new virus"
    config = copy.deepcopy(run.seed_config or {"canonical_names": {}})
    config["virus"] = virus_name
    config.setdefault("canonical_names", {})
    for canonical in canonicals:
        config["canonical_names"].setdefault(canonical, [])
    config.setdefault("excluded_names", [])
    config.pop("ignored_names", None)
    config.pop("ambiguous_names", None)
    config["notes"] = ("Bootstrapped from reference feature names. Query aliases were added "
                       "only after coordinate-supported user approval.")
    filename = safe_alias_filename(virus_name)
    path = CONFIG_DIR / filename
    index = 2
    while path.exists():
        path = CONFIG_DIR / f"{Path(filename).stem}_{index}{Path(filename).suffix}"
        index += 1
    write_new_alias_config(config, path)
    approved = [r for r in rows if r.get("action") == "save" and r.get("raw_value") and r.get("canonical_name")]
    excluded = [r for r in rows if r.get("action") == "ignore" and r.get("raw_value")]
    if approved or excluded:
        apply_approved_alias_suggestions(path, approved_rows=approved, excluded_rows=excluded)
    # A bare file name: resolved next to the registry, wherever the data folder is.
    append_alias_registry_entry(REGISTRY_PATH, virus_name=virus_name, keywords=_split_keywords(keywords, virus_name),
                                alias_config_path=Path(path.name))
    _enter_names(run, load_alias_lookup(path), path, virus_name)
    return run.stage


# ── step 2 · review names ────────────────────────────────────────────────

def load_excluded_names(config_path: Optional[Path]) -> set:
    if config_path is None or not Path(config_path).exists():
        return set()
    return {normalize_text(n) for n in get_excluded_names(load_alias_config(Path(config_path)))}


def scan_unknown_names(query_records, alias_lookup, excluded_names, ref_feature_type=None) -> Dict[str, Dict]:
    """One row per exact set of unresolved names (as ui/services._scan_unknown_names)."""
    result: Dict[str, Dict] = {}
    key_by_names: Dict[frozenset, str] = {}
    for rec in query_records:
        selected = select_feature_type(rec, alias_lookup, allowed_types=reference_levels(ref_feature_type))
        if selected is None:
            continue
        for feat in rec.features:
            if feat.type != selected:
                continue
            seen_vals, candidates = set(), []
            for fld in _LOOKUP_QUALIFIER_KEYS:
                val = feat.qualifiers.get(fld, [None])[0]
                if val and val not in seen_vals:
                    seen_vals.add(val)
                    candidates.append(val)
            if not candidates:
                continue
            hits = {v: lookup_field_value(v, alias_lookup) for v in candidates}
            if any(h is not None and h not in (AMBIGUOUS_SENTINEL, EXCLUDED_SENTINEL, IGNORED_SENTINEL) for h in hits.values()):
                continue
            kept = [v for v in candidates if normalize_text(v) not in excluded_names]
            if not kept:
                continue
            names = frozenset(normalize_text(v) for v in kept)
            key = key_by_names.get(names)
            if key is None:
                key = kept[0] if kept[0] not in result else " · ".join(kept)
                base, suffix = key, 2
                while key in result:
                    key, suffix = f"{base} ({suffix})", suffix + 1
                key_by_names[names] = key
                result[key] = {"records": [], "candidates": kept, "ambiguous": False}
            if rec.id not in result[key]["records"]:
                result[key]["records"].append(rec.id)
    return result


def scan_unknown_ref_names(ref_features: list, excluded_names: set) -> List[str]:
    seen = []
    for f in ref_features:
        if f.get("name_source") != "raw":
            continue
        raw = f.get("raw_name") or f.get("name") or ""
        if normalize_text(raw) in excluded_names:
            continue
        if raw and raw not in seen:
            seen.append(raw)
    return sorted(seen)


def _lift_for_review(run: Run) -> Callable[[SeqRecord], list]:
    """Lift a record with the main reference's genes plus those only another has."""
    owners = gene_owners(run.references) if run.several else {}
    sources = [(run.ref_features, run.ref_record)] + [
        (owned, ref.record)
        for ref in run.references[1:]
        for owned in [[f for f in ref.features if owners.get(f["name"]) == ref.label]]
        if owned
    ]
    opts = run.options

    def lift(record: SeqRecord) -> list:
        return [
            row
            for features, ref_record in sources
            for row in lift_all_tblastn(
                features, ref_record, record,
                min_coverage=opts["min_coverage"], min_identity=opts["min_identity"],
                evalue=opts["evalue"], rescue_window=opts["rescue_window"],
            )
        ]
    return lift


def review_compute(run: Run, report: Callable) -> Dict:
    """Position evidence for every row: where each unknown name sits."""
    excluded = load_excluded_names(run.alias_config_path)
    records = {r.id: r for r in run.query_records}
    lifted: Dict[str, list] = {}
    lift_record = _lift_for_review(run)

    def lift(record):
        lifted[record.id] = lift_record(record)
        return lifted[record.id]

    try:
        evidence = position_evidence(
            run.unknown_names, records, run.alias_lookup, excluded, lift,
            lambda done, total, rid: report(done, total, f"Checking positions · {done} of {total} records aligned"),
            run.ref_feature_type,
        )
        status = "ok"
    except Exception as exc:  # e.g. BLAST+ missing: the review still works without it
        log_error("position check for review names", exc)
        evidence, status = {}, "error"
    run.review = {
        "evidence": evidence,
        "lifted": lifted,
        "status": status,
        "patterns": name_patterns(records.values(), run.alias_lookup, excluded, run.ref_feature_type),
    }
    return {"status": status}


def _on_reference(run: Run, row_evidence: Dict) -> Optional[Dict[str, Any]]:
    """The row's sampled span drawn on the reference: record coordinates moved
    onto the reference by that record's offset (genes lifted onto it)."""
    record_id = row_evidence.get("record")
    start, end = row_evidence.get("start"), row_evidence.get("end")
    lifted = (run.review or {}).get("lifted", {}).get(record_id) or []
    if not record_id or start is None or not lifted:
        return None
    from web.results import record_placement  # avoid an import cycle at module load
    strands = {f["name"]: f.get("strand") or "+" for f in run.run_features()}
    offset, flipped = record_placement(lifted, strands, row_evidence.get("record_length") or 0)
    length = row_evidence.get("record_length") or 0
    if flipped:
        start, end = length - end + 1, length - start + 1
    return {"start": start + offset, "end": end + offset}


def names_view(run: Run) -> Dict[str, Any]:
    review = run.review or {}
    evidence = review.get("evidence", {})
    canonicals = list(run.canonical_list)
    base = run.alias_lookup or {}
    rows = []
    for key, info in run.unknown_names.items():
        row_evidence = evidence.get(key, {})
        suggestion = None
        if row_evidence.get("verdict") == DECISIVE and row_evidence.get("gene") in canonicals:
            suggestion = row_evidence["gene"]
        llm = run.llm_reviews.get(key) or run.llm_reviews.get(normalize_text(key)) or {}
        if suggestion is None and llm:
            if llm.get("action") == "save_alias" and llm.get("canonical_name") in canonicals:
                suggestion = llm["canonical_name"]
        rows.append({
            "key": key,
            "candidates": info["candidates"],
            "records": info["records"],
            "evidence": _jsonable(row_evidence),
            "on_reference": _on_reference(run, row_evidence) if row_evidence else None,
            "suggestion": suggestion,
            "llm": _jsonable(llm) if llm else None,
        })
    # Names a row shares with features meant to end up as something else are
    # never pre-selected for saving: as an alias they would rename those too.
    shared = names_shared_elsewhere(
        run.unknown_names, {r["key"]: r["suggestion"] for r in rows}, review.get("patterns") or [], base,
    ) if review else {}
    for row in rows:
        first = row["candidates"][0]
        risky = shared.get(row["key"], set())
        row["shared"] = sorted(risky)
        row["save_default"] = [first] if (
            row["suggestion"] and is_specific_name(first) and first not in risky
            and (row["llm"] or {}).get("action") != "ignore"
        ) else []
    return {
        "virus": run.virus_name,
        "config": Path(run.alias_config_path).name if run.alias_config_path else None,
        "canonicals": canonicals,
        "unknown_ref": run.unknown_ref_names,
        "rows": rows,
        "status": review.get("status") if review else "pending",
        "job": run.review_job,
        "references": [reference_card(r, i) for i, r in enumerate(run.references)] if run.several else [
            {"letter": "A", "label": run.ref_record.id, "length": len(run.ref_record.seq), "genes": reference_genes(run.ref_features)}
        ] if run.ref_record is not None else [],
        "llm": llm_available(),
        "llm_diagnostics": {k: v for k, v in _jsonable(run.llm_diagnostics).items()} if run.llm_diagnostics else None,
        "lift_missing": run.options.get("lift_missing"),
    }


def add_canonicals(run: Run, names: List[str]) -> int:
    """Brand-new canonical names (empty alias list) in the run's alias config."""
    path = run.alias_config_path
    if not path or not Path(path).exists():
        raise StepError("This run has no alias config to add to.")
    cfg = load_alias_config(Path(path))
    added = 0
    for name in names:
        name = name.strip()
        if name and name not in cfg["canonical_names"]:
            cfg["canonical_names"][name] = []
            log_canonical_added(Path(path).name, name)
            added += 1
    if added:
        save_validated_alias_config(Path(path), cfg)
        lookup = load_alias_lookup(Path(path))
        keep_review = run.review
        _enter_names(run, lookup, Path(path), run.virus_name)
        # The positions do not change with a new canonical name.
        run.review = keep_review
        if run.stage == "running":
            run.stage = "names"
    return added


def llm_review(run: Run) -> Dict:
    evidence = (run.review or {}).get("evidence", {})
    ordered = sorted(run.unknown_names, key=lambda key: evidence.get(key, {}).get("verdict") == DECISIVE)
    items = {key: {**run.unknown_names[key], "position": llm_position_context(evidence.get(key, {}))} for key in ordered}
    existing: Dict[str, List[str]] = {}
    if run.alias_config_path and Path(run.alias_config_path).exists():
        for canonical, entry in load_alias_config(Path(run.alias_config_path)).get("canonical_names", {}).items():
            aliases = entry.get("aliases", []) if isinstance(entry, dict) else entry
            existing[canonical] = list(aliases)[:12]
    reviews, diagnostics = review_unresolved_names(
        unknown_items=items,
        ambiguous_items={},
        virus_name=run.virus_name or "unknown virus",
        canonical_names=run.canonical_list,
        excluded_names=load_excluded_names(run.alias_config_path),
        cache=run.llm_cache,
        existing_aliases=existing,
    )
    run.llm_reviews, run.llm_diagnostics = reviews, diagnostics
    return _jsonable(diagnostics)


def apply_names(run: Run, decisions: Dict[str, Optional[str]], save: Dict[str, List[str]]) -> Dict[str, Any]:
    """Map the decided rows for this run (no other feature changes name) and
    save the ticked names to the alias config."""
    decisions = {k: (v or None) for k, v in decisions.items() if k in run.unknown_names}
    patterns = (run.review or {}).get("patterns")
    if patterns is None:
        excluded = load_excluded_names(run.alias_config_path)
        patterns = name_patterns(run.query_records, run.alias_lookup, excluded, run.ref_feature_type)
    session_lookup, blocked = plan_session_lookup(run.unknown_names, decisions, patterns, run.alias_lookup or {})
    to_save: Dict[str, str] = {}
    for key, canonical in decisions.items():
        if canonical:
            for candidate in save.get(key, []):
                if candidate in run.unknown_names[key]["candidates"]:
                    to_save[candidate] = canonical
    written = 0
    if to_save and run.alias_config_path and Path(run.alias_config_path).exists():
        cfg = load_alias_config(Path(run.alias_config_path))
        for raw_name, canonical in to_save.items():
            aliases = cfg["canonical_names"].get(canonical)
            if aliases is None:
                continue
            aliases = aliases.get("aliases", []) if isinstance(aliases, dict) else aliases
            if raw_name not in aliases:
                aliases.append(raw_name)
                log_alias_added(Path(run.alias_config_path).name, raw_name, canonical)
                written += 1
        if written:
            save_validated_alias_config(Path(run.alias_config_path), cfg)
    if decisions:
        log_session_decisions(decisions=dict(session_lookup), saved_names=list(to_save))
    run.resolver = dict(session_lookup)
    run.stage = "running"
    return {"saved": written, "blocked": blocked, "mapped": sum(1 for v in decisions.values() if v)}


def effective_lookup(run: Run) -> Dict[str, str]:
    effective = dict(run.alias_lookup or {})
    for raw_name, canonical in run.resolver.items():
        if canonical:
            effective[normalize_text(raw_name)] = canonical
    return effective


def remember_references(run: Run) -> None:
    """Keep this run's references so the next run only needs the query file."""
    if run.references:
        items = [(o.get("path"), o.get("saved_id"), r.record, r.feature_type, len(r.features))
                 for o, r in zip(run.reference_sources, run.references)]
    else:
        origin = run.reference_sources[0] if run.reference_sources else {}
        items = [(origin.get("path"), origin.get("saved_id"), run.ref_record, run.ref_feature_type, len(run.ref_features))]
    for source, saved_id, record, feature_type, n_features in items:
        if not source:
            continue
        try:
            if saved_id:
                mark_used(saved_id)
            else:
                save_reference(Path(source), record, run.virus_name, feature_type, n_features)
        except OSError as exc:  # never block a run over the convenience copy
            log_error("saving reference", exc)


def log_start(run: Run) -> None:
    opts = run.options
    log_run_start(
        ref_id=" + ".join(r.label for r in run.references) if run.several else run.ref_record.id,
        n_queries=len(run.query_records),
        min_coverage=opts["min_coverage"], min_identity=opts["min_identity"],
        evalue=opts["evalue"], rescue_window=opts["rescue_window"],
        virus_name=run.virus_name,
        alias_config=Path(run.alias_config_path).name if run.alias_config_path else None,
    )


def log_complete(run: Run, summary: Dict[str, int]) -> None:
    log_run_complete(
        ref_id=" + ".join(r.label for r in run.references) if run.several else run.ref_record.id,
        n_queries=len(run.query_records), summary=summary,
    )


def next_run_number() -> int:
    _RUN_COUNTER[0] += 1
    return _RUN_COUNTER[0]
