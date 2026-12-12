# ViraLift — Validation Methodology (context)

How lifting accuracy is validated, and the exact conditions under which a prediction is
counted correct. This is the shared reference for every accuracy notebook and for the
tool-comparison notebooks.

---

## 0. Core principles

1. **Real tool functions only — no reimplementation.**
   Validation notebooks **import the shipped tool logic verbatim from `app.src`** (extraction,
   alias resolution, tblastn lifting, boundary rescue). The notebook never re-codes what the
   tool does; it only *calls* it. This guarantees the validation measures the real tool, not a
   look-alike. The **metric** functions (IoU, truth comparison, per-gene roll-up) live once in
   `validation/_shared/validation_utils.py` and are shared by all notebooks, so scoring is
   identical everywhere.

   Real tool functions used (imported from `app.src`):
   - `app.src.lifting.tblastn_lifter.lift_all_tblastn` — protein-guided tblastn lift + boundary rescue
   - `app.src.features.ref_loader.prepare_reference_features`, `annotation_strategy.get_strategy / select_feature_type`
   - `app.src.io.genbank_parser` — `load_genbank_records`, `parse_cds_features`, `parse_mat_peptides`
   - `app.src.alias.*` — `detect_alias_config_for_record`, `load_alias_lookup`, `apply_alias_to_features`
   - `app.src.pipeline.run_pipeline` / `PipelineConfig` (production defaults are reused, not re-set)

2. **Leakage-free.** No tool sees the truth. ViraLift lifts from the **reference proteins**;
   external tools (Liftoff/GATU) lift from the **reference annotation** onto the target
   **sequence with its own annotation stripped**. The record's own annotation is read **only**
   by the scorer.

3. **Generic.** No `if virus == X` and no hard-coded gene names anywhere in the lift or the
   metric. Everything (target gene set, codon-checkable set, etc.) is derived from the
   reference and the alias config at run time.

4. **Engine forced.** To measure *lifting* quality (not routing), the tblastn engine is forced
   on every record — including records that already carry annotation.

---

## 0.1 Why the method transfers to a virus it has not seen

Each virus added here is evaluated on whatever GenBank happens to hold, and for some that is
little: of the 730 near-complete JEV genomes on NCBI, only 44 (6%) carry a full mature-peptide
annotation, so 44 is not a sample drawn from a larger set — it is the whole evaluable
population. A number from so few records carries the weight of a claim about the virus only if
the claim is also argued from the method. The argument has three parts, each of which the run
output can check.

**(a) The engine holds no knowledge of any particular virus.** Principle 0.3 above is a design
rule, and it is testable: searching the lifting path (`app/src/lifting/`,
`app/src/features/`, `app/src/pipeline.py`) for virus names or gene names returns matches in
comments only. "Does it work on virus X" is therefore not a question about new code. It is the
question of whether X meets the method's preconditions:

| | Precondition | How it is checked for a new virus |
|---|---|---|
| P1 | One reference carries translatable features at a single level (CDS or mat_peptide) | `prepare_reference_features` returns a gene set |
| P2 | Genes are collinear between reference and query — no rearrangement | genome architecture; a species-level property |
| P3 | Protein conservation stays above tblastn's detection floor | the identity distribution in `per_prediction.tsv` |
| P4 | A name dictionary maps the query's spellings onto the reference's genes | the alias config leaves nothing unresolved |

**(b) Accuracy is governed by protein divergence, not by virus identity.** `summary.json`
carries `accuracy_by_identity` for every dataset, and across the validated viruses it is flat:
PRRSV 100% below 85% identity (n=35) and 96.9% at or above 95%; FMDV 100% below 85% (n=60) and
99.8% above; PEDV 99.8%. Nothing suggests a divergence term in the error. A new virus therefore
inherits the measured behaviour to the extent that its identity distribution lies inside the
range already covered, which `per_prediction.tsv` states directly — for JEV, a median of 98.5%
against a genotype III reference, with the most divergent pair that still lifts correctly at
43.7% (MW766362.1 prM, coverage 1.00).

