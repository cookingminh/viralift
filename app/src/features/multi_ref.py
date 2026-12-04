# Several reference genomes of one virus in one run.
#
# One reference cannot be close to every record: FMDV serotypes share about
# 60-70% of VP1, PRRSV-1 and PRRSV-2 are two species, and a JEV record of
# genotype I lifts better from a genotype I genome than from SA14-14-2. With
# several references each record is processed against the one closest to it,
# and every reference shares the run's one alias vocabulary, so gene names stay
# the same whichever reference a record used. Coordinates are always the
# record's own, so mixing references never shifts them.
#
# How the closest reference is chosen (`ReferenceFit.fit`, 0-1):
#   - a record without usable annotation is lifted with tblastn against every
#     reference; the fit is the share of the reference protein expected inside
#     the record that was recovered, weighted by identity:
#         sum(passing genes: aa x coverage x identity) / sum(genes inside: aa)
#     Genes that lie outside a partial record (gene_presence.py) are left out
#     of both sums, so a VP1-only record is judged on VP1 alone.
#   - an annotated record keeps its own coordinates; its annotated genes are
#     translated and aligned to each reference's protein of the same name
#     (annotation_check.match_reference), with the same formula. A reference
#     that lacks one of the record's genes scores zero on it, and one that
#     cuts a gene elsewhere than the annotation does scores less on it, so the
#     annotation check then compares like with like.
# Unlike counting passing genes, this does not favour a reference that simply
# has more genes (a RefSeq that also annotates nested anchC and pr), and a
# reference that loses a gene pays for it.
#
# A record keeps the main reference unless another fits it clearly better
# (SWITCH_MARGIN): the earliest reference whose fit is within the margin of
# the best is used. References a point or two apart lift a record alike, and
# switching between them on that noise would only hand records the other
# reference's boundary conventions at random. Measured on JEV (AF315119 +
# NC_001437, 98.9% identical, five boundaries drawn differently): choosing the
# strictly closest put 28 of 43 records on the RefSeq on fit differences of
# 0.002-0.01 and placed 72.8% of the genes the records annotate correctly;
# the main reference alone places 85.7% (validation/units/11_multi_reference).
#
# Genes the chosen reference does not have but another reference does are
# added from that reference when the record carries them: annotated genes are
# always kept, lifted genes only when found. Every row carries the label of the
# reference its reference coordinates come from (LiftedFeature.reference).
from dataclasses import dataclass, field, replace
from pathlib import Path
from statistics import median
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from Bio.SeqRecord import SeqRecord

from app.src.features.ref_loader import prepare_reference_features
from app.src.lifting.annotation_check import match_reference
from app.src.lifting.base import LiftedFeature, PASS_STATUSES
from app.src.lifting.gene_presence import missing_genes_outside_record


# More references cost one more tblastn lift per unannotated record each, and
# four is as many as stay easy to tell apart on the map (A-D).
MAX_REFERENCES = 4
LETTERS = "ABCD"
# Annotated records: proteins longer than this (replicase ORF1a/ORF1ab) are
# left out of the choice when the record has shorter genes, which carry the
# same signal at a fraction of the alignment time.
LONG_PROTEIN_AA = 1500
# Fits closer than this count as a tie (the earlier reference wins).
FIT_TIE = 1e-4
# Another reference is used only when it fits a record by more than this
# better than an earlier one (fit points, 0-1; about one point per 1% protein
# identity). See the header and validation/units/11_multi_reference.
SWITCH_MARGIN = 0.02
# A record whose closest reference is below this protein identity (%) is far
# from every reference: a closer reference would likely lift it better.
FAR_IDENTITY_PCT = 85.0
# A gene counts as looking like one reference rather than the others only when
# it beats the runner-up by both margins. Measured over the 3,159 genes of
# validation unit 11: the median gene sits 0.0 points from its runner-up and
# ordinary variation reaches 1-2 points, so a point alone says little; and
# identity is a percentage, so on FMDV 2A (18 aa) one residue is 5.6 points,
# which is why the residue floor is there as well.
MIN_LEAN_POINTS = 1.0
MIN_LEAN_RESIDUES = 3


