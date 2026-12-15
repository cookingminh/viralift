"""Running a run, and everything the Results and Export screens show.

Mirrors ui/stages/running.py and ui/stages/results.py: the same pipeline
calls, the same record health, annotation-check choices, manual tblastn
lifts, FASTA filters and left-out reasons, without Streamlit.
"""
from __future__ import annotations

import csv
import multiprocessing
import os
import dataclasses
import io
import time
from collections import Counter, deque
from concurrent.futures import ProcessPoolExecutor, as_completed
from statistics import median
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from app.src.features.multi_ref import (
    FAR_IDENTITY_PCT, LONG_PROTEIN_AA, MIN_LEAN_POINTS, MIN_LEAN_RESIDUES, SWITCH_MARGIN, letter, summarize_choices, tag,
)
from app.src.features.variants import ends_with_stop, frameshift_suspected, gene_variants
from app.src.io.result_writer import summarize_counts
from app.src.io.run_logger import log_error
from app.src.lifting.base import PASS_STATUSES, STATUS_META, LiftedFeature
from app.src.lifting.gene_presence import NOT_IN_SEQUENCE, missing_genes_outside_record, nothing_located
from app.src.lifting.tblastn_lifter import process_one_query_record, translate_feature
from app.src.pipeline import PipelineConfig, run_pipeline, run_pipeline_multi
from Bio.Seq import Seq
from ui.fasta_names import FIELDS, PRESETS, build_header, load_settings, make_unique, record_metadata, save_settings, valid_settings
from web.core import Run, effective_lookup, log_complete, log_start, next_run_number, remember_references

Results = List[Tuple[str, List[LiftedFeature]]]

REVIEW_STATUSES = {s for s, m in STATUS_META.items() if m.get("category") == "review"}
ADJUSTED = {"ok_rescued", "ok_extrapolated", "ok_no_start_codon", "ok_no_stop_codon", "ok_gap_filled"}
FAILED = {"no_hit", "translation_fail"}
NOT_COMPARABLE = {"not_in_reference", "excluded_name"}
MANUALLY_APPROVABLE = {"invalid_boundaries", "low_coverage", "low_identity", "low_coverage_and_identity", "overlong_annotation"}
HEALTH_ORDER = ("failed", "needs_review", "no_genes", "partial", "passed", "empty")


# ── marks ─────────────────────────────────────────────────────────────────

def mark(lf: LiftedFeature) -> str:
    """The design system's six marks: d t r l n q x (see C00 · Status marks)."""
    status = lf.status
    if status == NOT_IN_SEQUENCE:
        return "x"
    if status in NOT_COMPARABLE:
        return "q"
    if status in FAILED:
        return "n"
    if status in REVIEW_STATUSES:
        return "l"
    if status in ADJUSTED:
        return "r"
    return "t" if lf.method == "tblastn" else "d"


# Same rules as the Streamlit matrix (ui/genome_map.py): hatched cells are genes
# tblastn put on the record; an orange corner marks a passing gene much shorter
# than its reference gene.
SHORT_FRACTION = 0.8


def placed_by_tblastn(lf: LiftedFeature) -> bool:
    return lf.method == "tblastn" and lf.query_start is not None and lf.query_end is not None


def variant_flag(lf: LiftedFeature) -> Optional[str]:
    """Quick flags for the matrix, without aligning anything: "fs" a frameshift
    is suspected, "stop" the gene ends at a stop codon well before the
    reference gene does (an early stop)."""
    if frameshift_suspected(lf):
        return "fs"
    if is_much_shorter(lf) and ends_with_stop(lf.sequence):
        return "stop"
    return None


def is_much_shorter(lf: LiftedFeature, fraction: float = SHORT_FRACTION) -> bool:
    if None in (lf.query_start, lf.query_end, lf.ref_start, lf.ref_end) or lf.status not in PASS_STATUSES:
        return False
    return (lf.query_end - lf.query_start + 1) < fraction * (lf.ref_end - lf.ref_start + 1)


def record_placement(features: Sequence[LiftedFeature], ref_strands: Dict[str, str], length: int) -> Tuple[int, bool]:
    """(offset, flipped) lining a record up with its reference (ui/genome_map.py)."""
    placed = [
        lf for lf in features
        if lf.query_start is not None and lf.query_end is not None and lf.ref_start is not None
        and lf.ref_end is not None and lf.status in PASS_STATUSES
    ]
    if not placed:
        return 0, False
    same = sum(lf.query_end - lf.query_start + 1 for lf in placed if lf.strand == ref_strands.get(lf.name, "+"))
    opposite = sum(lf.query_end - lf.query_start + 1 for lf in placed if lf.strand != ref_strands.get(lf.name, "+"))
    flipped = opposite > same
    starts = [(length - lf.query_end + 1) if flipped else lf.query_start for lf in placed]
    offset = median(lf.ref_start - start for lf, start in zip(placed, starts))
    return int(round(offset)), flipped


# ── running ───────────────────────────────────────────────────────────────

def run_config(run: Run) -> PipelineConfig:
    o = run.options
    return PipelineConfig(
        min_coverage=o["min_coverage"], min_identity=o["min_identity"], evalue=o["evalue"],
        rescue_window=o["rescue_window"], catch_record_errors=True,
        lift_missing=o["lift_missing"], check_annotations=o["check_annotations"],
    )


# Records are independent, and most of a run is CPU-bound protein alignment
# (the annotation check), so a large run is spread over worker processes.
# Each worker calls the same run_pipeline / run_pipeline_multi on one record,
# so the rows are exactly those of a sequential run. Small runs stay in this
# process: starting workers costs more than it saves.
PARALLEL_MIN_RECORDS = 12
_POOL = None
_POOL_SIZE = 0


def _workers() -> int:
    env = os.environ.get("VIRALIFT_WORKERS")
    if env and env.isdigit():
        return max(1, int(env))
    return max(1, min(8, (os.cpu_count() or 2) - 1))


def _exit_with_parent(parent: int) -> None:
    """Worker initializer: leave as soon as the server process is gone (the
    desktop app quit, or the server was killed), so no worker lingers."""
    import threading

    def watch() -> None:
        if os.name == "nt":
            import ctypes
            SYNCHRONIZE, INFINITE = 0x00100000, 0xFFFFFFFF
            handle = ctypes.windll.kernel32.OpenProcess(SYNCHRONIZE, False, parent)
            if handle:
                ctypes.windll.kernel32.WaitForSingleObject(handle, INFINITE)
            os._exit(0)
        while os.getppid() == parent:
            time.sleep(1.0)
        os._exit(0)

    threading.Thread(target=watch, name="viralift-parent-watch", daemon=True).start()