**(c) A new virus's architecture is usually one already validated.** JEV is a single-ORF
polyprotein cut into mature peptides — the FMDV architecture, validated at 99.8%. Its two
awkward features each have a precedent: the 69 nt 2K peptide is shorter than FMDV's 2A (54 nt),
which `_fill_contiguous_gaps` already recovers, and the NS1′ ribosomal frameshift is the
situation of PRRSV ORF1b, which has no ATG start of its own.

Read together, the three parts turn a small evaluable set from a weakness into a confirmed
prediction: the preconditions are checked first, the architecture is matched to an already
validated one, and the run then reports what was predicted. Where it does not, the gap is
attributed rather than left standing — for JEV, to GenBank's own disagreement (§8.1).

One caution when quoting (b) for JEV specifically: its lowest identity bin holds only 9
pairs, so cite the FMDV and PRRSV sub-85% bins (n=60 and n=35, both 100%) alongside it. Note
too that the JEV reference is the genotype III vaccine strain SA14-14-2 while most circulating
JEV is genotype I, so that benchmark is already a cross-genotype test: the method does not
need a reference of the query's own genotype.

---

## 1. Truth

- Validate on records that **carry annotation**. That record's own GenBank annotation, after
  **name normalisation through the per-virus alias config**, is the **truth**.
- Coordinates are 1-based inclusive `[start, end]` (`parse_cds_features`: `start =
  location.start + 1`, `end = location.end`) — the same convention as GFF, so no conversion is
  needed when comparing to external tools.

---

## 2. The R ∩ truth restriction (evaluable set)

Accuracy is scored **only on genes whose name is in the reference gene set `R`** (i.e. the
reference actually carries that gene), intersected with the genes present in each record's
truth.

**Why:** a reference-based lifter — ViraLift, Liftoff, GATU, LiftOn — can only ever produce a
gene the reference carries. A truth gene whose name is **outside `R`** is unliftable *by
construction*, not a tool error, so it must not sit in the denominator. Concretely, these are
excluded:

- merge / granularity names: `ORF1ab` when the reference splits `ORF1a` / `ORF1b`; a single
  `3B` vs a split `3B1 / 3B2 / 3B3`;
- non-gene or catch-all labels from inconsistent lab submissions: `polyprotein`,
  `hypothetical protein`, `non-structural protein`, strain-specific ORFs such as `HNZK1`.

Implementation: `parse_truth_features(..., filter_nested=False, target_names=R,
keep_extra_names=[])`, with `R = {feature['name'] for feature in reference_features}`. This is
the same restriction the paper's accuracy harness applies via `parse_validation_truth_features`
→ `truth_target_names` → `should_use_target_truth_filter` (denominator = `R ∩ query-truth`).

**Important separation of concerns.** Name inconsistency (the "alias gap") is **not** folded
into the lifting metric. In lifting we *normalise names first* (via the alias config) and then
score **coordinates** on `R ∩ truth`. The **name-standardisation capability itself** is
validated in a **separate** harness (alias coverage / config reconstruction), never conflated
with lifting accuracy.

---

## 3. When is a gene "coordinate-correct"?

A gene is correct if its lifted coordinates satisfy:

> **IoU(pred, truth) ≥ 0.90**  **OR**  **both boundaries within ±6 bp** of truth

- **IoU** = overlap / union of `[start, end]` vs truth (1.0 = identical span).
- The **±6 bp** absolute tolerance rescues short features where IoU is over-sensitive (a
  1–2 codon annotation-convention difference leaves a long feature at IoU ≈ 0.99 but pushes a
  very short one below 0.90).
- **`exact`** (`start == truth_start and end == truth_end`) is a strict subset, tracked for
  reference.

---

## 4. Codon handling

The lifter computes `has_start_codon` / `has_stop_codon` / `in_frame` for CDS lifts. How these
are used depends on the harness:

- **ViraLift standalone accuracy:** hold a gene to the codon check **only if its reference CDS
  is itself codon-clean** (valid start + stop + frame), computed by
  `ref_codon_checkable_genes(bundle)`. Genes whose reference is partial / frameshift /
  overlapping — e.g. **PRRSV ORF1b** (`<7687..12072`, a −1 ribosomal frameshift with no
  independent ATG start) — are **exempt**: an "invalid codon" there is biology, not a tool
  error. Non-CDS reference types (mat_peptide) carry no codon check at all.