@dataclass
class Reference:
    """A reference genome prepared for a run."""
    label: str                      # accession (record id), unique in a run
    record: SeqRecord
    features: List[Dict]            # alias-normalised, in the reference's order
    feature_type: str               # "CDS" | "mat_peptide"
    alias_config_path: Optional[Path] = None
    alias_lookup: Dict[str, str] = field(default_factory=dict)
    virus_name: Optional[str] = None

    @property
    def length(self) -> int:
        return len(self.record.seq)


def letter(index: int) -> str:
    """A, B, C, D: the short name a reference goes by in the UI."""
    return LETTERS[index] if 0 <= index < len(LETTERS) else str(index + 1)


def load_reference(
    record: SeqRecord,
    alias_config_arg: Optional[str],
    alias_registry_arg: str,
) -> Reference:
    features, feature_type, alias_path, virus, lookup = prepare_reference_features(
        ref_record=record, alias_config_arg=alias_config_arg, alias_registry_arg=alias_registry_arg,
    )
    return Reference(
        label=record.id or record.name or "reference",
        record=record,
        features=features,
        feature_type=feature_type,
        alias_config_path=alias_path,
        alias_lookup=lookup,
        virus_name=virus,
    )


def load_references(
    records: Sequence[SeqRecord],
    alias_config_arg: Optional[str],
    alias_registry_arg: str,
) -> List[Reference]:
    """The references of one run, the first being the main one.

    One vocabulary for every reference: the main one's alias config, unless
    `alias_config_arg` names one. A reference the registry recognises as
    another virus than the main one is refused (ValueError).
    """
    primary = load_reference(records[0], alias_config_arg, alias_registry_arg)
    config = alias_config_arg or (str(primary.alias_config_path) if primary.alias_config_path else None)
    references = [primary]
    for record in records[1:]:
        detected = load_reference(record, None, alias_registry_arg)
        if not alias_config_arg and detected.virus_name and primary.virus_name and detected.virus_name != primary.virus_name:
            raise ValueError(
                f"Extra reference {detected.label} is {detected.virus_name}, but the main reference "
                f"{primary.label} is {primary.virus_name}: all references must be the same virus."
            )
        references.append(detected if detected.alias_config_path == primary.alias_config_path
                          else load_reference(record, config, alias_registry_arg))
    return references


def reference_set_problems(refs: Sequence[Reference]) -> List[str]:
    """Why these references cannot be used together (empty when they can).

    - each reference must be a different record: rows and choices are keyed by
      its label, so the same accession twice would overwrite itself;
    - one feature level: a CDS reference and a mat_peptide reference would
      give different kinds of genes to different records;
    - one alias config: the shared vocabulary is what keeps names consistent.
    """
    problems = []
    labels = [ref.label for ref in refs]
    duplicates = sorted({label for label in labels if labels.count(label) > 1})
    if duplicates:
        problems.append("duplicate:" + ", ".join(duplicates))
    if len(refs) > MAX_REFERENCES:
        problems.append(f"too_many:{len(refs)}")
    levels = sorted({ref.feature_type for ref in refs})
    if len(levels) > 1:
        problems.append("levels:" + "; ".join(
            f"{level}: {', '.join(r.label for r in refs if r.feature_type == level)}" for level in levels
        ))
    configs = {str(ref.alias_config_path) if ref.alias_config_path else "" for ref in refs}
    if len(configs) > 1:
        problems.append("configs:" + "; ".join(
            f"{ref.label}: {Path(ref.alias_config_path).name if ref.alias_config_path else 'none'}" for ref in refs
        ))
    return problems


def validate_reference_set(refs: Sequence[Reference]) -> None:
    if not refs:
        raise ValueError("A multi-reference run needs at least one reference.")
    problems = reference_set_problems(refs)
    if problems:
        raise ValueError("These references cannot be used together: " + " | ".join(problems))


# ── genes across references ─────────────────────────────────────────────