def _pool():
    """One pool for the server's lifetime: workers start once and keep their
    alignment caches warm between runs."""
    global _POOL, _POOL_SIZE
    size = _workers()
    if _POOL is None or _POOL_SIZE != size:
        if _POOL is not None:
            _POOL.shutdown(wait=False, cancel_futures=True)
        _POOL = ProcessPoolExecutor(
            max_workers=size, mp_context=multiprocessing.get_context("spawn"),
            initializer=_exit_with_parent, initargs=(os.getpid(),),
        )
        _POOL_SIZE = size
    return _POOL


def _reset_pool() -> None:
    global _POOL
    if _POOL is not None:
        _POOL.shutdown(wait=False, cancel_futures=True)
    _POOL = None


def _one_record(job: Tuple) -> Dict[str, Any]:
    """Process one record (in this process or a worker)."""
    several, refs, ref_record, ref_features, ref_feature_type, lookup, cfg, record = job
    t0 = time.time()
    if several:
        result = run_pipeline_multi(refs, [record], lookup, cfg)
    else:
        result = run_pipeline(ref_record, [record], ref_features, ref_feature_type, lookup, cfg)
    return {
        "features": result.all_results[0][1] if result.all_results else [],
        "errors": result.errors,
        "choices": dict(result.reference_choices) if several else {},
        "ref_errors": list(result.reference_errors) if several else [],
        "direct": result.direct_count,
        "lifted": result.lifted_count,
        "checked": result.annotations_checked,
        "time": time.time() - t0,
    }


def execute(run: Run, report: Callable) -> Dict:
    """Run the pipeline record by record, so the screen can show each one as it
    finishes. Each record goes through the real run_pipeline /
    run_pipeline_multi, in a worker process when the run is large."""
    remember_references(run)
    log_start(run)
    cfg = run_config(run)
    lookup = effective_lookup(run)
    records = run.query_records
    total = len(records)
    expected = len(run.run_features())
    outputs: List[Optional[Dict[str, Any]]] = [None] * total
    counts = {"direct": 0, "lifted": 0, "failed": 0}
    latest: deque = deque(maxlen=6)
    started = time.time()
    strands = {f["name"]: f.get("strand") or "+" for f in run.ref_features}
    job = lambda record: (run.several, run.references if run.several else None, run.ref_record,
                          run.ref_features, run.ref_feature_type, lookup, cfg, record)

    def finished(index: int, out: Dict[str, Any], done: int) -> None:
        record = records[index]
        outputs[index] = out
        failed = bool(out["errors"])
        counts["failed"] += failed
        if not failed:
            counts["direct"] += out["direct"]
            counts["lifted"] += out["lifted"]
        features = out["features"]
        route_name = "failed" if failed else ("tblastn" if out["lifted"] else ("direct + check" if out["checked"] else "direct"))
        placed = sum(1 for f in features if f.status in PASS_STATUSES and f.query_start is not None and f.ref_start is not None)
        review = sum(1 for f in features if f.status in REVIEW_STATUSES)
        outside = missing_genes_outside_record(features, len(record.seq), strands) if not run.several else []
        latest.appendleft({
            "id": record.id, "route": route_name, "placed": placed, "expected": expected,
            "review": review, "partial": bool(outside), "time": round(out["time"], 2),
            "error": out["errors"][0]["error"] if failed else None,
        })
        elapsed = time.time() - started
        eta = (elapsed / done) * (total - done) if done else None
        report(done, total, f"{record.id} · {route_name}", **counts, latest=list(latest), eta=eta,
               workers=workers)

    workers = _workers() if total >= PARALLEL_MIN_RECORDS else 1
    report(0, total, "Starting", **counts, latest=[], eta=None, workers=workers)
    pending = list(range(total))
    if workers > 1:
        try:
            pool = _pool()
            futures = {pool.submit(_one_record, job(records[i])): i for i in pending}
            done = 0
            for future in as_completed(futures):
                done += 1
                finished(futures[future], future.result(), done)
            pending = []
        except Exception as exc:  # a broken pool must never lose the run
            log_error("parallel run, continuing in one process", exc)
            _reset_pool()
            pending = [i for i in range(total) if outputs[i] is None]
            workers = 1
    for i in pending:
        finished(i, _one_record(job(records[i])), sum(1 for o in outputs if o is not None) + 1)

    all_results: Results = []
    choices: Dict[str, Any] = {}
    ref_errors: List[Dict] = []
    errors: List[Dict] = []
    for record, out in zip(records, outputs):
        all_results.append((record.id, out["features"]))
        errors.extend(out["errors"])
        choices.update(out["choices"])
        ref_errors.extend(out["ref_errors"])

    summary = summarize_counts(all_results)
    log_complete(run, summary)
    with run.lock:
        run.all_results = all_results
        run.reference_choices = choices
        run.reference_errors = ref_errors
        run.errors = errors
        run.choices, run.manual_lifts = {}, {}
        run.approved, run.excluded = set(), set()
        run.choice_version += 1
        run.views_cache = None
        run.run_number = next_run_number()
        run.stage = "results"
    report(total, total, "done", **counts, latest=list(latest), eta=0)
    return {"records": total, **counts}


# ── views of a finished run ──────────────────────────────────────────────

def _letters(run: Run) -> Dict[str, str]:
    return {r.label: letter(i) for i, r in enumerate(run.references)} if run.several else {}


def _internal_stop(sequence: Optional[str]) -> Optional[int]:
    """1-based codon of the first in-frame stop before the last codon, if any:
    the check validate_cds_boundaries fails a CDS on (invalid_boundaries)."""
    if not sequence or len(sequence) % 3:
        return None
    seq = sequence.upper()
    for i in range(0, len(seq) - 3, 3):
        if seq[i:i + 3] in ("TAA", "TAG", "TGA"):
            return i // 3 + 1
    return None


def record_reference(run: Run, record_id: str):
    if not run.several:
        return None
    choice = run.reference_choices.get(record_id)
    label = choice.chosen if choice is not None else None
    return next((r for r in run.references if r.label == label), run.references[0])