- **Cross-tool comparison:** the codon check is **disabled for both tools**
  (`codon_required_names=set()`), because external tools (Liftoff/GATU) do not report codon
  validity — holding only ViraLift to it would be unfair, and it would wrongly fail ORF1b even
  when coordinates are exact. The comparison is therefore **coordinate-only**.

---

## 5. Denominator

**Truth-anchored, per gene.** For each `(record, gene ∈ R ∩ truth)`, the gene is correct if the
tool produced a same-name prediction that is coordinate-correct. A gene the tool **fails to
lift at all counts as incorrect** — a tool is never rewarded for skipping hard genes.

`accuracy = correct / (reference genes present in truth)`.

---

## 6. Two harnesses (do not conflate their numbers)

| Harness | Purpose | Codon check | Denominator | Entry point |
|---|---|---|---|---|
| **ViraLift standalone accuracy** | headline lifting accuracy of ViraLift | per-gene exemption (`ref_codon_checkable_genes`) | `R ∩ truth`, per gene | `run_lifting_accuracy` → `run_tblastn_against_truth` → `summarize_per_gene` / `summarize_overall` |
| **Tool comparison** | fair head-to-head vs Liftoff / GATU | **off for both tools** | `R ∩ truth`, truth-anchored | `05_tool_comparison/liftoff_compare.ipynb`, `gatu_5case_validate.ipynb` |

Both harnesses use the **same lift** (`lift_all_tblastn`) and the same coordinate rule
(§3); they differ only in codon handling and reporting. The comparison number is therefore
*stricter* than, and must not be quoted as, the standalone headline.

---

## 7. What is NOT measured here

- **Name standardisation / alias reconciliation** → separate harness (alias coverage,
  config reconstruction). Lifting validation assumes names already normalised.
- **Routing** (annotated vs unannotated) → the engine is forced, so routing is out of scope
  here; recovery of unannotated records is covered by its own notebook.

---

## 8. Datasets

| Virus | Reference | Query set | Feature level | Reference genes `R` |
|---|---|---|---|---|
| PRRSV | `PRRS_ref_test.gb` (PQ623173.1) | `PRRS_100seq_anno.gb` (100) | CDS | ORF1a, ORF1b, ORF2a, ORF2b, ORF3, ORF4, ORF5, ORF6, ORF7 |
| FMDV | `FMD_ref_test.gb` (FJ175661.1) | `FMD_100seq_anno.gb` (100) | mat_peptide | Lpro, VP4, VP2, VP3, VP1, 2A, 2B, 2C, 3A, 3B, 3Cpro, 3Dpol |
| PEDV | `PED_ref_1.gb` (PZ105934.1) | `PED_100seqs.gb` (100) | CDS | ORF1a, ORF1b, S, ORF3, E, M, N |
| JEV | `JEV_ref_AF315119.gb` (SA14-14-2) | `JEV_100seqs.gb` (100) / `JEV_annotated.gb` (44) | mat_peptide | C, prM, E, NS1, NS2A, NS2B, NS3, NS4A, NS4B, NS5 |

`JEV_100seqs.gb` scores only 13 records (the other 87 carry just a `polyprotein` CDS or no
annotation at all), so `jev_annotated` — 44 genomes that carry all ten peptides, harvested from
the 730 near-complete JEV genomes on NCBI — is the larger evaluable set. `jev_refseq` lifts the
same query from `NC_001437.1` and exists only for the comparison in §8.1.

### 8.1 JEV — GenBank is split on two cleavage boundaries

JEV is the first dataset where **the truth records disagree with each other**, so the headline
number must be read per gene. Two boundaries are annotated two ways in GenBank:

| Boundary | Convention A (this reference, SA14-14-2) | Convention B (`NC_001437.1`) | Genomes A : B |
|---|---|---|---|
| NS1 / NS2A | NS1 1,245 nt, NS2A 492 nt | NS1 1,056 nt, NS2A 681 nt | 34 : 15 |
| NS4A / NS4B | NS4A 801 nt, NS4B 411 nt | NS4A 447 nt (2K folded in), NS4B 765 nt | 34 : 15 |

