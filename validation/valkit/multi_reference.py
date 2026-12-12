"""
Several references: does a run with 2-4 references lift better than one, and
does it pick the right reference for each record? (units/11_multi_reference)

For a dataset that declares more than one reference, every scored record is
lifted with tblastn against every reference once, and the same lifts are
scored these ways on the same truth:

    single <ref>      every record from that one reference (run_pipeline's lift)
    several           run_pipeline_multi as shipped: the main reference unless
                      another fits the record clearly better (SWITCH_MARGIN),
                      plus genes only another reference has
    several, closest  the same with no margin: the strictly closest reference
    best per record   for each record the single reference that scored best on
                      it: the ceiling for any per-record choice

The annotations are stripped before the lift (the record goes down the
production tblastn path) and kept as the truth, as in lifting_accuracy.
Annotated records are also run through run_pipeline_multi as they are, which
chooses by annotation fit; that choice is checked against the same per-record
best, i.e. against the reference whose lift reproduces the record's own
annotation.

Two denominators, both (record, gene) pairs where the record's truth has the
gene (METHODOLOGY.md §10):

    shared   genes every reference has: like-for-like boundary and lift quality
    all      genes any reference has: a gene a configuration cannot name counts
             as missed, so what several references add shows up here

A record that is itself one of the references is left out: it would be its own
perfect match. So is a second record with an id already seen (lifts are cached
by id). Scoring rules (IoU >= 0.90 or both ends within 6 bp, codon check
where the gene's own reference is a clean CDS) are lifting_accuracy's,
unchanged.
"""
from __future__ import annotations

import time
from collections import Counter, defaultdict
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import pandas as pd
from Bio.SeqRecord import SeqRecord

from app.src.features.multi_ref import (
    FAR_IDENTITY_PCT, SWITCH_MARGIN, Reference, fit_by_reference, gene_order, letter, load_references,
    merged_features, tag,
)
from app.src.features.reference_compare import compare_references, describe
from app.src.io.genbank_parser import load_genbank_records, load_single_genbank
from app.src.lifting.base import PASS_STATUSES
from app.src.lifting.tblastn_lifter import process_one_query_record, translate_feature
from app.src.pipeline import PipelineConfig, run_pipeline_multi

from validation.valkit.metrics import compare_predictions_to_truth, lifted_to_rows
from validation.valkit.datasets import FROZEN_REGISTRY
from validation.valkit.paths import CONFIG
from validation.valkit.truth import parse_validation_truth_features, ref_codon_checkable_genes

SEVERAL = "several"
CLOSEST = "several, closest"
BEST = "best per record"


def single(label: str) -> str:
    return f"single {label}"


# ── scoring (pure: no tblastn, unit-tested in tests/test_multi_reference.py) ──

def score_rows(record_id: str, rows: Sequence, truth: Sequence[Dict], codon_by_reference: Dict[str, set],
               default_reference: str) -> pd.DataFrame:
    """lifting_accuracy's per-prediction scoring, each row held to the codon
    check of its own reference."""
    preds = lifted_to_rows(record_id, rows, "tblastn")
    for pred, row in zip(preds, rows):
        pred["reference"] = getattr(row, "reference", None) or default_reference
    frames = []
    for reference in dict.fromkeys(p["reference"] for p in preds):
        group = [p for p in preds if p["reference"] == reference]
        frames.append(compare_predictions_to_truth(group, truth, codon_required_names=codon_by_reference.get(reference, set())))
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def correct_genes(scored: pd.DataFrame) -> set:
    """Genes a configuration placed coordinate-correctly on one record."""
    if scored.empty:
        return set()
    return set(scored.loc[scored["coord_correct"].fillna(False).astype(bool), "pred_name"])


def extra_genes(scored: pd.DataFrame, truth_genes: set) -> set:
    """Genes a configuration placed (passing, with coordinates) that the
    record's own annotation does not name: not wrong, but nothing confirms them."""
    if scored.empty:
        return set()
    placed = scored[scored["pred_start"].notna() & scored["status"].isin(PASS_STATUSES)]
    return set(placed["pred_name"]) - truth_genes


