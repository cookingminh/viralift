"""Protein differences between a record's gene and the reference gene.

The lifter already knows, for every gene, the reference protein and where the
gene sits on the record. Aligning the two proteins end to end gives what the
record carries relative to the reference: amino-acid substitutions, in-frame
insertions and deletions, a gene that starts late or ends early, an early stop
codon, and (from the boundary checks) a frameshift.

Everything is relative to the chosen reference, and a difference can be a real
mutation or a sequencing error: the module reports, it does not judge.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Dict, List, Optional, Tuple

from Bio import Align
from Bio.Align import substitution_matrices
from Bio.Seq import Seq

from app.src.lifting.base import LiftedFeature

_MATRIX = substitution_matrices.load("BLOSUM62")
_ALPHABET = set(_MATRIX.alphabet)
# BLAST's protein gap costs; end gaps are free, so a gene that is partial on
# the record shows as a terminal difference, not as a deletion.
_ALIGNER = Align.PairwiseAligner(
    mode="global", substitution_matrix=_MATRIX, open_gap_score=-11, extend_gap_score=-1,
)
_ALIGNER.end_gap_score = 0

# A stop this far past the reference-implied end means the frame has shifted.
FRAMESHIFT_PAST_NT = 30
# The trailing stretch a frameshift garbles ends where this many identical
# residues in a row show the frame is the reference's again.
_IN_FRAME_RUN = 5

KINDS = ("substitution", "insertion", "deletion", "stop_gained", "frameshift",
         "starts_late", "ends_early", "starts_early", "ends_late")


@dataclass(frozen=True)
class Variant:
    kind: str           # one of KINDS
    ref_pos: int        # first reference residue concerned, 1-based (insertion: the one before)
    ref: str            # reference residues ("" for an insertion)
    alt: str            # record residues ("" for a deletion)
    rec_pos: Optional[int] = None   # first record residue concerned, 1-based
    note: str = ""

    @property
    def label(self) -> str:
        """Short HGVS-like name: D614G, 55_59del, 120_121insGT, Q300*, fs."""
        if self.kind == "substitution":
            return f"{self.ref}{self.ref_pos}{self.alt}"
        if self.kind == "stop_gained":
            return f"{self.ref}{self.ref_pos}*"
        if self.kind == "deletion":
            end = self.ref_pos + len(self.ref) - 1
            return f"{self.ref_pos}del" if end == self.ref_pos else f"{self.ref_pos}_{end}del"
        if self.kind == "insertion":
            return f"{self.ref_pos}_{self.ref_pos + 1}ins{self.alt}"
        if self.kind == "frameshift":
            return f"{self.ref}{self.ref_pos}fs" if self.ref else "fs"
        return self.kind.replace("_", " ")

    def to_dict(self) -> Dict:
        return {**asdict(self), "label": self.label}


def translate(sequence: Optional[str]) -> Optional[str]:
    """The gene's protein, in frame 0; internal stops kept as '*'."""
    if not sequence:
        return None
    codons = sequence[: len(sequence) - len(sequence) % 3]
    if not codons:
        return None
    try:
        protein = str(Seq(codons).translate(table=1))
    except Exception:
        return None
    if protein.endswith("*"):
        protein = protein[:-1]
    return "".join(aa if aa in _ALPHABET else "X" for aa in protein)


def ends_with_stop(sequence: Optional[str]) -> bool:
    return bool(sequence) and len(sequence) % 3 == 0 and sequence[-3:].upper() in ("TAA", "TAG", "TGA")


def frameshift_suspected(lf: LiftedFeature) -> bool:
    """A gene that starts well but has no stop at its end, and whose frame
    runs well past the reference-implied end (or off the record)."""
    if lf.status != "invalid_boundaries" or not lf.has_start_codon or lf.has_stop_codon is not False:
        return False
    if lf.query_start is None or lf.query_end is None or lf.ref_start is None or lf.ref_end is None:
        return False
    if lf.first_stop_end is None:
        return True
    expected = lf.ref_end - lf.ref_start + 1
    if lf.strand == "-":
        past = (lf.query_end - expected + 1) - lf.first_stop_end
    else:
        past = lf.first_stop_end - (lf.query_start + expected - 1)
    return past >= FRAMESHIFT_PAST_NT


