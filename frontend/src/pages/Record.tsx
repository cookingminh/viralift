// Results · the selected record and gene, opened under the matrix on the
// Results page (R1 on the design canvas): the two-track genome map, the gene
// detail with its annotation check (C09) and "why this reference" (C10).
// Nothing here changes the URL by itself, so the page never jumps.
import { ReactNode, useCallback, useEffect, useMemo, useState } from "react";
import { api, fmt, pct } from "../api";
import { RecordMap, SpanTrack, zoomControls, type View } from "../maps";
import { STATUS_HELP, statusLabel } from "../status";
import { Banner, Dialog, Fold, Meter, Seg, Spinner, StatusTag, useAction, useToast } from "../ui";
import { Loading } from "./Names";
import type { RunState } from "./Run";

export type RecordNav = { index: number; total: number; prev: () => void; next: () => void };

export function RecordPanel({
  run,
  recordId,
  gene,
  onPick,
  nav,
  onChanged,
}: {
  run: RunState;
  recordId: string;
  gene?: string | null;
  onPick: (gene: string) => void;
  nav: RecordNav;
  onChanged: () => void;
}) {
  const [rec, setRec] = useState<any>(null);
  const [detail, setDetail] = useState<any>(null);
  const [aligned, setAligned] = useState(true);
  const [view, setView] = useState<View>(null);
  const [seqKind, setSeqKind] = useState<"aa" | "nt">("aa");
  const [allSeq, setAllSeq] = useState(false);
  const { busy, run: act } = useAction();
  const toast = useToast();
  // Switching record or gene keeps the current content on screen (dimmed)
  // until the new one arrives: blanking it would shrink the page and make the
  // browser jump the scroll position.
  const loadRecord = useCallback(
    () => api.get(`/runs/${run.id}/records/${encodeURIComponent(recordId)}`).then((r: any) => setRec({ ...r, _for: recordId })),
    [run.id, recordId],
  );
  useEffect(() => {
    loadRecord().catch((e) => toast(e.message, "e"));
  }, [loadRecord, toast]);
  useEffect(() => setView(null), [recordId]);
  const ready = rec?._for === recordId;

  // The gene to open: the one asked for, else the first that needs a look.
  const selected = useMemo(() => {
    if (!rec || !ready) return null;
    if (gene && rec.features.some((f: any) => f.name === gene)) return gene;
    const look = rec.features.find((f: any) => f.mark === "l" || f.mark === "n");
    return (look ?? rec.features.find((f: any) => f.ref_start !== null) ?? rec.features[0])?.name ?? null;
  }, [rec, gene, ready]);

  useEffect(() => {
    if (!selected) return;
    setAllSeq(false);
    api
      .get(`/runs/${run.id}/records/${encodeURIComponent(recordId)}/genes/${encodeURIComponent(selected)}`)
      .then((g: any) => setDetail({ ...g, _for: recordId }))
      .catch((e) => toast(e.message, "e"));
  }, [run.id, recordId, selected, toast]);

  const pick = onPick;
  const action = (name: string) =>
    act(name, async () => {
      const out = await api.post(`/runs/${run.id}/records/${encodeURIComponent(recordId)}/genes/${encodeURIComponent(selected!)}/${name}`);
      toast(out.message, out.ok ? undefined : "e");
      // tag it with the record, or the panel reads as stale (dimmed, locked)
      if (out.gene) setDetail({ ...out.gene, _for: recordId });
      await loadRecord();
      onChanged();
    });

  if (!rec) return <Loading />;
  const lo = aligned ? Math.min(1, rec.placement.offset + 1) : 1;
  const hi = aligned ? Math.max(rec.reference.length, rec.length + rec.placement.offset) : Math.max(rec.reference.length, rec.length);
  const zc = zoomControls(view, setView, lo, hi);
  const review = rec.features.filter((f: any) => f.mark === "l" || f.mark === "n").length;
  const d = detail;
  const stale = !ready || !detail || detail._for !== recordId || detail.name !== selected;
  const choice = rec.choice;

  return (
    <div className="col" style={{ gap: 28 }} aria-busy={!ready}>
      <section className={`sec${ready ? "" : " stale"}`}>
        <div className="sec-head">
          <h2 className="h2">
            <span className="num">②</span> Record <span className="mono" style={{ fontSize: 17 }}>{recordId}</span>
          </h2>
          <div style={{ display: "flex", gap: 6 }}>
            <button className="btn sm" disabled={nav.total < 2} onClick={nav.prev} title="Previous record in the matrix (↑)">
              ↑ Previous
            </button>
            <button className="btn sm" disabled={nav.total < 2} onClick={nav.next} title="Next record in the matrix (↓)">
              ↓ Next
            </button>
          </div>
        </div>
        <p className="s">
          {fmt(rec.length)} bp · {rec.annotated ? "annotated record" : "no annotation"} · {rec.placed} of {rec.expected} genes placed
          {review > 0 ? (
            <>
              {" · "}
              <span className="o-text">{review} to review</span>
            </>
          ) : null}
          {rec.reference.letter ? ` · reference ${rec.reference.letter} · ${rec.reference.label}` : ""}
          {nav.total > 0 && nav.index >= 0 ? ` · row ${nav.index + 1} of ${fmt(nav.total)}` : ""}
          {rec.description ? ` · ${rec.description}` : ""}
        </p>
        {rec.error && (
          <Banner tone="e">
            <b>This record failed:</b> {rec.error}
          </Banner>
        )}
        <div style={{ display: "flex", flexWrap: "wrap", gap: 10, alignItems: "center" }}>
          <Seg
            label="Coordinates"
            value={aligned ? "aligned" : "own"}
            onChange={(v) => {
              setAligned(v === "aligned");
              setView(null);
            }}
            options={[
              { value: "aligned", label: "Aligned to reference" },
              { value: "own", label: "Own coordinates" },
            ]}
          />
          <div style={{ display: "flex", gap: 4 }}>
            <button className="btn" aria-label="Zoom out" style={{ minWidth: 44, padding: 0 }} onClick={zc.zoomOut} disabled={!view}>
              −
            </button>
            <button className="btn" aria-label="Zoom in" style={{ minWidth: 44, padding: 0 }} onClick={zc.zoomIn}>
              +
            </button>
            <button className="btn" onClick={zc.fit} disabled={!view}>
              Fit
            </button>
          </div>
          {d?.start && (
            <button
              className="btn g"
              onClick={() => {
                const q = (v: number) => (aligned ? (rec.placement.flipped ? rec.length - v + 1 : v) + rec.placement.offset : v);
                const a = Math.min(q(d.start), q(d.end));
                const b = Math.max(q(d.start), q(d.end));
                const pad = Math.max(300, (b - a) * 0.6);
                setView({ a: Math.max(lo, a - pad), b: Math.min(hi, b + pad) });
              }}
            >
              Zoom to {d.label}
            </button>
          )}
        </div>
        <RecordMap
          refLabel={rec.reference.label}
          refLength={rec.reference.length}
          refGenes={rec.reference.genes}
          recordId={recordId}
          recordLength={rec.length}
          features={rec.features}
          placement={rec.placement}
          aligned={aligned}
          selected={selected}
          onSelect={pick}
          view={view}
          setView={setView}
        />
        <Fold id="map-legend" label="Legend">
        <div className="legend">
          <span>
            <span className="sw" style={{ background: "var(--ref)" }} /> reference gene
          </span>
          <span>
            <span className="sw" style={{ background: "var(--ink)" }} /> from annotation
          </span>
          <span>
            <span className="sw" style={{ background: "var(--lift-map)" }} /> placed by tblastn
          </span>
          <span>
            <span className="sw" style={{ background: "var(--lift-map)", border: "1.5px solid var(--ink)" }} /> OK, adjusted (rescued, extrapolated…)
          </span>
          <span>
            <span className="sw" style={{ background: "var(--signal)" }} /> needs review
          </span>
          <span>
            <span className="sw" style={{ border: "1px dashed var(--grey)" }} /> annotated, not in reference
          </span>
          <span>Lanes are reading frames +1, +2, +3</span>
        </div>
        <div className="s">
          Click a gene to open it · drag, scroll sideways or use the bar below to pan · Ctrl + scroll to zoom.
        </div>
        </Fold>
        {rec.placement.flipped && <p className="s">Reverse complement of the reference, shown mirrored.</p>}
      </section>

      {d && (
        <section className={`sec${d.mark === "l" || d.mark === "n" ? " o" : ""}${stale ? " stale" : ""}`}>
          <div className="sec-head">
            <h2 className="h2">
              <span className="num">③</span> Gene <span style={{ fontWeight: 800 }}>{d.label}</span>
            </h2>
            <span className="s">← → other genes of this record</span>
          </div>
          <div className="row" style={{ gap: "28px 48px" }}>
          <section className="sec" style={{ flex: "1 1 460px" }}>
            <div style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap" }}>
              <span className={`pill ${d.mark === "l" || d.mark === "n" ? "o" : d.mark === "x" || d.mark === "q" ? "g" : ""}`} title={STATUS_HELP[d.status]}>
                {statusLabel(d.status, d.mark)}
              </span>
              {d.ref && <span className="pill g">from reference {d.ref}</span>}
              {d.source_name && d.source_name !== d.label && <span className="s">Annotated as “{d.source_name}”</span>}
            </div>
            {STATUS_HELP[d.status] && <p className="s">{STATUS_HELP[d.status]}</p>}
            <div className="grid2" style={{ gap: 20 }}>
              <div className="col" style={{ gap: 6 }}>
                <span className="lbl">Coverage</span>
                <span className={`big${d.status.includes("coverage") ? " o" : ""}`} style={{ fontSize: 24 }}>
                  {pct(d.coverage)}
                </span>
                <Meter value={d.coverage} cutoff={d.cutoffs.coverage} warn={d.status.includes("coverage")} />
                <span className="s">Run cut-off: {fmt(d.cutoffs.coverage)}%</span>
              </div>
              <div className="col" style={{ gap: 6 }}>
                <span className="lbl">Identity</span>
                <span className={`big${d.status.includes("identity") ? " o" : ""}`} style={{ fontSize: 24 }}>
                  {pct(d.identity)}
                </span>
                <Meter value={d.identity} cutoff={d.cutoffs.identity} warn={d.status.includes("identity")} />
                <span className="s">Run cut-off: {fmt(d.cutoffs.identity)}%</span>
              </div>
            </div>
            <table className="mx tl">
              <thead>
                <tr>
                  <th style={{ width: "30%" }} />
                  <th style={{ width: "40%" }}>Coordinates</th>
                  <th>Length</th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <th scope="row" style={{ fontWeight: 600 }}>
                    Record
                  </th>
                  <td className="mono">{d.start ? `${fmt(d.start)}–${fmt(d.end)} (${d.strand})` : "—"}</td>
                  <td className="mono">{d.length ? `${fmt(d.length)} nt` : "—"}</td>
                </tr>
                <tr>
                  <th scope="row" style={{ fontWeight: 600 }}>
                    Reference
                  </th>
                  <td className="mono">{d.ref_start ? `${fmt(d.ref_start)}–${fmt(d.ref_end)}` : "—"}</td>
                  <td className="mono">{d.ref_length ? `${fmt(d.ref_length)} nt` : "—"}</td>
                </tr>
                <tr>
                  <th scope="row" style={{ fontWeight: 600 }}>
                    Method
                  </th>
                  <td>
                    {d.method === "direct" ? (d.annotation_check ? "Direct + check" : "Direct") : "tblastn"}
                    {d.rescue ? ` · ${d.rescue}` : ""}
                  </td>
                  <td>{d.length && d.ref_length ? `${Math.round((100 * d.length) / d.ref_length)}% of ref.` : "—"}</td>
                </tr>
                {d.raw_start && (d.raw_start !== d.start || d.raw_end !== d.end) && (
                  <tr>
                    <th scope="row" style={{ fontWeight: 600 }}>
                      Raw hit
                    </th>
                    <td className="mono">
                      {fmt(d.raw_start)}–{fmt(d.raw_end)}
                    </td>
                    <td className="s">before the boundary checks</td>
                  </tr>
                )}
                {(d.has_start !== null || d.has_stop !== null) && (
                  <tr>
                    <th scope="row" style={{ fontWeight: 600 }}>
                      Checks
                    </th>
                    <td colSpan={2}>
                      start codon {d.has_start ? "✓" : "✗"} · stop codon {d.has_stop ? "✓" : "✗"} · in frame {d.in_frame ? "✓" : "✗"} ·{" "}
                      {d.internal_stop ? <span className="o-text">stop codon inside the gene ✗ (codon {d.internal_stop})</span> : "no stop inside ✓"}
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
            {d.ref_start !== null && (
              <>
                {d.export ? (
                  <ExportControls x={d.export} busy={busy} action={action} />
                ) : (
                  <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                    <button className={`btn${d.approved ? "" : " p"}`} disabled={!!busy || !d.has_sequence} onClick={() => action("keep")}>
                      {busy === "keep" ? <Spinner /> : null} {d.approved ? "✓ Approved for export · undo" : "Approve for export"}
                    </button>
                    <button className="btn g o" disabled={!!busy} onClick={() => action("exclude")}>
                      {d.excluded ? "Include again" : "Exclude"}
                    </button>
                  </div>
                )}
              </>
            )}
          </section>

          <section className="sec" style={{ flex: "1 1 460px" }}>
            {d.check ? <CheckPanel d={d} rec={rec} busy={busy} action={action} /> : <h2 className="h2">Sequence</h2>}
            {d.nt ? (
              <div className="col" style={{ gap: 6 }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <span className="lbl">{seqKind === "aa" ? `Protein · ${fmt(d.aa?.length ?? 0)} aa` : `Nucleotides · ${fmt(d.nt.length)} nt`}</span>
                  <Seg
                    value={seqKind}
                    onChange={setSeqKind}
                    options={[
                      { value: "aa", label: "aa" },
                      { value: "nt", label: "nt" },
                    ]}
                  />
                </div>
                {(() => {
                  const s = (seqKind === "aa" ? d.aa : d.nt) ?? "";
                  const cut = 600;
                  return (
                    <>
                      <div className="mono code">{allSeq || s.length <= cut ? s : s.slice(0, cut) + "…"}</div>
                      <div style={{ display: "flex", gap: 12 }}>
                        {s.length > cut && (
                          <button className="btn g" style={{ paddingLeft: 0 }} onClick={() => setAllSeq(!allSeq)}>
                            {allSeq ? "Show less" : "Show all"}
                          </button>
                        )}
                        <button
                          className="btn g"
                          style={{ paddingLeft: 0 }}
                          onClick={() => {
                            navigator.clipboard?.writeText(`>${recordId}_${d.label}\n${s}`);
                            toast("Copied as FASTA");
                          }}
                        >
                          Copy as FASTA
                        </button>
                      </div>
                    </>
                  );
                })()}
              </div>
            ) : (
              <p className="s">No sequence for this gene on the record.</p>
            )}
          </section>
          </div>
        </section>
      )}

      {choice && <WhyReference choice={choice} recordId={recordId} />}

      <section className="sec">
        <div className="sec-head">
          <h2 className="h2">All genes on this record</h2>
        </div>
        <div style={{ overflowX: "auto" }}>
          <table className="mx tl">
            <thead>
              <tr>
                <th>Gene</th>
                <th>Status</th>
                <th>Record coordinates</th>
                <th>Identity</th>
                <th>Coverage</th>
                <th>Method</th>
              </tr>
            </thead>
            <tbody>
              {rec.features.map((f: any, i: number) => (
                <tr key={f.name + i} className={`click${f.name === selected ? " sel" : ""}`} onClick={() => pick(f.name)}>
                  <th scope="row" style={{ fontWeight: 600 }}>
                    {f.label}
                    {f.ref ? <sup className="s"> {f.ref}</sup> : null}
                  </th>
                  <td>
                    <StatusTag status={f.status} mark={f.mark} />
                  </td>
                  <td className="mono">{f.start ? `${fmt(f.start)}–${fmt(f.end)} (${f.strand})` : "—"}</td>
                  <td>{pct(f.identity)}</td>
                  <td>{pct(f.coverage)}</td>
                  <td className="s">
                    {f.method}
                    {f.chosen ? " · your choice" : ""}
                    {f.approved ? " · approved" : ""}
                    {f.excluded ? " · left out" : ""}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}

// Is this gene in the FASTA export? One action at a time: Exclude for a gene
// the filters let in, Export anyway for one they leave out, undo for either.
function ExportControls({ x, busy, action }: { x: any; busy: string | null; action: (a: string) => void }) {
  let line: ReactNode;
  let button: ReactNode = null;
  if (x.excluded) {
    line = <span className="xs-out">Left out: excluded by you</span>;
    button = (
      <button className="btn" disabled={!!busy} onClick={() => action("exclude")}>
        {busy === "exclude" ? <Spinner /> : null} Include again
      </button>
    );
  } else if (x.approved) {
    line = x.in ? (
      <span className="xs-in">✓ In the export · approved by you</span>
    ) : (
      <span className="xs-out">Approved, but approved genes are off in the export settings</span>
    );
    button = (
      <button className="btn" disabled={!!busy} onClick={() => action("keep")}>
        {busy === "keep" ? <Spinner /> : null} Undo approval
      </button>
    );
  } else if (x.in) {
    line = <span className="xs-in">✓ In the export</span>;
    button = (
      <button className="btn g o" disabled={!!busy} onClick={() => action("exclude")}>
        {busy === "exclude" ? <Spinner /> : null} Exclude
      </button>
    );
  } else {
    line = <span className="xs-out">Left out: {(x.filters ?? x.reason ?? "").replace(/ · not approved$/, "")}</span>;
    if (x.can_approve) {
      button = (
        <button className="btn p" disabled={!!busy} onClick={() => action("keep")} title="Put it in the export despite the filters">
          {busy === "keep" ? <Spinner /> : null} Export anyway
        </button>
      );
    }
  }
  return (
    <div className="xs">
      {line}
      {button}
    </div>
  );
}

// Where the annotation and tblastn each place the gene, side by side, and
// which one the run uses. Switching is always possible, both ways.
function CheckPanel({ d, busy, action }: { d: any; rec: any; busy: string | null; action: (a: string) => void }) {
  const c = d.check;
  const ann = c.annotation?.start ? c.annotation : null;
  const tbn = c.tblastn?.start ? c.tblastn : null;
  const spans = [c.reference, ann ? [ann.start, ann.end] : null, tbn ? [tbn.start, tbn.end] : null].filter(Boolean) as number[][];
  const lo = Math.min(...spans.map((x) => Math.min(...x))) - 60;
  const hi = Math.max(...spans.map((x) => Math.max(...x))) + 60;
  const same = ann && tbn && tbn.start === ann.start && tbn.end === ann.end;
  const both = ann && tbn;
  const cols = [ann && { key: "annotation", title: "Annotation", p: ann }, tbn && { key: "tblastn", title: "tblastn", p: tbn }].filter(Boolean) as { key: string; title: string; p: any }[];
  const rows: [string, (p: any) => string][] = [
    ["Coordinates", (p) => `${fmt(p.start)}–${fmt(p.end)}`],
    ["Length", (p) => (p.length || (p.start && p.end) ? `${fmt(p.length ?? Math.abs(p.end - p.start) + 1)} nt` : "—")],
    ["Identity", (p) => (p.identity != null ? `${p.identity}%` : "—")],
    ["Coverage", (p) => (p.coverage != null ? `${p.coverage}%` : "—")],
    ["Status", (p) => p.status_label ?? p.status ?? "—"],
  ];
  return (
    <>
      <h2 className="h2">{both || c.can_check ? "Annotation or tblastn" : "Placement"}</h2>
      <div className="col" style={{ gap: 10 }}>
        <div style={{ display: "flex", gap: 12, alignItems: "center" }}>
          <span className="lbl" style={{ width: 92 }}>
            Reference
          </span>
          <SpanTrack lo={lo} hi={hi} span={c.reference} fill="var(--mute)" color="var(--ink)" text={c.reference ? `≈ ${fmt(c.reference[0])}–${fmt(c.reference[1])}` : "not lined up"} />
        </div>
        {(ann || c.in_use === "annotation") && (
          <div style={{ display: "flex", gap: 12, alignItems: "center" }}>
            <span className="lbl" style={{ width: 92 }}>
              Annotation
            </span>
            <SpanTrack lo={lo} hi={hi} span={ann ? [ann.start, ann.end] : null} fill="var(--ink)" color="var(--paper)" text={c.in_use === "annotation" ? "in use" : ""} />
          </div>
        )}
        <div style={{ display: "flex", gap: 12, alignItems: "center" }}>
          <span className="lbl" style={{ width: 92 }}>
            tblastn
          </span>
          <SpanTrack
            lo={lo}
            hi={hi}
            span={tbn ? [tbn.start, tbn.end] : null}
            fill="var(--lift)"
            text={tbn ? (c.in_use === "tblastn" ? "in use" : same ? "same position" : "") : c.can_check ? "not checked yet" : "no placement"}
          />
        </div>
      </div>
      {cols.length > 1 && (
        <table className="mx tl place-cmp">
          <thead>
            <tr>
              <th style={{ width: "26%" }} />
              {cols.map((col) => (
                <th key={col.key}>
                  {col.title} {c.in_use === col.key && <span className="pill f">In use</span>}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map(([label, value]) => {
              const vals = cols.map((col) => value(col.p));
              // a value one side lacks is not a difference
              const known = vals.filter((v) => v !== "—");
              const differs = known.length > 1 && known.some((v) => v !== known[0]);
              return (
                <tr key={label}>
                  <th scope="row" style={{ fontWeight: 600 }}>
                    {label}
                  </th>
                  {vals.map((v, i) => (
                    <td key={cols[i].key} className={`mono${differs ? " diff" : ""}`}>
                      {v}
                    </td>
                  ))}
                </tr>
              );
            })}
          </tbody>
        </table>
      )}
      {(c.lines.length > 0 || c.verdict) && (
        <Banner tone={c.verdict && c.verdict !== "confirmed" ? undefined : "k"}>
          {c.verdict && (
            <>
              Check: <b>{c.verdict.replace(/_/g, " ")}</b>.{" "}
            </>
          )}
          {c.lines.join(" ")}
          {same && d.status.includes("identity") && " The gene is right; the strain is simply distant from the reference. A closer reference would score it higher."}
        </Banner>
      )}
      {(ann || c.can_check || c.action) && (
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
          <button className={`btn${c.in_use === "annotation" ? "" : " p"}`} disabled={c.in_use === "annotation" || !!busy} onClick={() => action("use_annotation")}>
            {c.in_use === "annotation" ? "✓ Using the annotation" : "Use the annotation"}
          </button>
          {c.can_check ? (
            <button className="btn" disabled={!!busy} onClick={() => action("check")}>
              {busy === "check" ? <Spinner /> : null} Compare with tblastn
            </button>
          ) : (
            tbn && !same && (
              <button className={`btn${c.in_use === "tblastn" ? "" : " p"}`} disabled={c.in_use === "tblastn" || c.action !== "use_tblastn" || !!busy} onClick={() => action("use_tblastn")}>
                {c.in_use === "tblastn" ? "✓ Using tblastn" : "Use tblastn"}
              </button>
            )
          )}
          {both && !same && <span className="s">Switch back at any time.</span>}
        </div>
      )}
    </>
  );
}

function WhyReference({ choice, recordId }: { choice: any; recordId: string }) {
  const [help, setHelp] = useState(false);
  const leaning = choice.affinities.filter((a: any) => a.leans);
  const used = choice.fits.find((f: any) => f.ref === choice.chosen);
  const best = [...choice.fits].sort((x: any, y: any) => y.fit - x.fit)[0];
  const others = choice.fits.filter((f: any) => f.ref !== choice.chosen);
  const margin = choice.margin ?? 2;
  const pts = (v: number) => (Math.round(v * 10) / 10).toFixed(1);
  const headline =
    !used || !best
      ? null
      : best.ref === used.ref
        ? `${used.ref} fits best: ${pts(used.fit)}${others.length ? ` vs ${others.map((f: any) => `${pts(f.fit)} for ${f.ref}`).join(", ")}` : ""}.`
        : `${best.ref} fits ${pts(best.fit)}, ${used.ref} ${pts(used.fit)}: within ${fmt(margin)} points, so the main reference ${used.ref} is kept.`;
  const idLine = (a: any) =>
    Object.entries(a.identities ?? {})
      .map(([ref, v]) => `${ref} ${v}%`)
      .join(" · ");
  return (
    <section className="sec">
      <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
        <div className="kick">{recordId} · why this reference</div>
        <button className="qbtn sm" aria-label="How the reference is chosen" aria-haspopup="dialog" onClick={() => setHelp(true)}>
          ?
        </button>
      </div>
      {help && <ChoiceHelp choice={choice} onClose={() => setHelp(false)} />}
      <div className="row" style={{ gap: "24px 48px" }}>
        <div className="col" style={{ flex: "1 1 360px", gap: 10 }}>
          {headline && <p className="p" style={{ margin: 0 }}>{headline}</p>}
          <table className="mx tl">
            <thead>
              <tr>
                <th style={{ width: "12%" }}>Ref</th>
                <th style={{ width: "20%" }}>Fit · 0–100</th>
                <th style={{ width: "22%" }}>Genes</th>
                <th>Protein identity</th>
              </tr>
            </thead>
            <tbody>
              {choice.fits.map((f: any) => (
                <tr key={f.ref}>
                  <td className="rf">{f.ref}</td>
                  <td>{f.ref === choice.chosen ? <b>{pts(f.fit)}</b> : pts(f.fit)}</td>
                  <td title="Genes that pass the run's cut-offs, of the genes compared">
                    {f.passed} of {f.expected}
                  </td>
                  <td>
                    {pct(f.identity)} {f.ref === choice.chosen && <span className="pill f">Used</span>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <span className="s">
            {choice.basis === "annotation" ? "Compared on the record’s own annotated genes." : "Compared on the genes tblastn placed against each reference."} Another reference is used only when it fits at least {fmt(margin)} points better.
          </span>
        </div>
        <div className="col" style={{ flex: "1 1 320px", gap: 6 }}>
          <span className="h3">Gene by gene</span>
          <span className="s">Which reference each gene’s protein is closer to, and by how many identity points.</span>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
            {choice.affinities.length === 0 && <span className="s">Not enough genes placed against two references.</span>}
            {choice.affinities.map((a: any) => (
              <span key={a.gene} className={`pill${a.closest !== choice.chosen && a.leans ? " o" : a.leans ? "" : " g"}`} title={`${a.label}: ${idLine(a)}${a.leans ? "" : " · too close to call"}`}>
                {a.label} · {a.closest} +{pts(a.gap)}
              </span>
            ))}
          </div>
          {choice.affinities.length > 0 && <span className="s">Outlined: clearly closer · grey: too close to call · orange: closer to a reference this record does not use.</span>}
          {choice.elsewhere.length > 0 ? (
            <p className="p">
              {choice.elsewhere.join(", ")} {choice.elsewhere.length > 1 ? "are" : "is"} clearly closer to another reference. Worth a look; not a recombination test.
            </p>
          ) : leaning.length > 0 ? (
            <p className="s">Every gene that clearly leans to one reference leans to {choice.chosen}.</p>
          ) : (
            choice.affinities.length > 0 && <p className="s">No gene leans clearly to one reference.</p>
          )}
          {choice.added > 0 && <p className="s">{choice.added} gene(s) came from another reference.</p>}
        </div>
      </div>
    </section>
  );
}

function ChoiceHelp({ choice, onClose }: { choice: any; onClose: () => void }) {
  const margin = choice.margin ?? 2;
  const used = choice.fits.find((f: any) => f.ref === choice.chosen) ?? choice.fits[0];
  // an example from this record: its gene with the widest gap
  const ex = [...choice.affinities].sort((x: any, y: any) => y.gap - x.gap)[0];
  const exNext = ex ? Object.keys(ex.identities ?? {}).find((r) => r !== ex.closest) : null;
  const example = ex && exNext && ex.gap > 0 ? `“${ex.label} · ${ex.closest} +${ex.gap.toFixed(1)}” = ${ex.label} is ${ex.gap.toFixed(1)} points more identical to ${ex.closest} than to ${exNext}` : null;
  return (
    <Dialog title="How the reference is chosen" onClose={onClose} width={560}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
        <h2 className="h2">How the reference is chosen</h2>
        <button className="btn g" onClick={onClose} aria-label="Close">
          Close
        </button>
      </div>
    <div className="help-box">
      <div>
        <b>Fit · 0–100</b>
        <p>
          How much of each reference’s proteins the record carries, weighted by how identical they are: the sum over genes of protein length × coverage × identity, divided by the total protein length.{" "}
          {choice.basis === "annotation"
            ? "This record is annotated, so its genes are translated and aligned to each reference’s protein of the same name."
            : "This record has no usable annotation, so it is lifted with tblastn against every reference."}{" "}
          A gene a reference lacks counts as zero; one it cuts differently scores lower.
        </p>
      </div>
      <div>
        <b>Which reference is used</b>
        <p>
          The main reference (A) stays unless another fits at least {fmt(margin)} points better. References a point or two apart lift a record the same way, and switching on that noise would only mix their gene-boundary conventions.
        </p>
      </div>
      <div>
        <b>Genes and protein identity</b>
        <p>
          “{used?.passed} of {used?.expected}” counts the genes compared that pass the run’s coverage and identity cut-offs. Protein identity is their average, weighted by length. Replicase proteins over {fmt(choice.long_aa ?? 1500)} aa (ORF1a, ORF1ab) are left out when shorter genes are there: they carry the same signal and take far longer to align.
        </p>
      </div>
      <div>
        <b>Gene by gene</b>
        <p>
          Each gene’s protein identity to every reference; the pill names the closest one and the gap to the next, in identity points{example ? ` (${example})` : ""}. Hover a pill for every value. A gap counts only above {fmt(choice.lean_points ?? 1)} point and {fmt(choice.lean_residues ?? 3)} amino acids, so a short gene needs a wider one. This marks genes worth a look; it does not choose the reference and is not a recombination test.
        </p>
      </div>
    </div>
    </Dialog>
  );
}
