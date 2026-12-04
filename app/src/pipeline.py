from dataclasses import dataclass, field, replace
from typing import Callable, Dict, List, Optional, Tuple

from Bio.SeqRecord import SeqRecord

from app.src.features.annotation_strategy import get_strategy, reference_levels
from app.src.features.direct_extractor import direct_extract_with_alias
from app.src.features.multi_ref import (
    SWITCH_MARGIN,
    LiftFn,
    Reference,
    ReferenceChoice,
    add_from_other_references,
    annotated_genes,
    annotation_affinities,
    annotation_fit,
    choose,
    coordinate_offset,
    gene_owners,
    lift_affinities,
    lift_fit,
    merged_features,
    ordered,
    tag,
    validate_reference_set,
)
from app.src.io.result_writer import summarize_counts
from app.src.io.run_logger import log_error
from app.src.lifting.annotation_check import check_annotations, reference_proteins
from app.src.lifting.base import LiftedFeature, PASS_STATUSES
from app.src.lifting.missing_genes import add_missing_genes
from app.src.lifting.tblastn_lifter import process_one_query_record, translate_feature


ProgressCallback = Callable[[int, int, str], None]


@dataclass(frozen=True)
class PipelineConfig:
    min_coverage: float = 0.5
    min_identity: float = 0.3
    evalue: float = 1e-5
    rescue_window: int = 200
    catch_record_errors: bool = False
    # Also lift, with tblastn, the reference genes an annotated record does not
    # name (app/src/lifting/missing_genes.py). Off by default so the CLI output
    # stays as validated; the UI turns it on.
    lift_missing: bool = False
    # Check each annotated gene against the reference protein, and use tblastn
    # where the annotation fails (app/src/lifting/annotation_check.py). Off by
    # default for the same reason; the UI turns it on.
    check_annotations: bool = False
    # Several references only: how much better another reference must fit a
    # record to be used instead of an earlier one (multi_ref.SWITCH_MARGIN).
    switch_margin: float = SWITCH_MARGIN


@dataclass
class PipelineRunResult:
    all_results: List[Tuple[str, List[LiftedFeature]]] = field(default_factory=list)
    summary: Dict[str, int] = field(default_factory=dict)
    direct_count: int = 0
    lifted_count: int = 0
    missing_lifted_count: int = 0    # annotated records that were also lifted
    annotations_checked: int = 0     # annotated genes checked against the reference
    annotations_replaced: int = 0    # ... of which tblastn replaced
    errors: List[Dict[str, str]] = field(default_factory=list)
    # Multi-reference runs only (run_pipeline_multi).
    reference_choices: Dict[str, ReferenceChoice] = field(default_factory=dict)
    genes_from_other_references: int = 0
    # A reference that failed on a record whose other references worked: the
    # record is not lost, so this is not a record error.
    reference_errors: List[Dict[str, str]] = field(default_factory=list)


class _once:
    """Run a record's tblastn lift at most once, whoever asks first."""

    def __init__(self, lift: Callable[[], List[LiftedFeature]]):
        self._lift = lift
        self._rows: Optional[List[LiftedFeature]] = None

    def __call__(self) -> List[LiftedFeature]:
        if self._rows is None:
            self._rows = self._lift()
        return self._rows

    @property
    def ran(self) -> bool:
        return self._rows is not None


def run_pipeline(
    ref_record: SeqRecord,
    query_records: List[SeqRecord],
    ref_features: List[Dict],
    ref_feature_type: str,
    alias_lookup: Dict[str, str],
    config: Optional[PipelineConfig] = None,
    progress_callback: Optional[ProgressCallback] = None,
) -> PipelineRunResult:
    """
    Run the core ViraLift pipeline over query records.

    CLI and UI both call this function so direct extraction, tblastn lifting,
    summary counting, and per-record error handling stay in one place.
    """
    cfg = config or PipelineConfig()
    result = PipelineRunResult()
    proteins = (
        reference_proteins(ref_features, lambda feature: translate_feature(feature, ref_record))
        if cfg.check_annotations else {}
    )
    total = len(query_records)

    for index, query_record in enumerate(query_records, start=1):
        if progress_callback is not None:
            progress_callback(index - 1, total, query_record.id)

        # The reference defines the working level for the whole run. A query
        # that happens to carry mature-peptide annotations must not silently
        # switch level on its own: the resulting genes would have no reference
        # counterpart, so asking for a gene like ORF5 across a corpus would
        # return it for every record except that one.
        strategy, query_feature_type = get_strategy(
            query_record,
            alias_lookup,
            allowed_types=reference_levels(ref_feature_type),
        )

        @_once
        def lift() -> List[LiftedFeature]:
            return process_one_query_record(
                ref_record=ref_record,
                query_record=query_record,
                ref_cds=ref_features,
                ref_feature_type=ref_feature_type,
                min_coverage=cfg.min_coverage,
                min_identity=cfg.min_identity,
                evalue=cfg.evalue,
                rescue_window=cfg.rescue_window,
                quiet=True,
            )

        # A failure keeps whatever rows the record already has, so a failed
        # missing-gene lift still returns the annotated genes.
        features: List[LiftedFeature] = []
        try:
            if strategy == "direct":
                features = direct_extract_with_alias(
                    query_record=query_record,
                    query_feature_type=query_feature_type,
                    ref_features=ref_features,
                    alias_lookup=alias_lookup,
                )
                result.direct_count += 1
                if cfg.check_annotations:
                    features = check_annotations(
                        features, ref_features, proteins, lift, cfg.min_coverage, cfg.min_identity,
                        len(query_record.seq),
                    )
                    result.annotations_checked += sum(1 for f in features if f.annotation_check)
                    result.annotations_replaced += sum(1 for f in features if f.annotation is not None)
                if cfg.lift_missing:
                    features, _ = add_missing_genes(
                        features, ref_features, len(query_record.seq), lift,
                    )
                result.missing_lifted_count += lift.ran
            else:
                features = lift()
                result.lifted_count += 1
        except Exception as exc:
            if not cfg.catch_record_errors:
                raise
            log_error(f"processing record {query_record.id}", exc)
            result.errors.append({"record_id": query_record.id, "error": str(exc)})

        result.all_results.append((query_record.id, features))

    if progress_callback is not None:
        progress_callback(total, total, "done")

    result.summary = summarize_counts(result.all_results)
    return result