def protein_variants(ref_protein: str, rec_protein: str) -> List[Variant]:
    """Differences between two proteins, in reference order."""
    if not ref_protein or not rec_protein:
        return []
    if ref_protein == rec_protein:
        return []
    alignment = _ALIGNER.align(ref_protein, rec_protein)[0]
    coords = alignment.coordinates
    out: List[Variant] = []
    n_ref, n_rec = len(ref_protein), len(rec_protein)
    for k in range(coords.shape[1] - 1):
        r0, q0 = int(coords[0, k]), int(coords[1, k])
        r1, q1 = int(coords[0, k + 1]), int(coords[1, k + 1])
        if r1 > r0 and q1 > q0:  # aligned block
            for i in range(r1 - r0):
                a, b = ref_protein[r0 + i], rec_protein[q0 + i]
                if a != b:
                    kind = "stop_gained" if b == "*" else "substitution"
                    out.append(Variant(kind, r0 + i + 1, a, b, q0 + i + 1))
        elif r1 > r0:  # reference residues with no counterpart
            seg = ref_protein[r0:r1]
            if q0 == 0:
                out.append(Variant("starts_late", 1, seg, "", None, f"{len(seg)} aa missing at the start"))
            elif q0 == n_rec:
                out.append(Variant("ends_early", r0 + 1, seg, "", None, f"{len(seg)} aa missing at the end"))
            else:
                out.append(Variant("deletion", r0 + 1, seg, "", q0))
        elif q1 > q0:  # record residues with no counterpart
            seg = rec_protein[q0:q1]
            if r0 == 0:
                out.append(Variant("starts_early", 1, "", seg, 1, f"{len(seg)} aa before the reference start"))
            elif r0 == n_ref:
                out.append(Variant("ends_late", n_ref, "", seg, q0 + 1, f"{len(seg)} aa past the reference end"))
            else:
                out.append(Variant("insertion", r0, "", seg, q0 + 1))
    return out


def _frameshift_start(variants: List[Variant], ref_protein: str, rec_protein: str) -> Tuple[int, int]:
    """Index in `variants` where the garbled tail of a frameshift begins: the
    differences after the last run of identical residues in frame, and the
    last reference residue of that run."""
    alignment = _ALIGNER.align(ref_protein, rec_protein)[0]
    coords = alignment.coordinates
    last_good = 0
    for k in range(coords.shape[1] - 1):
        r0, q0, r1, q1 = (int(x) for x in (coords[0, k], coords[1, k], coords[0, k + 1], coords[1, k + 1]))
        if r1 > r0 and q1 > q0:
            run = 0
            for i in range(r1 - r0):
                run = run + 1 if ref_protein[r0 + i] == rec_protein[q0 + i] else 0
                if run >= _IN_FRAME_RUN:
                    last_good = r0 + i + 1
    return next((i for i, v in enumerate(variants) if v.ref_pos > last_good), len(variants)), last_good


def gene_variants(lf: LiftedFeature, ref_protein: Optional[str]) -> Dict:
    """Variants of one lifted gene against its reference protein.

    Returns {variants: [...], summary: {kind: n}, ref_aa, rec_aa}; an empty
    list with a reason when there is nothing to compare."""
    rec_protein = translate(lf.sequence)
    if not ref_protein or not rec_protein:
        return {"variants": [], "summary": {}, "ref_aa": len(ref_protein or ""), "rec_aa": len(rec_protein or ""),
                "reason": "No sequence to compare." if not rec_protein else "No reference protein."}
    variants = protein_variants(ref_protein, rec_protein)
    if ends_with_stop(lf.sequence):
        # The gene ends at a stop codon before the reference gene does: an early
        # stop, not a record that simply runs out.
        variants = [
            Variant("stop_gained", v.ref_pos, v.ref[:1], "*", None,
                    f"protein {len(v.ref)} aa shorter")
            if v.kind == "ends_early" else v
            for v in variants
        ]
    if frameshift_suspected(lf):
        cut, last_good = _frameshift_start(variants, ref_protein, rec_protein)
        # what follows the shift is read in the wrong frame: not variants
        variants = [v for v in variants[:cut] if v.kind != "ends_late"]
        pos = min(last_good + 1, len(ref_protein))
        where = f"next stop at nt {lf.first_stop_end:,}" if lf.first_stop_end else "no stop before the record ends"
        variants.append(Variant("frameshift", pos, ref_protein[pos - 1], "", None,
                                f"no stop at the reference end; {where}"))
    summary: Dict[str, int] = {}
    for v in variants:
        summary[v.kind] = summary.get(v.kind, 0) + 1
    return {"variants": [v.to_dict() for v in variants], "summary": summary,
            "ref_aa": len(ref_protein), "rec_aa": len(rec_protein), "reason": None}
