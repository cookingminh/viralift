"""Multi-reference runs (app/src/features/multi_ref.py, pipeline.run_pipeline_multi)
and the reference comparison (app/src/features/reference_compare.py).

BLAST-free: lifts are stubbed; annotated records and the comparison use the
Smith-Waterman aligner, which needs only Biopython.
"""
import csv
import random
from argparse import Namespace
from dataclasses import replace
from pathlib import Path

import pytest
from Bio.Seq import Seq
from Bio.SeqFeature import FeatureLocation, SeqFeature
from Bio.SeqRecord import SeqRecord

from app.src.features import multi_ref
from app.src.features.multi_ref import (
    Reference,
    ReferenceChoice,
    ReferenceFit,
    add_from_other_references,
    annotation_fit,
    annotation_affinities,
    choose,
    gene_order,
    leaning_genes,
    lift_affinities,
    lift_fit,
    merged_features,
    reference_set_problems,
    summarize_choices,
)
from app.src.features.reference_compare import compare_pair, compare_references, describe
from app.src.io.result_writer import write_results_tsv
from app.src.lifting.annotation_check import reference_proteins
from app.src.lifting.base import LiftedFeature
from app.src.lifting.tblastn_lifter import translate_feature
from app.src.pipeline import PipelineConfig, run_pipeline_multi

CODONS = [a + b + c for a in "ACGT" for b in "ACGT" for c in "ACGT" if a + b + c not in ("TAA", "TAG", "TGA")]
LOOKUP = {"g1": "G1", "g2": "G2", "g3": "G3"}


def _gene(rng: random.Random, codons: int) -> str:
    return "ATG" + "".join(rng.choice(CODONS) for _ in range(codons - 1)) + "TAA"


def _mutate(seq: str, rng: random.Random, share: float) -> str:
    """Swap `share` of the codons after the start codon for other sense codons."""
    codons = [seq[i:i + 3] for i in range(0, len(seq), 3)]
    for i in range(1, len(codons) - 1):
        if rng.random() < share:
            codons[i] = rng.choice(CODONS)
    return "".join(codons)


def _genome(genes, spacer="CCCCCCCCCC"):
    """(sequence, [(name, start, end)]) with the genes laid out after a spacer each."""
    seq, spans = "", []
    for name, gene in genes:
        seq += spacer
        spans.append((name, len(seq) + 1, len(seq) + len(gene)))
        seq += gene
    return seq + spacer, spans


def _record(record_id, seq, spans=(), annotate=True):
    record = SeqRecord(Seq(seq), id=record_id, name=record_id, description=record_id)
    if annotate:
        for name, start, end in spans:
            record.features.append(SeqFeature(
                FeatureLocation(start - 1, end, strand=1), type="CDS", qualifiers={"gene": [name]},
            ))
    return record


def _reference(label, seq, spans):
    features = [
        {"name": name, "raw_name": name, "name_source": "alias", "start": start, "end": end, "strand": "+"}
        for name, start, end in spans
    ]
    return Reference(label=label, record=_record(label, seq, spans), features=features, feature_type="CDS",
                     alias_lookup=dict(LOOKUP))


def _row(name, status="ok", identity=95.0, coverage=1.0, ref=(1, 300), query=(1, 300), method="tblastn"):
    return LiftedFeature(
        name=name, source_name=None, ref_start=ref[0], ref_end=ref[1], strand="+",
        query_start=None if query is None else query[0], query_end=None if query is None else query[1],
        sequence=None if query is None else "A" * (query[1] - query[0] + 1),
        coverage=coverage if query is not None else 0.0, status=status, method=method,
        identity=identity if query is not None else None,
    )


@pytest.fixture(scope="module")
def corpus():
    """Two references of a three-gene virus. B shares only ~75% of A's G1 and G2
    protein and adds G3; record `near_b` is a copy of B with a few changes."""
    rng = random.Random(7)
    g1, g2, g3 = _gene(rng, 120), _gene(rng, 90), _gene(rng, 60)
    b1, b2 = _mutate(g1, rng, 0.3), _mutate(g2, rng, 0.3)
    seq_a, spans_a = _genome([("G1", g1), ("G2", g2)])
    seq_b, spans_b = _genome([("G1", b1), ("G2", b2), ("G3", g3)])
    near_b = _mutate(seq_b, random.Random(3), 0.0)
    return {
        "A": _reference("A1", seq_a, spans_a),
        "B": _reference("B1", seq_b, spans_b),
        "near_b": (near_b, spans_b),
    }