def own_rows(run: Run, record_id: str, features: List[LiftedFeature]) -> List[int]:
    own = record_reference(run, record_id)
    if own is None:
        return list(range(len(features)))
    return [i for i, f in enumerate(features) if f.reference in (None, own.label)]


def own_strands(run: Run, record_id: str) -> Dict[str, str]:
    own = record_reference(run, record_id)
    features = own.features if own is not None else run.ref_features
    return {f["name"]: f.get("strand") or "+" for f in features}


def views(run: Run) -> Tuple[Results, Results]:
    """(chosen, display): rows with the user's choices, and the same rows with
    no_hit genes outside a partial record shown as not_in_sequence."""
    cached = run.views_cache
    if cached and cached[0] is run.all_results and cached[1] == run.choice_version:
        return cached[2], cached[3]
    chosen = [
        (rid, [run.choices.get((rid, f.name), f) if f.ref_start is not None else f for f in features])
        for rid, features in run.all_results
    ] if run.choices else run.all_results
    display = []
    for rid, features in chosen:
        record = run.record(rid)
        length = len(record.seq) if record is not None else 0
        if run.several:
            own = own_rows(run, rid, features)
            inside = missing_genes_outside_record([features[i] for i in own], length, own_strands(run, rid))
            outside = {own[i] for i in inside}
        else:
            outside = set(missing_genes_outside_record(features, length, own_strands(run, rid)))
        display.append((rid, [dataclasses.replace(f, status=NOT_IN_SEQUENCE) if i in outside else f
                              for i, f in enumerate(features)]))
    run.views_cache = (run.all_results, run.choice_version, chosen, display)
    return chosen, display


def health(run: Run, record_id: str, features: List[LiftedFeature], errors: Dict[str, str]) -> str:
    if record_id in errors:
        return "failed"
    if not features:
        return "empty"
    if nothing_located(features):
        return "no_genes"
    if any(f.status in REVIEW_STATUSES for f in features):
        return "needs_review"
    if any(f.status == NOT_IN_SEQUENCE for f in features):
        return "partial"
    return "passed"


def label_map(run: Run) -> Dict[str, str]:
    """{canonical: display name}: the reference's own names when asked for."""
    if not run.options.get("use_ref_names"):
        return {}
    return {f["name"]: f["raw_name"] for f in run.run_features() if f.get("raw_name") and f.get("name")}


def gene_list(run: Run) -> List[Dict[str, Any]]:
    labels = label_map(run)
    owners = {}
    if run.several:
        from app.src.features.multi_ref import gene_owners
        owners = gene_owners(run.references)
    letters = _letters(run)
    # Every reference shares the run's gene names: a column names the
    # references only when some of them lack the gene.
    has = {r.label: {x.get("name") for x in r.features} for r in run.references} if run.several else {}
    out = []
    for f in run.run_features():
        name = f.get("name") or f.get("raw_name")
        holders = [letters.get(label) for label, names in has.items() if name in names]
        out.append({
            "name": name, "label": labels.get(name, name), "start": int(f["start"]), "end": int(f["end"]),
            "strand": f.get("strand") or "+",
            "ref": "".join(holders) if owners and 0 < len(holders) < len(has) else None,
        })
    return out


def export_key(record_id: str, lf: LiftedFeature, gene: str) -> str:
    return "|".join(str(v) for v in (record_id, gene, lf.status, lf.query_start, lf.query_end, lf.strand))


def _pct(value: Optional[float], digits: int = 1) -> Optional[float]:
    return None if value is None else round(float(value), digits)


def results_view(run: Run) -> Dict[str, Any]:
    chosen, display = views(run)
    genes = gene_list(run)
    names = [g["name"] for g in genes]
    labels = label_map(run)
    letters = _letters(run)
    errors = {e["record_id"]: e["error"] for e in run.errors}

    records = []
    gene_pass = Counter()
    gene_total = Counter()
    flags = []
    summary = summarize_counts(display)
    absent = summary.pop(NOT_IN_SEQUENCE, 0)
    rows_total = passing = review = 0
    method_counts: Counter = Counter()
    check_counts: Counter = Counter()
    checked = replaced = 0
    partial_records = 0
    variant_genes: Counter = Counter()
    variant_records: Dict[str, set] = {"fs": set(), "stop": set()}
    order = {rid: i for i, (rid, _) in enumerate(display)}
    for rid, features in display:
        record = run.record(rid)
        by_name: Dict[str, LiftedFeature] = {}
        for f in features:
            by_name.setdefault(f.name, f)
        h = health(run, rid, features, errors)
        partial_records += any(f.status == NOT_IN_SEQUENCE for f in features)
        own = record_reference(run, rid)
        own_label = own.label if own is not None else None
        cells = []
        for name in names:
            f = by_name.get(name)
            if f is None:
                cells.append(None)
                continue
            cells.append([mark(f), f.status, _pct(f.identity), _pct((f.coverage or 0) * 100 if f.coverage is not None else None),
                          letters.get(f.reference) if run.several and f.reference and f.reference != own_label else None,
                          1 if placed_by_tblastn(f) else 0, 1 if is_much_shorter(f) else 0, variant_flag(f)])
        extra = [f.name for f in features if f.name not in set(names)]
        for f in features:
            rows_total += 1
            if f.status == NOT_IN_SEQUENCE:
                continue
            method_counts[f.method or "unknown"] += 1
            if f.annotation_check:
                checked += 1
                check_counts[f.annotation_check] += 1
                replaced += f.annotation is not None
            gene_total[f.name] += 1
            flag = variant_flag(f)
            if flag:
                variant_genes[flag] += 1
                variant_records[flag].add(rid)
            if f.status in PASS_STATUSES:
                passing += 1
                gene_pass[f.name] += 1
            if f.status in REVIEW_STATUSES:
                review += 1
                flags.append({
                    "record": rid, "gene": f.name, "label": labels.get(f.name, f.name), "status": f.status,
                    "identity": _pct(f.identity), "coverage": _pct(f.coverage * 100 if f.coverage is not None else None),
                    "source_name": f.source_name, "start": f.query_start, "end": f.query_end,
                    "length": (f.query_end - f.query_start + 1) if f.query_start and f.query_end else None,
                    "method": f.method, "order": order[rid],
                    "key": export_key(rid, f, labels.get(f.name, f.name)),
                })
        choice = run.reference_choices.get(rid)
        in_sequence = [f for f in by_name.values() if f.status != NOT_IN_SEQUENCE]
        records.append({
            "id": rid,
            "length": len(record.seq) if record is not None else None,
            "health": h,
            "ref": letters.get(choice.chosen) if choice is not None else None,
            "cells": cells,
            "extra": extra,
            "review": sum(1 for f in features if f.status in REVIEW_STATUSES),
            "passed": sum(1 for f in in_sequence if f.status in PASS_STATUSES),
            "total": len(in_sequence),
            "error": errors.get(rid),
        })
    for flag in flags:
        flag["approved"] = flag["key"] in run.approved
        flag["excluded"] = flag["key"] in run.excluded
    flags.sort(key=lambda f: (f["order"], names.index(f["gene"]) if f["gene"] in names else 99))

    in_sequence = rows_total - absent
    per_gene = [{"name": g["name"], "label": g["label"], "passed": gene_pass[g["name"]], "total": gene_total[g["name"]]} for g in genes]
    view: Dict[str, Any] = {
        "run_number": run.run_number,
        "context": run.context_label(),
        "virus": run.virus_name,
        "genes": genes,
        # The matrix's reference bar: genes are drawn at their start/end on it.
        "reference": {"id": run.ref_record.id, "length": len(run.ref_record.seq)},
        "records": records,
        "numbers": {
            "records": len(display),
            "failed": len(errors),
            "features": in_sequence,
            "absent": absent,
            "passing": passing,
            "review": review,
            "partial_records": partial_records,
            "methods": dict(method_counts),
            "checked": checked,
            "check_counts": dict(check_counts),
            "replaced": replaced,
            "summary": summary,
            "variants": {k: {"genes": variant_genes[k], "records": len(variant_records[k])} for k in ("fs", "stop")},
        },
        "per_gene": per_gene,
        # so the page can count the same way over the records it shows
        "pass_statuses": sorted(PASS_STATUSES),
        "absent_status": NOT_IN_SEQUENCE,
        "flags": flags,
        "errors": [{"record": e["record_id"], "error": e["error"]} for e in run.errors],
        "options": run.options,
        "several": run.several,
        "approved": len(run.approved),
        "excluded": len(run.excluded),
        "default_export_gene": _default_export_gene(per_gene),
    }
    if run.several:
        view["references"] = references_view(run, display)
    return view