# ── several references ───────────────────────────────────────────────────

def _default_lift(cfg: PipelineConfig) -> LiftFn:
    def lift(reference: Reference, query_record: SeqRecord) -> List[LiftedFeature]:
        return process_one_query_record(
            ref_record=reference.record,
            query_record=query_record,
            ref_cds=reference.features,
            ref_feature_type=reference.feature_type,
            min_coverage=cfg.min_coverage,
            min_identity=cfg.min_identity,
            evalue=cfg.evalue,
            rescue_window=cfg.rescue_window,
            quiet=True,
        )
    return lift


def _owned_indexes(reference: Reference, owners: Dict[str, str]) -> List[int]:
    """Indexes of the reference's features whose genes the run takes from it."""
    return [i for i, f in enumerate(reference.features) if owners.get(f.get("name")) == reference.label]


def _subset_lift(lift: Callable[[], List[LiftedFeature]], indexes: List[int]) -> Callable[[], List[LiftedFeature]]:
    """A whole-record lift narrowed to some reference features, in their order."""
    return lambda: [lift()[i] for i in indexes]


def _process_annotated(
    query_record: SeqRecord,
    query_feature_type: str,
    references: List[Reference],
    chosen: str,
    alias_lookup: Dict[str, str],
    proteins: Dict[str, Dict[str, str]],
    lifts: Dict[str, "_once"],
    cfg: PipelineConfig,
) -> Tuple[List[LiftedFeature], int]:
    """An annotated record against its closest reference, as run_pipeline does
    with one reference, plus the genes only the other references have.

    Returns the rows and how many genes came from another reference.
    """
    by_label = {ref.label: ref for ref in references}
    owners = gene_owners(references, first=chosen)
    rows = direct_extract_with_alias(
        query_record=query_record,
        query_feature_type=query_feature_type,
        ref_features=merged_features(references, first=chosen),
        alias_lookup=alias_lookup,
    )
    rows = [replace(row, reference=owners.get(row.name, chosen)) for row in rows]
    length = len(query_record.seq)

    if cfg.check_annotations:
        for reference in ordered(references, chosen):
            if reference.label == chosen:
                subset, lift = reference.features, lifts[chosen]
            else:
                indexes = _owned_indexes(reference, owners)
                if not indexes:
                    continue
                subset = [reference.features[i] for i in indexes]
                lift = _subset_lift(lifts[reference.label], indexes)
            rows = check_annotations(
                rows, subset, proteins[reference.label], lift, cfg.min_coverage, cfg.min_identity, length,
            )

    added = sum(1 for row in rows if row.reference != chosen and row.ref_start is not None)
    if cfg.lift_missing:
        # Each reference's genes are placed with anchors in its own coordinates:
        # the chosen reference's rows, shifted onto the other reference.
        own = [row for row in rows if row.reference == chosen]
        _, appended = _append_missing(own, by_label[chosen].features, length, lifts[chosen])
        rows = rows + appended
        anchors = [row for row in own if row.ref_start is not None and row.status in PASS_STATUSES]
        for reference in ordered(references, chosen)[1:]:
            indexes = _owned_indexes(reference, owners)
            if not indexes:
                continue
            offset = coordinate_offset(by_label[chosen], reference)
            shifted = [replace(a, ref_start=a.ref_start + offset, ref_end=a.ref_end + offset) for a in anchors]
            base = shifted + [row for row in rows if row.reference == reference.label]
            _, appended = _append_missing(
                base, [reference.features[i] for i in indexes], length,
                _subset_lift(lifts[reference.label], indexes),
            )
            # Only what was found: a gene the record's own reference lacks is
            # not something to review.
            found = [row for row in appended if row.status in PASS_STATUSES and row.query_start is not None]
            rows = rows + found
            added += len(found)
    return rows, added


