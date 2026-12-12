// Results · gene detail and annotation check (C09), with the multi-reference
// "why this reference" panel (C10).
import { useCallback, useEffect, useMemo, useState } from "react";
import { api, fmt, pct } from "../api";
import { useChrome } from "../App";
import { RecordMap, SpanTrack, zoomControls, type View } from "../maps";
import { HEALTH_LABEL, STATUS_HELP, statusLabel } from "../status";
import { Banner, Check, Meter, Seg, Spinner, StatusTag, useAction, useToast } from "../ui";
import { Loading } from "./Names";
import type { RunState } from "./Run";

export function RecordPage({ run, recordId, gene, go }: { run: RunState; recordId: string; gene?: string; go: (p: string) => void }) {
  const [rec, setRec] = useState<any>(null);
  const [detail, setDetail] = useState<any>(null);
  const [summary, setSummary] = useState<any>(null);
  const [aligned, setAligned] = useState(true);
  const [view, setView] = useState<View>(null);
  const [seqKind, setSeqKind] = useState<"aa" | "nt">("aa");
  const [allSeq, setAllSeq] = useState(false);
  const { busy, run: act } = useAction();
  const toast = useToast();
  const chrome = useChrome();
  useEffect(() => chrome({ guide: "record" }), [chrome]);

  const loadRecord = useCallback(() => api.get(`/runs/${run.id}/records/${encodeURIComponent(recordId)}`).then(setRec), [run.id, recordId]);
  useEffect(() => {
    setRec(null);
    setView(null);
    loadRecord().catch((e) => toast(e.message, "e"));
  }, [loadRecord, toast]);
  useEffect(() => {
    api.get(`/runs/${run.id}/results`).then(setSummary).catch(() => {});
  }, [run.id]);

  // The gene to open: the one asked for, else the first that needs a look.
  const selected = useMemo(() => {
    if (!rec) return null;
    if (gene && rec.features.some((f: any) => f.name === gene)) return gene;
    const look = rec.features.find((f: any) => f.mark === "l" || f.mark === "n");
    return (look ?? rec.features.find((f: any) => f.ref_start !== null) ?? rec.features[0])?.name ?? null;
  }, [rec, gene]);

  useEffect(() => {
    if (!selected) return setDetail(null);
    setAllSeq(false);
    api.get(`/runs/${run.id}/records/${encodeURIComponent(recordId)}/genes/${encodeURIComponent(selected)}`).then(setDetail).catch((e) => toast(e.message, "e"));
  }, [run.id, recordId, selected, toast]);

  const pick = (name: string) => go(`run/record/${encodeURIComponent(recordId)}/${encodeURIComponent(name)}`);

  const look = useMemo(() => {
    if (!summary) return [];
    const seen = new Set<string>();
    const out: { record: string; gene: string; text: string }[] = [];
    for (const f of summary.flags) {
      if (seen.has(f.record)) continue;
      seen.add(f.record);
      out.push({ record: f.record, gene: f.gene, text: `${f.label} ${f.status.includes("identity") && f.identity != null ? Math.round(f.identity) + "%" : statusLabel(f.status, "l").toLowerCase()}` });
    }
    for (const r of summary.records) {
      if (out.length >= 12) break;
      if (!seen.has(r.id) && (r.health === "partial" || r.health === "failed" || r.health === "no_genes")) {
        seen.add(r.id);
        out.push({ record: r.id, gene: "", text: HEALTH_LABEL[r.health].toLowerCase() });
      }
    }
    return out;
  }, [summary]);
  const order: string[] = useMemo(() => (look.length ? look.map((l) => l.record) : summary?.records.map((r: any) => r.id) ?? []), [look, summary]);
  const at = order.indexOf(recordId);
  const step = (d: number) => {
    const next = order[(at + d + order.length) % order.length];
    const l = look.find((x) => x.record === next);
    go(`run/record/${encodeURIComponent(next)}${l?.gene ? "/" + encodeURIComponent(l.gene) : ""}`);
  };

  const action = (name: string) =>
    act(name, async () => {
      const out = await api.post(`/runs/${run.id}/records/${encodeURIComponent(recordId)}/genes/${encodeURIComponent(selected!)}/${name}`);
      toast(out.message, out.ok ? undefined : "e");
      setDetail(out.gene);
      await loadRecord();
    });

  if (!rec) return <Loading />;
  const lo = aligned ? Math.min(1, rec.placement.offset + 1) : 1;
  const hi = aligned ? Math.max(rec.reference.length, rec.length + rec.placement.offset) : Math.max(rec.reference.length, rec.length);
  const zc = zoomControls(view, setView, lo, hi);
  const review = rec.features.filter((f: any) => f.mark === "l" || f.mark === "n").length;
  const d = detail && detail.name === selected ? detail : null;
  const choice = rec.choice;

  return (
    <main className="wrap">
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 12 }}>
        <div className="s">
          <a href="#/run/results" onClick={(e) => (e.preventDefault(), go("run/results"))}>
            Results
          </a>{" "}
          / {recordId} / <b style={{ color: "var(--ink)" }}>{d?.label ?? selected}</b>
        </div>
        <div style={{ display: "flex", gap: 10, flexWrap: "wrap", alignItems: "center" }}>
          {look.length > 0 && <span className="pill o">Worth a look · {look.length}</span>}
          <button className="btn" disabled={order.length < 2} onClick={() => step(-1)}>
            ← Previous
          </button>
          <button className="btn" disabled={order.length < 2} onClick={() => step(1)}>
            Next →
          </button>
        </div>
      </div>

      <header className="col" style={{ gap: 6 }}>
        <h1 className="h1">{recordId}</h1>
        <p className="s">
          {fmt(rec.length)} bp · {rec.annotated ? "annotated record" : "no annotation"} · {rec.placed} of {rec.expected} genes placed
          {review > 0 ? ` · ${review} to review` : ""}
          {rec.reference.letter ? ` · reference ${rec.reference.letter} · ${rec.reference.label}` : ""}
          {rec.description ? ` · ${rec.description}` : ""}
        </p>
        {rec.error && (
          <Banner tone="e">
            <b>This record failed:</b> {rec.error}
          </Banner>
        )}
      </header>

      <section className="sec">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", flexWrap: "wrap", gap: 8 }}>
          <h2 className="h2">Genome map</h2>
          <span className="s">Drag to pan · Ctrl + scroll to zoom · double-click to zoom in</span>
        </div>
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
          {look.length > 0 && (
            <>
              <span className="s" style={{ marginLeft: "auto" }}>
                Worth a look:
              </span>
              {look.slice(0, 4).map((l) => (
                <button key={l.record} className={`pill ${l.record === recordId ? "f" : "g"}`} onClick={() => go(`run/record/${encodeURIComponent(l.record)}${l.gene ? "/" + encodeURIComponent(l.gene) : ""}`)}>
                  {l.record} · {l.text}
                </button>
              ))}
            </>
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
          Ribbons join each reference gene to where it landed. Click a gene, a ribbon or a row below to open it.{rec.placement.flipped ? " This record is the reverse complement of the reference; aligned view draws it mirrored." : ""}
        </div>
      </section>

      {d && (
        <div className="row" style={{ gap: "40px 48px" }}>
          <section className={`sec${d.mark === "l" || d.mark === "n" ? " o" : ""}`} style={{ flex: "1 1 460px" }}>
            <div style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap" }}>
              <h2 className="h2">{d.label}</h2>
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
                <span className={`big${d.status.includes("coverage") ? " o" : ""}`} style={{ fontSize: 34 }}>
                  {pct(d.coverage)}
                </span>
                <Meter value={d.coverage} cutoff={d.cutoffs.coverage} warn={d.status.includes("coverage")} />
                <span className="s">Run cut-off: {fmt(d.cutoffs.coverage)}%</span>
              </div>
              <div className="col" style={{ gap: 6 }}>
                <span className="lbl">Identity</span>
                <span className={`big${d.status.includes("identity") ? " o" : ""}`} style={{ fontSize: 34 }}>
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
                      start codon {d.has_start ? "✓" : "✗"} · stop codon {d.has_stop ? "✓" : "✗"} · in frame {d.in_frame ? "✓" : "✗"}
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
            {d.ref_start !== null && (
              <>
                <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                  <button className={`btn${d.approved ? "" : " p"}`} disabled={!!busy || !d.has_sequence} onClick={() => action("keep")}>
                    {busy === "keep" ? <Spinner /> : null} {d.approved ? `Kept as ${d.label} · undo` : `Keep as ${d.label}`}
                  </button>
                  <button className="btn" disabled={!!busy} onClick={() => action("relift")}>
                    {busy === "relift" ? <Spinner /> : null} Re-lift with tblastn
                  </button>
                  <button className="btn g o" disabled={!!busy} onClick={() => action("exclude")}>
                    {d.excluded ? "Include again" : "Exclude"}
                  </button>
                </div>
                <label style={{ display: "flex", gap: 10, alignItems: "center", fontSize: 14 }}>
                  <Check on={d.approved} disabled={!d.has_sequence || !!busy} onChange={() => action("keep")} label="Approve for FASTA export" /> Approve for FASTA export
                  {d.excluded && <span className="s"> · left out of the export</span>}
                </label>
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
      )}

      {choice && <WhyReference choice={choice} recordId={recordId} />}

      <section className="sec">
        <h2 className="h3">All genes on this record</h2>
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
    </main>
  );
}

function CheckPanel({ d, rec, busy, action }: { d: any; rec: any; busy: string | null; action: (a: string) => void }) {
  const c = d.check;
  const spans = [c.reference, c.annotation?.start ? [c.annotation.start, c.annotation.end] : null, c.tblastn?.start ? [c.tblastn.start, c.tblastn.end] : null].filter(Boolean) as number[][];
  const lo = Math.min(...spans.map((s) => Math.min(...s))) - 60;
  const hi = Math.max(...spans.map((s) => Math.max(...s))) + 60;
  const same = c.tblastn && c.annotation && c.tblastn.start === c.annotation.start && c.tblastn.end === c.annotation.end;
  return (
    <>
      <h2 className="h2">Annotation check</h2>
      <p className="p">Where each places {d.label} on this record:</p>
      <div className="col" style={{ gap: 10 }}>
        <div style={{ display: "flex", gap: 12, alignItems: "center" }}>
          <span className="lbl" style={{ width: 92 }}>
            Reference
          </span>
          <SpanTrack lo={lo} hi={hi} span={c.reference} fill="var(--mute)" color="var(--ink)" text={c.reference ? `≈ ${fmt(c.reference[0])}–${fmt(c.reference[1])}` : "not lined up"} />
        </div>
        <div style={{ display: "flex", gap: 12, alignItems: "center" }}>
          <span className="lbl" style={{ width: 92 }}>
            Annotation
          </span>
          <SpanTrack
            lo={lo}
            hi={hi}
            span={c.annotation?.start ? [c.annotation.start, c.annotation.end] : null}
            fill="var(--ink)"
            color="var(--paper)"
            text={`${c.in_use === "annotation" ? "in use · " : ""}${c.annotation?.identity != null ? c.annotation.identity + "% identity" : ""}`}
          />
        </div>
        <div style={{ display: "flex", gap: 12, alignItems: "center" }}>
          <span className="lbl" style={{ width: 92 }}>
            tblastn
          </span>
          <SpanTrack
            lo={lo}
            hi={hi}
            span={c.tblastn?.start ? [c.tblastn.start, c.tblastn.end] : null}
            fill="var(--lift)"
            text={c.tblastn ? `${c.in_use === "tblastn" ? "in use · " : same ? "same position · " : ""}${c.tblastn.identity != null ? c.tblastn.identity + "%" : ""}` : c.can_check ? "not checked yet" : "no placement"}
          />
        </div>
      </div>
      {(c.lines.length > 0 || c.verdict) && (
        <Banner tone={c.verdict && c.verdict !== "confirmed" ? undefined : "k"}>
          {c.verdict && (
            <>
              Check: <b>{c.verdict.replace(/_/g, " ")}</b>.{" "}
            </>
          )}
          {c.lines.join(" ")}
          {same && d.status.includes("identity") && " The gene is right; the strain is simply distant from the reference — a closer reference would score it higher."}
        </Banner>
      )}
      <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
        <button className="btn p" disabled={c.in_use === "annotation" || !!busy} onClick={() => action("use_annotation")}>
          {c.in_use === "annotation" ? "Use the annotation · in use" : "Use the annotation"}
        </button>
        {c.can_check ? (
          <button className="btn" disabled={!!busy} onClick={() => action("check")}>
            {busy === "check" ? <Spinner /> : null} Check with tblastn
          </button>
        ) : (
          <button className="btn" disabled={c.in_use === "tblastn" || c.action !== "use_tblastn" || !!busy} onClick={() => action("use_tblastn")}>
            {c.in_use === "tblastn" ? "Use tblastn · in use" : "Use tblastn"}
          </button>
        )}
      </div>
    </>
  );
}

function WhyReference({ choice, recordId }: { choice: any; recordId: string }) {
  const leaning = choice.affinities.filter((a: any) => a.leans);
  return (
    <section className="sec">
      <div className="kick">{recordId} · why this reference</div>
      <div className="row" style={{ gap: "24px 48px" }}>
        <div style={{ flex: "1 1 360px" }}>
          <table className="mx tl">
            <thead>
              <tr>
                <th style={{ width: "14%" }}>Ref</th>
                <th style={{ width: "18%" }}>Fit</th>
                <th>Basis: {choice.basis}</th>
              </tr>
            </thead>
            <tbody>
              {choice.fits.map((f: any) => (
                <tr key={f.ref}>
                  <td className="rf">{f.ref}</td>
                  <td>{f.ref === choice.chosen ? <b>{fmt(f.fit)}</b> : fmt(f.fit)}</td>
                  <td>
                    {f.passed} of {f.expected} genes · {pct(f.identity)} {f.ref === choice.chosen && <span className="pill f">Used</span>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="col" style={{ flex: "1 1 320px", gap: 6 }}>
          <span className="h3">Gene by gene</span>
          <span className="s">which reference each gene looks most like</span>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
            {choice.affinities.length === 0 && <span className="s">Not enough genes placed against two references.</span>}
            {choice.affinities.map((a: any) => (
              <span key={a.gene} className={`pill${a.closest !== choice.chosen && a.leans ? " o" : a.leans ? "" : " g"}`}>
                {a.label} · {a.closest} +{a.gap}
              </span>
            ))}
          </div>
          {choice.elsewhere.length > 0 ? (
            <p className="p">
              {choice.elsewhere.join(", ")} look{choice.elsewhere.length > 1 ? "" : "s"} more like another reference than the one this record used. A capsid or envelope gene that points elsewhere is worth a look — this is a pointer, not a
              recombination test.
            </p>
          ) : (
            leaning.length > 0 && <p className="s">Every gene that leans clearly leans to the reference this record used.</p>
          )}
          {choice.added > 0 && <p className="s">{choice.added} gene(s) came from another reference.</p>}
        </div>
      </div>
    </section>
  );
}