# ── fit and choice ───────────────────────────────────────────────────────

def test_lift_fit_weights_identity_by_protein_length():
    # Worked example from lift_fit: A (300 aa) passes at 90%, B (100 aa) has no hit.
    features = [
        {"name": "A", "start": 1, "end": 900, "strand": "+"},
        {"name": "B", "start": 1001, "end": 1300, "strand": "+"},
    ]
    rows = [
        _row("A", identity=90.0, ref=(1, 900), query=(1, 900)),
        _row("B", status="no_hit", ref=(1001, 1300), query=None),
    ]
    fit = lift_fit("ref", rows, features, record_length=1400)
    assert fit.fit == pytest.approx(300 * 0.9 / 400)
    assert (fit.passed, fit.expected, fit.identity) == (1, 2, 90.0)


def test_lift_fit_leaves_out_genes_outside_a_partial_record():
    # The record holds only A; B would sit far past its end, so B is not expected.
    features = [
        {"name": "A", "start": 1, "end": 900, "strand": "+"},
        {"name": "B", "start": 5001, "end": 5300, "strand": "+"},
    ]
    rows = [
        _row("A", identity=90.0, ref=(1, 900), query=(1, 900)),
        _row("B", status="no_hit", ref=(5001, 5300), query=None),
    ]
    fit = lift_fit("ref", rows, features, record_length=950)
    assert fit.fit == pytest.approx(0.9)
    assert fit.expected == 1


def test_a_reference_with_more_genes_does_not_win_by_count():
    # B passes more genes (it has more) but is further away: A stays closer.
    a = ReferenceFit("A", fit=0.95, passed=10, expected=10, identity=95.0, basis="tblastn")
    b = ReferenceFit("B", fit=0.90, passed=15, expected=15, identity=90.0, basis="tblastn")
    assert choose([a, b]) == "A"
    assert choose([b, a]) == "A"


def test_ties_keep_the_earlier_reference():
    a = ReferenceFit("A", 0.9, 5, 5, 90.0, "tblastn")
    b = ReferenceFit("B", 0.9 + multi_ref.FIT_TIE / 2, 5, 5, 90.0, "tblastn")
    assert choose([a, b]) == "A"
    assert choose([b, a]) == "B"


def test_the_main_reference_is_kept_unless_another_fits_clearly_better():
    # JEV: a record 0.6 points closer to the RefSeq stays on the main
    # reference; one 5 points closer (another serotype, say) switches.
    a = ReferenceFit("A", 0.900, 10, 10, 90.0, "tblastn")
    near = ReferenceFit("B", 0.906, 10, 10, 90.6, "tblastn")
    far = ReferenceFit("B", 0.950, 10, 10, 95.0, "tblastn")
    assert choose([a, near]) == "A"
    assert choose([a, far]) == "B"
    assert choose([a, near], margin=0) == "B"
    choice = ReferenceChoice("r", choose([a, near]), [a, near])
    assert choice.kept_over is near and choice.margin < 0
    assert ReferenceChoice("r", "B", [a, far]).kept_over is None


def test_of_several_close_references_the_earliest_is_used():
    # B and C both fit clearly better than A; C is best by less than the
    # margin, so B, the earlier, is used.
    fits = [
        ReferenceFit("A", 0.800, 10, 10, 80.0, "tblastn"),
        ReferenceFit("B", 0.830, 10, 10, 83.0, "tblastn"),
        ReferenceFit("C", 0.845, 10, 10, 84.5, "tblastn"),
    ]
    assert choose(fits) == "B"
    assert choose(fits, margin=0) == "C"
    assert choose([]) is None


