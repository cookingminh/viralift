"""The export filter keeps every pass status the engine gives."""
from types import SimpleNamespace

from web.results import _left_out_reason

ON = {"include_rescued": True, "include_extrapolated": True, "include_review": True, "min_coverage": 0.5, "min_identity": 0.0}


def feature(status, coverage=1.0, identity=95.0):
    return SimpleNamespace(status=status, sequence="ATG", coverage=coverage, identity=identity)


def test_frameshift_product_without_start_codon_is_exported():
    # ok_no_start_codon is given only when the reference gene has no ATG (PRRSV ORF1b).
    assert _left_out_reason(feature("ok_no_start_codon"), False, False, ON) is None


def test_gap_filled_follows_the_extrapolated_switch():
    assert _left_out_reason(feature("ok_gap_filled"), False, False, ON) is None
    off = {**ON, "include_extrapolated": False}
    assert _left_out_reason(feature("ok_gap_filled"), False, False, off)[0] == "option_off"


def test_review_statuses_still_need_approval():
    assert _left_out_reason(feature("invalid_boundaries"), False, False, ON)[0] == "review"
    assert _left_out_reason(feature("invalid_boundaries"), True, False, ON) is None
