import csv
from pathlib import Path
from typing import Dict, List, Tuple

from app.src.lifting.base import ALL_STATUSES


"""
Module: result_writer.py

Purpose:
    Write pipeline results to disk and compute run-level summaries.

Functions:
    summarize_counts()  — aggregate status counts across all records.
    write_results_tsv() — full annotation table as TSV.
"""


def summarize_counts(all_results: List[Tuple[str, List]]) -> Dict[str, int]:
    """
    Aggregate feature status counts across all processed query records.

    The summary is seeded from ALL_STATUSES (the single source of truth in
    base.py), so any status a LiftedFeature can carry is always represented —
    no status can be silently dropped. Any unexpected status still gets counted
    under its own key rather than being discarded.

    Args:
        all_results: List of (query_id, lifted_features).

    Returns:
        Dict with counts per status key.
    """
    summary = {status: 0 for status in ALL_STATUSES}
    for _, results in all_results:
        for lifted in results:
            status = lifted.status
            summary[status] = summary.get(status, 0) + 1
    return summary


CHECK_FIELDS = ["annotation_check", "best_match", "annotation_start", "annotation_end"]
# Multi-reference runs only: the reference each row comes from.
REFERENCE_FIELD = "reference"


def write_results_tsv(all_results: List[Tuple[str, List]], out_path: Path) -> None:
    """
    Write extracted feature results from all query records to a TSV file.

    Args:
        all_results: List of (query_id, lifted_features).
        out_path:    Output TSV path.
    """
    fieldnames = [
        "query_id", "name", "source_name", "ref_start", "ref_end",
        "start", "end", "strand", "method", "status", "coverage",
        "identity", "score", "has_start_codon", "has_stop_codon",
        "in_frame", "rescue_target", "rescue_offset", "rescue_action", "length",
    ]

    rows: List[Dict] = []
    for query_id, results in all_results:
        for lifted in results:
            rows.append({
                "query_id":       query_id,
                "name":           lifted.name,
                "source_name":    lifted.source_name or "",
                "ref_start":      lifted.ref_start,
                "ref_end":        lifted.ref_end,
                "start":          lifted.query_start,
                "end":            lifted.query_end,
                "strand":         lifted.strand,
                "method":         lifted.method,
                "status":         lifted.status,
                "coverage":       lifted.coverage,
                "identity":       lifted.identity,
                "score":          lifted.score,
                "has_start_codon": lifted.has_start_codon,
                "has_stop_codon":  lifted.has_stop_codon,
                "in_frame":        lifted.in_frame,
                "rescue_target":   lifted.rescue_target,
                "rescue_offset":   lifted.rescue_offset,
                "rescue_action":   lifted.rescue_action,
                "length":         len(lifted.sequence) if lifted.sequence else None,
                # Annotation check: the verdict on the record's own annotation and,
                # when tblastn replaced it, where the annotation was.
                "annotation_check": lifted.annotation_check or "",
                "best_match":       lifted.best_match or "",
                "annotation_start": lifted.annotation.query_start if lifted.annotation else None,
                "annotation_end":   lifted.annotation.query_end if lifted.annotation else None,
                REFERENCE_FIELD:    getattr(lifted, "reference", None) or "",
            })

    # The check's columns appear only when it ran, so a run without it writes
    # exactly the columns it always did.
    if any(row["annotation_check"] for row in rows):
        fieldnames += CHECK_FIELDS
    else:
        for row in rows:
            for field in CHECK_FIELDS:
                del row[field]
    # Likewise the reference column: only a multi-reference run sets it, so a
    # single-reference TSV stays byte-for-byte what it was.
    if any(row[REFERENCE_FIELD] for row in rows):
        fieldnames.append(REFERENCE_FIELD)
    else:
        for row in rows:
            del row[REFERENCE_FIELD]

    # Always write the file — even with no rows, emit a header-only TSV so
    # downstream consumers can rely on the output path existing.
    with open(out_path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, delimiter="\t")
        writer.writeheader()
        writer.writerows(rows)


def write_reference_report(
    out_path: Path,
    references: List,
    comparisons: Dict,
    usage: Dict,
    far: List[Tuple[str, float]],
    choices: Dict,
    describe,
    far_identity: float,
) -> None:
    """The multi-reference run as text: the references, how they differ, how
    many records chose each, and the records far from all of them.

    `references` are multi_ref.Reference (run order), `comparisons` maps
    (label a, label b) to reference_compare.PairComparison, `usage` and `far`
    come from multi_ref.summarize_choices, and `describe(diff, a, b)` words
    one gene's difference.
    """
    letters = {ref.label: chr(ord("A") + i) for i, ref in enumerate(references)}
    width = max(len(ref.label) for ref in references)
    lines = ["ViraLift multi-reference report", "=" * 31, "", "References (A is the main one: ties go to it)"]
    for ref in references:
        lines.append(
            f"  {letters[ref.label]}  {ref.label:<{width}}  {ref.length:>9,} bp  {len(ref.features):>3} genes  "
            f"{ref.record.description}"
        )
    lines += ["", "How the references differ (protein, gene by gene)"]
    for (a, b), pair in comparisons.items():
        la, lb = letters[a], letters[b]
        identity = f"{pair.identity:.1%}" if pair.identity is not None else "n/a"
        lines.append(f"  {la} vs {lb}: {identity} protein identity over {len(pair.shared)} shared genes"
                     + ("  -- nearly identical: the second reference adds little" if pair.redundant else ""))
        for kind, label in (("boundary", "boundaries differ"), ("divergent", "divergent")):
            genes = [g for g in pair.genes if g.kind == kind]
            if genes:
                lines.append(f"    {label}: " + "; ".join(f"{g.name} ({describe(g, la, lb)})" for g in genes))
        if pair.only_a:
            lines.append(f"    only in {la}: " + ", ".join(pair.only_a))
        if pair.only_b:
            lines.append(f"    only in {lb}: " + ", ".join(pair.only_b))
    if any(pair.boundary for pair in comparisons.values()):
        lines.append("  Genes whose boundaries differ come back with the boundaries of the reference each record chose.")

    lines += ["", "Records per reference",
              f"  {'reference':<{width + 3}}  {'records':>7}  {'lifted':>6}  {'annotated':>9}  {'median identity':>15}"]
    for ref in references:
        entry = usage.get(ref.label)
        if entry is None:
            continue
        median_identity = f"{entry.median_identity:.1f}%" if entry.median_identity is not None else "-"
        lines.append(
            f"  {letters[ref.label]} {ref.label:<{width}}  {entry.records:>7,}  {entry.lifted:>6,}  "
            f"{entry.annotated:>9,}  {median_identity:>15}"
        )
    added = sum(choice.added for choice in choices.values())
    if added:
        lines.append(f"  Genes taken from a reference other than the record's own: {added:,}")

    lines += ["", f"Records far from every reference (closest below {far_identity:.0f}% protein identity)"]
    if far:
        for record_id, identity in far:
            chosen = choices[record_id].chosen
            lines.append(f"  {record_id:<{width + 4}}  {identity:5.1f}%  closest: {letters.get(chosen, '?')} {chosen}")
        lines.append("  A reference closer to these records would likely lift them better.")
    else:
        lines.append("  none")

    with open(out_path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