def test_genes_only_another_reference_found_are_added_closest_first():
    chosen = [_row("G1"), _row("G2", status="no_hit", query=None)]
    per_reference = {
        "A": chosen,
        "B": [_row("G1", identity=80.0), _row("G3", identity=80.0), _row("G4", status="low_coverage")],
        "C": [_row("G3", identity=99.0), _row("G2", identity=99.0)],
    }
    fits = [ReferenceFit("A", 0.9, 1, 2, 95.0, "tblastn"), ReferenceFit("B", 0.5, 1, 3, 80.0, "tblastn"),
            ReferenceFit("C", 0.7, 2, 2, 99.0, "tblastn")]
    rows, added = add_from_other_references(chosen, per_reference, fits, "A")
    # G2 stays the chosen reference's (failed) row; G3 comes from C (closer than
    # B); G4 was not found, so it is not added.
    assert [r.name for r in rows] == ["G1", "G2", "G3"]
    assert rows[2].identity == 99.0
    assert added == 1


def test_gene_order_places_genes_of_later_references_among_the_first_ones(corpus):
    a, b = corpus["A"], corpus["B"]
    assert gene_order([a, b]) == ["G1", "G2", "G3"]
    late = replace(b, features=[{**f, "start": f["start"] - 1000} if f["name"] == "G3" else f for f in b.features])
    assert gene_order([a, late])[0] == "G3"


def test_merged_features_take_each_gene_from_the_first_reference_that_has_it(corpus):
    a, b = corpus["A"], corpus["B"]
    merged = merged_features([a, b], first="B1")
    assert [f["name"] for f in merged] == ["G1", "G2", "G3"]
    assert merged[0] is b.features[0]
    merged = merged_features([a, b])
    assert merged[0] is a.features[0] and merged[2] is b.features[2]


def test_reference_set_problems(corpus):
    a, b = corpus["A"], corpus["B"]
    assert reference_set_problems([a, b]) == []
    assert reference_set_problems([a, replace(b, label="A1")])[0].startswith("duplicate:")
    assert reference_set_problems([a, replace(b, feature_type="mat_peptide")])[0].startswith("levels:")
    assert reference_set_problems([a, replace(b, alias_config_path="x.json")])[0].startswith("configs:")
    assert any(p.startswith("too_many") for p in reference_set_problems(
        [replace(a, label=str(i)) for i in range(multi_ref.MAX_REFERENCES + 1)]
    ))


def test_annotation_fit_scores_zero_for_a_gene_the_reference_lacks(corpus):
    a, b = corpus["A"], corpus["B"]
    seq, spans = corpus["near_b"]
    genes = [
        LiftedFeature(name=n, source_name=None, ref_start=1, ref_end=2, strand="+", query_start=s, query_end=e,
                      sequence=seq[s - 1:e], coverage=1.0, status="ok", method="direct")
        for n, s, e in spans
    ]
    proteins_a = reference_proteins(a.features, lambda f: translate_feature(f, a.record))
    proteins_b = reference_proteins(b.features, lambda f: translate_feature(f, b.record))
    fit_a = annotation_fit("A1", genes, proteins_a, 0.5, 0.3)
    fit_b = annotation_fit("B1", genes, proteins_b, 0.5, 0.3)
    assert fit_b.fit == pytest.approx(1.0, abs=0.01)
    assert fit_b.identity == pytest.approx(100.0)
    # A has no G3, and G1/G2 differ: well below B.
    assert fit_a.fit < 0.7
    assert fit_a.expected == 3 and fit_a.passed == 2


# ── the pipeline ─────────────────────────────────────────────────────────

def _stub_lift(results):
    """lift_fn returning canned rows per (reference, record)."""
    calls = []

    def lift(reference, record):
        calls.append((reference.label, record.id))
        value = results[(reference.label, record.id)]
        if isinstance(value, Exception):
            raise value
        return [replace(row) for row in value]
    lift.calls = calls
    return lift