def best_references(correct_by_reference: Dict[str, int]) -> List[str]:
    """The references that scored highest on a record, in run order."""
    top = max(correct_by_reference.values())
    return [label for label, n in correct_by_reference.items() if n == top]


def tally(pairs: Sequence[Tuple[str, str]], correct: Dict[str, Dict[str, set]], configurations: Sequence[str],
          genes: Optional[set] = None) -> Dict[str, Dict]:
    """correct / total per configuration over (record, gene) truth pairs,
    optionally limited to some genes."""
    chosen = [(r, g) for r, g in pairs if genes is None or g in genes]
    total = len(chosen)
    out = {}
    for config in configurations:
        hit = sum(1 for r, g in chosen if g in correct[config].get(r, set()))
        out[config] = {"total": total, "correct": hit, "pct": round(hit / total * 100, 2) if total else None}
    return out


# ── one dataset ──────────────────────────────────────────────────────────

def _accession(record_id: str) -> str:
    return (record_id or "").split(".")[0]


def _stripped(record: SeqRecord) -> SeqRecord:
    """The record's sequence without its annotation: the tblastn path."""
    return SeqRecord(record.seq, id=record.id, name=record.name, description=record.description,
                     annotations={"molecule_type": record.annotations.get("molecule_type", "DNA")})


def _cached_lift(cfg: PipelineConfig, seconds: Dict[str, float]):
    """run_pipeline_multi's default lift, run once per (reference, record) and
    timed per reference; callers get copies, so nothing they do leaks back."""
    cache: Dict[Tuple[str, str], list] = {}

    def lift(reference: Reference, record: SeqRecord):
        key = (reference.label, record.id)
        if key not in cache:
            t0 = time.time()
            cache[key] = process_one_query_record(
                ref_record=reference.record, query_record=record, ref_cds=reference.features,
                ref_feature_type=reference.feature_type, min_coverage=cfg.min_coverage,
                min_identity=cfg.min_identity, evalue=cfg.evalue, rescue_window=cfg.rescue_window, quiet=True,
            )
            seconds[reference.label] = seconds.get(reference.label, 0.0) + time.time() - t0
        return deepcopy(cache[key])

    return lift


