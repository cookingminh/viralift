// Engine statuses → the six marks of the design system (C00 · Status marks).
// The label always travels with the mark, so colour is never the only cue.

export type Mark = "d" | "t" | "r" | "l" | "n" | "q" | "x";

export const STATUS_LABEL: Record<string, string> = {
  ok: "OK",
  ok_rescued: "Rescued",
  ok_extrapolated: "Extrapolated",
  ok_no_start_codon: "No start codon",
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
  ok_rescued: "A boundary was moved to the nearest valid start or stop, e.g. stop +3 bp.",
  ok_extrapolated: "Part of the gene was missing from the hit and was extended from the reference.",
  ok_no_start_codon: "Passes, but has no start codon (often a frameshift product such as ORF1b).",
  ok_gap_filled: "Placed between its neighbours where the hit was weak.",
  invalid_boundaries: "Strong protein match, but the CDS fails a start / stop / frame check, or has a stop codon inside it (often a sequencing error or frameshift in the record).",
  low_coverage: "The match covers less of the reference protein than the run's cut-off.",
  low_identity: "The protein is less identical to the reference than the run's cut-off.",
  low_coverage_and_identity: "Both coverage and identity are under the cut-offs.",
  no_hit: "tblastn found nothing for this gene on the record.",
  translation_fail: "The sequence could not be translated.",
  unresolved_name: "The annotated name could not be mapped to a gene.",
  not_in_reference: "Annotated on the record, but the reference has no such gene.",
  overlong_annotation: "The annotated feature is much longer than the reference gene.",
  not_in_sequence: "The gene lies outside a partial record. Nothing to review.",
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