def test_an_unannotated_record_keeps_its_closest_reference(corpus):
    a, b = corpus["A"], corpus["B"]
    seq, _ = corpus["near_b"]
    record = _record("q1", seq, annotate=False)
    lift = _stub_lift({
        ("A1", "q1"): [_row("G1", identity=70.0, ref=(11, 370), query=(11, 370)),
                       _row("G2", identity=70.0, ref=(381, 650), query=(381, 650))],
        ("B1", "q1"): [_row("G1", identity=99.0, ref=(11, 370), query=(11, 370)),
                       _row("G2", identity=99.0, ref=(381, 650), query=(381, 650)),
                       _row("G3", identity=99.0, ref=(661, 840), query=(661, 840))],
    })
    result = run_pipeline_multi([a, b], [record], dict(LOOKUP), PipelineConfig(), lift_fn=lift)
    choice = result.reference_choices["q1"]
    assert choice.chosen == "B1" and choice.basis == "tblastn"
    assert choice.margin == pytest.approx(0.99 - 0.70 * (90 + 120) / (90 + 120), abs=1e-6)
    rows = dict(result.all_results)["q1"]
    assert [r.name for r in rows] == ["G1", "G2", "G3"]
    assert {r.reference for r in rows} == {"B1"}
    assert result.lifted_count == 1


def test_a_gene_only_another_reference_has_is_added_from_it(corpus):
    a, b = corpus["A"], corpus["B"]
    record = _record("q2", corpus["near_b"][0], annotate=False)
    lift = _stub_lift({
        ("A1", "q2"): [_row("G1", identity=99.0, ref=(11, 370), query=(11, 370)),
                       _row("G2", identity=99.0, ref=(381, 650), query=(381, 650))],
        ("B1", "q2"): [_row("G1", identity=80.0, ref=(11, 370), query=(11, 370)),
                       _row("G2", identity=80.0, ref=(381, 650), query=(381, 650)),
                       _row("G3", identity=80.0, ref=(661, 840), query=(661, 840))],
    })
    result = run_pipeline_multi([a, b], [record], dict(LOOKUP), PipelineConfig(), lift_fn=lift)
    rows = dict(result.all_results)["q2"]
    assert result.reference_choices["q2"].chosen == "A1"
    assert [(r.name, r.reference) for r in rows] == [("G1", "A1"), ("G2", "A1"), ("G3", "B1")]
    assert result.reference_choices["q2"].added == 1
    assert result.genes_from_other_references == 1


def test_one_failing_reference_does_not_lose_the_record(corpus):
    a, b = corpus["A"], corpus["B"]
    record = _record("q3", corpus["near_b"][0], annotate=False)
    lift = _stub_lift({
        ("A1", "q3"): RuntimeError("tblastn crashed"),
        ("B1", "q3"): [_row("G1", ref=(11, 370), query=(11, 370))],
    })
    result = run_pipeline_multi([a, b], [record], dict(LOOKUP), PipelineConfig(catch_record_errors=True), lift_fn=lift)
    assert result.reference_choices["q3"].chosen == "B1"
    assert result.errors == []
    assert result.reference_errors[0]["reference"] == "A1"

    lift = _stub_lift({("A1", "q3"): RuntimeError("x"), ("B1", "q3"): RuntimeError("y")})
    result = run_pipeline_multi([a, b], [record], dict(LOOKUP), PipelineConfig(catch_record_errors=True), lift_fn=lift)
    assert result.errors and dict(result.all_results)["q3"] == []
    with pytest.raises(RuntimeError):
        run_pipeline_multi([a, b], [record], dict(LOOKUP), PipelineConfig(), lift_fn=lift)


def test_an_annotated_record_is_matched_by_its_proteins_without_lifting(corpus):
    a, b = corpus["A"], corpus["B"]
    seq, spans = corpus["near_b"]
    record = _record("anno", seq, spans)
    lift = _stub_lift({})
    result = run_pipeline_multi([a, b], [record], dict(LOOKUP), PipelineConfig(), lift_fn=lift)
    choice = result.reference_choices["anno"]
    assert choice.chosen == "B1" and choice.basis == "annotation"
    assert lift.calls == []          # no lift: neither check nor lift-missing is on
    rows = dict(result.all_results)["anno"]
    assert [(r.name, r.status, r.reference) for r in rows] == [("G1", "ok", "B1"), ("G2", "ok", "B1"), ("G3", "ok", "B1")]
    assert result.direct_count == 1


