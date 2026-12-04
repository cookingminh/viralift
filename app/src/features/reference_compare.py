# How two references of one virus differ, gene by gene.
#
# Shown in Setup before a multi-reference run, because the differences decide
# what the run returns: each record is lifted from the reference closest to
# it, so a gene the references cut at different places comes back with
# different boundaries depending on which reference a record chose. JEV's
# AF315119 and NC_001437 are 98.9% identical in protein, yet split NS1/NS2A
# and NS4A/NS4B at different residues (415 vs 352 aa for NS1) and the RefSeq
# adds anchC, pr, M, 2K and NS1'.
#
# Genes are matched by canonical name (the shared alias vocabulary). Each pair
# of proteins is aligned locally with the annotation check's aligner
# (Smith-Waterman, BLOSUM62, BLAST gap costs), which needs no BLAST+ and takes
# a fraction of a second even for a 4,000 aa replicase. From the alignment:
#   identity   identical / aligned residue pairs, as for the annotation check;
#   start/end  how many more residues one protein has before / after the
#              aligned part than the other: a cleavage site or start codon
#              placed differently, not a sequence difference.
from dataclasses import dataclass, field, replace
from itertools import combinations
from statistics import median
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from app.src.lifting.annotation_check import _ALIGNER, reference_proteins

# A boundary differs when one protein extends this many residues further.
# Below it, divergent ends that simply do not align are not a boundary.
BOUNDARY_AA = 5
# Where one reference's gene runs further, the other reference's genes that
# hold that stretch instead are named when they overlap it by this many nt.
HOLDER_MIN_NT = 15
# Below this protein identity a gene counts as divergent between references.
DIVERGENT_IDENTITY = 0.9
# Two references this close in protein, with the same genes and boundaries,
# make the second one pointless: every record would lift alike.
REDUNDANT_IDENTITY = 0.99

KINDS = ("same", "divergent", "boundary", "only_a", "only_b", "no_protein")


@dataclass(frozen=True)
class GeneDiff:
    name: str
    a: Optional[Tuple[int, int, str]]   # start, end, strand on reference A (1-based)
    b: Optional[Tuple[int, int, str]]
    a_aa: Optional[int] = None
    b_aa: Optional[int] = None
    identity: Optional[float] = None    # 0-1
    aligned_aa: int = 0
    # Positive: B has that many more residues before (start_shift: B starts
    # earlier) / after (end_shift: B ends later) the aligned part than A;
    # negative: fewer. JEV NS1: end_shift -63 means B's NS1 stops 63 residues
    # (189 nt) before A's.
    start_shift: int = 0
    end_shift: int = 0
    kind: str = "same"
    # Boundary genes: B's genes that hold the stretch only A's gene covers, and
    # A's genes that hold the stretch only B's covers (JEV NS4A: A's runs on
    # where B has 2K and the start of NS4B, so b_holders = ("2K", "NS4B")).
    a_holders: Tuple[str, ...] = ()
    b_holders: Tuple[str, ...] = ()

    @property
    def length_delta_nt(self) -> Optional[int]:
        if self.a is None or self.b is None:
            return None
        return (self.b[1] - self.b[0]) - (self.a[1] - self.a[0])


@dataclass
class PairComparison:
    a: str
    b: str
    genes: List[GeneDiff] = field(default_factory=list)
    identity: Optional[float] = None    # over shared genes, weighted by aligned length
    offset: int = 0                     # median (start on B - start on A) over shared genes

    def _names(self, *kinds: str) -> List[str]:
        return [g.name for g in self.genes if g.kind in kinds]

    @property
    def shared(self) -> List[str]:
        return [g.name for g in self.genes if g.a is not None and g.b is not None]

    @property
    def only_a(self) -> List[str]:
        return self._names("only_a")

    @property
    def only_b(self) -> List[str]:
        return self._names("only_b")

    @property
    def boundary(self) -> List[str]:
        return self._names("boundary")

    @property
    def divergent(self) -> List[str]:
        return self._names("divergent")

    @property
    def redundant(self) -> bool:
        return (
            self.identity is not None and self.identity >= REDUNDANT_IDENTITY
            and not (self.only_a or self.only_b or self.boundary)
        )

    def gene(self, name: str) -> Optional[GeneDiff]:
        return next((g for g in self.genes if g.name == name), None)


def _span(feature: Dict) -> Tuple[int, int, str]:
    return int(feature["start"]), int(feature["end"]), feature.get("strand") or "+"


def _uncovered(span: Tuple[int, int], cover: Tuple[int, int]) -> List[Tuple[int, int]]:
    """The parts of `span` outside `cover` (closed intervals)."""
    parts = []
    if span[0] < cover[0]:
        parts.append((span[0], min(span[1], cover[0] - 1)))
    if span[1] > cover[1]:
        parts.append((max(span[0], cover[1] + 1), span[1]))
    return [part for part in parts if part[0] <= part[1]]


def _holders(stretches: List[Tuple[int, int]], features: Sequence[Dict], shift: int, name: str) -> Tuple[str, ...]:
    """Genes (other than `name`) overlapping any stretch by HOLDER_MIN_NT,
    in position order; `shift` moves the features onto the stretches' axis."""
    found = []
    for f in sorted(features, key=lambda f: int(f["start"])):
        if f["name"] == name or f["name"] in found:
            continue
        start, end = int(f["start"]) - shift, int(f["end"]) - shift
        overlap = sum(max(0, min(end, b) - max(start, a) + 1) for a, b in stretches)
        if overlap >= HOLDER_MIN_NT:
            found.append(f["name"])
    return tuple(found)


