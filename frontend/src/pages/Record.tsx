// Results · the selected record and gene, opened under the matrix on the
// Results page (R1 on the design canvas): the two-track genome map, the gene
// detail with its annotation check (C09) and "why this reference" (C10).
// Nothing here changes the URL by itself, so the page never jumps.
import { ReactNode, useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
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
  // Draw the map at the panel's width, so its labels keep their real size.
  const mapBox = useRef<HTMLDivElement>(null);
  const [mapW, setMapW] = useState<number>();
  useLayoutEffect(() => {
    const el = mapBox.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => setMapW(Math.round(e.contentRect.width)));
    ro.observe(el);
    return () => ro.disconnect();
  });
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
        <div ref={mapBox}>
        <RecordMap
          W={mapW ? Math.max(600, mapW) : undefined}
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
        </div>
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
          <div className="gene-cols">
            <div className="col" style={{ gap: 14, minWidth: 0 }}>
              <div style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap" }}>
                <span className={`pill ${d.mark === "l" || d.mark === "n" ? "o" : d.mark === "x" || d.mark === "q" ? "g" : ""}`} title={STATUS_HELP[d.status]}>
                  {statusLabel(d.status, d.mark)}
                </span>
                {d.ref && <span className="pill g">from reference {d.ref}</span>}
                {d.source_name && d.source_name !== d.label && <span className="s">annotated as “{d.source_name}”</span>}
              </div>
              {(d.mark === "l" || d.mark === "n") && (boundaryReason(d) ?? STATUS_HELP[d.status]) && (
                <p className="s o-text" style={{ margin: 0 }}>
                  {boundaryReason(d) ?? STATUS_HELP[d.status]}
                </p>
              )}
              <div className="col" style={{ gap: 8 }}>
                {(
                  [
                    ["Coverage", d.coverage, d.cutoffs.coverage, d.status.includes("coverage")],
                    ["Identity", d.identity, d.cutoffs.identity, d.status.includes("identity")],
                  ] as [string, number, number, boolean][]
                ).map(([label, value, cut, warn]) => (
                  <div key={label} className="gene-stat" title={`Run cut-off: ${fmt(cut)}%`}>
                    <span className="lbl">{label}</span>
                    <span className={`big${warn ? " o" : ""}`}>{pct(value)}</span>
                    <Meter value={value} cutoff={cut} warn={warn} />
                  </div>
                ))}
              </div>
              <table className="mx tl gene-facts">
                <tbody>
                  <tr>
                    <th scope="row">Record</th>
                    <td className="mono">{d.start ? `${fmt(d.start)}–${fmt(d.end)} (${d.strand})` : "—"}</td>
                    <td className="s">{d.length ? `${fmt(d.length)} nt` : ""}</td>
                  </tr>
                  <tr>
                    <th scope="row">Reference</th>
                    <td className="mono">{d.ref_start ? `${fmt(d.ref_start)}–${fmt(d.ref_end)}` : "—"}</td>
                    <td className="s">{d.ref_length ? `${fmt(d.ref_length)} nt` : ""}</td>
                  </tr>
                  <tr>
                    <th scope="row">Method</th>
                    <td>
                      {d.method === "direct" ? (d.annotation_check ? "Direct + check" : "Direct") : "tblastn"}
                      {d.rescue ? ` · ${d.rescue}` : ""}
                    </td>
                    <td className="s">{d.length && d.ref_length ? `${Math.round((100 * d.length) / d.ref_length)}% of ref.` : ""}</td>
                  </tr>
                  {d.raw_start && (d.raw_start !== d.start || d.raw_end !== d.end) && (
                    <tr>
                      <th scope="row">Raw hit</th>
                      <td className="mono">
                        {fmt(d.raw_start)}–{fmt(d.raw_end)}
                      </td>
                      <td className="s">before checks</td>
                    </tr>
                  )}
                </tbody>
              </table>
              {(d.has_start !== null || d.has_stop !== null) && (
                <div className="col" style={{ gap: 6 }}>
                  <div className="chips">
                    {(
                      [
                        [d.status === "ok_no_start_codon" ? "no start, as in ref." : "start", d.status === "ok_no_start_codon" ? null : d.has_start],
                        [d.status === "ok_no_stop_codon" ? "no stop, as in ref." : "stop", d.status === "ok_no_stop_codon" ? null : d.has_stop],
                        ["frame", d.in_frame],
                        [d.internal_stop ? `stop inside (codon ${fmt(d.internal_stop)})` : "no stop inside", !d.internal_stop],
                      ] as [string, boolean | null][]
                    ).map(([label, ok]) => (
                      <span key={label} className={`chip${ok === false ? " bad" : ""}`}>
                        {label} {ok === null ? "" : ok ? "✓" : "✗"}
                      </span>
                    ))}
                  </div>
                  <StopNote d={d} />
                </div>
              )}
              {d.ref_start !== null &&
                (d.export ? (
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
                ))}
            </div>

            <GeneTabs
              d={d}
              rec={rec}
              busy={busy}
              action={action}
              variantsUrl={d.has_sequence && d.ref_start !== null ? `/runs/${run.id}/records/${encodeURIComponent(recordId)}/genes/${encodeURIComponent(d.name)}/variants` : null}
              sequence={
                d.nt ? (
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
                )
              }
            />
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
              {[...rec.features]
                // in record order; genes not placed on the record go last, in reference order
                .sort((a: any, b: any) => (a.start ?? Infinity) - (b.start ?? Infinity) || (a.ref_start ?? Infinity) - (b.ref_start ?? Infinity))
                .map((f: any, i: number) => (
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
function CheckPanel({ d, busy, action, heading = true }: { d: any; rec: any; busy: string | null; action: (a: string) => void; heading?: boolean }) {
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
      {heading && <h2 className="h2">{both || c.can_check ? "Annotation or tblastn" : "Placement"}</h2>}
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
        </div>
      )}
    </>
  );
}