def test_an_annotated_gene_only_another_reference_has_is_kept():
    # The record is A (G1, G2 identical to A's) and also annotates a short G3
    # that only B has. A stays the closest (a missing gene costs A only G3's
    # share), and G3 keeps its annotation with B's reference coordinates.
    rng = random.Random(5)
    g1, g2, g3 = _gene(rng, 300), _gene(rng, 200), _gene(rng, 30)
    seq_a, spans_a = _genome([("G1", g1), ("G2", g2)])
    seq_b, spans_b = _genome([("G1", _mutate(g1, rng, 0.3)), ("G2", _mutate(g2, rng, 0.3)), ("G3", g3)])
    a, b = _reference("A1", seq_a, spans_a), _reference("B1", seq_b, spans_b)
    seq, spans = _genome([("G1", g1), ("G2", g2), ("G3", g3)])
    record = _record("mixed", seq, spans)
    result = run_pipeline_multi([a, b], [record], dict(LOOKUP), PipelineConfig(), lift_fn=_stub_lift({}))
    choice = result.reference_choices["mixed"]
    assert choice.chosen == "A1"
    fit_a = choice.fit_of("A1")
    assert fit_a.fit == pytest.approx((299 + 199) / (299 + 199 + 29), abs=0.01)
    rows = {r.name: r for r in dict(result.all_results)["mixed"]}
    assert rows["G1"].reference == "A1"
    assert rows["G3"].status == "ok" and rows["G3"].reference == "B1"
    assert (rows["G3"].ref_start, rows["G3"].ref_end) == spans_b[2][1:]
    assert choice.added == 1


def test_summary_counts_records_per_reference_and_far_records():
    choices = {
        "r1": multi_ref.ReferenceChoice("r1", "A", [ReferenceFit("A", 0.9, 1, 1, 98.0, "tblastn")], "tblastn"),
        "r2": multi_ref.ReferenceChoice("r2", "B", [ReferenceFit("B", 0.7, 1, 1, 70.0, "annotation")], "annotation"),
    }
    usage, far = summarize_choices(["A", "B", "C"], choices)
    assert (usage["A"].records, usage["A"].lifted, usage["B"].annotated, usage["C"].records) == (1, 1, 1, 0)
    assert far == [("r2", 70.0)]


# ── output ───────────────────────────────────────────────────────────────

def test_tsv_gains_a_reference_column_only_in_a_multi_reference_run(tmp_path):
    row = _row("G1")
    single, multi = tmp_path / "single.tsv", tmp_path / "multi.tsv"
    write_results_tsv([("q", [row])], single)
    write_results_tsv([("q", [replace(row, reference="B1")])], multi)
    single_header = next(csv.reader(single.open(), delimiter="\t"))
    multi_rows = list(csv.DictReader(multi.open(), delimiter="\t"))
    assert "reference" not in single_header
    assert single_header[-1] == "length"
    assert multi_rows[0]["reference"] == "B1"


# ── comparing references ─────────────────────────────────────────────────

def test_compare_finds_boundary_shifts_and_genes_only_one_reference_has():
    rng = random.Random(11)
    p = "".join(rng.choice("ACDEFGHIKLMNPQRSTVWY") for _ in range(400))
    a_features = [{"name": "N", "start": 1, "end": 1200}, {"name": "X", "start": 1300, "end": 1600}]
    b_features = [{"name": "N", "start": 1, "end": 1011}, {"name": "Y", "start": 1100, "end": 1400}]
    # B's N stops 63 residues earlier (JEV NS1: 415 vs 352 aa).
    pair = compare_pair("A", a_features, {"N": p, "X": p[:100]}, "B", b_features, {"N": p[:337], "Y": p[:100]})
    n = pair.gene("N")
    assert (n.kind, n.start_shift, n.end_shift, n.identity) == ("boundary", 0, -63, 1.0)
    # The 189 nt only A's N covers (1012-1200) is part of B's Y.
    assert n.b_holders == ("Y",) and n.a_holders == ()
    assert describe(n) == "B ends 189 nt earlier; B has that stretch in Y"
    assert pair.only_a == ["X"] and pair.only_b == ["Y"]
    assert [g.name for g in pair.genes] == ["N", "Y", "X"]
    assert not pair.redundant


def test_compare_flags_redundant_references(corpus):
    a = corpus["A"]
    same = compare_references(
        [("A", a.features, a.record), ("A2", a.features, a.record)], translate_feature,
    )[("A", "A2")]
    assert same.identity == 1.0 and same.redundant
    b = corpus["B"]
    other = compare_references([("A", a.features, a.record), ("B", b.features, b.record)], translate_feature)[("A", "B")]
    assert other.only_b == ["G3"] and not other.redundant
    assert other.gene("G1").kind == "divergent" and other.gene("G1").identity < 0.9