def ordered(refs: Sequence[Reference], first: Optional[str] = None) -> List[Reference]:
    """The references with `first` moved to the front, the rest in run order."""
    head = [ref for ref in refs if ref.label == first]
    return head + [ref for ref in refs if ref.label != first]


def gene_owners(refs: Sequence[Reference], first: Optional[str] = None) -> Dict[str, str]:
    """{gene name: label of the reference it is taken from}: `first` for its
    own genes, else the earliest reference that has the gene."""
    owners: Dict[str, str] = {}
    for ref in ordered(refs, first):
        for feature in ref.features:
            owners.setdefault(feature.get("name"), ref.label)
    return owners


def merged_features(refs: Sequence[Reference], first: Optional[str] = None) -> List[Dict]:
    """One feature per gene name over all references (see gene_owners)."""
    seen = set()
    merged: List[Dict] = []
    for ref in ordered(refs, first):
        for feature in ref.features:
            name = feature.get("name")
            if name in seen:
                continue
            seen.add(name)
            merged.append(feature)
    return merged


def gene_order(refs: Sequence[Reference]) -> List[str]:
    """Every gene name of the run in genome order: the first reference's genes
    by position, then each gene only a later reference has, placed among them
    by where it sits on its own reference shifted onto the first one."""
    primary = refs[0]
    positions: Dict[str, float] = {}
    for feature in primary.features:
        positions.setdefault(feature["name"], float(feature["start"]))
    for ref in refs[1:]:
        offset = coordinate_offset(primary, ref)
        for feature in ref.features:
            positions.setdefault(feature["name"], float(feature["start"]) - offset + 0.5)
    return sorted(positions, key=lambda name: positions[name])


def coordinate_offset(a: Reference, b: Reference) -> int:
    """Median of (start on b - start on a) over the genes both have: how far
    b's coordinates sit from a's for the same gene."""
    starts_a = {f["name"]: int(f["start"]) for f in a.features}
    shifts = [int(f["start"]) - starts_a[f["name"]] for f in b.features if f["name"] in starts_a]
    return int(round(median(shifts))) if shifts else 0


def tag(rows: Sequence[LiftedFeature], label: str) -> List[LiftedFeature]:
    """The rows marked as coming from reference `label`."""
    return [replace(row, reference=label) for row in rows]


# ── how close a record is to each reference ─────────────────────────────

@dataclass(frozen=True)
class ReferenceFit:
    label: str
    fit: float                      # 0-1, see the module header
    passed: int                     # genes recovered (lift) or matching (annotation)
    expected: int                   # genes the fit was computed over
    identity: Optional[float]       # % protein identity, weighted by gene length
    basis: str                      # "tblastn" | "annotation"


@dataclass
class ReferenceChoice:
    """Which reference a record was processed against, and why."""
    record_id: str
    chosen: Optional[str]
    fits: List[ReferenceFit] = field(default_factory=list)   # run order
    basis: str = "tblastn"
    added: int = 0                  # genes taken from the other references
    # Marking only (see "which reference each gene looks most like"): never
    # read when placing a gene.
    affinities: List["GeneAffinity"] = field(default_factory=list)

    def fit_of(self, label: Optional[str]) -> Optional[ReferenceFit]:
        return next((fit for fit in self.fits if fit.label == label), None)

    @property
    def leaning(self) -> Dict[str, List[str]]:
        """{reference label: the genes that look most like it}."""
        return leaning_genes(self.affinities)

    @property
    def is_split(self) -> bool:
        """Genes of this record look most like different references: worth a
        look, not a finding (a mixed-up file, a recombinant, or a gene whose
        references simply differ there)."""
        return len(self.leaning) > 1

    @property
    def elsewhere(self) -> List["GeneAffinity"]:
        """The genes that look most like a reference the record did not use,
        the clearest first."""
        other = [a for a in self.affinities if a.leans and a.closest != self.chosen]
        return sorted(other, key=lambda a: -a.gap)

    @property
    def runner_up(self) -> Optional[ReferenceFit]:
        others = [fit for fit in self.fits if fit.label != self.chosen]
        return max(others, key=lambda fit: fit.fit) if others else None

    @property
    def margin(self) -> Optional[float]:
        """How much closer the chosen reference is than the next best (fit
        points, 0-1); negative when an earlier reference was kept although
        another fit slightly better (under SWITCH_MARGIN)."""
        chosen, other = self.fit_of(self.chosen), self.runner_up
        return None if chosen is None or other is None else chosen.fit - other.fit

    @property
    def kept_over(self) -> Optional[ReferenceFit]:
        """The reference that fit better than the chosen one but not by
        enough to switch to it (None when the chosen one fit best)."""
        chosen, other = self.fit_of(self.chosen), self.runner_up
        return other if chosen is not None and other is not None and other.fit > chosen.fit + FIT_TIE else None