def _default_export_gene(per_gene: List[Dict]) -> Optional[str]:
    """The gene the footer offers to export: the last one picked, else the first."""
    return per_gene[0]["name"] if per_gene else None


def references_view(run: Run, display: Results) -> Dict[str, Any]:
    from web.core import compare_payload, reference_card
    letters = _letters(run)
    usage, far = summarize_choices([r.label for r in run.references], run.reference_choices)
    total = max(1, len(run.reference_choices))
    cards = []
    for i, ref in enumerate(run.references):
        u = usage.get(ref.label)
        card = reference_card(ref, i)
        card.update({"records": u.records if u else 0, "share": (u.records if u else 0) / total,
                     "median_identity": u.median_identity if u else None})
        cards.append(card)
    kept_over = 0
    split = 0
    for choice in run.reference_choices.values():
        if choice.kept_over is not None:
            kept_over += 1
        if choice.is_split:
            split += 1
    added = sum(c.added for c in run.reference_choices.values())
    # Which reference each record and each gene is actually closest to, used or not.
    closest = Counter()
    lean: Dict[str, Counter] = {}
    for choice in run.reference_choices.values():
        if choice.fits:
            best = max(f.fit for f in choice.fits)
            first = next(f for f in choice.fits if f.fit == best)
            closest[letters.get(first.label)] += 1
        for a in choice.affinities:
            lean.setdefault(a.name, Counter())[letters.get(a.closest) if a.leans else "tie"] += 1
    labels = label_map(run)
    order = [f["name"] for f in run.run_features()]
    genes = [{"gene": name, "label": labels.get(name, name), "records": sum(lean[name].values()),
              "closer": {letters.get(r.label): lean[name].get(letters.get(r.label), 0) for r in run.references},
              "tie": lean[name].get("tie", 0)}
             for name in sorted(lean, key=lambda n: order.index(n) if n in order else len(order))]
    for card in cards:
        card["closest"] = closest.get(card["letter"], 0)
    key = ("compare-run", tuple(r.label for r in run.references))
    if key not in run.export:
        run.export[key] = compare_payload(run.references)
    compare = run.export[key]
    boundary = sorted({g for pair in compare["pairs"] for g in pair["boundary"]})
    return {
        "cards": cards,
        "far": [{"record": rid, "identity": round(identity, 1)} for rid, identity in far],
        "far_identity": FAR_IDENTITY_PCT,
        "kept_over": kept_over,
        "split": split,
        "added": added,
        "genes": genes,
        "margin": round(SWITCH_MARGIN * 100, 1),
        "boundary": boundary,
        "compare": compare,
        "letters": letters,
    }


# ── one record ────────────────────────────────────────────────────────────

def _rescue_text(lf: LiftedFeature) -> str:
    if lf.rescue_action:
        return lf.rescue_action
    if lf.rescue_target and lf.rescue_offset is not None:
        return f"{lf.rescue_target} {lf.rescue_offset:+d} bp"
    if lf.rescue_offset is not None:
        return f"start {lf.rescue_offset:+d} bp"
    return ""


def feature_view(run: Run, record_id: str, lf: LiftedFeature, labels: Dict[str, str], letters: Dict[str, str]) -> Dict[str, Any]:
    gene = labels.get(lf.name, lf.name)
    own = record_reference(run, record_id)
    key = export_key(record_id, lf, gene)
    return {
        "name": lf.name,
        "label": gene,
        "source_name": lf.source_name,
        "ref_start": lf.ref_start, "ref_end": lf.ref_end,
        "start": lf.query_start, "end": lf.query_end,
        "strand": lf.strand,
        "status": lf.status, "mark": mark(lf), "method": lf.method,
        "coverage": _pct(lf.coverage * 100 if lf.coverage is not None else None),
        "identity": _pct(lf.identity),
        "raw_start": lf.raw_start, "raw_end": lf.raw_end,
        "rescue": _rescue_text(lf),
        "has_start": lf.has_start_codon, "has_stop": lf.has_stop_codon, "in_frame": lf.in_frame,
        "internal_stop": _internal_stop(lf.sequence),
        "first_stop_end": lf.first_stop_end,
        "annotation_check": lf.annotation_check, "best_match": lf.best_match,
        "annotation": {"start": lf.annotation.query_start, "end": lf.annotation.query_end,
                       "identity": _pct(lf.annotation.identity)} if lf.annotation is not None else None,
        # Set only for a gene taken from a reference other than the record's own.
        "ref": letters.get(lf.reference) if lf.reference and own is not None and lf.reference != own.label else None,
        "length": (lf.query_end - lf.query_start + 1) if lf.query_start and lf.query_end else None,
        "ref_length": (lf.ref_end - lf.ref_start + 1) if lf.ref_start and lf.ref_end else None,
        "has_sequence": bool(lf.sequence),
        "key": key,
        "approved": key in run.approved,
        "excluded": key in run.excluded,
        "chosen": (record_id, lf.name) in run.choices,
    }