def test_genes_checked_against_another_reference_are_not_rechecked():
    # The record is closest to A. Its G2 is a fragment that fails the check
    # against A; its G3 only B has. Checking G3 against B must leave G2 alone,
    # not look it up among B's genes (it used to raise KeyError: 'G2').
    rng = random.Random(9)
    g1, g2, g3 = _gene(rng, 300), _gene(rng, 100), _gene(rng, 40)
    seq_a, spans_a = _genome([("G1", g1), ("G2", g2)])
    seq_b, spans_b = _genome([("G1", _mutate(g1, rng, 0.3)), ("G2", g2), ("G3", g3)])
    a, b = _reference("A1", seq_a, spans_a), _reference("B1", seq_b, spans_b)
    seq, spans = _genome([("G1", g1), ("G2", g2[:60]), ("G3", g3)])
    record = _record("frag", seq, spans)
    lift = _stub_lift({
        ("A1", "frag"): [_row("G1", ref=spans_a[0][1:], query=spans[0][1:]),
                         _row("G2", status="no_hit", ref=spans_a[1][1:], query=None)],
        ("B1", "frag"): [_row("G1", ref=spans_b[0][1:], query=spans[0][1:]),
                         _row("G2", status="no_hit", ref=spans_b[1][1:], query=None),
                         _row("G3", ref=spans_b[2][1:], query=spans[2][1:])],
    })
    result = run_pipeline_multi(
        [a, b], [record], dict(LOOKUP), PipelineConfig(check_annotations=True), lift_fn=lift,
    )
    assert result.reference_choices["frag"].chosen == "A1"
    rows = {r.name: r for r in dict(result.all_results)["frag"]}
    assert rows["G2"].annotation_check in ("partial", "fragment") and rows["G2"].reference == "A1"
    assert rows["G3"].annotation_check == "confirmed" and rows["G3"].reference == "B1"


DATA = Path(__file__).resolve().parents[3] / "app" / "data"


@pytest.mark.skipif(
    not (DATA / "PED" / "PED_ref_1.gb").exists() or not (DATA / "PRRS" / "PRRS_ref_test.gb").exists(),
    reason="needs the PEDV and PRRSV sample references in app/data",
)
def test_cli_refuses_an_extra_reference_of_another_virus(tmp_path):
    from app.src.alias.alias_registry import DEFAULT_REGISTRY_PATH
    from app.src.main import main_multi

    args = Namespace(
        reference=str(DATA / "PED" / "PED_ref_1.gb"),
        extra_reference=[str(DATA / "PRRS" / "PRRS_ref_test.gb")],
        query=str(DATA / "PRRS" / "PRRS_ref_test.gb"),
        alias_config=None,
        alias_registry=str(DEFAULT_REGISTRY_PATH),
    )
    with pytest.raises(ValueError, match="must be the same virus"):
        main_multi(args, tmp_path)


# ── which reference each gene looks most like ───────────────────────────

def _affinities(**per_reference):
    """lift_affinities over {label: [(gene, identity, aa), ...]}."""
    return {
        a.name: a
        for a in lift_affinities({
            label: [
                _row(name, identity=identity, query=(1, aa * 3))
                for name, identity, aa in genes
            ]
            for label, genes in per_reference.items()
        })
    }


def test_a_gene_looks_most_like_the_reference_it_is_most_identical_to():
    found = _affinities(
        A=[("VP1", 70.0, 210), ("3D", 98.0, 470)],
        B=[("VP1", 95.0, 210), ("3D", 97.5, 470)],
    )
    assert found["VP1"].closest == "B" and found["VP1"].leans
    assert found["VP1"].gap == pytest.approx(25.0)
    assert found["VP1"].residues == pytest.approx(52.5)
    # 3D is half a point apart: the record's genes do not disagree about it.
    assert found["3D"].closest == "A" and not found["3D"].leans


def test_a_gene_only_one_reference_places_has_nothing_to_compare():
    found = _affinities(A=[("ORF5a", 99.0, 50)], B=[])
    assert found == {}