def _protein_aa(feature: Dict) -> int:
    return max(1, (int(feature["end"]) - int(feature["start"]) + 1) // 3)


def lift_fit(
    label: str,
    rows: Sequence[LiftedFeature],
    ref_features: Sequence[Dict],
    record_length: int,
) -> ReferenceFit:
    """How well a tblastn lift against one reference went (see the header).

    Worked example: a reference with A (300 aa) and B (100 aa). A passes with
    coverage 1.0 and identity 90%, B is no_hit inside the record:
    fit = 300 x 1.0 x 0.90 / (300 + 100) = 0.675. Had B been outside a partial
    record, fit = 300 x 0.90 / 300 = 0.90.
    """
    aa = {f["name"]: _protein_aa(f) for f in ref_features}
    strands = {f["name"]: f.get("strand", "+") for f in ref_features}
    outside = set(missing_genes_outside_record(rows, record_length, strands))
    expected = [row for i, row in enumerate(rows) if i not in outside and row.name in aa]
    total = sum(aa[row.name] for row in expected)
    passing = [
        row for row in expected
        if row.status in PASS_STATUSES and row.query_start is not None and row.identity is not None
    ]
    score = sum(aa[r.name] * min(float(r.coverage or 0.0), 1.0) * float(r.identity) / 100 for r in passing)
    weight = sum(aa[r.name] for r in passing)
    return ReferenceFit(
        label=label,
        fit=score / total if total else 0.0,
        passed=len(passing),
        expected=len(expected),
        identity=round(sum(aa[r.name] * float(r.identity) for r in passing) / weight, 1) if weight else None,
        basis="tblastn",
    )


def annotated_genes(rows: Sequence[LiftedFeature]) -> List[LiftedFeature]:
    """The annotated genes an annotated record is matched to the references by:
    rows whose name resolved to a gene of the run, longest replicase proteins
    left out when shorter genes are there (LONG_PROTEIN_AA)."""
    named = [r for r in rows if r.method == "direct" and r.status == "ok" and r.sequence]
    short = [r for r in named if len(r.sequence) // 3 <= LONG_PROTEIN_AA]
    return short or named


def annotation_fit(
    label: str,
    genes: Sequence[LiftedFeature],
    proteins: Dict[str, str],
    min_coverage: float,
    min_identity: float,
) -> ReferenceFit:
    """How close an annotated record's genes are to one reference's proteins.

    Each gene weighs its reference protein's length, or its own translated
    length when the reference lacks the gene (and then scores zero). Coverage
    is the smaller of the reference's and the annotation's aligned share, so
    the reference whose gene boundaries match the annotation's comes first.
    """
    score = total = matched_weight = identity_sum = 0.0
    passed = 0
    for row in genes:
        target = proteins.get(row.name)
        if not target:
            total += max(1, len(row.sequence) // 3)
            continue
        weight = len(target)
        total += weight
        match = match_reference(row.sequence, target)
        if match is None:
            continue
        # Both ways: a reference that cuts the gene differently (JEV NS1, 415
        # vs 352 aa) matches an annotation of the other convention less well,
        # whichever of the two is longer.
        own = (match.query_aa - match.extra_aa) / match.query_aa if match.query_aa else 0.0
        coverage = min(match.coverage, own, 1.0)
        score += weight * coverage * match.identity
        matched_weight += weight
        identity_sum += weight * match.identity * 100
        if coverage >= min_coverage and match.identity >= min_identity:
            passed += 1
    return ReferenceFit(
        label=label,
        fit=score / total if total else 0.0,
        passed=passed,
        expected=len(genes),
        identity=round(identity_sum / matched_weight, 1) if matched_weight else None,
        basis="annotation",
    )


def choose(fits: Sequence[ReferenceFit], margin: float = SWITCH_MARGIN) -> Optional[str]:
    """The earliest reference (the main one first) whose fit is within
    `margin` of the best fit: another reference only when it is clearly
    closer. With margin 0, the closest reference, ties (FIT_TIE) to the
    earlier one."""
    if not fits:
        return None
    best = max(fit.fit for fit in fits)
    slack = max(margin, FIT_TIE)
    return next(fit.label for fit in fits if fit.fit >= best - slack)


def add_from_other_references(
    rows: List[LiftedFeature],
    per_reference: Dict[str, List[LiftedFeature]],
    fits: Sequence[ReferenceFit],
    chosen: str,
) -> Tuple[List[LiftedFeature], int]:
    """The chosen reference's rows plus the genes it lacks that another
    reference's lift found, from the closest such reference first.

    Only genes found (passing and placed) are added: a gene the record's own
    reference does not have is not something to review.
    """
    have = {row.name for row in rows}
    added: List[LiftedFeature] = []
    for fit in sorted((f for f in fits if f.label != chosen), key=lambda f: -f.fit):
        for row in per_reference.get(fit.label, []):
            if row.name in have or row.status not in PASS_STATUSES or row.query_start is None:
                continue
            have.add(row.name)
            added.append(row)
    return rows + added, len(added)


# ── which reference each gene looks most like ───────────────────────────
#
# The choice above is one reference per record. A record can still be a
# mixture: in FMDV the capsid decides the serotype while the non-structural
# proteins are alike across serotypes, and PRRSV recombines around its
# structural genes. Both show up here as genes of one record looking most
# like different references.
#
# This layer only marks. Every gene keeps the coordinates it already had,
# from the reference the record was processed against, whatever it says;
# nothing downstream reads it. It costs nothing to compute: the tblastn path
# reuses the lifts already run for the choice, and the annotated path reuses
# match_reference's cached alignments.
#
# It is not a recombination test. Identity to two reference genomes is weak
# evidence on its own; a real call needs a sliding window over an alignment
# of many genomes with bootstrap support (RDP, SimPlot). Read it as a pointer
# to the genes worth looking at.

@dataclass(frozen=True)
class GeneAffinity:
    """How identical one gene of a record is to each reference's protein."""
    name: str
    identities: Dict[str, float]    # reference label -> % identity, 0-100
    aa: int                         # protein length the gap is counted over

    @property
    def ranked(self) -> List[Tuple[str, float]]:
        """References, the most identical first; ties keep run order."""
        order = {label: i for i, label in enumerate(self.identities)}
        return sorted(self.identities.items(), key=lambda kv: (-kv[1], order[kv[0]]))

    @property
    def closest(self) -> Optional[str]:
        return self.ranked[0][0] if self.identities else None

    @property
    def gap(self) -> float:
        """Points of identity between the closest reference and the next."""
        ranked = self.ranked
        return ranked[0][1] - ranked[1][1] if len(ranked) > 1 else 0.0

    @property
    def residues(self) -> float:
        """The gap as amino acids of the gene's protein."""
        return self.gap / 100 * self.aa

    @property
    def leans(self) -> bool:
        """The gene looks like one reference rather than the others, by more
        than the noise of either measure (MIN_LEAN_POINTS/RESIDUES)."""
        return (
            len(self.identities) > 1
            and self.gap >= MIN_LEAN_POINTS
            and self.residues >= MIN_LEAN_RESIDUES
        )


def _affinity(name: str, identities: Dict[str, float], aa: int) -> Optional[GeneAffinity]:
    """One gene's affinity, or None when fewer than two references place it."""
    if len(identities) < 2 or aa <= 0:
        return None
    return GeneAffinity(name=name, identities=identities, aa=aa)


def lift_affinities(per_reference: Dict[str, Sequence[LiftedFeature]]) -> List[GeneAffinity]:
    """Per gene, how identical the record is to each reference, from the
    tblastn lifts already run to choose between them.

    A gene is compared only where at least two references placed it. The
    length the gap is counted over is the shortest the references give it,
    so references that draw a gene differently (JEV NS1, 415 vs 352 aa) are
    held to the stricter residue floor.
    """
    identities: Dict[str, Dict[str, float]] = {}
    lengths: Dict[str, List[int]] = {}
    for label, rows in per_reference.items():
        for row in rows:
            if row.status not in PASS_STATUSES or row.identity is None:
                continue
            if row.query_start is None or row.query_end is None:
                continue
            identities.setdefault(row.name, {})[label] = float(row.identity)
            lengths.setdefault(row.name, []).append((int(row.query_end) - int(row.query_start) + 1) // 3)
    found = (_affinity(name, per_label, min(lengths[name])) for name, per_label in identities.items())
    return [affinity for affinity in found if affinity is not None]


def annotation_affinities(
    genes: Sequence[LiftedFeature],
    proteins: Dict[str, Dict[str, str]],
) -> List[GeneAffinity]:
    """The same, for a record read from its own annotation: each annotated
    gene aligned to every reference's protein of that name.

    `proteins` is the run's {reference label: {gene: protein}}. The
    alignments are match_reference's, already computed and cached by
    annotation_fit, so this adds no alignment work.
    """
    affinities: List[GeneAffinity] = []
    for row in genes:
        if not row.sequence:
            continue
        identities: Dict[str, float] = {}
        aligned: List[int] = []
        for label, by_name in proteins.items():
            target = by_name.get(row.name)
            if not target:
                continue
            match = match_reference(row.sequence, target)
            if match is None:
                continue
            identities[label] = round(float(match.identity) * 100, 1)
            aligned.append(int(match.aligned_aa))
        affinity = _affinity(row.name, identities, min(aligned) if aligned else 0)
        if affinity is not None:
            affinities.append(affinity)
    return affinities


def leaning_genes(affinities: Sequence[GeneAffinity]) -> Dict[str, List[str]]:
    """{reference label: the genes that look most like it}, for the genes
    that lean clearly. Run order of the references, gene order within."""
    leaning: Dict[str, List[str]] = {}
    for affinity in affinities:
        if affinity.leans and affinity.closest is not None:
            leaning.setdefault(affinity.closest, []).append(affinity.name)
    return leaning


# ── run summary ─────────────────────────────────────────────────────────

@dataclass
class ReferenceUsage:
    label: str
    records: int = 0
    lifted: int = 0                 # chosen by tblastn fit
    annotated: int = 0              # chosen by annotation fit
    identities: List[float] = field(default_factory=list)

    @property
    def median_identity(self) -> Optional[float]:
        return round(float(median(self.identities)), 1) if self.identities else None


def summarize_choices(
    labels: Sequence[str],
    choices: Dict[str, ReferenceChoice],
    far_identity: float = FAR_IDENTITY_PCT,
) -> Tuple[Dict[str, ReferenceUsage], List[Tuple[str, float]]]:
    """Per reference: how many records chose it and how close they are; and the
    records whose closest reference is still far (record id, identity %)."""
    usage = {label: ReferenceUsage(label) for label in labels}
    far: List[Tuple[str, float]] = []
    for record_id, choice in choices.items():
        if choice.chosen not in usage:
            continue
        entry = usage[choice.chosen]
        entry.records += 1
        if choice.basis == "annotation":
            entry.annotated += 1
        else:
            entry.lifted += 1
        fit = choice.fit_of(choice.chosen)
        if fit is not None and fit.identity is not None:
            entry.identities.append(fit.identity)
            if fit.identity < far_identity:
                far.append((record_id, fit.identity))
    far.sort(key=lambda item: item[1])
    return usage, far


def fit_by_reference(fits: Sequence[ReferenceFit]) -> Dict[str, ReferenceFit]:
    return {fit.label: fit for fit in fits}


LiftFn = Callable[[Reference, SeqRecord], List[LiftedFeature]]