function WhyReference({ choice }: { choice: any; recordId: string }) {
  const [open, setOpen] = useState(false);
  const pts = (v: number) => (Math.round(v * 10) / 10).toFixed(1);
  const fits: any[] = choice.fits;
  const used = fits.find((f) => f.ref === choice.chosen);
  const next = fits.filter((f) => f.ref !== choice.chosen).sort((x, y) => y.fit - x.fit)[0];
  // genes clearly closer to a reference this record does not use
  const elsewhere = (choice.affinities as any[]).filter((a) => a.leans && a.closest !== choice.chosen);
  if (!used) return null;
  return (
    <section className="sec why">
      <div className="why-line">
        <span className="lbl">Reference</span>
        <span className="why-ref">
          <b>{used.ref}</b>
          <span className="mono">{used.label}</span>
        </span>
        <span className="s">
          fit <b className="mono" style={{ color: "var(--ink)" }}>{pts(used.fit)}</b>
          {next ? (
            <>
              {" "}
              · next {next.ref} <span className="mono">{pts(next.fit)}</span>
            </>
          ) : null}{" "}
          · of {fits.length} references
        </span>
        {elsewhere.map((a) => (
          <span key={a.gene} className="why-tag">
            {a.label} closer to {a.closest}
          </span>
        ))}
        <button className="btn sm why-toggle" aria-expanded={open} onClick={() => setOpen(!open)}>
          {open ? "Hide details ▴" : "Details ▾"}
        </button>
      </div>
      {open && (
        <div className="col" style={{ gap: 8 }}>
          <div style={{ overflowX: "auto" }}>
            <table className="why-table">
              <thead>
                <tr className="group">
                  <th colSpan={3} />
                  <th colSpan={choice.affinities.length}>Protein identity, by gene</th>
                </tr>
                <tr>
                  <th className="ref">Reference</th>
                  <th>
                    Fit <span className="s">0–100</span>
                  </th>
                  <th className="sep">Genes</th>
                  {(choice.affinities as any[]).map((a) => (
                    <th key={a.gene}>{a.label}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {fits.map((f) => {
                  const on = f.ref === choice.chosen;
                  const topFit = f.fit === Math.max(...fits.map((x) => x.fit));
                  return (
                    <tr key={f.ref} className={on ? "on" : ""}>
                      <th scope="row" className="ref">
                        <span className="why-refcell">
                          <b>{f.ref}</b>
                          <span className="mono">{f.label}</span>
                          {on && <span className="pill f">used</span>}
                        </span>
                      </th>
                      <td className={topFit ? "best" : "dim"}>{pts(f.fit)}</td>
                      <td className="dim sep">
                        {f.passed}/{f.expected}
                      </td>
                      {(choice.affinities as any[]).map((a) => {
                        const v = a.identities?.[f.ref];
                        const vals = fits.map((x) => a.identities?.[x.ref]).filter((x) => x != null) as number[];
                        const lean = a.leans && a.closest === f.ref;
                        const cls = lean ? (on ? "best" : "other") : v != null && v < Math.max(...vals) ? "dim" : "";
                        return (
                          <td key={a.gene} className={cls}>
                            {v == null ? "—" : `${v.toFixed(1)}%`}
                          </td>
                        );
                      })}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <span className="s">
            Bold: clearly closest (≥ {fmt(choice.lean_points ?? 1)} point and {fmt(choice.lean_residues ?? 3)} aa) · <span className="o-text">orange</span>: closest is not the reference in use · switching needs +{fmt(choice.margin ?? 2)} fit
            {choice.affinities.some((a: any) => fits.some((f) => a.identities?.[f.ref] == null)) ? " · — not placed" : ""}
            {choice.added > 0 ? ` · ${choice.added} gene(s) taken from another reference` : ""}
          </span>
        </div>
      )}
    </section>
  );
}

function StopNote({ d }: { d: any }) {
  if (d.status !== "invalid_boundaries" || !d.has_start || d.has_stop || !d.start || !d.end) return null;
  if (d.first_stop_end == null) return <span className="s">No in-frame stop before the record ends.</span>;
  const plus = d.strand !== "-";
  const expected = d.ref_length ? (plus ? d.start + d.ref_length - 1 : d.end - d.ref_length + 1) : null;
  const past = expected != null ? (plus ? d.first_stop_end - expected : expected - d.first_stop_end) : null;
  return (
    <span className="s">
      Next in-frame stop at <span className="mono">{fmt(d.first_stop_end)}</span>
      {past != null && past !== 0 ? `, ${fmt(Math.abs(past))} nt ${past > 0 ? "past" : "before"} the reference end` : ""}.
    </span>
  );
}

const VARIANT_KIND: Record<string, string> = {
  substitution: "Substitution",
  insertion: "Insertion",
  deletion: "Deletion",
  stop_gained: "Early stop",
  frameshift: "Frameshift",
  starts_late: "Starts late",
  ends_early: "Ends early",
  starts_early: "Starts early",
  ends_late: "Ends late",
};
const VARIANT_PLURAL: Record<string, string> = {
  substitution: "substitutions",
  insertion: "insertions",
  deletion: "deletions",
  stop_gained: "early stops",
  frameshift: "frameshifts",
};
const SERIOUS = new Set(["frameshift", "stop_gained"]);

function useVariants(url: string | null, stamp: string) {
  const [v, setV] = useState<any>(null);
  useEffect(() => {
    let live = true;
    setV(null);
    if (!url) return;
    api
      .get(url)
      .then((out: any) => live && setV(out))
      .catch((e) => live && setV({ variants: [], summary: {}, reason: `Could not compare: ${e.message}` }));
    return () => {
      live = false;
    };
  }, [url, stamp]);
  return v;
}

type GeneTab = "placement" | "variants" | "sequence";

// The gene's evidence, one tab at a time: where it sits, what changed, the sequence.
function GeneTabs(props: { d: any; rec: any; busy: string | null; action: (a: string) => void; variantsUrl: string | null; sequence: ReactNode }) {
  const { d } = props;
  const v = useVariants(props.variantsUrl, `${d.status}:${d.start}:${d.end}`);
  const [picked, setPicked] = useState<GeneTab | null>(null);
  const tabs = ([d.check ? "placement" : null, props.variantsUrl ? "variants" : null, "sequence"].filter(Boolean) as GeneTab[]);
  const fallback: GeneTab = d.check && (d.mark === "l" || d.mark === "n") ? "placement" : props.variantsUrl ? "variants" : tabs[0];
  const tab = picked && tabs.includes(picked) ? picked : fallback;
  const n = v?.variants?.length;
  const serious = (v?.variants ?? []).some((x: any) => SERIOUS.has(x.kind));
  const label = (t: GeneTab) =>
    t === "placement" ? "Placement" : t === "sequence" ? "Sequence" : (
      <>
        Variants{n != null ? ` · ${fmt(n)}` : ""}
        {serious && <span className="tab-dot" aria-label="frameshift or early stop" />}
      </>
    );
  return (
    <div className="col" style={{ gap: 14, minWidth: 0 }}>
      <div className="tabs sm" role="tablist">
        {tabs.map((t) => (
          <button key={t} role="tab" aria-selected={tab === t} className={tab === t ? "on" : ""} onClick={() => setPicked(t)}>
            {label(t)}
          </button>
        ))}
      </div>
      {tab === "placement" && d.check && <CheckPanel d={d} rec={props.rec} busy={props.busy} action={props.action} heading={false} />}
      {tab === "variants" && <VariantsPanel v={v} gene={d.label} />}
      {tab === "sequence" && props.sequence}
    </div>
  );
}

// Protein differences of this gene against its reference gene.
function VariantsPanel({ v, gene }: { v: any; gene: string }) {
  const [all, setAll] = useState(false);
  useEffect(() => setAll(false), [v]);
  // frameshifts and early stops first: they change the protein the most
  const raw: any[] = v?.variants ?? [];
  const list = [...raw.filter((x) => SERIOUS.has(x.kind)), ...raw.filter((x) => !SERIOUS.has(x.kind))];
  const shown = all ? list : list.slice(0, 8);
  const counts = Object.entries(v?.summary ?? {}).map(([k, n]: [string, any]) => `${fmt(n)} ${n === 1 ? (VARIANT_KIND[k] ?? k).toLowerCase() : VARIANT_PLURAL[k] ?? (VARIANT_KIND[k] ?? k).toLowerCase()}`);
  const ref = v?.letter ? `${v.letter} · ${v.reference}` : v?.reference;
  if (!v)
    return (
      <span className="s">
        <Spinner /> Comparing proteins…
      </span>
    );
  if (v.reason) return <span className="s">{v.reason}</span>;
  if (!list.length) return <span className="s">Same protein as the reference{ref ? ` (${ref})` : ""}, {fmt(v.ref_aa)} aa.</span>;
  return (
    <div className="col" style={{ gap: 10 }}>
      <span className="p">
        {counts.join(" · ")} <span className="s">vs {ref}</span>
      </span>
      <ProteinTrack v={v} />
      <table className="mx tl var-table">
        <tbody>
          {shown.map((x, i) => (
            <tr key={i}>
              <td className={`mono${SERIOUS.has(x.kind) ? " o-text" : ""}`} style={{ width: "24%", fontWeight: SERIOUS.has(x.kind) ? 700 : undefined }}>
                {x.label}
              </td>
              <td className="s">
                {SERIOUS.has(x.kind) || !["substitution"].includes(x.kind) ? `${VARIANT_KIND[x.kind] ?? x.kind}` : ""}
                {SERIOUS.has(x.kind) || !["substitution"].includes(x.kind) ? " · " : ""}
                {x.note ||
                  (x.kind === "substitution"
                    ? `aa ${fmt(x.ref_pos)}`
                    : x.kind === "deletion"
                      ? `${fmt(x.ref.length)} aa missing`
                      : x.kind === "insertion"
                        ? `${fmt(x.alt.length)} aa extra`
                        : x.kind === "stop_gained"
                          ? `stop at aa ${fmt(x.ref_pos)} of ${fmt(v.ref_aa)}`
                          : "")}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {list.length > 8 && (
        <button className="btn g" style={{ paddingLeft: 0, alignSelf: "flex-start" }} onClick={() => setAll(!all)}>
          {all ? "Show fewer" : `Show all ${fmt(list.length)}`}
        </button>
      )}
    </div>
  );
}

// The reference protein as a line: a tick per difference, the part an early
// stop, a frameshift or a partial record loses drawn dashed.
function ProteinTrack({ v }: { v: any }) {
  const len = Math.max(1, v.ref_aa);
  const at = (p: number) => `${Math.max(0, Math.min(100, ((p - 0.5) / len) * 100))}%`;
  const lost: { from: number; to: number; serious: boolean }[] = [];
  const ticks: { pos: number; kind: string; label: string }[] = [];
  for (const x of v.variants as any[]) {
    if (x.kind === "stop_gained" || x.kind === "frameshift") {
      ticks.push({ pos: x.ref_pos, kind: "serious", label: x.label });
      // the protein ends at an early stop; after a frameshift it is read in the wrong frame
      lost.push({ from: x.ref_pos, to: len, serious: true });
    } else if (x.kind === "ends_early") lost.push({ from: x.ref_pos, to: len, serious: false });
    else if (x.kind === "starts_late") lost.push({ from: 1, to: x.ref.length, serious: false });
    else if (x.kind === "insertion" || x.kind === "deletion") ticks.push({ pos: x.ref_pos, kind: "indel", label: x.label });
    else if (x.kind === "substitution") ticks.push({ pos: x.ref_pos, kind: "sub", label: x.label });
  }
  const first = ticks.find((t) => t.kind === "serious");
  return (
    <div className="ptrack" aria-hidden="true">
      <div className="ptrack-line">
        {lost.map((l, i) => (
          <span key={i} className={`ptrack-lost${l.serious ? " o" : ""}`} style={{ left: at(l.from), width: `calc(${at(l.to + 1)} - ${at(l.from)})` }} />
        ))}
        {ticks.map((t, i) => (
          <i key={i} className={`ptrack-tick ${t.kind}`} style={{ left: at(t.pos) }} title={t.label} />
        ))}
        {first && (
          <span className="ptrack-label" style={{ left: at(first.pos), transform: first.pos / len > 0.8 ? "translateX(-100%)" : first.pos / len < 0.2 ? "none" : "translateX(-50%)" }}>
            {first.label}
          </span>
        )}
      </div>
      <div className="ptrack-axis">
        <span>1</span>
        <span>{fmt(len)} aa</span>
      </div>
    </div>
  );
}

// Invalid boundary: say which check failed instead of listing them all.
function boundaryReason(d: any): string | null {
  if (d.status !== "invalid_boundaries") return null;
  const out: string[] = [];
  if (d.has_start === false) out.push("No ATG start codon");
  if (d.has_stop === false) {
    const far = d.first_stop_end == null || (d.ref_length && d.start && d.end && Math.abs(d.first_stop_end - (d.strand === "-" ? d.end - d.ref_length + 1 : d.start + d.ref_length - 1)) >= 30);
    out.push(far && d.has_start ? "No stop codon at the end: likely frameshift" : "No stop codon at the end");
  }
  if (d.in_frame === false) out.push("Length not a multiple of 3");
  if (d.internal_stop) out.push(`Stop codon inside the gene (codon ${fmt(d.internal_stop)})`);
  return out.length ? out.join(" · ") + "." : null;
}
