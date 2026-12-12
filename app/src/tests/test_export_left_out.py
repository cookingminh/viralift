"""Why the FASTA export leaves a gene out (ui/stages/results.py _left_out_reason)."""
from app.src.lifting.base import LiftedFeature
from ui.stages.results import _left_out_reason

ACCEPTED = {"ok", "direct", "ok_rescued", "ok_extrapolated"}


def gene(status="ok", sequence="ATG", coverage=1.0, identity=95.0):
    return LiftedFeature(
        name="VP1", source_name=None, ref_start=3356, ref_end=3988, strand="+",
        query_start=1 if sequence else None, query_end=633 if sequence else None, sequence=sequence,
        coverage=coverage, status=status, method="tblastn", identity=identity,
    )


def kind(feature, approved=False, accepted=ACCEPTED, min_coverage=0.8, min_identity=0.0):
    reason = _left_out_reason(feature, approved, accepted, min_coverage, min_identity)
    return reason and reason[0]


def test_a_passing_gene_is_exported():
    assert kind(gene()) is None


def test_each_reason_in_the_order_the_filter_applies_them():
    assert kind(gene(status="no_hit", sequence=None)) == "no_sequence"
    assert kind(gene(status="ok_rescued"), accepted={"ok"}) == "option_off"
    assert kind(gene(status="low_coverage")) == "review"
    assert kind(gene(status="ok_no_start_codon")) == "status"
    assert kind(gene(coverage=0.79)) == "coverage"
    assert kind(gene(identity=40.0), min_identity=50.0) == "identity"


def test_an_approved_gene_is_exported_whatever_its_status():
    assert kind(gene(status="low_coverage", coverage=0.3), approved=True) is None
    # but nothing can be exported without a sequence
    assert kind(gene(status="no_hit", sequence=None), approved=True) == "no_sequence"


def test_the_reason_names_the_value_and_the_limit():
    _, text = _left_out_reason(gene(coverage=0.791), False, ACCEPTED, 0.8, 0.0)
    assert text == "Coverage 79.1% is under 80%"
