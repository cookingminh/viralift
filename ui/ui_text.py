"""Display text used by the Streamlit UI."""

UI_TEXT = {
    "en": {
        # ── shell ─────────────────────────────────────────────────────
        "brand_subtitle": "Viral gene name standardisation",
        "records_loaded": "{count} records",
        "theme_hint": "Light / dark follows your system; switch it from the ⋮ menu at the top right.",
        "step": "Step",
        "step_of": "{index} of 3 · {name}",
        "step_setup": "Setup",
        "step_setup_note": "Reference + query files",
        "step_review": "Review names",
        "step_review_note": "Only if names are unknown",
        "step_results": "Results",
        "step_results_note": "Inspect and export",
        "guide": "Guide",
        "guide_help": "How this page works, the two annotation paths, and what each status means",
        "guide_this_page": "This page",
        "guide_workflow": "How ViraLift works",
        "guide_reference": "Statuses & terms",
        # ── step 1 · setup ────────────────────────────────────────────
        "run_setup": "Run pipeline",
        "upload_title": "Set up a run",
        "upload_body": (
            "Upload one well-annotated reference and the genomes to standardise. "
            "ViraLift picks direct extraction or tblastn lifting per record and only "
            "asks about gene names it cannot resolve."
        ),
        "reference_record": "Reference",
        "reference_caption": "One well-annotated GenBank record (.gb, .gbk)",
        "references_record": "References",
        "references_caption": "2 to {max} well-annotated GenBank records of one virus (.gb, .gbk)",
        "query_records": "Query records",
        "query_caption": "One or more genomes; annotation is optional",
        "crawler_query_ready": "Using Data crawler output",
        "saved_reference": "Saved reference",
        "ref_upload_new": "Upload a new reference…",
        "ref_option": "{virus} · {id} · {length} bp · {genes} genes",
        "unknown_virus": "Unknown virus",
        "ref_saved_hint": "The reference is remembered after the run, so next time you only add the query. Manage saved references in Alias manager.",
        "ref_suggested": "Suggested: the query looks like {virus}, and this is its {kind} reference.",
        "ref_default": "default",
        "ref_most_recent": "most recently used",
        "ref_virus_mismatch": "This reference is {ref_virus}, but the query looks like {query_virus}.",
        "ref_none_for_virus": "The query looks like {virus}. No saved reference for it yet: upload one and it is remembered for next time.",
        "forget_reference": "Forget",
        "forget_reference_help": "Remove this reference from the saved list. Your results are not affected.",
        "query_detected": "Looks like {virus} ({matched} of the first {checked} records).",
        "clear_crawler_query": "Use a different file",
        "ref_preview_title": "What this reference will look for",
        "ref_preview_caption": "{count} {level} genes, named by {source}. Every query record is placed against this map.",
        "ref_preview_no_alias": "their own annotation (no alias config for this virus yet)",
        "ref_preview_error": "This reference cannot be used: {error}",
        "ref_preview_raw": "{count} gene(s) are not in the alias config and keep their raw names: {names}.",
        "ref_preview_query": (
            "Query: {count} record(s) · {full} near full length · {partial} partial (under {share} of the "
            "reference length). Genes outside a partial record show as Not in sequence."
        ),
        "run_options": "Run options",
        "run_options_caption": "Defaults suit most viral datasets.",
        "file_requirements": "File requirements",
        "file_requirements_body": (
            "- Reference file: exactly one GenBank record with usable CDS or mat_peptide annotations.\n"
            "- Query file: one or more GenBank records; annotations are optional.\n"
            "- Supported extensions: `.gb` and `.gbk`.\n"
            "- The alias config is auto-detected from `app/config/virus_alias_registry.json`."
        ),
        "lifting_thresholds": "Thresholds (tblastn and annotation check)",
        "threshold_caption": "Defaults are permissive for divergent viral genomes. Tighten them for higher-confidence extraction.",
        "min_coverage": "Min coverage",
        "min_identity": "Min identity",
        "evalue": "E-value",
        "rescue_window": "Rescue window (bp)",
        "lift_missing": "Lift genes the annotation is missing",
        "lift_missing_help": (
            "ON (default): when an annotated record does not name some reference genes (a genome "
            "annotated only as P1/P2/P3 precursors, or short peptides such as 2A and 3B left out), "
            "those genes are lifted with tblastn. The annotated genes are kept exactly as they are, "
            "and genes that lie outside a partial record are not searched.\n\n"
            "OFF: annotated records return only the genes they name (the CLI default)."
        ),
        "check_annotations": "Check annotations against the reference",
        "check_annotations_help": (
            "ON (default): every annotated gene is translated and aligned to the reference protein of "
            "the same name, so its coverage and identity are real (a 69 nt \"VP1\" fragment gets 11%, "
            "not 100%). A gene that is partial, too divergent or longer than the gene is searched with "
            "tblastn, which replaces it when it places the gene differently; the annotation stays "
            "visible and you can switch back.\n\n"
            "OFF: annotated genes are taken as they are (coverage 100%), as in the CLI by default."
        ),
        "use_ref_names": "Output the reference's own gene names",
        "use_ref_names_help": (
            "OFF (default): output canonical names from the alias config key (e.g. 'Lpro').\n\n"
            "ON: output the reference's original gene name instead (e.g. 'Lab' if that's what the reference says)."
        ),
        "ready_to_run": "Ready · {ref} → {query}",
        "add_files_hint": "Add a reference and a query file to continue.",
        "hint_ref": "Add a reference to continue.",
        "hint_query": "Add a query file to continue.",
        "hint_refs": "Pick {count} references to continue.",
        "hint_refs_one": "Pick one more reference to continue.",
        "hint_refs_query": "Pick {count} references and add a query file to continue.",
        "hint_refs_query_one": "Pick one more reference and add a query file to continue.",
        "hint_fix_refs": "Fix the references above to continue.",
        "run_button": "Continue",
        "loading_files": "Reading GenBank files...",
        "load_error": "We could not load these files",
        "reference_file": "Reference file",
        "query_file": "Query file",
        "name_mode": "Name mode",
        "reference_names": "reference names",
        "canonical_names": "canonical names",
        # ── several references (ui/multi_reference.py) ───────────────
        "ref_mode": "How many references",
        "ref_mode_one": "One reference",
        "ref_mode_multi": "Several references",
        "ref_mode_help": (
            "Several references: a query record is processed with another reference when it is "
            "clearly closer to it than the main one, and a gene only one reference has is still found. "
            "Worth it when the query spans genotypes or lineages that one reference does not "
            "represent well."
        ),
        "multi_saved": "Saved references",
        "multi_saved_placeholder": "Pick saved references",
        "multi_option": "{id} · {virus} · {genes} genes",
        "multi_upload": "Or upload GenBank files",
        "multi_main": "Main reference (A)",
        "multi_main_help": (
            "The main reference sets the gene order, and a record keeps it unless another reference "
            "fits it clearly better ({margin} points of fit). A record nothing can be compared for uses it."
        ),
        "multi_hint": (
            "Pick 2 to {max} references of the same virus. A record uses the main one unless another "
            "is clearly closer to it."
        ),
        "multi_suggested": "Pre-selected: the saved {virus} references.",
        "multi_suggested_default": "Pre-selected: the saved {virus} references, with your default {main} as the main one.",
        "multi_need_more": "Add one more reference to see how they differ.",
        "multi_title": "Your references and how they differ",
        "multi_caption": "{count} references · {level} genes · named by {source}",
        "multi_caption_one": "1 reference · {level} genes · named by {source}",
        "multi_problem_duplicate": "The same record was picked twice ({labels}). Keep one of them.",
        "multi_problem_too_many": "At most {max} references can be used together; {count} are picked.",
        "multi_problem_levels": (
            "The references are annotated at different levels ({detail}). Use references that all "
            "have mat_peptide genes, or all only CDS."
        ),
        "multi_problem_configs": "The references use different alias configs ({detail}).",
        "multi_problem_virus": "{ref} is {virus}, but the main reference is {main_virus}. All references must be the same virus.",
        "multi_problem_error": "{ref} cannot be used: {error}",
        "ready_to_run_multi": "Ready · {count} references ({main} main) → {query}",
        "multi_cost": "Records without annotation are lifted against every reference: about {count}× the time of one reference.",
        "ref_role_main": "Main",
        "ref_role_extra": "Extra",
        "ref_card_genes": "{count} {level} genes",
        "ref_card_use": "<b>{count}</b> records · {share}",
        "ref_card_use_one": "<b>1</b> record · {share}",
        "ref_card_use_identity": " · median identity <b>{identity}</b>",
        "cmp_absent": "absent",
        "cmp_kind_same": "Same",
        "cmp_kind_divergent": "Sequence differs",
        "cmp_kind_boundary": "Different boundaries",
        "cmp_kind_only_a": "Only in {a}",
        "cmp_kind_only_b": "Only in {b}",
        "cmp_kind_no_protein": "Not comparable",
        "cmp_no_differences": "No differences: every gene is in both references, with the same boundaries.",
        "cmp_col_gene": "Gene",
        "cmp_col_identity": "Protein identity",
        "cmp_col_difference": "Difference",
        "cmp_sum_identity": "protein identity over the shared genes",
        "cmp_sum_shared": "genes in both",
        "cmp_sum_boundary": "genes with different boundaries",
        "cmp_sum_only_one": "genes only {owner} has",
        "cmp_sum_only_both": "genes only one has ({count_a} in {a}, {count_b} in {b})",
        "cmp_sum_only_none": "genes only one has",
        "cmp_warn_boundary": (
            "{count} genes start or end at different places in {a} and {b}: {genes}. A record lifted "
            "against {a} gets {a}'s boundaries for them, one lifted against {b} gets {b}'s, so the same "
            "gene can differ in length between records. If the output must be uniform, use references "
            "that agree on these boundaries, or one reference."
        ),
        "cmp_warn_boundary_one": (
            "1 gene starts or ends at different places in {a} and {b}: {genes}. A record lifted "
            "against {a} gets {a}'s boundaries for it, one lifted against {b} gets {b}'s, so the same "
            "gene can differ in length between records. If the output must be uniform, use references "
            "that agree on this boundary, or one reference."
        ),
        "cmp_note_close": (
            "{a} and {b} are {identity} identical in protein, less apart than the {margin} points of fit a "
            "record needs to leave {a}: records without annotation will almost all use {a}. An annotated "
            "record uses {b} when its annotation draws the genes the way {b} does."
        ),
        "cmp_warn_redundant": (
            "{a} and {b} are nearly identical ({identity} protein identity, same genes and boundaries). "
            "The extra reference costs run time but will rarely change a result: a more distant strain "
            "helps more."
        ),
        "cmp_info_only": (
            "Only {owner} has {genes}. Records that use {other} still get these genes from {owner} when "
            "tblastn finds them on the record, or when the record annotates them."
        ),
        "cmp_ok_divergent": (
            "Same genes and boundaries, different sequence: {genes} (lowest {gene}, {identity} protein "
            "identity). This is what several references are for: each record is placed with the closer one."
        ),
        "cmp_legend": (
            "One row per reference, lined up on the main one. Ribbons join the same gene: the darker, the "
            "closer the two proteins. Orange: the gene starts or ends somewhere else. Dashed gene: only that "
            "reference has it. Hover a gene for its coordinates in each reference."
        ),
        "cmp_pick_pair": "Pair to compare",
        "cmp_show": "Show",
        "cmp_show_diff": "Differences · {count}",
        "cmp_show_all": "All genes · {count}",
        "choice_title": "Why this reference",
        "choice_basis_tblastn": "tblastn against each reference",
        "choice_basis_annotation": "the record's annotated proteins against each reference",
        "choice_basis_default": "nothing to compare",
        "choice_facts": "{passed} of {expected} genes · {identity} identity",
        "choice_closest": "Used",
        "choice_close_call": "A close call: the references fit this record almost equally, so either gives near-identical results.",
        "choice_kept": (
            "{other} fits {points} points better, under the {margin} needed to leave {chosen}: references "
            "this close lift a record alike, and switching would only change which reference's gene "
            "boundaries it gets."
        ),
        "choice_default_note": "No annotated gene could be compared, so the record uses the main reference.",
        "affinity_title": "Gene by gene",
        "affinity_sub": "which reference each gene looks most like",
        "affinity_gene": "{gene} +{points}",
        "affinity_split": (
            "This record's genes do not agree: {genes}. The run still used {chosen} for all of them, "
            "so no coordinate changed."
        ),
        "affinity_split_genes": "{genes} look most like {label}",
        "affinity_why": (
            "A record can look like two references at once: it may be a recombinant, a file that mixes "
            "two genomes, or simply a gene the references happen to differ on. This is a pointer to the "
            "genes worth checking, not a recombination test."
        ),
        "affinity_elsewhere": (
            "{genes} look more like {other} than like {chosen}, the reference this record used."
        ),
        "affinity_elsewhere_one": (
            "{genes} looks more like {other} than like {chosen}, the reference this record used."
        ),
        "affinity_help": (
            "Protein identity of each gene against every reference, from the alignments already made to "
            "choose the record's reference. A gene is only called closer to one reference when it beats "
            "the next by at least {points} point and {residues} amino acids, so single residues on short "
            "genes do not count."
        ),
        "choice_fit_help": (
            "Fit, 0-100: the share of the reference's genes found on the record, weighted by protein "
            "length, coverage and identity. Genes outside a partial record do not count."
        ),
        # ── step 2 · review names ─────────────────────────────────────
        "alias_review": "Run pipeline",
        "resolve_title": "Review unknown names",
        "resolve_body": (
            "These names are not covered by the alias database. Map the ones you trust; "
            "anything left as raw keeps its original name in the output."
        ),
        "virus_banner": "Virus <b>{virus}</b> · alias config <span class='vl-mono'>{config}</span> · {count} canonical names.",
        "reference": "Reference",
        "detected_virus": "Virus",
        "alias_keys": "Canonical names",
        "ref_missing_title": "{count} reference gene(s) are not in the alias database",
        "ref_missing_body": (
            "Lifting still works for them (tblastn matches protein sequence, not names), "
            "but they will appear with their raw annotation name. Add them as canonical "
            "names so future runs recognise them."
        ),
        "ref_names_pick": "Reference names to add",
        "save_ref_names": "Add as canonical names",
        "canonicals_added": "{count} new canonical name(s) added to the alias config",
        "already_exists": "All selected names already exist in the config.",
        "names_to_decide": "Names to decide",
        "unknown_query_intro": "{count} name(s) in the query file are not in the {virus} alias config.",
        "all_known": "Every query gene name is already in the alias config. Nothing to decide here.",
        "add_canonical_target": "Add canonical name",
        "add_canonical_caption": "Create a target like `ORF1ab` first if the right one is missing.",
        "llm_suggest": "Suggest with LLM",
        "llm_caption": "Sends names, qualifier values, record IDs, coordinates and canonical names, never sequences. Suggestions pre-fill the dropdowns; you still decide.",
        "ignore_option": "-- exclude / keep raw name --",
        "keep_raw_note": "Kept as the raw name. Nothing is saved.",
        "position_checking": "Checking where each name sits on the reference…",
        "position_progress": "Checking positions · {done} of {total} records aligned",
        "position_unavailable": "Position check unavailable (tblastn could not run). Decide from the names, or use the LLM.",
        "position_summary": "Position check: {match} row(s) match one reference gene, {spans} span several genes, {other} undecided.",
        "position_match": "Position: matches {gene} at {start}–{end} · IoU {iou} · {agree}/{checked} records",
        "position_spans": "Position: spans {count} genes, {first}–{last}. A precursor, not one gene: keep it raw, or add a canonical for it.",
        "position_spans_lifted": (
            "Position: spans {count} genes, {first}–{last}. A precursor, not one gene: its genes are "
            "lifted on their own (Lift genes the annotation is missing), so keeping it raw loses nothing."
        ),
        "position_inside": "Position: lies inside {gene}. A sub-part, not a gene of its own.",
        "position_overlaps": "Position: only partly overlaps {gene} (IoU {iou}).",
        "position_mixed": "Position: the checked records disagree ({agree} of {checked} alike).",
        "position_none": "Position: no reference gene found on {checked} record(s).",
        "position_unplaced": "Position: not checked; the names were not found on the sampled records.",
        "llm_disagrees": "The coordinates say {gene}, so the mapping follows them.",
        "shared_name_warning": "{names} also names other genes in this file. Saved as an alias it would rename them in every later run.",
        "blocked_rows": (
            "Kept raw this run: {rows}. Their only names also appear on genes meant to end up "
            "differently, so mapping them would rename those too. Map them through a more "
            "specific name, or add one in Alias manager."
        ),
        "unknown_prefix": "Unknown",
        "appears_in": "Appears in",
        "map_to_canonical": "Map to canonical",
        "save_aliases": "Save to alias config",
        "save_candidate_help": "Selected values are added to the alias config so future runs recognise them. Unselected values apply to this run only.",
        "decision_summary": "{mapped} mapped · {raw} kept raw",
        "back": "Back",
        "continue": "Run annotation",
        "aliases_saved": "{count} alias(es) saved to config",
        # ── running ───────────────────────────────────────────────────
        "processing": "Processing",
        "running_title": "Running annotation",
        "running_body": "Each query record is routed independently. Records that fail are logged and listed in the results.",
        "starting": "Starting...",
        "done": "Done.",
        # ── step 3 · results ──────────────────────────────────────────
        "run_review": "Run pipeline",
        "results_title": "Results",
        "results_body": "Check run health, open any feature for detail, then export TSV or FASTA.",
        "ref_names_caption": "Showing reference gene names. Start a new run to use canonical names.",
        "new_run": "New run",
        "records_processed": "Records",
        "features_found": "Features",
        "pass_rate": "Pass rate",
        "needs_review": "Needs review",
        "failed_delta": "{count} failed",
        "all_processed": "all processed",
        "passed_count": "{count} passed",
        "review_note": "boundary, coverage or no hit",
        "not_in_sequence_note": "+{count} not in sequence",
        "partial_records_banner": (
            "<b>{partial} of {total} records are partial</b>: they cover only part of the "
            "reference genome. Their {absent} genes outside the sequenced region are marked "
            "<i>Not in sequence</i> and left out of the pass rate and review counts."
        ),
        "not_in_sequence_help": (
            "tblastn found nothing for this gene, and the genes it did find place it outside "
            "this record: the record covers only part of the genome. There is nothing to "
            "review; the gene is left out of the pass rate."
        ),
        "nothing_to_review": "nothing to review",
        # ── results · several references ─────────────────────────────
        "refs_title": "References used",
        "refs_caption": (
            "A record used the main reference unless another fit it clearly better. "
            "{added} genes came from a reference other than the record's own."
        ),
        "refs_caption_none": "A record used the main reference unless another fit it clearly better.",
        "refs_caption_one": (
            "A record used the main reference unless another fit it clearly better. "
            "1 gene came from a reference other than the record's own."
        ),
        "refs_far": (
            "<b>{count} records are far from every reference</b> (under {identity} protein identity to "
            "the closest). A reference closer to them would place their genes better."
        ),
        "refs_far_one": (
            "<b>1 record is far from every reference</b> (under {identity} protein identity to "
            "the closest). A reference closer to it would place its genes better."
        ),
        "refs_boundary": (
            "<b>The references disagree on where {count} genes start or end</b> ({genes}). Genes lifted "
            "with tblastn take the boundaries of the record's own reference, so their length can differ "
            "between records that used different references. Filter the map by reference to compare them."
        ),
        "refs_boundary_one": (
            "<b>The references disagree on where 1 gene starts or ends</b> ({genes}). Genes lifted "
            "with tblastn take the boundaries of the record's own reference, so its length can differ "
            "between records that used different references. Filter the map by reference to compare them."
        ),
        "refs_kept": (
            "{count} records kept {main} although another reference fit them up to {margin} points better: "
            "too little to change how a record lifts. Each one's Why this reference shows the fits."
        ),
        "refs_kept_one": (
            "1 record kept {main} although another reference fit it up to {margin} points better: "
            "too little to change how a record lifts. Its Why this reference shows the fits."
        ),
        "refs_split": (
            "{count} records have genes that look most like a reference the record did not use. "
            "Open one and read Gene by gene: a capsid or envelope gene that points elsewhere is worth a look."
        ),
        "refs_split_one": (
            "1 record has genes that look most like a reference it did not use. "
            "Open it and read Gene by gene: a capsid or envelope gene that points elsewhere is worth a look."
        ),
        "refs_compare": "How the references differ",
        "refs_far_open": "Open a far record on the map",
        "refs_errors": "{count} lifts against one reference failed; those records kept the other references' result.",
        "refs_errors_one": "1 lift against one reference failed; that record kept the other references' result.",
        "map_ref_filter": "Reference",
        "map_ref_all": "All references",
        "map_sort_margin": "Sort: closest call between references first",
        "map_matrix_title_multi": "Every record against the reference it used",
        "map_matrix_legend_multi": (
            " · Each row's letter is the reference it used; italic columns are genes only another reference has."
        ),
        "record_reference": "Reference {letter} · {label}",
        "detail_other_reference": (
            "This gene comes from reference {letter} ({label}): the record's own reference ({own}) does not have it."
        ),
        "running_multi": "{count} references: each record is placed with the main one, or another that is clearly closer.",
        "topbar_refs_more": "+{count} ref",
        # ── annotation check ─────────────────────────────────────────
        "check_confirmed": "Matches reference",
        "check_partial": "Partial",
        "check_fragment": "Fragment",
        "check_low_identity": "Low identity",
        "check_overlong": "Longer than gene",
        "check_replaced": "{verdict} → tblastn",
        "check_looks_like": "{verdict} · looks like {gene}",
        "annotation_check_banner": (
            "<b>Annotation check</b>: {confirmed} of {checked} annotated genes match the reference"
            "{issues}.{replaced} Click a gene on the genome map to compare its annotation with tblastn."
        ),
        "annotation_check_issue": "{count} {label}",
        "annotation_check_replaced": " For {count} of them tblastn's more exact placement is used.",
        "check_section": "Annotation check",
        "check_compare_title": "Where each places {gene} on this record",
        "check_row_reference": "Reference",
        "check_row_annotation": "Annotation",
        "check_row_tblastn": "tblastn",
        "check_in_use": "in use",
        "check_share": "{share} of the reference length",
        "check_identity": "{identity} identity",
        "check_projected": "≈ {start}–{end} on this record",
        "check_delta": "The annotation {parts} than tblastn's placement.",
        "check_delta_start": "starts {n} nt {direction}",
        "check_delta_end": "ends {n} nt {direction}",
        "check_and": " and ",
        "check_earlier": "earlier",
        "check_later": "later",
        "check_delta_same": "The annotation and tblastn place {gene} at the same position.",
        "check_best_match": "The annotated sequence matches reference {gene} far better than {name}.",
        "check_tblastn_same": "tblastn places {gene} at the same position ({status}).",
        "check_tblastn_none": "tblastn found no better placement for {gene} ({status}).",
        "use_annotation": "Use the annotation",
        "use_tblastn": "Use tblastn",
        "check_with_tblastn": "Check with tblastn",
        "check_with_tblastn_help": "Search the whole record with the reference protein and compare.",
        "checking_tblastn": "Searching {record} with tblastn…",
        "processing_error": "{count} query record(s) failed during processing. They are excluded from the pass rate and listed below.",
        "processing_errors": "Processing errors",
        "view_map": "Genome map",
        # ── gene detail (Genome map and Features) ─────────────────────
        "seq_show_all": "Show all",
        "seq_show_less": "Show less",
        "detail_record": "Record",
        "detail_reference": "Reference",
        "detail_not_placed": "not placed on this record",
        "detail_no_reference": "no reference gene of this name",
        "detail_share": "{share} of the reference gene's length",
        "detail_not_aligned": "Taken from the record's annotation as it is, not aligned to the reference protein.",
        "detail_turn_on_check": "Turn on Check annotations against the reference to measure coverage and identity.",
        "detail_coverage": "Coverage",
        "detail_identity": "Identity",
        "detail_cutoff": "Run cut-off: {value}",
        "detail_rescue": "Rescue",
        "detail_raw_hit": "Raw tblastn hit",
        "detail_bit_score": "Bit score",
        "detail_annotated_as": "Annotated as “{name}”",
        "view_export": "Export",
        # ── genome map (ui/genome_map.py) ─────────────────────────────
        "map_matrix_title": "Every record against the reference",
        "map_matrix_caption": (
            "{shown} of {total} records · one row per record, one column per reference gene. "
            "Click a row or a cell to open it below, a gene name to see that gene in every record."
        ),
        "map_matrix_legend": (
            "Green: OK · blue: OK after an adjustment · orange: needs review · red: no hit · "
            "dashed: outside a partial record · hatched: placed by tblastn (the rest come from "
            "the record's annotation) · orange corner: much shorter than the reference gene · "
            "+n: annotated names the reference does not have."
        ),
        "map_sort": "Sort",
        "map_sort_order": "Sort: run order",
        "map_sort_review": "Sort: needs review first",
        "map_sort_identity": "Sort: lowest identity",
        "map_sort_coverage": "Sort: lowest coverage",
        "map_sort_length": "Sort: shortest against the reference",
        "map_metric_identity": "identity",
        "map_metric_coverage": "coverage",
        "map_metric_length": "length against the reference gene",
        "map_sorted_gene": "Sorted by {gene}'s {metric}, lowest first. Close the gene to sort by each record's lowest instead.",
        "map_sorted_lowest": "Sorted by each record's lowest {metric}, lowest first. Click a gene name to sort by that gene.",
        "map_tone_ok": "OK",
        "map_tone_info": "OK, adjusted",
        "map_tone_warn": "Needs review",
        "map_tone_danger": "No hit",
        "map_tone_neutral": "Not in reference",
        "map_tone_absent": "Not in sequence",
        "map_focus_ref": "reference {start}–{end} · {length} nt",
        "map_focus_median": "median placed length {length} nt",
        "map_focus_by_ref": "by reference used: {lengths}",
        "map_export_gene": "Export {gene} · {count}",
        "map_close_focus": "Close",
        "map_focus_check": "{count} record(s) to check for this gene:",
        "map_share_of_ref": "{share} of reference length",
        "map_prev": "Previous",
        "map_next": "Next",
        "map_attention": "Worth a look · {count}",
        "map_tracks_legend": (
            "Ribbons join each reference gene to where it landed on this record. Drag to pan, "
            "pinch or Ctrl + scroll to zoom, double-click to zoom in. For CDS the lanes are reading "
            "frames +1, +2, +3. Hatching marks a gene placed by tblastn; a dashed grey gene is annotated under a name "
            "the reference does not have. A dashed orange bar "
            "under the record is the raw tblastn hit before a boundary rescue moved it."
        ),
        "map_short": "Passes, but is {share} of the reference gene's length.",
        "map_short_edge": "{share} of the reference gene's length: the record ends inside this gene.",
        "map_short_raw": (
            "The raw tblastn hit runs {raw_start}–{raw_end}; the stop-codon rescue ended the CDS at {end}. "
            "It still exports with the passing genes."
        ),
        "map_length": "Length",
        "map_shift": "Shift vs reference",
        "map_reverse": "reverse complement",
        "map_method": "Method",
        "map_pick_gene": "Pick a gene on the map above to see its coordinates, checks and sequence here.",
        "map_select_tip": (
            "Tip: click a gene on the map below, its ribbon, or a cell in the matrix above to see that "
            "gene's coordinates, coverage, identity, annotation check and sequence under the map."
        ),
        "map_showing_gene": "Showing {gene} under the map. Click another gene to switch, or {gene} again to close it.",
        "filter_all": "All",
        "method_direct": "Direct",
        "method_tblastn": "tblastn",
        "method_both": "Direct + tblastn",
        "search_record": "Search record ID",
        "health_filter": "Health",
        "record_overview": "Records",
        "all": "all",
        "failed": "Failed",
        "empty": "Empty",
        "health_partial": "Partial",
        "health_no_genes": "No genes found",
        "passed": "Passed",
        "invalid_boundary_help": (
            "tblastn found a strong protein match, but the extracted CDS did not pass the "
            "start/stop/frame checks. start = ATG at the beginning, stop = TAA/TAG/TGA at "
            "the end, frame = length divisible by 3. The rescue action shows which boundary "
            "was moved, e.g. start -12 bp or stop +6 bp."
        ),
        "export": "Export",
        "tsv": "Results table (TSV)",
        "fasta": "Sequences (FASTA)",
        "download_table": "Every feature with coordinates, status and method.",
        "download_display": "TSV · display names",
        "download_raw": "TSV · raw source names",
        "fasta_intro": "Pick genes and quality filters, then generate the downloads.",
        "genes_to_extract": "Genes to extract",
        "genes_picked": "{count} of {total} selected",
        "pick_all": "Select all",
        "pick_none": "Unselect all",
        "pick_hint": (
            "Click a gene on the reference or in the list below it to add or remove it. Numbers are the "
            "genes that passed the run; the quality filter below can still leave some out, and lists them."
        ),
        "pick_hint_empty": "No gene selected. Click genes on the reference, or Select all.",
        "output_format": "Output format",
        "one_fasta": "One file per gene",
        "all_fasta": "All genes in one file",
        "quality_filter": "Quality filter",
        "include_rescued": "Include rescued",
        "include_extrapolated": "Include extrapolated",
        "manual_approve_features": "Include features that need review",
        "manual_approve_help": "Tick review cases you have inspected. Approved features are exported even if they miss the status and quality filters.",
        "approve_column": "Approve",
        "clear_approvals": "Clear approvals",
        "approved_export_count": "{count} reviewed feature(s) approved for FASTA export.",
        "candidate_count": "{count} sequence(s) pass these filters.",
        "left_out_title": "{count} left out by these filters: which ones, and why",
        "left_out_download": "Download this list (TSV)",
        "left_out_no_sequence": "No sequence on this record ({status})",
        "left_out_option_off": "{status}: its Include box is off",
        "left_out_review": "Needs review ({status}): approve it above to export it",
        "left_out_status": "{status} is not exported",
        "left_out_coverage": "Coverage {value} is under {limit}",
        "left_out_identity": "Identity {value} is under {limit}",
        "left_out_kind_no_sequence": "{count} with no sequence",
        "left_out_kind_option_off": "{count} rescued or extrapolated, box off",
        "left_out_kind_review": "{count} need review",
        "left_out_kind_status": "{count} with a status the export skips",
        "left_out_kind_coverage": "{count} under the coverage limit",
        "left_out_kind_identity": "{count} under the identity limit",
        "generate_fasta": "Generate FASTA",
        "fasta_names": "Sequence names",
        "fasta_names_default": "Default",
        "fasta_names_isolate_host": "Accession_Isolate_Host",
        "fasta_name_fields": "Name fields, in order",
        "fasta_name_fields_help": (
            "Pick the parts of each sequence name in the order they should appear. Isolate falls back "
            "to the strain, Country reads geo_loc_name; both come from the record's source feature. "
            "Reference is the reference a sequence was placed with (runs with several references). "
            "Spaces and characters that break tree files ( ( ) , ; : ) become underscores. Your choice is remembered for the next run."
        ),
        "fasta_name_separator": "Separator",
        "fasta_name_missing": "Missing value",
        "fasta_name_missing_help": "NA keeps every field in its place; skip leaves an empty field out.",
        "fasta_name_preview": "First names in {file}:",
        "fasta_names_add_gene": "Add Gene to the name fields: with all genes in one file, a record's genes would otherwise share a name.",
        "fasta_names_renamed": "{count} repeated name(s) got a _2, _3 … suffix so every name in a file is unique.",
        "download_all_fasta": "Download all_genes.fasta",
        "no_sequences": "No sequences for `{gene}` passed the filter.",
        "gene_download": "{gene}.fasta · {count}",
        # ── shared labels ─────────────────────────────────────────────
        "alias_config": "Alias config",
        "loaded": "{count} loaded",
        "yes": "yes",
        "no": "no",
        # ── status labels ─────────────────────────────────────────────
        "status_ok": "OK",
        "status_ok_rescued": "Rescued",
        "status_ok_extrapolated": "Extrapolated",
        "status_ok_no_start_codon": "No start codon",
        "status_ok_no_stop_codon": "No stop codon",
        "status_ok_gap_filled": "Gap-filled",
        "status_direct": "Direct",
        "status_invalid_boundaries": "Invalid boundary",
        "status_low_coverage": "Low coverage",
        "status_low_identity": "Low identity",
        "status_low_coverage_and_identity": "Low coverage + identity",
        "status_no_hit": "No hit",
        "status_translation_fail": "Translation fail",
        "status_unresolved_name": "Unresolved name",
        "status_ambiguous_name": "Excluded name",
        "status_not_in_reference": "Not in reference",
        "status_not_in_sequence": "Not in sequence",
        "status_overlong_annotation": "Longer than gene",
    },
}
