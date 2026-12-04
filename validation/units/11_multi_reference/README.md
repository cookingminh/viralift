# 11 — Several references

Questions:

1. **Does a run with several references place genes better than one reference?**
2. **Does it pick, for each record, the reference that serves it best?**

Run:

```bash
python -m validation.valkit.runner multi_reference            # every dataset with 2+ references
python -m validation.valkit.runner multi_reference --datasets jev_multi
```

The task is `valkit/multi_reference.py`; scoring rules are METHODOLOGY.md §10 on top of the
lifting-accuracy rules (§1-5). Per dataset the run folder holds `configurations.tsv` (the
headline), `per_gene.tsv`, `per_record.tsv` (fits, choices, per-record scores), `per_prediction.tsv`
(every scored row, with its configuration and reference) and `comparison.tsv` (how the references
differ, as the Setup screen shows it).

## How it is measured

Every scored record is lifted with tblastn against every reference once, with its annotation
stripped so it takes the production tblastn path; the annotation is the truth. The same lifts are
then read five ways:

| Configuration | What it is |
|---|---|
| `single <ref>` | every record from that one reference: what a one-reference run gives |
| `several` | `run_pipeline_multi` as shipped: the main reference unless another fits the record by more than `SWITCH_MARGIN` (0.02), plus genes only another reference has |
| `several, closest` | the same with no margin: the strictly closest reference |
| `best per record` | for each record, the single reference that scored best on it: the ceiling for any per-record choice |

*Shared* counts the (record, gene) pairs for genes every reference has; *all* counts the genes any
reference has, so a configuration whose reference lacks the gene scores a miss there. The
annotated path (`run_pipeline_multi` on the records as they are, choosing by annotation fit) is
scored only for its choice, since its coordinates are the annotation's own.

The single-reference column reproduces `lifting_accuracy`: on JEV, the 426 (record, gene) rows of
`single AF315119.1` have the same coordinates and verdicts as the `jev_annotated` rows of run
`20261121T030635Z_26669cb_jev-groups_lifting_accuracy` (that run also scored `NC_001437.1`, left
out here because it is one of the references).

## Datasets

| Dataset | References (A main) | Query | Why |
|---|---|---|---|
| `jev_multi` | AF315119.1 (SA14-14-2), NC_001437.1 (RefSeq) | `JEV_annotated.gb`, 44 → 43 | 98.9% identical, but cut C, NS1/NS2A and NS4A/2K/NS4B differently; the RefSeq also names anchC, pr, M, NS1', 2K |
| `fmd_multi` | FJ175661.1 (O), MF782478.1 (Asia 1), OK318508.1 (A) | `FMD_100seq_anno.gb`, 100 → 97 | the query mixes serotypes (51 O, 29 Asia 1, 10 A, 4 SAT 1, …); VP1 is 68-74% identical between the three references, 3Dpol 98-99%; the two extra references come from NCBI nuccore, are not in the query and carry 12 mature peptides each (the main one is in the query and left out) |
| `ped_multi` | PZ105934.1, PV974486.1 | `PED_100seqs.gb`, 100 → 96 | two PEDV genomes, 95-100% identical in protein; B starts ORF1b 195 nt earlier; both are in the query and left out |
| `prrs_multi` | PQ623173.1 (VR-2332), MT746146.1 | `PRRS_100seq_anno.gb`, 100 | VR-2332 and a VR-2332-like genome (97-99.7% identical in protein) that also names ORF5a: near-redundant references; neither is in the query |

## Result of run `20261204T084758Z_f01828f_cleanconfig_multi_reference`

