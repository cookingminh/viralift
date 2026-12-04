# Several references

A run can use 2-4 reference genomes of one virus instead of one. Each query
record is then processed with the reference closest to it, and a gene only one
reference has is still found. It is meant for query sets that span genotypes or
lineages one reference does not represent well.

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

The first reference is the **main** one (A). It wins ties, sets the gene order
and is used for a record nothing can be compared for. In the UI each reference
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

Fits within 0.0001 are a tie and go to the earlier reference. Each record's
`ReferenceChoice` keeps every reference's fit, the basis (`tblastn`,
`annotation`, `default`) and how many genes came from other references.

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

## Cost

Unannotated records are lifted against every reference: about N times the
tblastn time for N references (JEV, 30 records: 52 s with one reference, 100 s
with two). Annotated records are matched without BLAST; only the genes they are
missing are lifted. `match_reference` is cached, so a protein is aligned once
per reference.

## In the UI

- **Setup**: *One reference / Several references*. Pick saved references (the
  query's virus's are pre-selected) and/or upload them, choose the main one.
  The comparison card shows the references, the stacked map, the pair in
  numbers, what the differences mean for the run, and a gene-by-gene table
  (with three or more: protein identity between every two, and a pair picker).
- **Results**: *References used* (records per reference, median identity,
  boundary warning, records far from every reference — under 85% protein
  identity to the closest), the comparison again, a reference filter and a
  *closest call* sort on the map, *Why this reference* per record, genes from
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
  by fit (only genes the chosen reference lacks come from another).
- Review names' position check uses the main reference, plus the genes only
  another reference has.
