// Step 3 · Results overview (C08) and several references (C10)
import { useCallback, useEffect, useMemo, useState } from "react";
import { api, download, fmt, pct } from "../api";
import { useChrome } from "../App";
import { MultiRefMap } from "../maps";
import { HEALTH_LABEL, shortGene, STATUS_HELP, statusLabel } from "../status";
import { Banner, Dot, Seg, Spinner, useAction, useToast } from "../ui";
import { Loading } from "./Names";
import type { RunState } from "./Run";

const HEALTH_ORDER = ["failed", "needs_review", "no_genes", "partial", "passed", "empty"];
const PAGE = 120;

export function Results({ run, go, onNew, onState }: { run: RunState; go: (p: string) => void; onNew: () => void; onState: (s: RunState) => void }) {
  const [view, setView] = useState<any>(null);
  const [search, setSearch] = useState("");
  const [health, setHealth] = useState("all");
  const [sort, setSort] = useState("review");
  const [refFilter, setRefFilter] = useState("all");
  const [limit, setLimit] = useState(PAGE);
  const [flagIndex, setFlagIndex] = useState(0);
  const [gene, setGene] = useState<string | null>(null);
  const [showErrors, setShowErrors] = useState(false);
  const { busy, run: act } = useAction();
  const toast = useToast();
  const chrome = useChrome();
  useEffect(() => chrome({ guide: "results" }), [chrome]);

  const load = useCallback(() => api.get(`/runs/${run.id}/results`).then(setView), [run.id]);
  useEffect(() => {
    load().catch((e) => toast(e.message, "e"));
  }, [load, toast]);

  const flags = view?.flags ?? [];
  const flag = flags[Math.min(flagIndex, Math.max(0, flags.length - 1))];
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement;
      if (["INPUT", "TEXTAREA", "SELECT"].includes(t.tagName)) return;
      if (e.key === "j" || e.key === "J") setFlagIndex((i) => Math.min(i + 1, flags.length - 1));
      if (e.key === "k" || e.key === "K") setFlagIndex((i) => Math.max(i - 1, 0));
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [flags.length]);

  const records = useMemo(() => {
    if (!view) return [];
    let rows = view.records as any[];
    const q = search.trim().toLowerCase();
    if (q) rows = rows.filter((r) => r.id.toLowerCase().includes(q));
    if (health !== "all") rows = rows.filter((r) => (health === "review" ? r.health === "needs_review" || r.health === "no_genes" : r.health === health));
    if (refFilter !== "all") rows = rows.filter((r) => r.ref === refFilter);
    const gi = gene ? view.genes.findIndex((g: any) => g.name === gene) : -1;
    const val = (r: any, k: number) => (gi >= 0 ? r.cells[gi]?.[k] : null) ?? 999;
    const order = [...rows];
    if (sort === "review") order.sort((a, b) => HEALTH_ORDER.indexOf(a.health) - HEALTH_ORDER.indexOf(b.health) || b.review - a.review);
    if (sort === "identity") order.sort((a, b) => val(a, 2) - val(b, 2));
    if (sort === "coverage") order.sort((a, b) => val(a, 3) - val(b, 3));
    if (sort === "length") order.sort((a, b) => (a.length ?? 0) - (b.length ?? 0));
    if (sort === "ref") order.sort((a, b) => String(a.ref).localeCompare(String(b.ref)));
    return order;
  }, [view, search, health, sort, refFilter, gene]);

  if (!view) return <Loading />;
  const n = view.numbers;
  const passRate = n.features ? (100 * n.passing) / n.features : 0;
  const exportGene = gene ?? flag?.gene ?? view.default_export_gene;
  const exportLabel = view.genes.find((g: any) => g.name === exportGene)?.label ?? exportGene;

  const flagAction = (action: string) =>
    act(action, async () => {
      const out = await api.post(`/runs/${run.id}/records/${encodeURIComponent(flag.record)}/genes/${encodeURIComponent(flag.gene)}/${action}`);
      toast(out.message, out.ok ? undefined : "e");
      await load();
    });

  const exportGeneNow = () =>
    act("export", async () => {
      await api.put(`/runs/${run.id}/export`, { genes: [exportLabel] });
      go("run/export");
    });

  const openRecord = (id: string, g?: string) => go(`run/record/${encodeURIComponent(id)}${g ? "/" + encodeURIComponent(g) : ""}`);
  const firstLook = flags[0]?.record ?? view.records.find((r: any) => r.health !== "passed")?.id ?? view.records[0]?.id;

  return (
    <main className="wrap">
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 12 }}>
        <div className="kick">
          Step 3 of 3 · Results · run {view.run_number}
          {view.several ? ` · ${view.references.cards.length} references` : ""}
        </div>
        <div style={{ display: "flex", gap: 10 }}>
          {firstLook && (
            <button className="btn" onClick={() => openRecord(firstLook, flags[0]?.gene)}>
              Genome map
            </button>
          )}
          <button
            className="btn"
            onClick={async () => {
              onState({ ...run, stage: "setup" });
              await api.post(`/runs/${run.id}/back`);
            }}
            title="Back to Setup with the same files"
          >
            Change setup
          </button>
          <button className="btn" onClick={onNew}>
            New run
          </button>
        </div>
      </div>

      <div className="row" style={{ gap: "40px 24px" }}>
        <section style={{ flex: "5 1 360px", minWidth: 0 }}>
          <div className="hero">
            {passRate.toFixed(1)}
            <span style={{ fontSize: 64 }}>%</span>
          </div>
          <p style={{ margin: "12px 0 0", fontSize: 18, lineHeight: 1.45, maxWidth: 380 }}>
            of {fmt(n.features)} gene calls passed.{" "}
            {n.review > 0 ? <span className="o-text">{fmt(n.review)} need review.</span> : <span>Nothing needs review.</span>}
          </p>
        </section>
        <section className="col" style={{ flex: "7 1 420px", gap: 16, alignSelf: "flex-end" }}>
          <div className="kick">Pass rate by gene{gene ? ` · ${gene} picked` : ""}</div>
          <div style={{ display: "flex", alignItems: "flex-end", gap: 6, height: 140, borderBottom: "1px solid var(--ink)" }}>
            {view.per_gene.map((g: any) => {
              const rate = g.total ? (100 * g.passed) / g.total : 0;
              const low = g.total > 0 && rate < 95;
              return (
                <button key={g.name} className={`pg${low ? " o" : ""}`} onClick={() => setGene(gene === g.name ? null : g.name)} title={`${g.label}: ${g.passed} of ${g.total} passed`} style={gene && gene !== g.name ? { opacity: 0.4 } : undefined}>
                  <span style={{ fontSize: 11, ...(low ? { color: "var(--signal-text)", fontWeight: 600 } : {}) }}>{g.total ? Math.floor(rate) : "—"}</span>
                  <div style={{ height: `${Math.max(2, rate * 0.94)}%` }} />
                </button>
              );
            })}
          </div>
          <div style={{ display: "flex", gap: 6, fontSize: 11, color: "var(--grey)" }}>
            {view.per_gene.map((g: any) => (
              <span key={g.name} className="clip" style={{ flex: 1, textAlign: "center", minWidth: 0 }}>
                {shortGene(g.label)}
              </span>
            ))}
          </div>
        </section>
      </div>

      <div className="stat-grid" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))" }}>
        <div>
          <div className="big">{fmt(n.records)}</div>
          <div className="s">records{n.failed ? ` · ${n.failed} failed` : ""}</div>
        </div>
        <div>
          <div className="big">{fmt(n.features)}</div>
          <div className="s">features{n.absent ? ` · +${fmt(n.absent)} not in sequence` : ""}</div>
        </div>
        <div>
          <div className="big">{fmt(n.passing)}</div>
          <div className="s">passed</div>
        </div>
        <div>
          <div className={`big${n.review ? " o" : ""}`}>{fmt(n.review)}</div>
          <div className="s">need review · boundary, coverage or no hit</div>
        </div>
      </div>

      {(n.partial_records > 0 || n.checked > 0 || n.failed > 0) && (
        <div className="row" style={{ gap: "16px 32px" }}>
          {n.partial_records > 0 && (
            <Banner tone="k" style={{ flex: "1 1 300px" }}>
              <b>
                {fmt(n.partial_records)} of {fmt(n.records)} records are partial
              </b>
              : they cover only part of the genome. Their {fmt(n.absent)} genes outside the sequenced region are marked <i>Not in sequence</i> and left out of the pass rate.
            </Banner>
          )}
          {n.checked > 0 && (
            <Banner tone={n.checked === (n.check_counts.confirmed ?? 0) ? "k" : undefined} style={{ flex: "1 1 300px" }}>
              <b>Annotation check</b>: {fmt(n.check_counts.confirmed ?? 0)} of {fmt(n.checked)} annotated genes match the reference
              {Object.entries(n.check_counts)
                .filter(([k]) => k !== "confirmed")
                .map(([k, v]) => ` · ${fmt(v as number)} ${k.replace(/_/g, " ")}`)
                .join("")}
              .{n.replaced > 0 && ` For ${fmt(n.replaced)} of them tblastn’s placement is used.`}
            </Banner>
          )}
          {n.failed > 0 && (
            <Banner tone="e" style={{ flex: "1 1 300px" }}>
              <b>
                {n.failed} query record{n.failed > 1 ? "s" : ""} failed
              </b>{" "}
              during processing and {n.failed > 1 ? "are" : "is"} left out of the pass rate.{" "}
              <a href="#errors" onClick={(e) => (e.preventDefault(), setShowErrors(!showErrors))}>
                {showErrors ? "Hide" : "See"} processing errors
              </a>
              {showErrors && (
                <ul className="mono" style={{ margin: "8px 0 0", paddingLeft: 18 }}>
                  {view.errors.map((e: any) => (
                    <li key={e.record}>
                      {e.record}: {e.error}
                    </li>
                  ))}
                </ul>
              )}
            </Banner>
          )}
        </div>
      )}

      {view.several && <ReferencesUsed refs={view.references} onOpen={openRecord} />}

      <div className="row" style={{ gap: "40px 24px" }}>
        <section className="col" style={{ flex: "8 1 520px", gap: 14 }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", flexWrap: "wrap", gap: 8 }}>
            <h2 className="h2">Records × genes</h2>
            <span className="s">{view.several ? "Each row’s letter is the reference it used" : "Click a row or a cell to open it"}</span>
          </div>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 12, alignItems: "center" }}>
            <input className="inp sm" aria-label="Search record ID" placeholder="Search record ID" style={{ flex: "1 1 180px" }} value={search} onChange={(e) => setSearch(e.target.value)} />
            <Seg
              label="Health"
              value={health}
              onChange={(v) => {
                setHealth(v);
                setLimit(PAGE);
              }}
              options={[
                { value: "all", label: "All" },
                { value: "review", label: "Review" },
                { value: "passed", label: "Passed" },
                { value: "partial", label: "Partial" },
                { value: "failed", label: "Failed" },
              ]}
            />
            {view.several && (
              <select className="inp sm" aria-label="Reference filter" style={{ flex: "0 1 160px" }} value={refFilter} onChange={(e) => setRefFilter(e.target.value)}>
                <option value="all">All references</option>
                {view.references.cards.map((c: any) => (
                  <option key={c.letter} value={c.letter}>
                    {c.letter} · {c.label}
                  </option>
                ))}
              </select>
            )}
            <select className="inp sm" aria-label="Sort" style={{ flex: "0 1 230px" }} value={sort} onChange={(e) => setSort(e.target.value)}>
              <option value="review">Sort: needs review first</option>
              <option value="order">Sort: file order</option>
              <option value="identity">Sort: lowest identity{gene ? ` (${gene})` : ""} first</option>
              <option value="coverage">Sort: lowest coverage{gene ? ` (${gene})` : ""} first</option>
              <option value="length">Sort: shortest record first</option>
              {view.several && <option value="ref">Sort: by reference</option>}
            </select>
          </div>
          {records.length === 0 ? (
            <div className="empty">
              <span className="h3">No records match this filter</span>
              <p className="p">Try All, or clear the record search.</p>
              <button
                className="btn"
                style={{ alignSelf: "flex-start" }}
                onClick={() => {
                  setSearch("");
                  setHealth("all");
                  setRefFilter("all");
                }}
              >
                Clear filters
              </button>
            </div>
          ) : (
            <div style={{ overflow: "auto", maxHeight: 640 }}>
              <table className="mx">
                <thead>
                  <tr>
                    <th style={{ width: view.several ? "22%" : "24%", textAlign: "left" }}>Record</th>
                    {view.several && <th style={{ width: "6%" }}>Ref</th>}
                    {view.genes.map((g: any) => (
                      <th key={g.name} title={g.label} style={gene === g.name ? { color: "var(--ink)" } : undefined}>
                        <button onClick={() => setGene(gene === g.name ? null : g.name)} style={{ all: "unset", cursor: "pointer" }}>
                          {shortGene(g.label)}
                        </button>
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {records.slice(0, limit).map((r: any) => {
                    const flagged = r.health === "needs_review" || r.health === "failed" || r.health === "no_genes";
                    return (
                      <tr key={r.id} className={`click${flag?.record === r.id ? " sel" : ""}`}>
                        <th
                          scope="row"
                          onClick={() => openRecord(r.id)}
                          style={{ textAlign: "left", fontWeight: flagged ? 600 : 500, color: flagged ? "var(--signal-text)" : undefined, cursor: "pointer" }}
                          title={`${HEALTH_LABEL[r.health]}${r.length ? ` · ${fmt(r.length)} bp` : ""}${r.error ? ` · ${r.error}` : ""}`}
                        >
                          {r.id}
                        </th>
                        {view.several && <td className="rf">{r.ref ?? "—"}</td>}
                        {r.cells.map((c: any, i: number) => {
                          const g = view.genes[i];
                          if (!c) {
                            return (
                              <td key={i} className="s" title={`${g.label}: not reported`}>
                                ·
                              </td>
                            );
                          }
                          const [mark, status, identity, coverage, from] = c;
                          const warn = mark === "l" || mark === "n";
                          return (
                            <td
                              key={i}
                              className={`cell${flag?.record === r.id && flag?.gene === g.name ? " sel" : ""}`}
                              style={warn ? { fontWeight: 600, color: "var(--signal-text)" } : undefined}
                              title={`${g.label} · ${statusLabel(status, mark)}${identity != null ? ` · ${identity}% identity` : ""}${coverage != null ? ` · ${coverage}% coverage` : ""}${from ? ` · from reference ${from}` : ""}\n${STATUS_HELP[status] ?? ""}`}
                              onClick={() => openRecord(r.id, g.name)}
                            >
                              <Dot m={mark} />
                              {mark === "l" && identity != null && status.includes("identity") ? ` ${identity}` : ""}
                              {from ? <sup className="s"> {from}</sup> : null}
                            </td>
                          );
                        })}
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
          <div className="legend">
            <span>
              <Dot m="d" /> Direct
            </span>
            <span>
              <Dot m="t" /> Lifted
            </span>
            <span>
              <Dot m="r" /> Rescued / adjusted
            </span>
            <span>
              <Dot m="l" /> Needs review
            </span>
            <span>
              <Dot m="n" /> No hit
            </span>
            <span>
              <Dot m="q" /> Not comparable
            </span>
            <span>
              <Dot m="x" /> Not in sequence
            </span>
          </div>
          <div className="s" style={{ display: "flex", gap: 12, alignItems: "center" }}>
            {Math.min(limit, records.length)} of {fmt(records.length)} records shown
            {records.length > limit && (
              <button className="btn g" onClick={() => setLimit(limit + PAGE * 4)}>
                Show more
              </button>
            )}
          </div>
        </section>

        <aside className="col" style={{ flex: "4 1 300px", borderTop: `2px solid ${flag ? "var(--signal)" : "var(--ink)"}`, paddingTop: 14, position: "sticky", top: 90 }}>
          {flag ? (
            <>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <div className="kick o">
                  Flag {flagIndex + 1} / {flags.length}
                </div>
                <div style={{ display: "flex", gap: 4 }}>
                  <button className="btn sm" aria-label="Previous flag" disabled={flagIndex === 0} onClick={() => setFlagIndex(flagIndex - 1)}>
                    ←
                  </button>
                  <button className="btn sm" aria-label="Next flag" disabled={flagIndex >= flags.length - 1} onClick={() => setFlagIndex(flagIndex + 1)}>
                    →
                  </button>
                </div>
              </div>
              <h3 style={{ margin: 0, font: "700 26px/1.1 'Inter Tight', sans-serif", letterSpacing: "-0.02em" }}>
                {flag.label}
                <br />
                <span style={{ fontSize: 20 }}>{flag.record}</span>
              </h3>
              <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
                <span className="pill o">{statusLabel(flag.status, "l")}</span>
                {flag.approved && <span className="pill f">Approved for export</span>}
                {flag.excluded && <span className="pill g">Left out of export</span>}
              </div>
              <div className="grid2" style={{ gap: 12 }}>
                <div>
                  <div className={`big${flag.status.includes("identity") ? " o" : ""}`} style={{ fontSize: 34 }}>
                    {flag.identity != null ? flag.identity.toFixed(1) : "—"}
                  </div>
                  <div className="s">identity % (min {fmt(view.options.min_identity * 100)})</div>
                </div>
                <div>
                  <div className={`big${flag.status.includes("coverage") ? " o" : ""}`} style={{ fontSize: 34 }}>
                    {flag.coverage != null ? flag.coverage.toFixed(1) : "—"}
                  </div>
                  <div className="s">coverage % (min {fmt(view.options.min_coverage * 100)})</div>
                </div>
              </div>
              <p className="p">
                {flag.source_name ? (
                  <>
                    Raw name “{flag.source_name}” → {flag.label} by alias.{" "}
                  </>
                ) : (
                  <>Placed by {flag.method === "tblastn" ? "tblastn" : "the annotation"}. </>
                )}
                {flag.start ? `${fmt(flag.start)}–${fmt(flag.end)}, ${fmt(flag.length)} bp.` : "Not placed on the record."}
                {STATUS_HELP[flag.status] ? ` ${STATUS_HELP[flag.status]}` : ""}
              </p>
              <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                <button className={`btn${flag.approved ? "" : " p"}`} disabled={!!busy} onClick={() => flagAction("keep")} title="Approve this gene for FASTA export">
                  {busy === "keep" ? <Spinner /> : null} {flag.approved ? "Kept · undo" : "Keep"}
                </button>
                <button className="btn" disabled={!!busy} onClick={() => flagAction("relift")} title="Place it with tblastn instead">
                  {busy === "relift" ? <Spinner /> : null} Re-lift
                </button>
                <button className="btn g o" disabled={!!busy} onClick={() => flagAction("exclude")}>
                  {flag.excluded ? "Include again" : "Exclude"}
                </button>
              </div>
              <a
                href="#"
                onClick={(e) => {
                  e.preventDefault();
                  openRecord(flag.record, flag.gene);
                }}
                style={{ fontSize: 14, fontWeight: 600 }}
              >
                Open gene detail →
              </a>
              <div className="s">
                Use <span className="kb">J</span> <span className="kb">K</span> for the next or previous flag.
              </div>
            </>
          ) : (
            <>
              <div className="kick">No flags</div>
              <p className="p">Every gene call passed or is simply not in the sequence. Nothing to review.</p>
            </>
          )}
        </aside>
      </div>

      <footer className="foot">
        <button className="btn a lg" disabled={!exportGene || !!busy} onClick={exportGeneNow}>
          Export {exportLabel} → FASTA
        </button>
        <a
          href="#"
          style={{ fontSize: 14, fontWeight: 600 }}
          onClick={(e) => {
            e.preventDefault();
            download(`/runs/${run.id}/export/tsv`);
          }}
        >
          TSV report
        </a>
        <a href="#/run/export" style={{ fontSize: 14, fontWeight: 600 }} onClick={(e) => (e.preventDefault(), go("run/export"))}>
          All export options
        </a>
        <span className="s" style={{ marginLeft: "auto" }}>
          {view.approved > 0 && `${view.approved} approved · `}
          {n.review > 0 ? `${fmt(n.review)} unreviewed will be left out` : "pick another gene on the bars above"}
        </span>
      </footer>
    </main>
  );
}

function ReferencesUsed({ refs, onOpen }: { refs: any; onOpen: (id: string, g?: string) => void }) {
  const cards = refs.cards;
  const [showCompare, setShowCompare] = useState(false);
  return (
    <>
      <section className="sec">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", flexWrap: "wrap", gap: 8 }}>
          <h2 className="h2">References used</h2>
          <a href="#" style={{ fontSize: 14, fontWeight: 600 }} onClick={(e) => (e.preventDefault(), setShowCompare(!showCompare))}>
            {showCompare ? "Hide" : "How the references differ"}
          </a>
        </div>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(240px, 1fr))", gap: 24 }}>
          {cards.map((c: any, i: number) => (
            <div key={c.letter} className="col" style={{ gap: 6 }}>
              <div style={{ display: "flex", gap: 10, alignItems: "baseline" }}>
                <span className="big">{c.letter}</span>
                <b>{c.label}</b>
                {i === 0 && <span className="pill f">Main</span>}
              </div>
              <div className="bar">
                <b style={{ width: `${c.share * 100}%` }} />
              </div>
              <span className="p">
                <b>{fmt(c.records)}</b> records · {Math.round(c.share * 100)}% · median identity <b>{pct(c.median_identity)}</b>
              </span>
            </div>
          ))}
        </div>
        <p className="s">
          A record used the main reference unless another fit it clearly better. {refs.added > 0 ? `${refs.added} genes came from a reference other than the record’s own.` : ""}
        </p>
        {showCompare && (
          <>
            <div style={{ overflowX: "auto" }}>
              <MultiRefMap refs={cards} pairs={refs.compare.pairs} diff={refs.boundary} />
            </div>
            <div className="legend">
              <span>Lined up on A.</span>
              <span>Darker ribbon = closer proteins.</span>
              {refs.boundary.length > 0 && <span style={{ color: "var(--signal-text)", fontWeight: 600 }}>Orange: {refs.boundary.join(", ")} start or end elsewhere.</span>}
            </div>
          </>
        )}
      </section>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))", gap: "16px 32px" }}>
        {refs.far.length > 0 && (
          <Banner>
            <b>
              {refs.far.length} record{refs.far.length > 1 ? "s are" : " is"} far from every reference
            </b>{" "}
            (under {refs.far_identity}% protein identity to the closest). A closer reference would place their genes better.{" "}
            <a href="#" onClick={(e) => (e.preventDefault(), onOpen(refs.far[0].record))}>
              Open a far record
            </a>
          </Banner>
        )}
        {refs.boundary.length > 0 && (
          <Banner>
            <b>
              The references disagree on where {refs.boundary.length} gene{refs.boundary.length > 1 ? "s start" : " starts"} or end{refs.boundary.length > 1 ? "" : "s"}
            </b>{" "}
            ({refs.boundary.join(", ")}). Their length can differ between records that used different references. Filter by reference to compare.
          </Banner>
        )}
        {refs.kept_over > 0 && <Banner tone="k">{refs.kept_over} records kept the main reference although another fit slightly better: too little to change how a record lifts.</Banner>}
        {refs.split > 0 && (
          <Banner tone="k">
            {refs.split} record{refs.split > 1 ? "s have" : " has"} genes that look most like a reference they did not use. Open one and read <i>Gene by gene</i>.
          </Banner>
        )}
      </div>
    </>
  );
}