def _append_missing(rows, ref_features, length, lift) -> Tuple[List[LiftedFeature], List[LiftedFeature]]:
    combined, _ = add_missing_genes(rows, ref_features, length, lift)
    return combined, combined[len(rows):]


def run_pipeline_multi(
    references: List[Reference],
    query_records: List[SeqRecord],
    alias_lookup: Dict[str, str],
    config: Optional[PipelineConfig] = None,
    progress_callback: Optional[ProgressCallback] = None,
    lift_fn: Optional[LiftFn] = None,
) -> PipelineRunResult:
    """
    Run ViraLift with several references of one virus (app/src/features/multi_ref.py).

    Each record is processed against the reference closest to it: an
    unannotated record is lifted against every reference and keeps the best
    lift, an annotated record is matched by its annotated proteins and then
    handled exactly as run_pipeline would with that one reference. Genes only
    another reference has are added from it (annotated, or found by its lift).
    Every row carries the label of its reference; the choice and the fit
    against every reference are kept in `reference_choices`.

    The first reference is the main one: ties go to it, and the run's gene
    order follows it. `lift_fn(reference, record)` is injectable for tests.
    """
    cfg = config or PipelineConfig()
    validate_reference_set(references)
    lift_with = lift_fn or _default_lift(cfg)
    primary = references[0]
    proteins = {
        ref.label: reference_proteins(ref.features, lambda feature, record=ref.record: translate_feature(feature, record))
        for ref in references
    }
    union = merged_features(references)
    result = PipelineRunResult()
    total = len(query_records)

    for index, query_record in enumerate(query_records, start=1):
        if progress_callback is not None:
            progress_callback(index - 1, total, query_record.id)

        lifts = {
            ref.label: _once(lambda ref=ref: tag(lift_with(ref, query_record), ref.label))
            for ref in references
        }
        features: List[LiftedFeature] = []
        choice: Optional[ReferenceChoice] = None
        try:
            strategy, query_feature_type = get_strategy(
                query_record, alias_lookup, allowed_types=reference_levels(primary.feature_type),
            )
            if strategy == "direct":
                first_pass = direct_extract_with_alias(
                    query_record=query_record,
                    query_feature_type=query_feature_type,
                    ref_features=union,
                    alias_lookup=alias_lookup,
                )
                genes = annotated_genes(first_pass)
                fits = [
                    annotation_fit(ref.label, genes, proteins[ref.label], cfg.min_coverage, cfg.min_identity)
                    for ref in references
                ]
                chosen = choose(fits, cfg.switch_margin) or primary.label
                choice = ReferenceChoice(
                    query_record.id, chosen, fits, "annotation" if genes else "default",
                    affinities=annotation_affinities(genes, proteins),
                )
                features, added = _process_annotated(
                    query_record, query_feature_type, references, chosen, alias_lookup, proteins, lifts, cfg,
                )
                choice.added = added
                result.direct_count += 1
                result.missing_lifted_count += any(lift.ran for lift in lifts.values())
                if cfg.check_annotations:
                    result.annotations_checked += sum(1 for f in features if f.annotation_check)
                    result.annotations_replaced += sum(1 for f in features if f.annotation is not None)
            else:
                per_reference: Dict[str, List[LiftedFeature]] = {}
                failures: List[Exception] = []
                for ref in references:
                    try:
                        per_reference[ref.label] = lifts[ref.label]()
                    except Exception as exc:
                        # One reference failing must not lose what the others found.
                        if not cfg.catch_record_errors:
                            raise
                        failures.append(exc)
                        log_error(f"processing record {query_record.id} against reference {ref.label}", exc)
                        result.reference_errors.append({
                            "record_id": query_record.id, "reference": ref.label, "error": str(exc),
                        })
                if not per_reference:
                    raise failures[-1]
                fits = [
                    lift_fit(ref.label, per_reference[ref.label], ref.features, len(query_record.seq))
                    for ref in references if ref.label in per_reference
                ]
                chosen = choose(fits, cfg.switch_margin)
                features, added = add_from_other_references(per_reference[chosen], per_reference, fits, chosen)
                choice = ReferenceChoice(
                    query_record.id, chosen, fits, "tblastn", added,
                    affinities=lift_affinities(per_reference),
                )
                result.lifted_count += 1
        except Exception as exc:
            if not cfg.catch_record_errors:
                raise
            log_error(f"processing record {query_record.id}", exc)
            result.errors.append({"record_id": query_record.id, "error": str(exc)})

        result.all_results.append((query_record.id, features))
        if choice is not None:
            result.reference_choices[query_record.id] = choice
            result.genes_from_other_references += choice.added

    if progress_callback is not None:
        progress_callback(total, total, "done")

    result.summary = summarize_counts(result.all_results)
    return result
