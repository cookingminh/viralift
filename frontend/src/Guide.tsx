import { useState } from "react";
import { Dialog, Dot, Seg } from "./ui";

const PAGE: Record<string, { title: string; body: string[] }> = {
  setup: {
    title: "Setup",
    body: [
      "Query: one or more GenBank records, annotated or not. Reference: a well-annotated GenBank record with CDS or mat_peptide features, dropped in or picked from Saved references.",
      "Add up to 4 references when the query spans several lineages: each record uses the closest one. The main reference (A) leads names and coordinates.",
      "Each record's genes are taken from its annotation or found with tblastn. Unknown names are reviewed in the next step.",
    ],
  },
  virus: {
    title: "Which virus is this?",
    body: ["No alias config matches this reference. Choose a registered virus and save a keyword, or start a new config."],
  },
  bootstrap: {
    title: "New virus",
    body: [
      "Canonical names come from the reference. A query name is suggested as an alias when its span matches a gene placed by tblastn (IoU ≥ 0.90).",
      "Save gene symbols such as GP5, not broad descriptions such as “major envelope glycoprotein”.",
    ],
  },
  names: {
    title: "Review names",
    body: [
      "Each row is a name the alias config does not know, shown where it sits on the reference.",
      "Mappings apply to this run. Ticked ones are also saved to the alias config. Names shared by several genes are never pre-ticked.",
    ],
  },
  running: { title: "Running", body: ["Each record is processed on its own: from its annotation, or with tblastn. Failures are listed in the results."] },
  results: {
    title: "Results",
    body: [
      "① Records × genes: one row per record, one cell per gene. Solid: from annotation. Hatched: placed by tblastn. Orange: needs review.",
      "② Record: the record mapped against the reference. ③ Gene: coverage, identity, checks and sequence.",
      "Keys: ↑ ↓ record · ← → gene · J K next / previous flag.",
      "Approve for export keeps a flagged gene, Exclude drops it, Re-lift places it with tblastn. Unreviewed flags are not exported.",
    ],
  },
  record: {
    title: "Record and gene",
    body: [
      "Drag to pan, Ctrl + scroll or double-click to zoom.",
      "When the annotation and tblastn disagree, switch between them. Checks: start codon, stop codon, frame, internal stop codons.",
    ],
  },
  export: {
    title: "Export",
    body: [
      "Pick genes on the map or in the list. Approved features are exported regardless of the filters.",
      "Sequence names are built from record metadata and remembered for next time.",
    ],
  },
  crawler: { title: "Data crawler", body: ["Download genomes from NCBI, split them by virus and send one file to Run pipeline. The NCBI email is set in Settings."] },
  settings: {
    title: "Settings",
    body: [
      "NCBI: email (required) and API key (optional), used by the Data crawler.",
      "LLM alias review: needs an OpenAI API key. Only uncertain names are sent.",
      "Test checks a key, typed or saved. Text fields save when you leave them.",
      "API keys are stored locally, readable only by your user account.",
    ],
  },
  alias: {
    title: "Alias manager",
    body: [
      "Maps the names labs use to one canonical name per gene. Changes save automatically, with a backup.",
      "Canonical names: pick a gene to edit its aliases. Paste several at once; select rows to remove or move them.",
      "References: saved references, default first. Keywords: identify the virus in a reference. Excluded: names never treated as a gene.",
    ],
  },
};

const STATUSES: [string, string, string][] = [
  ["d", "Direct", "From the record's annotation, checked against the reference protein."],
  ["t", "Lifted", "Placed by tblastn."],
  ["r", "Rescued / adjusted", "Boundary moved to a valid start or stop, or the gene was extrapolated or gap-filled."],
  ["l", "Needs review", "Low identity or coverage, invalid boundary, overlong, or unresolved name."],
  ["n", "No hit", "No tblastn hit, or translation failed."],
  ["q", "Not comparable", "Not in the reference, or an excluded name."],
  ["x", "Not in sequence", "Outside the sequenced region."],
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
              <p className="p">The record annotates the gene. The name is mapped through the alias config.</p>
            </div>
            <div className="col" style={{ gap: 6 }}>
              <Dot m="t" />
              <b>tblastn</b>
              <p className="p">No usable annotation. The reference protein is searched on the record, then start, stop and frame are checked.</p>
            </div>
          </div>
          <h3 className="h3">One run, three steps</h3>
          <p className="p">1 · Setup: query and reference. 2 · Names: map unknown names. 3 · Results: review flags and export FASTA.</p>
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
