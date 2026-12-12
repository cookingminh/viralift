// Results · Export (C11)
import { useEffect, useState } from "react";
import { api, download, fmt, pct } from "../api";
import { useChrome } from "../App";
import { RefMap } from "../maps";
import { statusLabel } from "../status";
import { Check, Dot, Seg, Spinner, Toggle, useAction } from "../ui";
import { Loading } from "./Names";
import type { RunState } from "./Run";

const REASON: Record<string, string> = {
  no_sequence: "with no sequence (No hit, Not in sequence)",
  review: "need review — approve them below to export",
  option_off: "rescued or extrapolated, with that option off",
  status: "with another status the filter leaves out",
  coverage: "under the coverage limit",
  identity: "under the identity limit",
  excluded: "left out by you",
};

export function Export({ run, go }: { run: RunState; go: (p: string) => void }) {
  const [view, setView] = useState<any>(null);
  const [limits, setLimits] = useState<{ cov: string; id: string } | null>(null);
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
  const commitLimits = () => {
    const cov = Number(limits.cov);
    const id = Number(limits.id);
    if (Number.isNaN(cov) || Number.isNaN(id)) return;
    put({ min_coverage: Math.max(0, Math.min(100, cov)) / 100, min_identity: Math.max(0, Math.min(100, id)) });
  };

  return (
    <main className="wrap">
      <header className="col" style={{ gap: 10 }}>
        <div className="s">
          <a href="#/run/results" onClick={(e) => (e.preventDefault(), go("run/results"))}>
            Results
          </a>{" "}
          / Export
        </div>
        <div className="kick">Step 3 of 3 · Results · Export</div>
        <h1 className="h1">Export</h1>
      </header>

      <section className="sec">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 12 }}>
          <div>
            <h2 className="h2">Results table (TSV)</h2>
            <p className="s" style={{ margin: "4px 0 0" }}>
              Every feature with coordinates, status and method.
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
              <span className="s">Click a gene on the reference or in the list to add or remove it. Numbers are the genes that passed the run.</span>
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
              <Toggle on={s.include_extrapolated} onChange={(v) => put({ include_extrapolated: v })} title="Include extrapolated" />
              <Toggle
                on={s.include_review}
                onChange={(v) => put({ include_review: v })}
                title="Include features that need review"
                help="Tick the cases you inspected. Approved features export even if they miss the filters."
              />
              <div className="grid2" style={{ maxWidth: 420 }}>
                <div className="fld">
                  <label htmlFor="lc">Min coverage (%)</label>
                  <input id="lc" className="inp" inputMode="decimal" value={limits.cov} onChange={(e) => setLimits({ ...limits, cov: e.target.value })} onBlur={commitLimits} onKeyDown={(e) => e.key === "Enter" && commitLimits()} />
                </div>
                <div className="fld">
                  <label htmlFor="li">Min identity (%)</label>
                  <input id="li" className="inp" inputMode="decimal" value={limits.id} onChange={(e) => setLimits({ ...limits, id: e.target.value })} onBlur={commitLimits} onKeyDown={(e) => e.key === "Enter" && commitLimits()} />
                </div>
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
                      {view.approved} reviewed feature{view.approved === 1 ? "" : "s"} approved for FASTA export
                      {view.review_total > view.review_rows.length ? ` · first ${view.review_rows.length} of ${view.review_total} shown` : ""}.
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
              <span className="s">Characters that break tree files ( ( ) , ; : ) become underscores. Your choice is remembered.</span>
            </div>

            <div className="sec o" style={{ gap: 10 }}>
              <div style={{ display: "flex", gap: 14, alignItems: "baseline" }}>
                <span className="big">{fmt(view.candidates)}</span>
                <span className="p">sequences pass these filters</span>
              </div>
              {view.left_out.total > 0 && (
                <details>
                  <summary style={{ fontSize: 14, fontWeight: 600, cursor: "pointer" }}>{fmt(view.left_out.total)} left out by these filters: which ones, and why</summary>
                  <ul className="p" style={{ margin: "10px 0 0", paddingLeft: 18, display: "flex", flexDirection: "column", gap: 4 }}>
                    {Object.entries(view.left_out.reasons).map(([k, v]) => (
                      <li key={k}>
                        {fmt(v as number)} {REASON[k] ?? k}
                      </li>
                    ))}
                  </ul>
                  <div style={{ overflow: "auto", maxHeight: 260, marginTop: 10 }}>
                    <table className="mx tl">
                      <thead>
                        <tr>
                          <th>Record</th>
                          <th>Gene</th>
                          <th>Why left out</th>
                        </tr>
                      </thead>
                      <tbody>
                        {view.left_out.rows.map((r: any, i: number) => (
                          <tr key={i}>
                            <td className="mono">{r.record}</td>
                            <td>{r.gene}</td>
                            <td>{r.why}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                  <button className="btn g" style={{ paddingLeft: 0 }} onClick={() => download(`/runs/${run.id}/export/left-out`)}>
                    Download this list (TSV)
                  </button>
                </details>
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
                Add the Gene field to the names, or sequences of different genes from one record get the same name (they are numbered _2, _3…).
              </span>
            )}
          </div>
        </div>
      </section>
    </main>
  );
}