def test_one_residue_on_a_short_protein_is_not_a_lean():
    # FMDV 2A is 18 aa, so a single residue is 5.6 points: over the point
    # floor, under the residue floor.
    found = _affinities(A=[("2A", 94.4, 18)], B=[("2A", 100.0, 18)])
    assert found["2A"].closest == "B"
    assert found["2A"].gap == pytest.approx(5.6)
    assert found["2A"].residues == pytest.approx(1.0, abs=0.01)
    assert not found["2A"].leans


def test_many_residues_but_a_fraction_of_a_point_is_not_a_lean():
    # A 4,000 aa replicase 0.5 points apart is 20 residues: the other way round.
    found = _affinities(A=[("ORF1a", 99.0, 4000)], B=[("ORF1a", 99.5, 4000)])
    assert found["ORF1a"].residues == pytest.approx(20.0)
    assert not found["ORF1a"].leans


def test_a_record_is_split_when_its_genes_point_at_different_references():
    rows = {
        "A": [_row("VP1", identity=70.0, query=(1, 630)), _row("Lpro", identity=99.0, query=(1, 600))],
        "B": [_row("VP1", identity=95.0, query=(1, 630)), _row("Lpro", identity=92.0, query=(1, 600))],
    }
    choice = ReferenceChoice("rec", "A", [], "tblastn", affinities=lift_affinities(rows))
    assert choice.is_split
    assert choice.leaning == {"B": ["VP1"], "A": ["Lpro"]}
    # The capsid points elsewhere than the reference the record was run against.
    assert [a.name for a in choice.elsewhere] == ["VP1"]


def test_a_record_whose_genes_agree_is_not_split():
    rows = {
        "A": [_row("VP1", identity=70.0, query=(1, 630)), _row("Lpro", identity=80.0, query=(1, 600))],
        "B": [_row("VP1", identity=95.0, query=(1, 630)), _row("Lpro", identity=99.0, query=(1, 600))],
    }
    choice = ReferenceChoice("rec", "B", [], "tblastn", affinities=lift_affinities(rows))
    assert not choice.is_split
    assert leaning_genes(choice.affinities) == {"B": ["VP1", "Lpro"]}
    assert choice.elsewhere == []


def test_the_gap_is_counted_over_the_shorter_of_two_gene_lengths():
    # JEV NS1 is 352 aa in one reference and 415 in the other; the stricter
    # length decides whether the gap clears the residue floor.
    found = _affinities(A=[("NS1", 98.0, 352)], B=[("NS1", 99.0, 415)])
    assert found["NS1"].aa == 352
    assert found["NS1"].residues == pytest.approx(3.52)


def _gene_nt(reference, name):
    """The nucleotide sequence of one gene of a reference."""
    feature = next(f for f in reference.features if f["name"] == name)
    return str(reference.record.seq[int(feature["start"]) - 1:int(feature["end"])])


def test_an_annotated_record_that_mixes_two_references_is_split(corpus):
    # G1 copied from reference A, G2 from reference B: the record's own
    # annotation, aligned to both references, points two ways.
    ref_a, ref_b = corpus["A"], corpus["B"]
    proteins = {
        ref.label: reference_proteins(
            ref.features, lambda feature, record=ref.record: translate_feature(feature, record),
        )
        for ref in (ref_a, ref_b)
    }
    genes = [
        _row("G1", method="direct", query=(1, 360)),
        _row("G2", method="direct", query=(1, 270)),
    ]
    genes = [
        replace(genes[0], sequence=_gene_nt(ref_a, "G1")),
        replace(genes[1], sequence=_gene_nt(ref_b, "G2")),
    ]
    found = {a.name: a for a in annotation_affinities(genes, proteins)}
    assert found["G1"].closest == ref_a.label and found["G1"].leans
    assert found["G2"].closest == ref_b.label and found["G2"].leans
    choice = ReferenceChoice("mosaic", ref_a.label, [], "annotation",
                             affinities=list(found.values()))
    assert choice.is_split
    assert choice.leaning == {ref_a.label: ["G1"], ref_b.label: ["G2"]}
    assert [a.name for a in choice.elsewhere] == ["G2"]