def record_view(run: Run, record_id: str) -> Dict[str, Any]:
    chosen, display = views(run)
    features = next((fs for rid, fs in display if rid == record_id), None)
    record = run.record(record_id)
    if features is None or record is None:
        raise KeyError(record_id)
    errors = {e["record_id"]: e["error"] for e in run.errors}
    labels = label_map(run)
    letters = _letters(run)
    own = record_reference(run, record_id)
    own_idx = own_rows(run, record_id, features)
    offset, flipped = record_placement([features[i] for i in own_idx], own_strands(run, record_id), len(record.seq))
    from web.core import reference_genes
    ref_features = own.features if own is not None else run.ref_features
    view: Dict[str, Any] = {
        "id": record_id,
        "description": record.description,
        "length": len(record.seq),
        "health": health(run, record_id, features, errors),
        "error": errors.get(record_id),
        "annotated": any(f.method == "direct" for f in features),
        "reference": {
            "letter": letters.get(own.label) if own is not None else None,
            "label": own.label if own is not None else run.ref_record.id,
            "length": own.length if own is not None else len(run.ref_record.seq),
            "genes": reference_genes(ref_features),
        },
        "placement": {"offset": offset, "flipped": flipped},
        "features": [feature_view(run, record_id, f, labels, letters) for f in features],
        "placed": sum(1 for f in features if f.status in PASS_STATUSES and f.query_start is not None and f.ref_start is not None),
        "expected": len(run.run_features()),
    }
    choice = run.reference_choices.get(record_id)
    if choice is not None:
        view["choice"] = {
            "chosen": letters.get(choice.chosen),
            "basis": choice.basis,
            "fits": [{"ref": letters.get(f.label), "label": f.label, "fit": round(f.fit * 100, 1), "passed": f.passed,
                      "expected": f.expected, "identity": _pct(f.identity)} for f in choice.fits],
            "affinities": [{"gene": a.name, "label": labels.get(a.name, a.name), "closest": letters.get(a.closest),
                            "gap": round(a.gap, 1), "residues": round(a.residues, 1), "leans": a.leans,
                            "identities": {letters.get(k): round(v, 1) for k, v in a.identities.items()}}
                           for a in choice.affinities],
            "elsewhere": [a.name for a in choice.elsewhere],
            "added": choice.added,
            # the rules, for the explanation in the panel
            "margin": round(SWITCH_MARGIN * 100, 1),
            "lean_points": MIN_LEAN_POINTS,
            "lean_residues": MIN_LEAN_RESIDUES,
            "long_aa": LONG_PROTEIN_AA,
        }
    return view


def _run_row(run: Run, record_id: str, name: str) -> Optional[LiftedFeature]:
    for rid, features in run.all_results:
        if rid == record_id:
            return next((f for f in features if f.name == name and f.ref_start is not None), None)
    return None


def _lift_key(run: Run, record_id: str, reference: Optional[str] = None) -> str:
    if not run.several:
        return record_id
    return f"{record_id}\x1f{reference or record_reference(run, record_id).label}"


def manual_lift(run: Run, record_id: str, reference: Optional[str] = None) -> List[LiftedFeature]:
    key = _lift_key(run, record_id, reference)
    if key not in run.manual_lifts:
        record = run.record(record_id)
        ref = next((r for r in run.references if r.label == reference), None) or record_reference(run, record_id)
        o = run.options
        rows = process_one_query_record(
            ref_record=ref.record if ref else run.ref_record,
            query_record=record,
            ref_cds=ref.features if ref else run.ref_features,
            ref_feature_type=ref.feature_type if ref else run.ref_feature_type,
            min_coverage=o["min_coverage"], min_identity=o["min_identity"], evalue=o["evalue"],
            rescue_window=o["rescue_window"], quiet=True,
        )
        run.manual_lifts[key] = tag(rows, ref.label) if ref else rows
    return run.manual_lifts[key]


def _find(run: Run, record_id: str, name: str) -> LiftedFeature:
    _, display = views(run)
    features = next((fs for rid, fs in display if rid == record_id), None)
    if features is None:
        raise KeyError(record_id)
    lf = next((f for f in features if f.name == name), None)
    if lf is None:
        raise KeyError(name)
    return lf


def _protein(sequence: Optional[str], strand: str) -> Optional[str]:
    if not sequence:
        return None
    try:
        seq = Seq(sequence[: len(sequence) - len(sequence) % 3])
        return str(seq.translate(table=1)).rstrip("*")
    except Exception:
        return None


def _ref_protein(run: Run, lf: LiftedFeature) -> Optional[str]:
    """The reference protein this gene was lifted or checked against."""
    cache = run.__dict__.setdefault("_ref_proteins", {})
    key = (lf.reference, lf.name)
    if key not in cache:
        if run.several and lf.reference:
            ref = next((r for r in run.references if r.label == lf.reference), None)
            record, features = (ref.record, ref.features) if ref is not None else (None, [])
        else:
            record, features = run.ref_record, run.ref_features
        feature = next((f for f in features if f.get("name") == lf.name), None)
        protein = translate_feature(feature, record) if feature is not None and record is not None else None
        cache[key] = protein.rstrip("*") if protein else None
    return cache[key]


def _variants(run: Run, record_id: str, lf: LiftedFeature) -> Dict[str, Any]:
    cache = run.__dict__.setdefault("_variants", {})
    key = (record_id, lf.name, lf.reference, lf.query_start, lf.query_end, lf.status)
    if key not in cache:
        cache[key] = gene_variants(lf, _ref_protein(run, lf))
    return cache[key]


