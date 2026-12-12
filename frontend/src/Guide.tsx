import { useState } from "react";
import { Dialog, Dot, Seg } from "./ui";

const PAGE: Record<string, { title: string; body: string[] }> = {
  setup: {
    title: "Setup",
    body: [
      "Add the genomes to standardise (query) and one well-annotated reference. A saved reference for the detected virus is picked for you.",
      "Several references help when the query spans lineages one reference does not represent: each record is processed against the reference it is closest to.",
      "Thresholds apply to tblastn and to the annotation check. The defaults are permissive for divergent viral genomes.",
      "How a run works: every record is placed against the reference’s genes, copied from its own annotation or found with tblastn. Names the alias config does not know are shown to you once; everything else is renamed silently. Then you review the few calls that look off and export a gene as FASTA.",
      "Files: the reference is one GenBank record with CDS or mat_peptide features; the query is one or more GenBank records, annotation optional (.gb, .gbk). Saved references and alias configs live in your ViraLift data folder.",
    ],
  },
  virus: {
    title: "Which virus is this?",
    body: [
      "No alias config matched the reference's metadata. Reuse a registered virus (and save a keyword so it is detected next time), or start a new config.",
    ],
  },
  bootstrap: {
    title: "New virus",
    body: [
      "Canonical names are seeded from the reference. Query names are suggested as aliases only when their annotated span coincides (IoU ≥ 0.90) with a gene tblastn places on the same record.",
      "Save strong gene symbols like GP5; exclude broad descriptions like “major envelope glycoprotein”.",
    ],
  },
  names: {
    title: "Review names",
    body: [
      "Each row is one exact set of names the alias config does not know. The map shows where that annotation sits on the reference, from a few sampled records lifted with tblastn.",
      "A mapping applies to this run. Ticked rows are also saved to the alias config, so future runs recognise the name. Names shared with features meant to become something else are never pre-ticked.",
    ],
  },
  running: { title: "Running", body: ["Each query record is routed independently: direct extraction from its annotation, or tblastn against the reference. Records that fail are logged and listed in the results."] },
  results: {
    title: "Results",
    body: [
      "The matrix shows every record × gene. Click a cell to open the gene. Flags list the calls that need review; use J and K to move between them.",
      "Keep approves a flagged gene for FASTA export. Exclude leaves it out. Re-lift replaces the placement with tblastn's when tblastn places the gene cleanly.",
    ],
  },
  record: {
    title: "Gene detail",
    body: [
      "Ribbons join each reference gene to where it landed on the record. Ctrl + scroll zooms, drag pans, double-click zooms in.",
      "The annotation check compares where the record's annotation and tblastn place the gene. Switch between them when they disagree.",
    ],
  },
  export: {
    title: "Export",
    body: [
      "Pick genes on the reference map or in the list. Approved features export even if they miss the filters; the left-out list says why every other gene was left out.",
      "Sequence names are built from record metadata. Characters that break tree files become underscores. Your naming is remembered.",
    ],
  },
  crawler: { title: "Data crawler", body: ["Build a GenBank dataset from NCBI, split it by virus using the registry keywords, then send one virus's file into the pipeline."] },
  alias: { title: "Alias manager", body: ["The shared vocabulary every run uses to standardise gene names. Every edit saves immediately and writes a timestamped backup."] },
};

const STATUSES: [string, string, string][] = [
  ["d", "Direct", "Copied from the record's own annotation and confirmed against the reference protein."],
  ["t", "Lifted", "Placed by tblastn: the reference protein searched on the record."],
  ["r", "Rescued / adjusted", "A boundary was moved to the nearest valid start or stop (e.g. stop +3 bp), or the gene was extrapolated or gap-filled."],
  ["l", "Needs review", "Low identity, low coverage, invalid boundary, longer than the gene, or an unresolved name."],
  ["n", "No hit", "tblastn found nothing for this gene on the record, or translation failed."],
  ["q", "Not comparable", "Annotated on the record but not in the reference, or an excluded name."],
  ["x", "Not in sequence", "The gene lies outside a partial record. Nothing to review."],
];

export function Guide({ page, onClose }: { page: string; onClose: () => void }) {
  const [tab, setTab] = useState<"page" | "how" | "terms">("page");
  const p = PAGE[page] ?? PAGE.setup;
  return (
    <Dialog title="ViraLift guide" onClose={onClose}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
        <h2 className="h2">ViraLift guide</h2>
        <button className="btn g" onClick={onClose} aria-label="Close guide">
          Close
        </button>
      </div>
      <Seg
        value={tab}
        onChange={setTab}
        options={[
          { value: "page", label: "This page" },
          { value: "how", label: "How ViraLift works" },
          { value: "terms", label: "Statuses & terms" },
        ]}
      />
      {tab === "page" && (
        <>
          <h3 className="h3">{p.title}</h3>
          {p.body.map((t) => (
            <p key={t} className="p">
              {t}
            </p>
          ))}
        </>
      )}
      {tab === "how" && (
        <>
          <h3 className="h3">Two ways a gene gets its name</h3>
          <div className="grid2">
            <div className="col" style={{ gap: 6 }}>
              <Dot m="d" />
              <b>Direct</b>
              <p className="p">The record already annotates the gene. Its name is mapped through the alias config, and the annotation check aligns it to the reference protein.</p>
            </div>
            <div className="col" style={{ gap: 6 }}>
              <Dot m="t" />
              <b>tblastn</b>
              <p className="p">The record has no usable annotation. The reference protein is searched on the record and the hit becomes the gene, with start, stop and frame checks.</p>
            </div>
          </div>
          <h3 className="h3">One run, three steps</h3>
          <p className="p">1 · Setup: reference and query. 2 · Names: decide the names the alias config does not know, once. 3 · Results: review the few calls that look off, then export a gene as FASTA.</p>
        </>
      )}
      {tab === "terms" && (
        <table className="mx tl">
          <thead>
            <tr>
              <th style={{ width: "34%" }}>Status</th>
              <th>Meaning</th>
            </tr>
          </thead>
          <tbody>
            {STATUSES.map(([m, name, text]) => (
              <tr key={m}>
                <td>
                  <Dot m={m} />
                  &nbsp; {name}
                </td>
                <td>{text}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <p className="s">
        Press <span className="kb">?</span> anywhere to open this guide.
      </p>
    </Dialog>
  );
}
