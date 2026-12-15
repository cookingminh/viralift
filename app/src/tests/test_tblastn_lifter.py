"""
Tests for the tblastn lifter.

Split into two groups:
  - Unit tests that need no BLAST binary (environment guard).
  - A small golden integration test, skipped automatically when tblastn is not
    on PATH, that exercises the real lift path end-to-end on bundled data.
"""
import shutil
from pathlib import Path

import pytest
from Bio.Seq import Seq
from Bio.SeqRecord import SeqRecord

from app.src.lifting import tblastn_lifter as tl
from app.src.lifting.tblastn_lifter import (
    BlastNotInstalledError,
    ensure_tblastn_available,
    _build_lifted_from_hsps,
    _threshold_failure_status,
)
from app.src.alias.alias_registry import DEFAULT_REGISTRY_PATH

HAS_TBLASTN = shutil.which("tblastn") is not None
DATA = Path(__file__).resolve().parents[2] / "data"

requires_blast = pytest.mark.skipif(
    not HAS_TBLASTN, reason="tblastn (BLAST+) not installed on PATH"
)


# --------------------------------------------------------------------------
# Environment guard — no BLAST binary needed
# --------------------------------------------------------------------------

def test_ensure_tblastn_available_raises_when_missing(monkeypatch):
    monkeypatch.setattr(tl.shutil, "which", lambda _name: None)
    with pytest.raises(BlastNotInstalledError):
        ensure_tblastn_available()


def test_ensure_tblastn_available_returns_path_when_present(monkeypatch):
    monkeypatch.setattr(tl.shutil, "which", lambda _name: "/usr/bin/tblastn")
    assert ensure_tblastn_available() == "/usr/bin/tblastn"


def test_lift_all_tblastn_fails_fast_without_blast(monkeypatch):
    # When BLAST is absent, the pipeline must raise a clear error instead of
    # silently turning every gene into no_hit.
    monkeypatch.setattr(tl.shutil, "which", lambda _name: None)
    with pytest.raises(BlastNotInstalledError):
        tl.lift_all_tblastn(
            ref_features=[{"name": "X", "start": 1, "end": 30, "strand": "+"}],
            ref_record=None,
            query_record=None,
        )


@pytest.mark.parametrize(
    "coverage,identity,expected",
    [
        (0.80, 0.80, None),
        (0.40, 0.80, "low_coverage"),
        (0.80, 0.20, "low_identity"),
        (0.40, 0.20, "low_coverage_and_identity"),
    ],
)
def test_threshold_failure_status_is_specific(coverage, identity, expected):
    assert _threshold_failure_status(
        coverage=coverage,
        identity=identity,
        min_coverage=0.5,
        min_identity=0.3,
    ) == expected


@pytest.mark.parametrize(
    "coverage,identity,expected_status",
    [
        (0.40, 0.80, "low_coverage"),
        (0.80, 0.20, "low_identity"),
        (0.40, 0.20, "low_coverage_and_identity"),
    ],
)
def test_build_lifted_from_hsps_reports_precise_threshold_failure(
    monkeypatch,
    coverage,
    identity,
    expected_status,
):
    monkeypatch.setattr(
        tl,
        "merge_hsps",
        lambda _hsps, protein_length: (10, 90, "+", coverage, identity, 42.0),
    )
    monkeypatch.setattr(tl, "rescue_stop_codon", lambda *args, **kwargs: None)

    result = _build_lifted_from_hsps(
        feature={"name": "ORF-test", "start": 1, "end": 90, "strand": "+"},
        hsps=[object()],
        query_record=SeqRecord(Seq("N" * 200)),
        protein_length=30,
        min_coverage=0.5,
        min_identity=0.3,
        rescue_window=20,
        validate_codons=True,
    )

    assert result.status == expected_status
    assert result.sequence is None
    assert result.identity == round(identity * 100, 1)


def test_ref_ends_with_stop_reads_the_reference_cds():
    ref = SeqRecord(Seq("ATG" + "GCT" * 5 + "TAA" + "ATG" + "GCT" * 5))
    assert tl.ref_ends_with_stop({"start": 1, "end": 21, "strand": "+"}, ref)
    assert not tl.ref_ends_with_stop({"start": 22, "end": 39, "strand": "+"}, ref)