def variants_view(run: Run, record_id: str, name: str) -> Dict[str, Any]:
    """Protein differences of one gene against its reference gene."""
    lf = _find(run, record_id, name)
    out = dict(_variants(run, record_id, lf))
    letters = _letters(run)
    out["reference"] = lf.reference or (run.ref_record.id if run.ref_record is not None else None)
    out["letter"] = letters.get(lf.reference) if run.several and lf.reference else None
    return out


VARIANT_COLUMNS = ("record_id", "gene", "reference", "kind", "change", "ref_pos", "ref", "alt", "rec_pos", "record_nt", "note")


def variants_tsv(run: Run) -> Tuple[str, int]:
    """Every difference of every placed gene against its reference, one per row."""
    _, display = views(run)
    labels = label_map(run)
    buf = io.StringIO()
    writer = csv.writer(buf, delimiter="\t", lineterminator="\n")
    writer.writerow(VARIANT_COLUMNS)
    rows = 0
    for rid, features in display:
        for lf in features:
            if not lf.sequence or lf.status == NOT_IN_SEQUENCE:
                continue
            out = _variants(run, rid, lf)
            for v in out["variants"]:
                nt = None
                if v.get("rec_pos") and lf.query_start and lf.query_end:
                    offset = (v["rec_pos"] - 1) * 3
                    nt = lf.query_start + offset if lf.strand != "-" else lf.query_end - offset
                writer.writerow([rid, labels.get(lf.name, lf.name), lf.reference or run.ref_record.id, v["kind"], v["label"],
                                 v["ref_pos"], v["ref"], v["alt"], v.get("rec_pos") or "", nt or "", v.get("note") or ""])
                rows += 1
    return buf.getvalue(), rows


def gene_view(run: Run, record_id: str, name: str) -> Dict[str, Any]:
    """One gene of one record: numbers, sequence, and the annotation check."""
    lf = _find(run, record_id, name)
    labels, letters = label_map(run), _letters(run)
    view = feature_view(run, record_id, lf, labels, letters)
    view["nt"] = lf.sequence
    view["aa"] = _protein(lf.sequence, lf.strand)
    view["cutoffs"] = {"coverage": run.options["min_coverage"] * 100, "identity": run.options["min_identity"] * 100}
    view["check"] = _check_view(run, record_id, lf)
    view["on_record"] = _reference_on_record(run, record_id, lf)
    view["export"] = _export_state(run, record_id, lf, labels.get(lf.name, lf.name))
    return view


def _export_state(run: Run, record_id: str, lf: LiftedFeature, gene: str) -> Dict[str, Any]:
    """Whether the gene goes into the FASTA export, and why not.

    `filters` is the reason the export's filters leave it out (None: they let
    it in); approving is only worth offering then."""
    key = export_key(record_id, lf, gene)
    settings = export_settings(run)
    approved, excluded = key in run.approved, key in run.excluded
    filters = _left_out_reason(lf, False, False, settings)
    now = _left_out_reason(lf, approved, excluded, settings)
    return {
        "in": now is None,
        "approved": approved,
        "excluded": excluded,
        "reason": now[1] if now else None,
        "filters": filters[1] if filters else None,
        "can_approve": bool(lf.sequence) and filters is not None and filters[0] != "no_sequence",
        "approval_counts": bool(settings.get("include_review")),
    }


def _reference_on_record(run: Run, record_id: str, lf: LiftedFeature) -> Optional[List[int]]:
    if lf.ref_start is None or lf.ref_end is None:
        return None
    own = record_reference(run, record_id)
    if own is not None and lf.reference not in (None, own.label):
        return None
    _, display = views(run)
    features = next(fs for rid, fs in display if rid == record_id)
    record = run.record(record_id)
    offset, flipped = record_placement([features[i] for i in own_rows(run, record_id, features)],
                                       own_strands(run, record_id), len(record.seq))
    start, end = lf.ref_start - offset, lf.ref_end - offset
    length = len(record.seq)
    return [length - end + 1, length - start + 1] if flipped else [start, end]


def _check_view(run: Run, record_id: str, lf: LiftedFeature) -> Optional[Dict[str, Any]]:
    """Annotation vs tblastn for a gene taken from the record's annotation."""
    annotated = lf.annotation if lf.annotation is not None else lf
    gene = label_map(run).get(lf.name, lf.name)
    if lf.status == NOT_IN_SEQUENCE or lf.query_start is None:
        return None
    if annotated.method != "direct" or annotated.ref_start is None:
        # placed by tblastn and not annotated on the record: the only placement
        return {
            "verdict": None,
            "lines": [f"This record has no {gene} annotation, so tblastn's placement is the only one."],
            "in_use": "tblastn",
            "action": None,
            "can_check": False,
            "reference": _reference_on_record(run, record_id, lf),
            "annotation": None,
            "tblastn": _placement(lf),
        }
    lines: List[str] = []
    if annotated.annotation_check and annotated.best_match:
        lines.append(f"The annotated sequence matches {annotated.best_match} far better than {gene}.")
    run_row = _run_row(run, record_id, lf.name)
    action = None
    can_check = False
    tblastn_row = None
    in_use = "annotation"
    if lf.annotation is not None:
        tblastn_row, in_use = lf, "tblastn"
        action = "use_annotation"
    elif run_row is not None and run_row.annotation is not None:
        tblastn_row = run_row
        action = "use_tblastn"
    elif _lift_key(run, record_id, lf.reference) in run.manual_lifts:
        alt = next((f for f in manual_lift(run, record_id, lf.reference) if f.name == lf.name), None)
        if alt is None or alt.status not in PASS_STATUSES or alt.query_start is None:
            lines.append(f"tblastn does not place {gene} on this record ({alt.status if alt else 'no_hit'}).")
        else:
            tblastn_row = alt
            if (alt.query_start, alt.query_end) == (lf.query_start, lf.query_end):
                lines.append(f"tblastn places {gene} at the same position ({STATUS_META.get(alt.status, {}).get('label', alt.status)}).")
            else:
                action = "use_tblastn"
    else:
        can_check = True
    ref_span = _reference_on_record(run, record_id, annotated)
    return {
        "verdict": lf.annotation_check,
        "lines": lines,
        "in_use": in_use,
        "action": action,
        "can_check": can_check,
        "reference": ref_span,
        "annotation": _placement(annotated),
        "tblastn": _placement(tblastn_row) if tblastn_row is not None else None,
    }