Convention B follows the cleavage sites: the 189 nt NS1 carries into is the NS1′ frameshift
region, and the 354 nt NS4A carries into belongs to NS4B. Convention A is nonetheless the
majority in GenBank, which is why it is the reference here.

A lift reproduces **its reference's** convention, so on `jev_annotated` the split shows up as a
clean separation, and 53 of the 66 coordinate misses sit at exactly ±189 bp (NS1/NS2A) or
±354 bp (NS4A/NS4B):

| Gene group | Genes | Accuracy |
|---|---|---|
| Boundary agreed in GenBank | C, prM, E, NS2B, NS3, NS5 | **98.1%** (256/261) |
| Boundary split in GenBank | NS1, NS2A, NS4A, NS4B | **65.1%** (114/175) |
| All ten | | 84.9% (370/436) |

Both groups are declared in `datasets.json` under `gene_groups` and scored into
`per_gene_group.tsv` (and `summary.json` -> `per_gene_group`), so the split is a configuration
line, not a hand calculation; any other virus can declare groups the same way, and genes no
group names are rolled up as `ungrouped` rather than dropped.

Quote the per-group table for JEV, not the single number: the 65.1% measures GenBank's
disagreement, not the lift. Of the five misses in the agreed group, one is a genuine lift
error (MW766364.1 NS2B, 66 bp short at the start); two are a rarer third convention, where a
record splits `anchC` from `C` and so calls C 315 nt rather than 381 (MN639770.1,
NC_001437.1); and two come from one mis-annotated record, L78128.1, whose structural names are
shifted by one position (its "membrane protein" sits on E's span and its "envelope protein" on
NS1's), so the lift is right and the record's own truth is wrong. The same records score 60.9% when lifted from `NC_001437.1`
(`jev_refseq`), which also annotates the nested `anchC`/`C` and `pr`/`M` peptides and so adds
predictions no record's truth contains.

---

## 9. Worked note — why one gene can show three different numbers

The **same** ViraLift lift of PRRSV can read as ~99.8% (standalone accuracy), ~95% (comparison,
`R ∩ truth`, codon-off), or ~73% (an earlier, flawed comparison run). The lift never changed —
only the scoring did:

- **codon check on every gene** (no exemption) → penalised ORF1b (no ATG) and any boundary-
  offset gene even with correct coordinates → collapses PRRSV;
- **denominator = predictions emitted** (not `R ∩ truth`) → counts a tool's not-in-truth extra
  predictions as failures, and lets a tool's *unlifted* genes vanish from its own denominator
  (this inflated Liftoff on FMDV, which silently drops ~1/4 of the mature peptides it cannot
  place);
- **including non-`R` truth names** (`polyprotein`, `ORF1ab`, `HNZK1`, `3B1/2/3`) → 0 % for
  both tools, dead weight that depresses absolutes equally.

The methodology above (codon exemption / codon-off, truth-anchored `R ∩ truth` denominator, real
imported lift) is what makes the numbers correct and comparable.

---

## 10. Several references (`units/11_multi_reference`)

A run with several references is scored with the rules above, on the same truth, plus:

- **One lift, several readings.** Each record is lifted with tblastn against every reference
  once (annotation stripped, kept as the truth), and those lifts are scored as each single
  reference, as the shipped several-reference run (`run_pipeline_multi`, main reference unless
  another fits clearly better), as the strictly closest reference, and as the best single
  reference per record (the ceiling for any per-record choice). Differences between them come
  from the choice alone, never from BLAST.
- **Two denominators.** *Shared*: (record, gene) pairs for genes every reference has, the
  like-for-like measure of boundaries and lift. *All*: pairs for genes any reference has; a
  configuration whose reference lacks the gene scores a miss, so what extra references add shows
  up here. Genes placed that the record does not annotate are counted apart
  (`extra_predictions`), never as errors.
- **Codon check per row.** Each row is held to the codon check of the reference it came from.
- **References are not queries.** A query record that is one of the references (same accession)
  is left out; it would be its own perfect match.
- **Choice quality.** Over the records where the references score differently ("decisive"),
  how often the chosen reference is among the best-scoring ones; the same for the annotated
  path, which chooses by annotation fit rather than by a lift.