def test_first_stop_downstream_both_strands():
    plus = SeqRecord(Seq("ATG" + "GCT" * 5 + "TAA" + "GCT" * 3))
    assert tl.first_stop_downstream(plus, 1, 18, "+") == 21
    assert tl.first_stop_downstream(SeqRecord(Seq("ATG" + "GCT" * 5)), 1, 18, "+") is None
    minus = SeqRecord(plus.seq.reverse_complement())
    n = len(minus.seq)
    assert tl.first_stop_downstream(minus, n - 17, n, "-") == n - 20


def _lift(monkeypatch, seq, ref_has_stop, q_end):
    monkeypatch.setattr(tl, "merge_hsps", lambda _h, protein_length: (1, q_end, "+", 1.0, 1.0, 50.0))
    monkeypatch.setattr(tl, "rescue_stop_codon", lambda *a, **k: None)
    return _build_lifted_from_hsps(
        feature={"name": "ORF-test", "start": 1, "end": q_end, "strand": "+"},
        hsps=[object()],
        query_record=SeqRecord(Seq(seq)),
        protein_length=q_end // 3,
        min_coverage=0.5,
        min_identity=0.3,
        rescue_window=20,
        validate_codons=True,
        ref_has_stop=ref_has_stop,
    )


def test_no_stop_in_reference_is_not_required(monkeypatch):
    seq = "ATG" + "GCT" * 29 + "GCTGCT"
    result = _lift(monkeypatch, seq, ref_has_stop=False, q_end=90)
    assert result.status == "ok_no_stop_codon"
    assert (result.query_start, result.query_end) == (1, 90)  # no +3 for a stop the reference lacks


def test_missing_stop_reports_where_the_frame_stops(monkeypatch):
    # one inserted base shifts the frame; the shifted frame stops at TAG further on
    seq = "ATG" + "GCT" * 29 + "A" + "GCTGCTGCTAGT" + "GCT" * 4
    result = _lift(monkeypatch, seq, ref_has_stop=True, q_end=90)
    assert result.status == "invalid_boundaries"
    assert result.first_stop_end is not None and result.first_stop_end > 93


# --------------------------------------------------------------------------
# Golden integration test — requires BLAST+
# --------------------------------------------------------------------------

@requires_blast
@pytest.mark.parametrize(
    "ref_file,query_file",
    [
        ("PRRS/PRRS_ref_test.gb", "PRRS/PRRSV_test.gb"),
        ("FMD/FMD_ref_test.gb", "FMD/FMD_test.gb"),
    ],
)
def test_lift_pipeline_golden(ref_file, query_file):
    from app.src.io.genbank_parser import load_single_genbank, load_genbank_records
    from app.src.features.ref_loader import prepare_reference_features
    from app.src.features.annotation_strategy import get_strategy
    from app.src.lifting.tblastn_lifter import process_one_query_record

    ref_path = DATA / ref_file
    query_path = DATA / query_file
    if not ref_path.exists() or not query_path.exists():
        pytest.skip(f"bundled data missing: {ref_file} / {query_file}")

    ref_record = load_single_genbank(ref_path)
    query_records = load_genbank_records(query_path)
    assert query_records

    ref_features, ref_feature_type, _cfg, _virus, alias_lookup = (
        prepare_reference_features(
            ref_record=ref_record,
            alias_config_arg=None,
            alias_registry_arg=str(DEFAULT_REGISTRY_PATH),
        )
    )
    assert ref_features

    # Force the tblastn path on at least the first record and assert it produces
    # the expected number of results with valid status codes — a stable
    # regression anchor that any refactor of the post-HSP logic must preserve.
    from app.src.lifting.base import ALL_STATUSES

    results = process_one_query_record(
        ref_record=ref_record,
        query_record=query_records[0],
        ref_cds=ref_features,
        ref_feature_type=ref_feature_type,
        min_coverage=0.5,
    )
    assert len(results) == len(ref_features)
    assert all(r.status in ALL_STATUSES for r in results)
    # At least one gene should lift cleanly on a same-virus reference.
    assert any(r.status in ("ok", "ok_rescued", "ok_extrapolated") for r in results)