def _placement(row: LiftedFeature) -> Dict[str, Any]:
    """One way of placing a gene, for the side-by-side table."""
    coverage = row.coverage * 100 if row.coverage is not None else None
    length = abs(row.query_end - row.query_start) + 1 if row.query_start is not None and row.query_end is not None else None
    return {"start": row.query_start, "end": row.query_end, "length": length, "identity": _pct(row.identity),
            "coverage": _pct(coverage), "status": row.status,
            "status_label": STATUS_META.get(row.status, {}).get("label", row.status)}


def gene_action(run: Run, record_id: str, name: str, action: str) -> Dict[str, Any]:
    """Keep / exclude / re-lift / use annotation / use tblastn / check with tblastn."""
    lf = _find(run, record_id, name)
    gene = label_map(run).get(lf.name, lf.name)
    key = export_key(record_id, lf, gene)
    message = ""
    if action == "keep":
        run.excluded.discard(key)
        if key in run.approved:
            run.approved.discard(key)
            message = f"{gene} on {record_id} is no longer approved for export."
        else:
            run.approved.add(key)
            message = f"{gene} on {record_id} approved for FASTA export."
    elif action == "exclude":
        run.approved.discard(key)
        if key in run.excluded:
            run.excluded.discard(key)
            message = f"{gene} on {record_id} is back in the export."
        else:
            run.excluded.add(key)
            message = f"{gene} on {record_id} left out of the export."
    elif action in ("check", "relift"):
        alt = next((f for f in manual_lift(run, record_id, lf.reference) if f.name == lf.name), None)
        if alt is None or alt.status not in PASS_STATUSES or alt.query_start is None:
            message = f"tblastn does not place {gene} on {record_id}; nothing changed."
        elif (alt.query_start, alt.query_end) == (lf.query_start, lf.query_end):
            message = f"tblastn places {gene} at the same position; nothing changed."
        else:
            message = f"tblastn places {gene} elsewhere: compare the two below and pick one."
    elif action == "use_tblastn":
        run_row = _run_row(run, record_id, lf.name)
        if lf.annotation is None and run_row is not None and run_row.annotation is not None:
            run.choices.pop((record_id, lf.name), None)   # back to the run's own tblastn row
        else:
            alt = next((f for f in manual_lift(run, record_id, lf.reference) if f.name == lf.name), None)
            if alt is None or alt.status not in PASS_STATUSES or alt.query_start is None:
                return {"ok": False, "message": f"tblastn does not place {gene} on {record_id} ({alt.status if alt else 'no_hit'}); nothing changed."}
            if lf.method == "direct":
                alt = dataclasses.replace(alt, source_name=lf.source_name, annotation_check=lf.annotation_check,
                                          best_match=lf.best_match, annotation=lf)
            run.choices[(record_id, lf.name)] = alt
        run.choice_version += 1
        message = f"{gene} on {record_id} now uses tblastn's placement. Use the annotation to switch back."
    elif action == "use_annotation":
        run_row = _run_row(run, record_id, lf.name)
        if run_row is not None and run_row.annotation is None:
            run.choices.pop((record_id, lf.name), None)
        elif lf.annotation is not None:
            run.choices[(record_id, lf.name)] = lf.annotation
        run.choice_version += 1
        message = f"{gene} on {record_id} now uses the record's annotation. Use tblastn to switch back."
    else:
        raise ValueError(f"Unknown action {action}")
    return {"ok": True, "message": message}


# ── export ────────────────────────────────────────────────────────────────

DEFAULT_EXPORT = {
    "genes": None, "mode": "one", "include_rescued": True, "include_extrapolated": True,
    "include_review": True, "min_coverage": 0.5, "min_identity": 0.0,
}


def export_settings(run: Run) -> Dict[str, Any]:
    settings = run.export.setdefault("settings", dict(DEFAULT_EXPORT))
    if "naming" not in run.export:
        run.export["naming"] = load_settings()
    return settings


def update_export(run: Run, body: Dict[str, Any]) -> None:
    settings = export_settings(run)
    for key in DEFAULT_EXPORT:
        if key in body:
            settings[key] = body[key]
    if "naming" in body:
        run.export["naming"] = valid_settings(body["naming"])
        try:
            save_settings(run.export["naming"])
        except OSError:
            pass  # a read-only config folder only loses the convenience
    if "approve" in body:
        for key, on in (body["approve"] or {}).items():
            (run.approved.add if on else run.approved.discard)(key)
    if body.get("clear_approvals"):
        run.approved.clear()


def _accepted(settings: Dict[str, Any]) -> set:
    # ok_no_start_codon / ok_no_stop_codon are passes: the engine only gives
    # them when the reference gene itself has no ATG (a -1 frameshift product
    # such as PRRSV ORF1b) or no stop codon.
    accepted = {"ok", "direct", "ok_no_start_codon", "ok_no_stop_codon"}
    if settings.get("include_rescued"):
        accepted.add("ok_rescued")
    if settings.get("include_extrapolated"):
        accepted.update({"ok_extrapolated", "ok_gap_filled"})
    return accepted


def _left_out_reason(lf: LiftedFeature, approved: bool, excluded: bool, settings: Dict[str, Any]) -> Optional[Tuple[str, str]]:
    label = STATUS_META.get(lf.status, {}).get("label", lf.status)
    if lf.status == NOT_IN_SEQUENCE:
        label = "Not in sequence"
    if not lf.sequence:
        return "no_sequence", f"No sequence ({label})"
    if excluded:
        return "excluded", "Excluded by you"
    if approved and settings.get("include_review"):
        return None
    if lf.status not in _accepted(settings):
        if lf.status in ("ok_rescued", "ok_extrapolated", "ok_gap_filled"):
            return "option_off", f"{label} (option off)"
        if lf.status in MANUALLY_APPROVABLE:
            return "review", f"{label} · not approved"
        return "status", f"{label}"
    if lf.coverage is not None and lf.coverage < settings["min_coverage"]:
        return "coverage", f"Coverage {lf.coverage:.1%} < {settings['min_coverage']:.0%}"
    if lf.identity is not None and lf.identity < settings["min_identity"]:
        return "identity", f"Identity {lf.identity:.1f}% < {settings['min_identity']:.0f}%"
    return None