def compare_proteins(name: str, fa: Dict, fb: Dict, pa: Optional[str], pb: Optional[str]) -> GeneDiff:
    """One gene both references have."""
    a, b = _span(fa), _span(fb)
    if not pa or not pb:
        return GeneDiff(name, a, b, len(pa) if pa else None, len(pb) if pb else None, kind="no_protein")
    alignment = _ALIGNER.align(pa, pb)[0]
    a_from, a_to = int(alignment.coordinates[0][0]), int(alignment.coordinates[0][-1])
    b_from, b_to = int(alignment.coordinates[1][0]), int(alignment.coordinates[1][-1])
    counts = alignment.counts()
    pairs = counts.identities + counts.mismatches
    identity = counts.identities / pairs if pairs else 0.0
    start_shift = b_from - a_from
    end_shift = (len(pb) - b_to) - (len(pa) - a_to)
    if max(abs(start_shift), abs(end_shift)) >= BOUNDARY_AA:
        kind = "boundary"
    elif identity < DIVERGENT_IDENTITY:
        kind = "divergent"
    else:
        kind = "same"
    return GeneDiff(
        name, a, b, len(pa), len(pb), round(identity, 4), a_to - a_from, start_shift, end_shift, kind,
    )


def compare_pair(
    a_label: str,
    a_features: Sequence[Dict],
    a_proteins: Dict[str, str],
    b_label: str,
    b_features: Sequence[Dict],
    b_proteins: Dict[str, str],
) -> PairComparison:
    """Every gene of either reference, in A's order with B's own genes placed
    by their position shifted onto A."""
    by_a = {}
    for f in a_features:
        by_a.setdefault(f["name"], f)
    by_b = {}
    for f in b_features:
        by_b.setdefault(f["name"], f)
    shifts = [int(by_b[n]["start"]) - int(f["start"]) for n, f in by_a.items() if n in by_b]
    offset = int(round(median(shifts))) if shifts else 0

    genes: List[Tuple[float, GeneDiff]] = []
    for name, fa in by_a.items():
        fb = by_b.get(name)
        if fb is None:
            diff = GeneDiff(name, _span(fa), None, len(a_proteins.get(name) or "") or None, kind="only_a")
        else:
            diff = compare_proteins(name, fa, fb, a_proteins.get(name), b_proteins.get(name))
            if diff.kind == "boundary":
                # Both spans on A's axis: what each covers that the other does not.
                span_a = (int(fa["start"]), int(fa["end"]))
                span_b = (int(fb["start"]) - offset, int(fb["end"]) - offset)
                diff = replace(
                    diff,
                    b_holders=_holders(_uncovered(span_a, span_b), b_features, offset, name),
                    a_holders=_holders(_uncovered(span_b, span_a), a_features, 0, name),
                )
        genes.append((float(fa["start"]), diff))
    for name, fb in by_b.items():
        if name not in by_a:
            diff = GeneDiff(name, None, _span(fb), b_aa=len(b_proteins.get(name) or "") or None, kind="only_b")
            genes.append((float(fb["start"]) - offset + 0.5, diff))
    genes.sort(key=lambda item: item[0])

    aligned = [(g.aligned_aa, g.identity) for _, g in genes if g.identity is not None and g.aligned_aa]
    weight = sum(n for n, _ in aligned)
    identity = round(sum(n * i for n, i in aligned) / weight, 4) if weight else None
    return PairComparison(a_label, b_label, [g for _, g in genes], identity, offset)


def compare_references(
    references: Sequence[Tuple[str, Sequence[Dict], object]],
    translate: Callable[[Dict, object], Optional[str]],
) -> Dict[Tuple[str, str], PairComparison]:
    """Every pair (a before b in the given order) of (label, features, record)."""
    proteins = {
        label: reference_proteins(features, lambda feature, record=record: translate(feature, record))
        for label, features, record in references
    }
    out: Dict[Tuple[str, str], PairComparison] = {}
    for (la, fa, _), (lb, fb, _) in combinations(references, 2):
        out[(la, lb)] = compare_pair(la, fa, proteins[la], lb, fb, proteins[lb])
    return out


def describe(diff: GeneDiff, a: str = "A", b: str = "B") -> str:
    """What differs about one gene, in words (nucleotides, as in the coordinates)."""
    if diff.kind == "only_a":
        return f"only in {a}"
    if diff.kind == "only_b":
        return f"only in {b}"
    if diff.kind == "no_protein":
        return "could not be translated"
    parts = []
    if abs(diff.start_shift) >= BOUNDARY_AA:
        parts.append(f"{b} starts {abs(diff.start_shift) * 3:,} nt {'earlier' if diff.start_shift > 0 else 'later'}")
    if abs(diff.end_shift) >= BOUNDARY_AA:
        parts.append(f"{b} ends {abs(diff.end_shift) * 3:,} nt {'later' if diff.end_shift > 0 else 'earlier'}")
    if diff.b_holders:
        parts.append(f"{b} has that stretch in {', '.join(diff.b_holders)}")
    if diff.a_holders:
        parts.append(f"{a} has that stretch in {', '.join(diff.a_holders)}")
    if diff.identity is not None and diff.identity < DIVERGENT_IDENTITY:
        parts.append(f"{diff.identity:.0%} protein identity")
    return "; ".join(parts) if parts else "same gene"
