"""
Scoring of the multi_reference task (valkit/multi_reference.py), pinned.
BLAST-free: lifted rows are built by hand. Coordinates are 1-based inclusive.
"""
from pathlib import Path

from app.src.lifting.base import LiftedFeature

from validation.valkit.multi_reference import (
    BEST, SEVERAL, best_references, correct_genes, extra_genes, score_rows, single, tally,
)


def row(name, start, end, reference, status="ok", has_start=True):
    return LiftedFeature(
        name=name, source_name=None, ref_start=1, ref_end=300, strand="+",
        query_start=start, query_end=end, sequence=None, coverage=1.0 if start else 0.0,
        status=status, method="tblastn", has_start_codon=has_start, has_stop_codon=True, in_frame=True,
        reference=reference,
    )


def truth(name, start, end):
    return {"name": name, "start": start, "end": end, "strand": "+"}


TRUTH = [truth("NS1", 1, 1245), truth("NS2A", 1246, 1737)]


def test_a_boundary_one_reference_draws_differently_is_wrong():
    # JEV NS1: A's NS1 is the 1,245 nt one the record annotates; B's stops
    # 189 nt earlier (1,056 nt), below IoU 0.90 and far outside 6 bp.
    scored = score_rows("r1", [row("NS1", 1, 1245, "A"), row("NS2A", 1246, 1737, "A")], TRUTH, {}, "A")
    assert correct_genes(scored) == {"NS1", "NS2A"}
    scored = score_rows("r1", [row("NS1", 1, 1056, "B"), row("NS2A", 1057, 1737, "B")], TRUTH, {}, "B")
    assert correct_genes(scored) == set()


def test_each_row_is_held_to_its_own_references_codon_check():
    # 3 bp off (within the 6 bp tolerance, so not exact) with a broken start
    # codon: wrong where the gene's reference is a clean CDS (A), right where
    # it is not (B). An exact match is correct whatever the codons say.
    rows = [row("NS1", 4, 1245, "A", has_start=False), row("NS2A", 1249, 1737, "B", has_start=False)]
    scored = score_rows("r1", rows, TRUTH, {"A": {"NS1", "NS2A"}, "B": set()}, "A")
    assert correct_genes(scored) == {"NS2A"}
    assert list(scored["reference"]) == ["A", "B"]


def test_rows_without_a_reference_take_the_default_one():
    unlabelled = row("NS1", 4, 1245, None, has_start=False)
    scored = score_rows("r1", [unlabelled], TRUTH, {"A": {"NS1"}}, "A")
    assert scored["reference"].tolist() == ["A"] and correct_genes(scored) == set()


def test_extra_genes_count_only_placed_passing_rows_the_truth_lacks():
    rows = [
        row("NS1", 1, 1245, "A"),
        row("2K", 2000, 2068, "B"),                       # placed, not annotated: extra
        row("anchC", None, None, "B", status="no_hit"),   # not placed: not extra
        row("M", 500, 724, "B", status="low_identity"),   # placed but failing: not extra
    ]
    scored = score_rows("r1", rows, TRUTH, {}, "A")
    assert extra_genes(scored, {"NS1", "NS2A"}) == {"2K"}


def test_ties_keep_every_best_reference_in_run_order():
    assert best_references({"A": 8, "B": 10, "C": 10}) == ["B", "C"]
    assert best_references({"A": 5, "B": 5}) == ["A", "B"]


def test_tally_counts_truth_pairs_and_limits_to_genes():
    # Record r1 annotates NS1 and 2K; only reference B has 2K. A single-A run
    # cannot name 2K, so on "all genes" it is a miss; on the shared genes
    # (here NS1 alone) both runs are judged on NS1 only.
    pairs = [("r1", "NS1"), ("r1", "2K")]
    correct = {single("A"): {"r1": {"NS1"}}, SEVERAL: {"r1": {"NS1", "2K"}}, BEST: {"r1": {"NS1"}}}
    configs = [single("A"), SEVERAL, BEST]
    all_genes = tally(pairs, correct, configs)
    assert all_genes[single("A")] == {"total": 2, "correct": 1, "pct": 50.0}
    assert all_genes[SEVERAL] == {"total": 2, "correct": 2, "pct": 100.0}
    shared = tally(pairs, correct, configs, {"NS1"})
    assert shared[single("A")]["total"] == 1 and shared[single("A")]["pct"] == 100.0
    assert tally(pairs, correct, configs, set())[SEVERAL] == {"total": 0, "correct": 0, "pct": None}


def test_per_gene_choice_reads_the_reference_order_from_the_run(tmp_path):
    """The analysis script takes A, B, C from the run's own configurations.tsv."""
    import csv
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "units" / "11_multi_reference"))
    import per_gene_choice

    folder = tmp_path / "ds"
    folder.mkdir()
    with (folder / "configurations.tsv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, delimiter="\t")
        writer.writerow(["configuration"])
        for name in ["single FIRST.1", "single SECOND.1", "several", "best per record"]:
            writer.writerow([name])
    assert per_gene_choice._references(folder) == ["FIRST.1", "SECOND.1"]
