# Several references

A run can use 2-4 reference genomes of one virus instead of one. Each query
record is processed with the main reference, or with another one when that one
fits the record clearly better, and a gene only one reference has is still
found. It is meant for query sets that span genotypes or lineages one reference
does not represent well.

A one-reference run is unchanged: same code path (`run_pipeline`), same TSV,
byte for byte.

| Where | What |
|---|---|
| `app/src/features/multi_ref.py` | `Reference`, the fit scores, choosing a reference, adding genes from the others, the run summary |
| `app/src/pipeline.py` | `run_pipeline_multi` |
| `app/src/features/reference_compare.py` | how two references differ, gene by gene |
| `app/src/main.py` | `--extra-reference` (CLI) |
| `ui/multi_reference.py` | reference cards, comparison panel, "why this reference" |
| `ui/stages/upload.py`, `results.py` | Setup and Results |

## The references

The first reference is the **main** one (A). A record keeps it unless another
reference fits clearly better; it sets the gene order and is used for a record
nothing can be compared for. In the UI each reference
has a letter (A-D) and a colour; the letter is always printed, so the colour is
never the only cue.

All references must be one virus, at one feature level (all `mat_peptide`, or
all only `CDS`), named with one alias config. The main reference's alias config
names every reference; the UI and the CLI refuse a reference the registry
recognises as another virus. `reference_set_problems` lists what else stops a
set being used (the same record twice, more than four, mixed levels).

## Which reference a record uses

**Unannotated record** (the tblastn path): it is lifted against every
reference and keeps the one with the best fit:

```
fit = Σ over passing genes (protein aa × coverage × identity)
      ─────────────────────────────────────────────────────────
      Σ over expected genes (protein aa)
```

Expected genes are the reference's genes, minus those that lie outside a
partial record (`missing_genes_outside_record`), so a VP1-only sequence is not
penalised for the genes it cannot contain. Worked example: a reference with
gene A (300 aa) and B (100 aa); A passes at coverage 1.0 and 90% identity, B is
a no hit inside the record: fit = 300 × 1.0 × 0.90 / 400 = 0.675. Had B been
outside a partial record, fit = 300 × 0.90 / 300 = 0.90.

**Annotated record** (the direct path): its annotated proteins are aligned
(Smith-Waterman, the annotation check's aligner, no BLAST) to each reference's
protein of the same name. Coverage counts both ways, the smaller of the
reference's and the annotation's aligned share, so the reference whose gene
boundaries match the annotation's wins. A gene the reference lacks scores 0.
Proteins over 1,500 aa are left out when shorter genes are there (they would
dominate the weight and are slow to align). The record is then handled exactly
as `run_pipeline` would with that reference (lift missing genes, annotation
check).

**The margin.** A record uses the earliest reference, the main one first, whose
fit is within `SWITCH_MARGIN` (0.02, about 2% protein identity) of the best
fit. References a point apart lift a record alike, so switching between them
on that difference would only hand records the other reference's boundary
conventions at random. The validation measured exactly that on JEV (below):
with the strictly closest reference, 28 of 43 records moved to the RefSeq on
fit differences of 0.002-0.01 and the run got worse than the main reference
alone. `PipelineConfig.switch_margin = 0` gives the strictly closest reference
(ties within 0.0001 to the earlier one).

The other side of the margin: the main reference decides most records, so it
must be the one whose gene boundaries the output should follow. On the same JEV
records, with the RefSeq as main the run places 59.6% of the shared genes,
against 85.7% with AF315119 as main. The Setup screen pre-selects the virus's
default reference as the main one.

Each record's `ReferenceChoice` keeps every reference's fit, the basis
(`tblastn`, `annotation`, `default`), how many genes came from other references
and, in `kept_over`, a reference that fit better but not by the margin.

## Genes only another reference has

JEV's RefSeq (NC_001437) has anchC, pr, M, NS1' and 2K; AF315119 does not. A
record that chose AF315119 still gets them:

- unannotated: a gene the chosen reference lacks is taken from the best-fitting
  reference whose lift found it (passing status);
- annotated: names are resolved against every reference's genes (chosen one
  first), each row checked against its own reference; a gene only another
  reference has and the record does not annotate is lifted from that reference
  (with *Lift genes the annotation is missing* on) and kept only when found.

Every row carries `reference` = the label of the reference its reference
coordinates and protein come from. The TSV adds a `reference` column only in a
run with several references.

## Which reference each gene looks most like

One reference is chosen per record, but a record can look like two: in FMDV
the capsid decides the serotype while the non-structural proteins are alike
across serotypes, and PRRSV recombines around its structural genes.

`GeneAffinity` holds, per gene, the protein identity against every reference
that placed it. The gene is called closer to one reference only when it beats
the runner-up by both `MIN_LEAN_POINTS` (1.0) and `MIN_LEAN_RESIDUES` (3).
Both floors are needed: over the 3,159 genes of validation unit 11 the median
gene sits 0.0 points from its runner-up and ordinary variation reaches 1-2
points, while identity is a percentage, so on FMDV 2A (18 aa) a single residue
is 5.6 points. The gap is counted over the shorter length the references give
the gene, so a reference that draws it longer does not buy residues.

`ReferenceChoice.leaning` is {reference: its genes}, `elsewhere` the genes
pointing away from the reference the record used, and `is_split` says the
genes point at more than one reference. Example, FMDV AY687333.1 (Asia 1) run
against O + Asia 1 + A references: VP1 +21, VP3 +16 and VP2 +12 points to the
Asia 1 reference it used, Lpro +2 to the O one.