def _sorted_out(run: Run) -> Tuple[List[Tuple[str, LiftedFeature, str]], List[Tuple[str, LiftedFeature, str, str, str]], Dict]:
    settings = export_settings(run)
    _, display = views(run)
    labels = label_map(run)
    all_genes = [g["label"] for g in gene_list(run)]
    selected = settings["genes"] if settings["genes"] is not None else all_genes
    candidates, left_out = [], []
    for rid, features in display:
        for lf in features:
            gene = labels.get(lf.name, lf.name)
            if gene not in selected:
                continue
            key = export_key(rid, lf, gene)
            reason = _left_out_reason(lf, key in run.approved, key in run.excluded, settings)
            if reason is None:
                candidates.append((rid, lf, gene))
            else:
                left_out.append((rid, lf, gene, *reason))
    return candidates, left_out, {"selected": selected, "all": all_genes}


def _header(run: Run, naming: Dict, rid: str, lf: LiftedFeature, gene: str) -> str:
    cache = run.export.setdefault("metadata", {})
    if rid not in cache:
        record = run.record(rid)
        cache[rid] = record_metadata(record) if record is not None else {"accession": rid}
    return build_header(naming["fields"], naming["separator"], naming["missing"], cache[rid], gene, lf)


def export_view(run: Run) -> Dict[str, Any]:
    settings = export_settings(run)
    naming = run.export["naming"]
    candidates, left_out, genes = _sorted_out(run)
    _, display = views(run)
    labels = label_map(run)
    exportable = Counter(labels.get(lf.name, lf.name) for _, fs in display for lf in fs
                         if lf.sequence and lf.status in PASS_STATUSES and lf.status != NOT_IN_SEQUENCE)
    per_gene = Counter(gene for _, _, gene in candidates)
    selected = genes["selected"]
    preview = []
    if candidates:
        if settings["mode"] == "all":
            first = [row for gene in selected for row in candidates if row[2] == gene]
        else:
            first_gene = next(g for g in selected if per_gene[g])
            first = [row for row in candidates if row[2] == first_gene]
        preview = make_unique([_header(run, naming, *row) for row in first[:50]], naming["separator"])[:3]
    reasons = Counter(kind for *_, kind, _ in left_out)
    review_rows = []
    for rid, features in display:
        for lf in features:
            gene = labels.get(lf.name, lf.name)
            if gene in selected and lf.status in MANUALLY_APPROVABLE and lf.sequence:
                key = export_key(rid, lf, gene)
                review_rows.append({
                    "record": rid, "gene": gene, "status": lf.status, "identity": _pct(lf.identity),
                    "coverage": _pct(lf.coverage * 100 if lf.coverage is not None else None),
                    "rescue": _rescue_text(lf), "key": key, "approved": key in run.approved,
                })
    return {
        "settings": settings,
        "naming": naming,
        "fields": FIELDS,
        "presets": PRESETS,
        "genes": [{**g, "exportable": exportable[g["label"]], "passing": per_gene[g["label"]]} for g in gene_list(run)],
        "selected": selected,
        "candidates": len(candidates),
        "per_gene": dict(per_gene),
        "preview": preview,
        "file_name": "all_genes.fasta" if settings["mode"] == "all" else (
            f"{next((g for g in selected if per_gene[g]), selected[0] if selected else 'gene')}.fasta"),
        "left_out": {
            "total": len(left_out),
            "reasons": dict(reasons),
            "rows": [{"record": rid, "gene": gene, "name": lf.name, "kind": kind, "status": lf.status, "why": text,
                      "coverage": _pct(lf.coverage * 100 if lf.coverage is not None else None), "identity": _pct(lf.identity)}
                     for rid, lf, gene, kind, text in left_out[:300]],
        },
        "review_rows": review_rows[:500],
        "review_total": len(review_rows),
        "approved": len(run.approved),
        "context": run.context_label(),
    }


def fasta_text(run: Run, gene: Optional[str]) -> Tuple[str, str, int]:
    """(file name, text, sequence count) for one gene, or all picked genes when gene is None."""
    export_settings(run)
    naming = run.export["naming"]
    candidates, _, genes = _sorted_out(run)
    if gene is None:
        rows = [row for g in genes["selected"] for row in candidates if row[2] == g]
        name = "all_genes.fasta"
    else:
        rows = [row for row in candidates if row[2] == gene]
        name = f"{gene}.fasta"
    headers = make_unique([_header(run, naming, *row) for row in rows], naming["separator"])
    text = "".join(f">{h}\n{row[1].sequence}\n" for h, row in zip(headers, rows))
    return name, text, len(rows)


def left_out_tsv(run: Run) -> str:
    export_settings(run)
    naming = run.export["naming"]
    _, left_out, _ = _sorted_out(run)
    out = io.StringIO()
    writer = csv.writer(out, delimiter="\t", lineterminator="\n")
    writer.writerow(["record", "fasta_name", "gene", "status", "coverage", "identity", "why_left_out"])
    for rid, lf, gene, _, text in left_out:
        writer.writerow([rid, _header(run, naming, rid, lf, gene), gene, lf.status,
                         "" if lf.coverage is None else round(lf.coverage * 100, 1),
                         "" if lf.identity is None else round(lf.identity, 1), text])
    return out.getvalue()


def results_tsv(run: Run, raw_names: bool) -> str:
    """Every feature with coordinates, status and method (ui/services._results_to_df)."""
    chosen, _ = views(run)
    labels = label_map(run)
    has_ref = run.several
    has_check = any(f.annotation_check for _, fs in chosen for f in fs)
    columns = ["record_id", "name", "source_name", "start", "end", "strand", "status", "coverage", "identity", "method"]
    if has_check:
        columns += ["annotation_check", "best_match", "annotation_start", "annotation_end"]
    if has_ref:
        columns.append("reference")
    out = io.StringIO()
    writer = csv.writer(out, delimiter="\t", lineterminator="\n")
    writer.writerow(columns)
    for rid, features in chosen:
        for lf in features:
            name = labels.get(lf.name, lf.name)
            if raw_names and lf.source_name:
                name = lf.source_name
            row = [rid, name, lf.source_name or "", lf.query_start, lf.query_end, lf.strand, lf.status,
                   round(lf.coverage, 3) if lf.coverage else None, lf.identity, lf.method]
            if has_check:
                row += [lf.annotation_check or "", lf.best_match or "",
                        lf.annotation.query_start if lf.annotation else None, lf.annotation.query_end if lf.annotation else None]
            if has_ref:
                row.append(lf.reference or "")
            writer.writerow(["" if v is None else v for v in row])
    return out.getvalue()
