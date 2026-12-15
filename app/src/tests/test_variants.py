from app.src.features.variants import frameshift_suspected, gene_variants, protein_variants, translate
from app.src.lifting.base import LiftedFeature

REF = "MKTAYIAKQRQISFVKSHFSRQLEERLGLIEVQAPILSRVGDGTQDNLSGAEKAVQVKVKALPDAQFEVVHSLAKWKRQTLGQHDFSAGEGLYTHMKALRPDEDRLSPLHSVYVDQWDWERVMGDGERQFSTLKSTVEAIWAGIKATEAAVSEEFGLAPFLPDQIHFVHSQELLSRYPDLDAKGRERAIAKDLGAVFLVGIGGKLSDGHRHDVRAPDYDDWUAELRRAAVAKQATGNTEHISGSVGLRGGHVVPQVAKVLAVSHTALVNLRLTKD".replace("U", "S")


def kinds(variants):
    return [(v.kind, v.label) for v in variants]


def test_identical_protein_has_no_variants():
    assert protein_variants(REF, REF) == []


def test_substitution_insertion_deletion():
    rec = REF[:9] + "W" + REF[10:40] + "GG" + REF[40:80] + REF[83:]
    got = kinds(protein_variants(REF, rec))
    assert ("substitution", f"{REF[9]}10W") in got
    assert ("insertion", "40_41insGG") in got
    assert ("deletion", "81_83del") in got


def test_terminal_differences_are_not_deletions():
    got = kinds(protein_variants(REF, REF[20:-15]))
    assert [k for k, _ in got] == ["starts_late", "ends_early"]


def test_internal_stop_is_an_early_stop():
    rec = REF[:50] + "*" + REF[51:]
    assert ("stop_gained", f"{REF[50]}51*") in kinds(protein_variants(REF, rec))


def test_translate_keeps_internal_stops():
    assert translate("ATGGCTTAAGCTTAA") == "MA*A"


def _lf(**kw):
    base = dict(name="G", source_name=None, ref_start=1, ref_end=300, strand="+", query_start=1, query_end=297,
                sequence=None, coverage=1.0, status="invalid_boundaries", method="tblastn",
                has_start_codon=True, has_stop_codon=False)
    base.update(kw)
    return LiftedFeature(**base)


def test_frameshift_suspected_needs_a_far_stop():
    assert frameshift_suspected(_lf(first_stop_end=900))
    assert frameshift_suspected(_lf(first_stop_end=None))
    assert not frameshift_suspected(_lf(first_stop_end=306))
    assert not frameshift_suspected(_lf(status="ok", has_stop_codon=True, first_stop_end=900))


def test_frameshift_drops_the_garbled_tail():
    nt_ref = "ATG" + "GCTGAAAAACTG" * 20  # M (A E K L)x20
    ref = translate(nt_ref)
    shifted = nt_ref[:150] + "A" + nt_ref[150:]  # one inserted base near residue 51
    lf = _lf(ref_end=len(nt_ref) + 3, query_end=len(shifted) // 3 * 3, sequence=shifted[: len(shifted) // 3 * 3],
             first_stop_end=5000)
    out = gene_variants(lf, ref)
    assert out["variants"][-1]["kind"] == "frameshift"
    assert all(v["ref_pos"] < 52 for v in out["variants"][:-1])


def test_early_stop_at_the_end_is_named_as_such():
    nt_ref = "ATG" + "GCTGAAAAACTG" * 20 + "TAA"
    ref = translate(nt_ref)
    nt_rec = "ATG" + "GCTGAAAAACTG" * 15 + "TAA"
    lf = _lf(status="ok", has_stop_codon=True, query_end=len(nt_rec), sequence=nt_rec)
    kinds_ = [v["kind"] for v in gene_variants(lf, ref)["variants"]]
    assert kinds_ == ["stop_gained"]
