// Results · Export (C11)
import { useEffect, useState } from "react";
import { api, download, fmt, pct } from "../api";
import { useChrome } from "../App";
import { RecordMap, RefMap, type View } from "../maps";
import { statusLabel } from "../status";
import { Check, Dot, Meter, Seg, Slider, Spinner, Toggle, useAction, useToast } from "../ui";
import { Loading } from "./Names";
import type { RunState } from "./Run";

const REASON: Record<string, string> = {
  no_sequence: "no sequence",
  review: "need review",
  option_off: "rescued or extrapolated",
  status: "other status",
  coverage: "low coverage",
  identity: "low identity",
  excluded: "excluded by you",
};

export function Export({ run, go }: { run: RunState; go: (p: string) => void }) {
  const [view, setView] = useState<any>(null);
  const [limits, setLimits] = useState<{ cov: string; id: string } | null>(null);
  const [inspect, setInspect] = useState<any>(null);
  const [showLeft, setShowLeft] = useState(false);
  const { busy, run: act } = useAction();
  const chrome = useChrome();
  useEffect(() => chrome({ guide: "export" }), [chrome]);
  useEffect(() => {
    api.get(`/runs/${run.id}/export`).then((v) => {
      setView(v);
      setLimits({ cov: String(Math.round(v.settings.min_coverage * 100)), id: String(v.settings.min_identity) });
    });
  }, [run.id]);
  if (!view || !limits) return <Loading />;

  const put = (body: object) => act("put", async () => setView(await api.put(`/runs/${run.id}/export`, body)));
  const s = view.settings;
  const naming = view.naming;
  const allLabels: string[] = view.genes.map((g: any) => g.label);
  const selected = new Set<string>(view.selected);
  const toggleGene = (label: string) => put({ genes: selected.has(label) ? [...selected].filter((g) => g !== label) : [...allLabels.filter((g) => selected.has(g) || g === label)] });
  const preset = Object.entries(view.presets).find(([, p]: any) => JSON.stringify(p.fields) === JSON.stringify(naming.fields) && p.separator === naming.separator && p.missing === naming.missing)?.[0];
  const setNaming = (n: object) => put({ naming: { ...naming, ...n } });
  const fieldsLeft = Object.keys(view.fields).filter((f) => !naming.fields.includes(f));
  const exported = view.genes.filter((g: any) => selected.has(g.label) && view.per_gene[g.label]);

  return (
    <main className="wrap">
      <header className="col" style={{ gap: 6 }}>
        <div className="kick">Step 3 of 3 · Results · Export</div>
        <h1 className="h1">Export</h1>
      </header>
      <div className="tabs" role="tablist">
        <button role="tab" aria-selected="false" onClick={() => go("run/results")}>
          Genome map
        </button>
        <button className="on" role="tab" aria-selected="true">
          Export · FASTA / TSV
        </button>
      </div>

      <section className="sec">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 12 }}>
          <div>
            <h2 className="h2">Results table (TSV)</h2>
            <p className="s" style={{ margin: "4px 0 0" }}>
              One row per feature: coordinates, status, method.
            </p>
          </div>
          <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
            <button className="btn" onClick={() => download(`/runs/${run.id}/export/tsv?names=display`)}>
              TSV · display names
            </button>
            <button className="btn" onClick={() => download(`/runs/${run.id}/export/tsv?names=raw`)}>
              TSV · raw source names
            </button>
          </div>
        </div>
      </section>

      <section className="sec">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 12 }}>
          <div>
            <h2 className="h2">Variants vs reference (TSV)</h2>
            <p className="s" style={{ margin: "4px 0 0" }}>
              One row per protein difference: substitutions, insertions, deletions, early stops, frameshifts.
            </p>
          </div>
          <button className="btn" onClick={() => download(`/runs/${run.id}/export/variants`)}>
            Variants TSV
          </button>
        </div>
      </section>

      <section className="sec">
        <h2 className="h2">Sequences (FASTA)</h2>
        <div className="row" style={{ gap: "40px 48px" }}>
          <div className="col" style={{ flex: "1 1 480px", gap: 24 }}>
            <div className="col" style={{ gap: 10 }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 8 }}>
                <span className="lbl">
                  Genes to extract · {selected.size} of {allLabels.length} selected
                </span>
                <div style={{ display: "flex", gap: 4 }}>
                  <button className="btn g" disabled={selected.size === allLabels.length} onClick={() => put({ genes: allLabels })}>
                    Select all
                  </button>
                  <button className="btn g" disabled={!selected.size} onClick={() => put({ genes: [] })}>
                    Unselect all
                  </button>
                </div>
              </div>
              <div style={{ overflowX: "auto" }}>
                <RefMap
                  length={Math.max(...view.genes.map((g: any) => g.end))}
                  genes={view.genes.map((g: any) => ({ ...g, name: g.name, label: g.label }))}
                  selected={selected}
                  onPick={toggleGene}
                  W={640}
                  label="Pick genes to export"
                />
              </div>
              <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
                {view.genes.map((g: any) => (
                  <button key={g.label} className={`pill ${selected.has(g.label) ? "f" : "g"}`} onClick={() => toggleGene(g.label)}>
                    {g.label} · {fmt(g.exportable)}
                  </button>
                ))}
              </div>
              <span className="s">Click a gene to add or remove it. Counts are genes that passed.</span>
            </div>
            <div className="col" style={{ gap: 8 }}>
              <span className="lbl">Output format</span>
              <Seg
                value={s.mode}
                onChange={(mode) => put({ mode })}
                options={[
                  { value: "one", label: "One file per gene" },
                  { value: "all", label: "All genes in one file" },
                ]}
              />
            </div>
            <div className="col" style={{ gap: 12 }}>
              <span className="lbl">Quality filter</span>
              <Toggle on={s.include_rescued} onChange={(v) => put({ include_rescued: v })} title="Include rescued" help="Boundaries moved to the nearest valid start or stop." />
              <Toggle on={s.include_extrapolated} onChange={(v) => put({ include_extrapolated: v })} title="Include extrapolated" help="Also gap-filled genes." />
              <Toggle
                on={s.include_review}
                onChange={(v) => put({ include_review: v })}
                title="Include features that need review"
                help="Approved features are exported regardless of the filters."
              />
              <div className="grid2" style={{ maxWidth: 460 }}>
                <Slider id="lc" label="Min coverage" value={Math.round(s.min_coverage * 100)} onCommit={(v) => put({ min_coverage: v / 100 })} />
                <Slider id="li" label="Min identity" value={Math.round(s.min_identity)} onCommit={(v) => put({ min_identity: v })} />
              </div>
              {s.include_review && view.review_rows.length > 0 && (
                <>
                  <div style={{ overflow: "auto", maxHeight: 320 }}>
                    <table className="mx tl">
                      <thead>
                        <tr>
                          <th style={{ width: "12%" }}>Approve</th>
                          <th style={{ width: "32%" }}>Record</th>
                          <th style={{ width: "16%" }}>Gene</th>
                          <th>Status</th>
                        </tr>
                      </thead>
                      <tbody>
                        {view.review_rows.map((r: any) => (
                          <tr key={r.key}>
                            <td>
                              <Check on={r.approved} label={`Approve ${r.gene} on ${r.record}`} onChange={(v) => put({ approve: { [r.key]: v } })} />
                            </td>
                            <td className="mono">
                              <a href="#" onClick={(e) => (e.preventDefault(), go(`run/record/${encodeURIComponent(r.record)}/${encodeURIComponent(r.gene)}`))}>
                                {r.record}
                              </a>
                            </td>
                            <td>{r.gene}</td>
                            <td>
                              <Dot m="l" /> {statusLabel(r.status, "l")}
                              {r.status.includes("identity") && r.identity != null ? ` · ${pct(r.identity)}` : ""}
                              {r.status.includes("coverage") && r.coverage != null ? ` · ${pct(r.coverage)}` : ""}
                              {r.status === "invalid_boundaries" && r.rescue ? ` · ${r.rescue}` : ""}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                  <div style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: 8 }}>
                    <span className="s">
                      {view.approved} of {view.review_total} approved
                      {view.review_total > view.review_rows.length ? ` · first ${view.review_rows.length} shown` : ""}
                    </span>
                    <button className="btn g" disabled={!view.approved} onClick={() => put({ clear_approvals: true })}>
                      Clear approvals
                    </button>
                  </div>
                </>
              )}
            </div>
          </div>

          <div className="col" style={{ flex: "1 1 420px", gap: 24 }}>
            <div className="col" style={{ gap: 10 }}>
              <span className="lbl">Sequence names</span>
              <Seg
                value={preset ?? "custom"}
                onChange={(v) => v !== "custom" && setNaming(view.presets[v])}
                options={[
                  { value: "default", label: "Default" },
                  { value: "accession_isolate_host", label: "Accession_Isolate_Host" },
                  { value: "custom", label: "Custom" },
                ]}
              />
              <div className="fld">
                <label>Name fields, in order</label>
                <div style={{ display: "flex", flexWrap: "wrap", gap: 8, borderBottom: "2px solid var(--ink)", padding: "8px 0", alignItems: "center" }}>
                  {naming.fields.map((f: string, i: number) => (
                    <button key={f} className="pill f" onClick={() => naming.fields.length > 1 && setNaming({ fields: naming.fields.filter((x: string) => x !== f) })} title="Remove">
                      {i + 1} {view.fields[f]} ×
                    </button>
                  ))}
                  {fieldsLeft.length > 0 && (
                    <select className="inp sm" aria-label="Add a name field" style={{ width: "auto", minHeight: 28, border: 0 }} value="" onChange={(e) => e.target.value && setNaming({ fields: [...naming.fields, e.target.value] })}>
                      <option value="">+ field</option>
                      {fieldsLeft.map((f) => (
                        <option key={f} value={f}>
                          {view.fields[f]}
                        </option>
                      ))}
                    </select>
                  )}
                </div>
              </div>
              <div className="grid2">
                <div className="fld">
                  <label htmlFor="e1">Separator</label>
                  <select id="e1" className="inp" value={naming.separator} onChange={(e) => setNaming({ separator: e.target.value })}>
                    <option value="_">_ underscore</option>
                    <option value="|">| pipe</option>
                  </select>
                </div>
                <div className="fld">
                  <label htmlFor="e2">Missing value</label>
                  <select id="e2" className="inp" value={naming.missing} onChange={(e) => setNaming({ missing: e.target.value })}>
                    <option value="NA">NA</option>
                    <option value="skip">skip</option>
                  </select>
                </div>
              </div>
              <span className="lbl">First names in {view.file_name}</span>
              <div className="mono code" style={{ lineHeight: 1.8 }}>
                {view.preview.length ? view.preview.map((h: string) => <div key={h}>&gt;{h}</div>) : <span className="s">No sequence passes these filters.</span>}
              </div>
              <span className="s">( ) , ; : are replaced with _ for tree software.</span>
            </div>

            <div className="sec o" style={{ gap: 10 }}>
              <div style={{ display: "flex", gap: 14, alignItems: "baseline" }}>
                <span className="big">{fmt(view.candidates)}</span>
                <span className="p">sequences pass these filters</span>
              </div>
              {view.left_out.total > 0 && (
                <div className="col" style={{ gap: 10 }}>
                  <div className="left-out-head">
                    <span className="p">
                      <b>{fmt(view.left_out.total)}</b> excluded
                      <span className="s">
                        {Object.entries(view.left_out.reasons)
                          .map(([k, v]) => ` · ${fmt(v as number)} ${REASON[k] ?? k}`)
                          .join("")}
                      </span>
                    </span>
                    <button className="btn sm" aria-expanded={showLeft} onClick={() => setShowLeft(!showLeft)}>
                      {showLeft ? "Hide" : "View"}
                    </button>
                  </div>
                  {showLeft && (
                    <>
                  <div style={{ overflow: "auto", maxHeight: 260 }}>
                    <table className="mx tl">
                      <thead>
                        <tr>
                          <th>Record</th>
                          <th>Gene</th>
                          <th>Reason</th>
                        </tr>
                      </thead>
                      <tbody>
                        {view.left_out.rows.map((r: any, i: number) => {
                          const on = inspect && inspect.record === r.record && inspect.name === r.name;
                          return (
                            <tr
                              key={i}
                              className={`click${on ? " sel" : ""}`}
                              tabIndex={0}
                              aria-expanded={on}
                              title="Show it on the genome map"
                              onClick={() => setInspect(on ? null : r)}
                              onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && (e.preventDefault(), setInspect(on ? null : r))}
                            >
                              <td className="mono">{r.record}</td>
                              <td>{r.gene}</td>
                              <td>{r.why}</td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                  {inspect ? (
                    <WhyLeftOut key={inspect.record + inspect.name} run={run} row={inspect} settings={view.settings} go={go} onClose={() => setInspect(null)} />
                  ) : (
                    <p className="s" style={{ marginTop: 6 }}>
                      Select a row to see it on the genome map.
                    </p>
                  )}
                  <button className="btn g" style={{ paddingLeft: 0, alignSelf: "flex-start" }} onClick={() => download(`/runs/${run.id}/export/left-out`)}>
                    Download list (TSV)
                  </button>
                    </>
                  )}
                </div>
              )}
            </div>
            <div style={{ display: "flex", flexWrap: "wrap", gap: 12, alignItems: "center" }}>
              {s.mode === "all" ? (
                <button className="btn a lg" disabled={!view.candidates || !!busy} onClick={() => download(`/runs/${run.id}/export/fasta`)}>
                  {busy ? <Spinner /> : null} all_genes.fasta · {fmt(view.candidates)} ↓
                </button>
              ) : exported.length === 0 ? (
                <button className="btn a lg" disabled>
                  Generate FASTA
                </button>
              ) : (
                exported.map((g: any, i: number) => (
                  <button key={g.label} className={`btn${i === 0 ? " a lg" : ""}`} onClick={() => download(`/runs/${run.id}/export/fasta?gene=${encodeURIComponent(g.label)}`)}>
                    {g.label}.fasta · {fmt(view.per_gene[g.label])} ↓
                  </button>
                ))
              )}
            </div>
            {s.mode === "all" && naming.fields.indexOf("gene") < 0 && selected.size > 1 && (
              <span className="s">
                Add the Gene field, or genes from one record share a name.
              </span>
            )}
          </div>
        </div>
      </section>

      <div className="dlbar" role="region" aria-label="Download">
        <span className="p">
          <b>{fmt(view.candidates)}</b> sequences pass the filters
          {view.left_out.total ? ` · ${fmt(view.left_out.total)} excluded` : ""} · {fmt(selected.size)} gene{selected.size === 1 ? "" : "s"}
          {s.mode === "all" ? " in one file" : ", one file each"}
        </span>
        <div style={{ display: "flex", gap: 8, marginLeft: "auto", flexWrap: "wrap" }}>
          {s.mode === "all" ? (
            <button className="btn a" disabled={!view.candidates || !!busy} onClick={() => download(`/runs/${run.id}/export/fasta`)}>
              Download all_genes.fasta ↓
            </button>
          ) : exported.length === 0 ? (
            <span className="s">Pick a gene to export.</span>
          ) : exported.length === 1 ? (
            <button className="btn a" onClick={() => download(`/runs/${run.id}/export/fasta?gene=${encodeURIComponent(exported[0].label)}`)}>
              Download {exported[0].label}.fasta ↓
            </button>
          ) : (
            <button
              className="btn a"
              onClick={async () => {
                for (const g of exported) {
                  download(`/runs/${run.id}/export/fasta?gene=${encodeURIComponent(g.label)}`);
                  await new Promise((r) => setTimeout(r, 400));
                }
              }}
            >
              Download {exported.length} FASTA files ↓
            </button>
          )}
        </div>
      </div>
    </main>
  );
}

// One left-out gene drawn on its record against the reference, zoomed to the
// gene, with the numbers that kept it out next to the limits.
function WhyLeftOut({ run, row, settings, go, onClose }: { run: RunState; row: any; settings: any; go: (p: string) => void; onClose: () => void }) {
  const [rec, setRec] = useState<any>(null);
  const [view, setView] = useState<View>(null);
  const toast = useToast();
  useEffect(() => {
    api
      .get(`/runs/${run.id}/records/${encodeURIComponent(row.record)}`)
      .then((r: any) => {
        setRec(r);
        const f = r.features.find((x: any) => x.name === row.name);
        const g = r.reference.genes.find((x: any) => x.name === row.name);
        const a = f?.ref_start ?? g?.start;
        const b = f?.ref_end ?? g?.end;
        if (a && b) {
          const pad = Math.max(400, (b - a) * 0.8);
          setView({ a: Math.max(1, a - pad), b: Math.min(r.reference.length, b + pad) });
        }
      })
      .catch((e) => toast(e.message, "e"));
  }, [run.id, row.record, row.name, toast]);
  const f = rec?.features.find((x: any) => x.name === row.name);
  const g = rec?.reference.genes.find((x: any) => x.name === row.name);
  const len = f?.start && f?.end ? Math.abs(f.end - f.start) + 1 : null;
  const refLen = g ? g.end - g.start + 1 : null;
  const minCov = Math.round((settings.min_coverage ?? 0) * 100);
  const minId = settings.min_identity ?? 0;
  return (
    <div className="col" style={{ gap: 10, borderTop: "2px solid var(--signal)", paddingTop: 10, marginTop: 10 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", gap: 8, flexWrap: "wrap" }}>
        <b>
          {row.gene} · <span className="mono">{row.record}</span>
        </b>
        <button className="btn g" style={{ padding: 0, minHeight: 0 }} onClick={onClose}>
          Close
        </button>
      </div>
      <p className="p">{row.why}.</p>
      {!rec ? (
        <p className="s">
          <Spinner /> Drawing the record…
        </p>
      ) : (
        <>
          <RecordMap
            refLabel={rec.reference.label}
            refLength={rec.reference.length}
            refGenes={rec.reference.genes}
            recordId={row.record}
            recordLength={rec.length}
            features={rec.features}
            placement={rec.placement}
            aligned
            selected={row.name}
            view={view}
            setView={setView}
            W={640}
            hatchId="hx-why"
          />
          <div className="grid2" style={{ gap: 14 }}>
            <div className="col" style={{ gap: 4 }}>
              <span className="lbl">
                Identity {pct(f?.identity ?? row.identity)} · limit {fmt(minId)}%
              </span>
              <Meter value={f?.identity ?? row.identity} cutoff={minId} warn={row.kind === "identity"} />
            </div>
            <div className="col" style={{ gap: 4 }}>
              <span className="lbl">
                Coverage {pct(f?.coverage ?? row.coverage)} · limit {fmt(minCov)}%
              </span>
              <Meter value={f?.coverage ?? row.coverage} cutoff={minCov} warn={row.kind === "coverage"} />
            </div>
          </div>
          <p className="s">
            {len && refLen
              ? `On the record ${fmt(len)} nt, the reference gene ${fmt(refLen)} nt (${Math.round((100 * len) / refLen)}%).`
              : f && f.start == null
                ? "Not found on this record."
                : ""}{" "}
            Drag the map to pan, Ctrl + scroll to zoom.
          </p>
          <a href={`#/run/results/${encodeURIComponent(row.record)}/${encodeURIComponent(row.name)}`} onClick={(e) => (e.preventDefault(), go(`run/results/${encodeURIComponent(row.record)}/${encodeURIComponent(row.name)}`))} style={{ fontSize: 13, fontWeight: 600 }}>
            Open in Genome map →
          </a>
        </>
      )}
    </div>
  );
}