def run_multi_reference(ds: Dict, out_dir: Path, progress: bool = True,
                        registry_path: Path = FROZEN_REGISTRY) -> Dict:
    t0 = time.time()
    out_dir.mkdir(parents=True, exist_ok=True)
    references = load_references([load_single_genbank(Path(p)) for p in ds["references"]], None, str(registry_path))
    main = references[0]
    letters = {ref.label: letter(i) for i, ref in enumerate(references)}
    union = merged_features(references)
    order = gene_order(references)
    shared = set.intersection(*({f["name"] for f in ref.features} for ref in references))
    codon_by_reference = {
        ref.label: ref_codon_checkable_genes({"feature_type": ref.feature_type, "record": ref.record, "features": ref.features})
        for ref in references
    }

    reference_ids = {_accession(ref.label) for ref in references}
    records, truths, excluded, duplicates, without_truth = [], {}, [], [], 0
    for record in load_genbank_records(Path(ds["query"])):
        if _accession(record.id) in reference_ids:
            excluded.append(record.id)
            continue
        if record.id in truths:
            duplicates.append(record.id)
            continue
        truth, _ = parse_validation_truth_features(record, main.alias_lookup, main.feature_type, union, ds["virus"])
        truth = [f for f in truth if f["name"] in set(order)]
        if not truth:
            without_truth += 1
            continue
        records.append(record)
        truths[record.id] = truth

    cfg = PipelineConfig(catch_record_errors=True)
    seconds: Dict[str, float] = {}
    lift = _cached_lift(cfg, seconds)
    bar = None
    if progress:
        from tqdm.auto import tqdm
        bar = tqdm(total=len(records), desc=f"several refs  {ds['label']}", unit="rec", dynamic_ncols=True)

    def tick(index: int, total: int, record_id: str) -> None:
        if bar is not None:
            bar.update(index - bar.n)
            bar.set_postfix_str(record_id, refresh=False)

    lifted = run_pipeline_multi(references, [_stripped(r) for r in records], main.alias_lookup, cfg,
                                progress_callback=tick, lift_fn=lift)
    if bar is not None:
        bar.close()
    # The same lifts (cached) chosen with no margin, and the annotated path.
    nearest = run_pipeline_multi(references, [_stripped(r) for r in records], main.alias_lookup,
                                 replace(cfg, switch_margin=0.0), lift_fn=lift)
    rows_of = {SEVERAL: dict(lifted.all_results), CLOSEST: dict(nearest.all_results)}
    annotated = run_pipeline_multi(references, records, main.alias_lookup, cfg, lift_fn=lift)
    annotated_nearest = run_pipeline_multi(references, records, main.alias_lookup,
                                           replace(cfg, switch_margin=0.0), lift_fn=lift)

    configurations = [single(ref.label) for ref in references] + [SEVERAL, CLOSEST, BEST]
    correct: Dict[str, Dict[str, set]] = {config: {} for config in configurations}
    extra: Counter = Counter()
    pairs: List[Tuple[str, str]] = []
    per_prediction, per_record = [], []
    for record in records:
        rid = record.id
        truth = truths[rid]
        genes = sorted({f["name"] for f in truth}, key=order.index)
        pairs.extend((rid, g) for g in genes)
        by_reference: Dict[str, int] = {}
        extras_by_reference: Dict[str, int] = {}
        for ref in references:
            rows = tag(lift(ref, _stripped(record)), ref.label)
            scored = score_rows(rid, rows, truth, codon_by_reference, main.label)
            hit = correct_genes(scored)
            correct[single(ref.label)][rid] = hit
            by_reference[ref.label] = len(hit & set(genes))
            extras_by_reference[ref.label] = len(extra_genes(scored, set(genes)))
            extra[single(ref.label)] += extras_by_reference[ref.label]
            per_prediction.append(scored.assign(configuration=single(ref.label)))
        for config in (SEVERAL, CLOSEST):
            scored = score_rows(rid, rows_of[config].get(rid, []), truth, codon_by_reference, main.label)
            correct[config][rid] = correct_genes(scored)
            extra[config] += len(extra_genes(scored, set(genes)))
            per_prediction.append(scored.assign(configuration=config))
        best = best_references(by_reference)
        correct[BEST][rid] = correct[single(best[0])][rid]
        extra[BEST] += extras_by_reference[best[0]]

        choice = lifted.reference_choices.get(rid)
        choice_nearest = nearest.reference_choices.get(rid)
        by_annotation = annotated.reference_choices.get(rid)
        by_annotation_nearest = annotated_nearest.reference_choices.get(rid)
        fits = fit_by_reference(choice.fits) if choice else {}
        row = {
            "record_id": rid,
            "organism": record.annotations.get("organism", ""),
            "length": len(record.seq),
            "truth_genes": len(genes),
            "chosen": letters.get(choice.chosen) if choice else None,
            "margin": round(choice.margin, 4) if choice and choice.margin is not None else None,
            "best": " ".join(letters[label] for label in best),
            "decisive": len(best) < len(references),
            "chosen_is_best": bool(choice) and choice.chosen in best,
            "closest": letters.get(choice_nearest.chosen) if choice_nearest else None,
            "closest_is_best": bool(choice_nearest) and choice_nearest.chosen in best,
            "by_annotation": letters.get(by_annotation.chosen) if by_annotation else None,
            "annotation_basis": by_annotation.basis if by_annotation else None,
            "annotation_is_best": bool(by_annotation) and by_annotation.chosen in best,
            "by_annotation_closest": letters.get(by_annotation_nearest.chosen) if by_annotation_nearest else None,
            "annotation_closest_is_best": bool(by_annotation_nearest) and by_annotation_nearest.chosen in best,
            "genes_from_other_references": choice.added if choice else 0,
        }
        annotation_fits = fit_by_reference(by_annotation.fits) if by_annotation else {}
        for ref in references:
            fit = fits.get(ref.label)
            key = letters[ref.label]
            row[f"fit_{key}"] = round(fit.fit, 4) if fit else None
            row[f"identity_{key}"] = fit.identity if fit else None
            row[f"correct_{key}"] = by_reference[ref.label]
            annotation_fit = annotation_fits.get(ref.label)
            row[f"annotation_fit_{key}"] = round(annotation_fit.fit, 4) if annotation_fit else None
        row["correct_several"] = len(correct[SEVERAL][rid] & set(genes))
        row["correct_closest"] = len(correct[CLOSEST][rid] & set(genes))
        per_record.append(row)

    per_record_df = pd.DataFrame(per_record)
    pd.concat(per_prediction, ignore_index=True).to_csv(out_dir / "per_prediction.tsv", sep="\t", index=False)
    per_record_df.to_csv(out_dir / "per_record.tsv", sep="\t", index=False)

    # configurations.tsv: the headline, on both denominators.
    on_shared = tally(pairs, correct, configurations, shared)
    on_all = tally(pairs, correct, configurations)
    identity = {}
    for ref in references:
        values = per_record_df[f"identity_{letters[ref.label]}"].dropna()
        identity[single(ref.label)] = values
    for config, column in ((SEVERAL, "chosen"), (CLOSEST, "closest")):
        used = [
            per_record_df.loc[i, f"identity_{per_record_df.loc[i, column]}"]
            for i in per_record_df.index if per_record_df.loc[i, column]
        ]
        identity[config] = pd.Series(used, dtype=float).dropna()
    config_rows = []
    for config in configurations:
        ident = identity.get(config)
        config_rows.append({
            "configuration": config,
            "shared_total": on_shared[config]["total"], "shared_correct": on_shared[config]["correct"],
            "shared_pct": on_shared[config]["pct"],
            "all_total": on_all[config]["total"], "all_correct": on_all[config]["correct"], "all_pct": on_all[config]["pct"],
            "median_identity": round(float(ident.median()), 1) if ident is not None and len(ident) else None,
            "far_records": int((ident < FAR_IDENTITY_PCT).sum()) if ident is not None and len(ident) else None,
            "extra_predictions": int(extra[config]),
        })
    pd.DataFrame(config_rows).to_csv(out_dir / "configurations.tsv", sep="\t", index=False)

    # per_gene.tsv: which reference names each gene, and each configuration's score on it.
    gene_rows = []
    for gene in order:
        counts = tally(pairs, correct, configurations, {gene})
        if not counts[configurations[0]]["total"]:
            continue
        gene_rows.append({
            "gene": gene,
            "in_references": " ".join(letters[r.label] for r in references if any(f["name"] == gene for f in r.features)),
            "total": counts[configurations[0]]["total"],
            **{f"{config}_correct": counts[config]["correct"] for config in configurations},
            **{f"{config}_pct": counts[config]["pct"] for config in configurations},
        })
    pd.DataFrame(gene_rows).to_csv(out_dir / "per_gene.tsv", sep="\t", index=False)

    groups = {}
    for name, genes in (ds.get("gene_groups") or {}).items():
        groups[name] = {"genes": " ".join(genes), **tally(pairs, correct, configurations, set(genes))}

    # comparison.tsv: how the references differ, as the Setup screen shows it.
    comparisons = compare_references([(r.label, r.features, r.record) for r in references], translate_feature)
    comparison_rows = [
        {"a": letters[a], "b": letters[b], "gene": g.name, "kind": g.kind, "identity": g.identity,
         "difference": describe(g, letters[a], letters[b])}
        for (a, b), pair in comparisons.items() for g in pair.genes
    ]
    pd.DataFrame(comparison_rows).to_csv(out_dir / "comparison.tsv", sep="\t", index=False)

    decisive = per_record_df[per_record_df["decisive"]] if len(per_record_df) else per_record_df
    annotation_scored = per_record_df[per_record_df["annotation_basis"] == "annotation"] if len(per_record_df) else per_record_df
    annotation_decisive = annotation_scored[annotation_scored["decisive"]] if len(annotation_scored) else annotation_scored
    by_organism: Dict[str, Counter] = defaultdict(Counter)
    for _, row in per_record_df.iterrows():
        by_organism[row["organism"]][row["chosen"]] += 1

    def count(frame: pd.DataFrame, column: str) -> int:
        return int(frame[column].sum()) if len(frame) else 0

    return {
        "virus": ds["virus"],
        "references": [
            {"letter": letters[r.label], "label": r.label, "genes": len(r.features), "length": r.length,
             "feature_type": r.feature_type}
            for r in references
        ],
        "records": {"query": len(records) + len(excluded) + len(duplicates) + without_truth,
                    "scored": len(records), "left_out_as_references": excluded,
                    "left_out_as_duplicate_ids": duplicates, "without_truth": without_truth},
        "shared_genes": sorted(shared, key=order.index),
        "configurations": {row["configuration"]: {k: v for k, v in row.items() if k != "configuration"} for row in config_rows},
        "per_gene_group": groups,
        "choice": {
            "switch_margin": SWITCH_MARGIN,
            "records_per_reference": dict(Counter(per_record_df["chosen"])) if len(per_record_df) else {},
            "records_per_reference_closest": dict(Counter(per_record_df["closest"])) if len(per_record_df) else {},
            "decisive_records": int(len(decisive)),
            "chosen_is_best": count(decisive, "chosen_is_best"),
            "closest_is_best": count(decisive, "closest_is_best"),
            "annotation_decisive_records": int(len(annotation_decisive)),
            "annotation_is_best": count(annotation_decisive, "annotation_is_best"),
            "annotation_closest_is_best": count(annotation_decisive, "annotation_closest_is_best"),
            "annotation_agrees_with_tblastn": int((annotation_scored["by_annotation"] == annotation_scored["chosen"]).sum())
            if len(annotation_scored) else 0,
            "annotation_records": int(len(annotation_scored)),
            "by_organism": {org: dict(c) for org, c in sorted(by_organism.items())},
        },
        "genes_from_other_references": int(per_record_df["genes_from_other_references"].sum()) if len(per_record_df) else 0,
        "errors": len(lifted.errors) + len(lifted.reference_errors),
        "seconds": {"lift_per_reference": {letters[k]: round(v, 1) for k, v in seconds.items()},
                    "total": round(time.time() - t0, 1)},
    }