Engine: host (Python 3.13.5, Biopython 1.86, tblastn 2.17.0), `PipelineConfig` defaults,
`SWITCH_MARGIN` 0.02. Alias configs: the committed ones, plus the JEV config and its registry entry,
which exist only in the working tree so far (fingerprints in the manifest; its `dirty_files` shows
`pp/config/virus_alias_registry.json`, the registry's name cut by a runner bug fixed after the run).
1,330 s in all.

Accuracy, % of (record, gene) truth pairs placed coordinate-correctly, *shared* / *all* genes
(one number where they are the same):

| Dataset | Records | Main alone | Other reference(s) alone | **Several** (shipped) | Several, closest | Best per record |
|---|---|---|---|---|---|---|
| `jev_multi` | 43 | 85.68 / 83.72 | 58.92 / 59.40 | **85.68 / 85.55** | 72.77 / 72.94 | 92.25 / 91.74 |
| `fmd_multi` | 97 | 99.83 | 99.83, 99.83 | **99.83** | 99.83 | 99.83 |
| `ped_multi` | 96 | 99.80 | 99.80 | **99.80** | 99.80 | 99.80 |
| `prrs_multi` | 100 | 99.75 | 99.75 | **99.75** | 99.75 | 99.75 |

### What it says

**1. With the margin, several references never placed fewer genes correctly than the main
reference alone.** On the shared genes the shipped run places exactly the genes the main reference
places, record for record, on all four datasets (FMDV included, where 39 records used another
reference).

**2. Without the margin they can do real harm, and JEV shows how.** AF315119 and NC_001437 are
98.9% identical, so the RefSeq fits a record better by at most 0.0099 (median 0.0054).
Choosing the strictly closest one sent 28 of 43 records to the RefSeq on that noise, and the RefSeq
draws C, NS1/NS2A and NS4A/NS4B its own way (METHODOLOGY.md §8.1): 72.77% instead of 85.68%, with
C falling from 41 to 14 of 42. With the margin every record stays on AF315119. The same rule kept
PEDV (fit differences ≤ 0.008) and PRRSV (≤ 0.003) from splitting their records 81 / 15 and
49 / 51 between two references that score identically on every one of them; on the annotated path
PRRSV split 70 / 30 on annotation-fit differences ≤ 0.008.

**3. Where a closer reference exists, the choice finds it.** FMDV: all 29 Asia 1 records went to
the Asia 1 reference and all 10 serotype A records to the A reference, on fit margins of 0.028 to
0.088, clear of the 0.02 margin; the 50 O records stayed on the O reference, and SAT 1, SAT 3 and C
records, which no reference represents, stayed on the main one. Protein identity to the reference
used rose from 92.0% to 97.0% (median, Asia 1) and from 90.9% to 99.0% (A). Accuracy did not move:
FMDV cleavage sites are conserved and tblastn already places them right from another serotype, at
99.83% either way. The five records under 85% identity (SAT 1, SAT 3) stay far: no reference of
their serotype was given.

**4. Genes only another reference has are added, and mostly not annotated.** NC_001437 names
anchC, pr, M, NS1' and 2K; they were added to every JEV record (214 genes). On the few records
that annotate them they are right (8 of 10 pairs, hence 83.72% → 85.55% on all genes); on the rest
they are genes the record's own annotation does not name (`extra_predictions` 4 → 208).
MT746146.1 has ORF5a, VR-2332 does not; it was added to all 100 PRRSV records and none annotates it
(103 → 203). Expected by design, but worth knowing: several references name more than the
records' annotations do.

**5. No sequence-based choice can see an annotation convention.** The per-record best for JEV is
92.25%: about a third of the genomes annotate in the RefSeq's convention, and their sequences do
not tell. The annotated path, which compares the record's own annotated proteins, picks the best
reference for 41 of 43 records (40 with no margin): a record that is annotated is matched to the
reference that draws its genes the same way.

**6. The margin makes the main reference matter most.** Read the other way round from the same
lifts (`per_record.tsv`, `per_prediction.tsv`), with NC_001437 as main only 1 of 43 records
fits AF315119 better by the margin, and the run places 59.62% of the shared genes (254/426) and
60.09% of all genes (262/436), against 85.68% and 85.55% with AF315119 as main. The margin keeps a
run from drifting to a worse reference, but it cannot correct a worse main one: the main reference
should be the one whose gene boundaries the output should follow. The Setup screen pre-selects the
virus's default reference as main for that reason.

**7. Choosing a reference per gene, instead of per record, does not help.** The same lifts scored
with every gene taken from the reference most identical to *that gene*
(`per_gene_choice.py --run <run>`, over the genes every reference placed and the record annotates):

| dataset | genes | per record (ships) | per gene | per gene, +margin | ceiling | records split |
|---|---|---|---|---|---|---|
| `fmd_multi` | 1,158 | 99.83% | 99.83% | 99.83% | 99.83% | 22/97 |
| `jev_multi` | 425 | 85.88% | 76.00% | 83.53% | 95.53% | 2/43 |
| `ped_multi` | 490 | 99.80% | 99.80% | 99.80% | 99.80% | 0/96 |
| `prrs_multi` | 796 | 99.75% | 99.75% | 99.75% | 99.75% | 38/100 |

JEV loses either way, for the reason the margin exists: AF315119 and NC_001437 cut NS1/NS2A and
NS4A/2K/NS4B differently, so taking NS1 from one and NS2A from the other overlaps or gaps them by
189 nt. On the other three nothing moves, because tblastn places a gene correctly from a more
distant reference anyway. (These percentages use a smaller denominator than the table above, which
counts a gene no reference placed as a miss.)

**8. Genes of one record do point at different references, and where biology says they should.**
With the shipped floors (1 point and 3 residues), FMDV AY687333.1, an Asia 1 record, has VP1 +21,
VP3 +16 and VP2 +12 points to the Asia 1 reference and Lpro +2 to the O one: the capsid carries the
serotype while the non-structural proteins do not. PRRSV splits 38 of 100 records around its
structural genes, PEDV none. The UI reports this per record (*Gene by gene*) without changing a
coordinate; it is a pointer to genes worth checking, not a recombination test.

**Cost.** Each reference's lift took as long as a one-reference run (PEDV 162 s, PRRSV 171 s, FMDV
164 s, JEV 73 s per reference for these sets), so N references cost N times the tblastn time for
unannotated records.

### Reading the run folder

- `configurations.tsv`: the table above with `median_identity` (to the reference used),
  `far_records` (under 85%) and `extra_predictions`.
- `per_record.tsv`: per record the fits (`fit_A`…, `annotation_fit_A`…), the choices (`chosen`,
  `closest`, `by_annotation`, `by_annotation_closest`), `best` (the references that scored highest
  on it) and the correct counts per configuration.
- `per_gene.tsv`, and for JEV `per_gene_group` in `summary.json`: the agreed-boundary genes score
  98.43% shipped (`several, closest` 87.84%), the split-boundary genes 66.67% (50.29%).
