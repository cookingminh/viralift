// Engine statuses → the six marks of the design system (C00 · Status marks).
// The label always travels with the mark, so colour is never the only cue.

export type Mark = "d" | "t" | "r" | "l" | "n" | "q" | "x";

export const STATUS_LABEL: Record<string, string> = {
  ok: "OK",
  ok_rescued: "Rescued",
  ok_extrapolated: "Extrapolated",
  ok_no_start_codon: "No start codon",
  ok_no_stop_codon: "No stop codon",
  ok_gap_filled: "Gap-filled",
  invalid_boundaries: "Invalid boundary",
  low_coverage: "Low coverage",
  low_identity: "Low identity",
  low_coverage_and_identity: "Low coverage + identity",
  no_hit: "No hit",
  translation_fail: "Translation fail",
  unresolved_name: "Unresolved name",
  not_in_reference: "Not in reference",
  overlong_annotation: "Longer than gene",
  not_in_sequence: "Not in sequence",
};

export const MARK_LABEL: Record<Mark, string> = {
  d: "Direct",
  t: "Lifted",
  r: "Adjusted",
  l: "Needs review",
  n: "Failed",
  q: "Not comparable",
  x: "Absent",
};

export function statusLabel(status: string, mark?: string): string {
  if (status === "ok") return mark === "t" ? "Lifted" : "Direct";
  return STATUS_LABEL[status] ?? status;
}

export const STATUS_HELP: Record<string, string> = {
  ok_rescued: "Boundary moved to the nearest valid start or stop.",
  ok_extrapolated: "Extended from the reference where the hit was incomplete.",
  ok_no_start_codon: "No start codon; expected for frameshift products such as ORF1b.",
  ok_no_stop_codon: "No stop codon; the reference gene has none either.",
  ok_gap_filled: "Placed between neighbouring genes; the hit was weak.",
  invalid_boundaries: "A start, stop, frame or internal stop codon check fails.",
  low_coverage: "Coverage below the cut-off.",
  low_identity: "Identity below the cut-off.",
  low_coverage_and_identity: "Coverage and identity below the cut-offs.",
  no_hit: "No tblastn hit on this record.",
  translation_fail: "The sequence could not be translated.",
  unresolved_name: "Annotated name not mapped to a gene.",
  not_in_reference: "Annotated, but not in the reference.",
  overlong_annotation: "Much longer than the reference gene.",
  not_in_sequence: "Outside the sequenced region.",
};

export const HEALTH_LABEL: Record<string, string> = {
  passed: "Passed",
  partial: "Partial",
  needs_review: "Needs review",
  no_genes: "No genes",
  failed: "Failed",
  empty: "Empty",
};

/** Short gene label for matrix headers: ORF1a → 1a. */
export const shortGene = (name: string) => (/^ORF\w+$/i.test(name) ? name.slice(3) : name);