def run_multi_reference_task(datasets: Dict[str, Dict], out_dir: Path, progress: bool) -> Dict:
    """runner.py's `multi_reference` task: every chosen dataset must declare
    two or more references."""
    cfg = PipelineConfig()
    result = {"task": "multi_reference", "engine": "viralift_multi_reference",
              "parameters": {"min_coverage": cfg.min_coverage, "min_identity": cfg.min_identity,
                             "evalue": cfg.evalue, "rescue_window": cfg.rescue_window,
                             "iou_threshold": 0.90, "bp_tolerance": 6, "far_identity_pct": FAR_IDENTITY_PCT,
                             "switch_margin": SWITCH_MARGIN},
              "datasets": {}}
    for label, ds in datasets.items():
        if len(ds["references"]) < 2:
            raise SystemExit(f"dataset {label!r} has one reference; multi_reference needs two or more")
        entry = run_multi_reference(ds, out_dir / label, progress=progress)
        result["datasets"][label] = entry
        configs = entry["configurations"]
        line = ", ".join(f"{name} {c['shared_pct']}% / {c['all_pct']}%" for name, c in configs.items())
        choice = entry["choice"]
        print(f"{label}: {entry['records']['scored']} records; shared / all genes: {line}; "
              f"choice best on {choice['chosen_is_best']}/{choice['decisive_records']} decisive records "
              f"(closest: {choice['closest_is_best']}) "
              f"({entry['seconds']['total']}s)", flush=True)
    return result