This layer only marks, and nothing downstream reads it: every gene keeps the
coordinates it already had, from the reference the record was processed
against. It costs no alignment, reusing the lifts (unannotated) and
`match_reference`'s cached alignments (annotated).

It is not a recombination test. Identity to two genomes is weak evidence on
its own; a real call needs a sliding window over an alignment of many genomes
with bootstrap support (RDP, SimPlot). Read it as a pointer to the genes worth
checking: a recombinant, a file that mixes two genomes, or a gene the
references simply differ on all look the same here.

## How two references differ

`compare_references` aligns each pair of same-named proteins and classifies
every gene:

| Kind | Meaning |
|---|---|
| `same` | same gene, same boundaries, ≥ 90% protein identity |
| `divergent` | same boundaries, < 90% identity |
| `boundary` | one protein runs ≥ 5 aa further at the start or end: a cleavage site or start codon placed differently |
| `only_a` / `only_b` | one reference does not have the gene |

For a boundary gene it also names the other reference's genes that hold the
stretch: AF315119's NS4A runs 423 nt on where NC_001437 has 2K and the start of
NS4B. Two references at ≥ 99% identity with the same genes and boundaries are
flagged **redundant**: the second adds run time and rarely changes a result.

Why it is shown before the run: a gene lifted with tblastn takes the boundaries
of the record's own reference. With JEV's two references, a record closer to
AF315119 gets a 1,245 nt NS1, one closer to NC_001437 a 1,056 nt NS1. If the
output must be uniform, use references that agree on the boundaries, or one.

## Validation

`python -m validation.valkit.runner multi_reference` lifts every record of four
annotated query sets against every reference, with the annotation stripped and
kept as the truth, and scores the same lifts as each single reference, as the
shipped run, as the strictly closest reference and as the best reference per
record (`validation/units/11_multi_reference/README.md`, METHODOLOGY.md §10).
Run `20261204T084758Z_f01828f`, % of annotated genes placed correctly, genes
every reference has:

| Query | Main alone | Several (shipped) | Strictly closest | Best per record |
|---|---|---|---|---|
| JEV, 43 (AF315119 + NC_001437) | 85.68 | 85.68 | 72.77 | 92.25 |
| FMDV, 97 (O + Asia 1 + A) | 99.83 | 99.83 | 99.83 | 99.83 |
| PEDV, 96 (two PEDV, 95-100% identical) | 99.80 | 99.80 | 99.80 | 99.80 |
| PRRSV, 100 (VR-2332 + a VR-2332-like genome) | 99.75 | 99.75 | 99.75 | 99.75 |

- The shipped run places exactly the genes the main reference places, record
  for record, on all four; the strictly closest reference loses 13 points on
  JEV, which is why the margin exists.
- FMDV: every Asia 1 and serotype A record went to its serotype's reference;
  identity to the reference used rose to 97-99%, accuracy was already 99.83%.
- Genes only another reference has are added to every record (JEV anchC, pr,
  M, NS1', 2K; PRRSV ORF5a), right where a record annotates them, and otherwise
  more than the record's annotation names.
- JEV's per-record ceiling (92.25%) is out of reach of any sequence-based
  choice: it is the annotation convention. The annotated path, which compares
  the record's own proteins, picks the best reference for 41 of 43 records.

## Cost

Unannotated records are lifted against every reference: about N times the
tblastn time for N references (JEV, 30 records: 52 s with one reference, 100 s
with two). Annotated records are matched without BLAST; only the genes they are
missing are lifted. `match_reference` is cached, so a protein is aligned once
per reference.

## In the UI

- **Setup**: one list of references, no mode switch. Add references by dropping
  files (a file with a few records gives one reference per record) or from
  *Saved references*; the query's virus's default is pre-selected. A second
  reference turns the run into a multi-reference run; *Make main* picks the
  main one.
  The comparison card shows the references, the stacked map, the pair in
  numbers, what the differences mean for the run (including, for two references
  closer than the switch margin, that unannotated records will almost all keep
  the main one), and a gene-by-gene table (with three or more: protein identity
  between every two, and a pair picker).
- **Results**: *References used* (records per reference, median identity,
  boundary warning, how many records kept the main reference over a slightly
  closer one, records far from every reference — under 85% protein identity to
  the closest), the comparison again, a reference filter and a *closest call*
  sort on the map, *Why this reference* per record (with the reason when the
  main one was kept), genes from
  another reference marked with its letter, `reference` in the TSV and as a
  FASTA name field.

## From the CLI

```bash
venv/bin/python -m app.src.main \
  --reference app/data/JEV/JEV_ref_AF315119.gb \
  --extra-reference app/data/JEV/JEV_ref_NC_001437_refseq.gb \
  --query app/data/JEV/JEV_annotated.gb \
  --output output/jev_two_refs --check-annotations --lift-missing
```

`extracted_cds.tsv` gains the `reference` column; `reference_report.txt` lists
the references, how each pair differs, records per reference and the records
far from all of them.

## Limits

- At most four references; one virus, one feature level, one alias config.
- A record uses one reference for its boundaries; genes are not mixed per gene
  by fit (only genes the chosen reference lacks come from another). Scored on
  validation unit 11, choosing per gene was worse on JEV (83.53% against
  85.88%, and 76.00% with no margin) and changed nothing on FMD, PED and PRRS,
  because two references that cut a gene differently would hand neighbouring
  genes conflicting boundaries, and tblastn already places a gene correctly
  from a more distant reference. Re-run it over a run folder with
  `validation/units/11_multi_reference/per_gene_choice.py`. Which reference
  each gene looks most like is still reported, as marking.
- Review names' position check uses the main reference, plus the genes only
  another reference has.
