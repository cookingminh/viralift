// Step 3 · Results (R1 + R2 on the design canvas): one page in three tiers.
// A compact run summary, the Records × genes matrix, then the selected record
// and gene opened right under it. Selecting never changes the page or scrolls
// it: the selection is written into the URL with replaceState only.
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, download, fmt, pct } from "../api";
import { useChrome } from "../App";
import { Matrix, MatrixLegend } from "../Matrix";
import { MultiRefMap } from "../maps";
import { Banner, Dialog, Fold, Spinner, useAction, useToast } from "../ui";
import { Loading } from "./Names";
import { RecordPanel } from "./Record";
import type { RunState } from "./Run";

const HEALTH_ORDER = ["failed", "needs_review", "no_genes", "partial", "passed", "empty"];
const enc = encodeURIComponent;

export function Results({
  run,
  go,
  onNew,
  onState,
  initial,
}: {
  run: RunState;
  go: (p: string) => void;
  onNew: () => void;
  onState: (s: RunState) => void;
  initial?: { record?: string; gene?: string };
}) {
  const [view, setView] = useState<any>(null);
  const [search, setSearch] = useState("");
  const [health, setHealth] = useState("all");
  const [sort, setSort] = useState("review");
  const [refFilter, setRefFilter] = useState("all");
  const [focus, setFocus] = useState<string | null>(null);
  // Picking a column sorts by that gene's identity (lowest first) and makes it
  // the gene the footer exports; clearing it puts the previous sort back.
  const sortBefore = useRef<string | null>(null);
  // Wide windows: matrix on the left (pinned, as tall as the window allows),
  // the record on the right.
  const split = useSplit();
  const pickColumn = (gene: string | null) => {
    if (gene) {
      if (!focus) sortBefore.current = sort;
      if (sort !== "identity" && sort !== "coverage") setSort("identity");
    } else if (sortBefore.current) {
      setSort(sortBefore.current);
      sortBefore.current = null;
    }
    setFocus(gene);
  };
  const [sel, setSel] = useState<{ record: string | null; gene: string | null }>({ record: initial?.record ?? null, gene: initial?.gene ?? null });
  const [flagIndex, setFlagIndex] = useState(-1);
  const [showErrors, setShowErrors] = useState(false);
  const [showRefs, setShowRefs] = useState(false);
  const { busy, run: act } = useAction();
  const toast = useToast();
  const chrome = useChrome();
  useEffect(() => chrome({ guide: "results" }), [chrome]);

  const load = useCallback(() => api.get(`/runs/${run.id}/results`).then(setView), [run.id]);
  useEffect(() => {
    load().catch((e) => toast(e.message, "e"));
  }, [load, toast]);

  const flags = view?.flags ?? [];

  const records = useMemo(() => {
    if (!view) return [];
    let rows = view.records as any[];
    const q = search.trim().toLowerCase();
    if (q) rows = rows.filter((r) => r.id.toLowerCase().includes(q));
    if (health === "variants") rows = rows.filter(hasVariant);
    else if (health !== "all") rows = rows.filter((r) => (health === "review" ? r.health === "needs_review" || r.health === "no_genes" : r.health === health));
    if (refFilter !== "all") rows = rows.filter((r) => r.ref === refFilter);
    const gi = focus ? view.genes.findIndex((g: any) => g.name === focus) : -1;
    const val = (r: any, k: number) => (gi >= 0 ? r.cells[gi]?.[k] : Math.min(...r.cells.filter(Boolean).map((c: any) => c[k] ?? 999), 999)) ?? 999;
    const order = [...rows];
    if (sort === "review") order.sort((a, b) => HEALTH_ORDER.indexOf(a.health) - HEALTH_ORDER.indexOf(b.health) || b.review - a.review);
    if (sort === "identity") order.sort((a, b) => val(a, 2) - val(b, 2));
    if (sort === "coverage") order.sort((a, b) => val(a, 3) - val(b, 3));
    if (sort === "length") order.sort((a, b) => (a.length ?? 0) - (b.length ?? 0));
    if (sort === "ref") order.sort((a, b) => String(a.ref).localeCompare(String(b.ref)));
    return order;
  }, [view, search, health, sort, refFilter, focus]);
  // Pass rate per gene over the records shown (filters included), counted as
  // the run counts it; the run's own numbers when nothing is filtered out.
  const perGene = useMemo(() => {
    if (!view) return [];
    if (records.length === view.records.length || !view.pass_statuses) return view.per_gene;
    const pass = new Set<string>(view.pass_statuses);
    return view.genes.map((g: any, i: number) => {
      let passed = 0;
      let total = 0;
      for (const r of records) {
        const cell = r.cells?.[i];
        if (!cell || cell[1] === view.absent_status) continue;
        total += 1;
        if (pass.has(cell[1])) passed += 1;
      }
      return { name: g.name, label: g.label, passed, total };
    });
  }, [view, records]);

  // Filtered to one reference: draw that reference's genome above the matrix.
  const mapRef = useMemo(() => {
    if (!view?.several || refFilter === "all") return null;
    const card = view.references?.cards?.find((c: any) => c.letter === refFilter);
    if (!card || card.letter === view.references.cards[0]?.letter) return null;
    const own = new Map(card.genes.map((g: any) => [g.name, g]));
    return {
      id: card.label,
      length: card.length,
      genes: view.genes.map((g: any) => {
        const h: any = own.get(g.name);
        return h ? { ...g, start: h.start, end: h.end } : g;
      }),
    };
  }, [view, refFilter]);

  // Something is always open under the matrix: the asked-for record, else the
  // first flag, else the first row.
  useEffect(() => {
    if (!view || (sel.record && view.records.some((r: any) => r.id === sel.record))) return;
    const first = flags[0];
    if (first) setSel({ record: first.record, gene: first.gene });
    else if (records[0]) setSel({ record: records[0].id, gene: null });
  }, [view, sel.record, flags, records]);

  // The selection goes into the URL for copying a link, without a hashchange
  // (which would re-render the route and scroll the page to the top).
  useEffect(() => {
    if (!sel.record) return;
    const next = `#/run/results/${enc(sel.record)}${sel.gene ? "/" + enc(sel.gene) : ""}`;
    if (window.location.hash !== next) window.history.replaceState(null, "", next);
  }, [sel]);

  const select = useCallback((record: string, gene: string | null) => setSel({ record, gene }), []);
  const index = records.findIndex((r: any) => r.id === sel.record);
  const stepRecord = useCallback(
    (d: number) => {
      if (!records.length) return;
      const i = index < 0 ? 0 : (index + d + records.length) % records.length;
      setSel({ record: records[i].id, gene: sel.gene });
    },
    [records, index, sel.gene],
  );
  const stepFlag = useCallback(
    (d: number) => {
      if (!flags.length) return;
      const i = flagIndex < 0 ? (d > 0 ? 0 : flags.length - 1) : (flagIndex + d + flags.length) % flags.length;
      setFlagIndex(i);
      setSel({ record: flags[i].record, gene: flags[i].gene });
    },
    [flags, flagIndex],
  );
  const stepGene = useCallback(
    (d: number) => {
      const row = view?.records.find((r: any) => r.id === sel.record);
      if (!row) return;
      const present = view.genes.filter((_: any, i: number) => row.cells[i]).map((g: any) => g.name);
      if (!present.length) return;
      const at = present.indexOf(sel.gene);
      const i = at < 0 ? 0 : (at + d + present.length) % present.length;
      setSel({ record: sel.record, gene: present[i] });
    },
    [view, sel],
  );

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement;
      if (["INPUT", "TEXTAREA", "SELECT"].includes(t.tagName) || e.metaKey || e.ctrlKey || e.altKey) return;
      const keys: Record<string, () => void> = {
        j: () => stepFlag(1),
        J: () => stepFlag(1),
        k: () => stepFlag(-1),
        K: () => stepFlag(-1),
        ArrowDown: () => stepRecord(1),
        ArrowUp: () => stepRecord(-1),
        ArrowRight: () => stepGene(1),
        ArrowLeft: () => stepGene(-1),
      };
      const fn = keys[e.key];
      if (fn) {
        e.preventDefault();
        fn();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [stepFlag, stepRecord, stepGene]);

  if (!view) return <Loading />;
  const focusLabel = view.genes.find((g: any) => g.name === focus)?.label ?? focus;
  const n = view.numbers;
  const passRate = n.features ? (100 * n.passing) / n.features : 0;
  const exportGene = focus ?? sel.gene ?? view.default_export_gene;
  const exportLabel = view.genes.find((g: any) => g.name === exportGene)?.label ?? exportGene;
  const nextFlag = flags[(flagIndex + 1) % Math.max(1, flags.length)];

  const exportGeneNow = () =>
    act("export", async () => {
      await api.put(`/runs/${run.id}/export`, { genes: [exportLabel] });
      go("run/export");
    });
  const checkLine =
    n.checked > 0
      ? {
          main: `${fmt(n.check_counts.confirmed ?? 0)} of ${fmt(n.checked)} annotated genes match the reference`,
          rest: [
            ...Object.entries(n.check_counts)
              .filter(([k]) => k !== "confirmed")
              .map(([k, v]) => `${fmt(v as number)} ${k.replace(/_/g, " ")}`),
            ...(n.replaced > 0 ? [`tblastn’s placement used for ${fmt(n.replaced)}`] : []),
          ],
        }
      : null;
  const counts = {
    review: view.records.filter((r: any) => r.health === "needs_review" || r.health === "no_genes").length,
    passed: view.records.filter((r: any) => r.health === "passed").length,
    partial: view.records.filter((r: any) => r.health === "partial").length,
    failed: view.records.filter((r: any) => r.health === "failed").length,
    variants: view.records.filter(hasVariant).length,
  };

  return (
    <main className="wrap">
      <header className="page-head">
        <div className="col" style={{ gap: 6 }}>
          <div className="kick">
            Step 3 of 3 · Results · run {view.run_number}
            {view.several ? ` · ${view.references.cards.length} references` : ""}
          </div>
          <h1 className="h1">Results</h1>
        </div>
        <div style={{ display: "flex", gap: 10 }}>
          <button
            className="btn lg"
            onClick={async () => {
              onState({ ...run, stage: "setup" });
              await api.post(`/runs/${run.id}/back`);
            }}
            title="Back to Setup with the same files"
          >
            Change setup
          </button>
          <button className="btn lg" onClick={onNew}>
            New run
          </button>
        </div>
      </header>

      <div className="col" style={{ gap: 8 }}>
        <div className="strip" aria-label="Run summary">
          <span>
            <b>{passRate.toFixed(1)}%</b>
            <span className="k">of {fmt(n.features)} gene calls passed</span>
          </span>
          <span>
            <b>{fmt(n.records)}</b>
            <span className="k">records{n.failed ? ` · ${n.failed} failed` : ""}</span>
          </span>
          <span>
            <b className={n.review ? "o" : ""}>{fmt(n.review)}</b>
            <span className="k">need review</span>
          </span>
          {n.absent > 0 && (
            <span>
              <b className="g">{fmt(n.absent)}</b>
              <span className="k">not in sequence</span>
            </span>
          )}
          {flags.length > 0 && (
            <button className="btn a sm" style={{ marginLeft: "auto" }} onClick={() => stepFlag(1)} title="Next gene to review (J)">
              Review next · {nextFlag?.label} in {nextFlag?.record} →
            </button>
          )}
        </div>
        {(checkLine || n.partial_records > 0 || view.several || n.variants) && (
          <dl className="run-meta">
            {checkLine && (
              <div>
                <dt>Annotation check</dt>
                <dd>
                  <span>
                    {checkLine.main}
                    {checkLine.rest.length > 0 && <span className="s"> · {checkLine.rest.join(" · ")}</span>}
                  </span>
                </dd>
              </div>
            )}
            {n.partial_records > 0 && (
              <div>
                <dt>Partial records</dt>
                <dd>
                  <span>
                    {fmt(n.partial_records)} records<span className="s"> · {fmt(n.absent)} genes outside the sequence are not counted</span>
                  </span>
                </dd>
              </div>
            )}
            {n.variants && (
              <div>
                <dt>Variants</dt>
                <dd>
                  <span>
                    {n.variants.fs.genes ? (
                      <span className="o-text">
                        {fmt(n.variants.fs.genes)} frameshift{n.variants.fs.genes === 1 ? "" : "s"}
                      </span>
                    ) : (
                      "No frameshifts"
                    )}
                    {" · "}
                    {n.variants.stop.genes ? (
                      <span className="o-text">
                        {fmt(n.variants.stop.genes)} early stop{n.variants.stop.genes === 1 ? "" : "s"}
                      </span>
                    ) : (
                      "no early stops"
                    )}
                    {counts.variants > 0 && (
                      <>
                        {" · "}
                        <button
                          className="linkbtn"
                          onClick={() => {
                            setHealth("variants");
                            document.getElementById("matrix")?.scrollIntoView({ behavior: "smooth", block: "start" });
                          }}
                        >
                          Show these {fmt(counts.variants)} records
                        </button>
                      </>
                    )}
                  </span>
                  <button className="linkbtn run-meta-act" onClick={() => download(`/runs/${run.id}/export/variants`)}>
                    Download variants (TSV)
                  </button>
                </dd>
              </div>
            )}
            {view.several && (
              <div>
                <dt>References</dt>
                <dd>
                  {view.references.cards.map((c: any) => (
                    <span key={c.letter} className="run-ref">
                      <b>{c.letter}</b> {c.label} <span className="s">· {fmt(c.records)} record{c.records === 1 ? "" : "s"}</span>
                    </span>
                  ))}
                  <button className="linkbtn run-meta-act" aria-expanded={showRefs} onClick={() => setShowRefs(!showRefs)}>
                    {showRefs ? "Hide references summary" : "View references summary"}
                  </button>
                </dd>
              </div>
            )}
          </dl>
        )}
        {n.failed > 0 && (
          <Banner tone="e">
            <b>
              {n.failed} query record{n.failed > 1 ? "s" : ""} failed
            </b>{" "}
            and {n.failed > 1 ? "are" : "is"} not counted.{" "}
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

      {view.several && showRefs && (
        <ReferencesUsed
          refs={view.references}
          onOpen={(id: string) => select(id, null)}
          filter={refFilter}
          onFilter={(l: string) => {
            setRefFilter(l);
            document.getElementById("matrix")?.scrollIntoView({ behavior: "smooth", block: "start" });
          }}
        />
      )}

      <div className="tabs" role="tablist">
        <button className="on" role="tab" aria-selected="true">
          Genome map
        </button>
        <button role="tab" aria-selected="false" onClick={() => go("run/export")}>
          Export · FASTA / TSV
        </button>
      </div>

      <div className={split.on && sel.record ? "res-split" : "res-stack"}>
      <section className="sec res-left" id="matrix">
        <div className="sec-head">
          <h2 className="h2">
            <span className="num">①</span> Records × genes
          </h2>
          <span className="s">
            {fmt(records.length)} of {fmt(view.records.length)} records{focus ? ` · column ${focus} picked` : ""}
          </span>
        </div>
        <div style={{ display: "flex", flexWrap: "wrap", gap: 10, alignItems: "center" }}>
          <div className="seg fill grow" role="group" aria-label="Show" style={{ flex: "1 1 100%" }}>
            {[
              ["all", `All · ${fmt(view.records.length)}`],
              ["review", `Needs review · ${fmt(counts.review)}`],
              ["passed", `Passed · ${fmt(counts.passed)}`],
              ["partial", `Partial · ${fmt(counts.partial)}`],
              ["failed", `Failed · ${fmt(counts.failed)}`],
              ["variants", `Frameshift / early stop · ${fmt(counts.variants)}`],
            ]
              .filter(([k]) => k === "all" || k === "passed" || counts[k as keyof typeof counts] > 0)
              .map(([k, label]) => (
                <button key={k} className={health === k ? "on" : ""} aria-pressed={health === k} onClick={() => setHealth(k)}>
                  {label}
                </button>
              ))}
          </div>
          {view.several && (
            <select className="inp sm" aria-label="Reference filter" style={{ flex: "0 1 170px" }} value={refFilter} onChange={(e) => setRefFilter(e.target.value)}>
              <option value="all">All references</option>
              {view.references.cards.map((c: any) => (
                <option key={c.letter} value={c.letter}>
                  {c.letter} · {c.label}
                </option>
              ))}
            </select>
          )}
          <select className="inp sm" aria-label="Sort" style={{ flex: "0 1 240px" }} value={sort} onChange={(e) => setSort(e.target.value)}>
            <option value="review">Sort: needs review first</option>
            <option value="order">Sort: run order</option>
            <option value="identity">Sort: lowest identity{focus ? ` (${focus})` : ""} first</option>
            <option value="coverage">Sort: lowest coverage{focus ? ` (${focus})` : ""} first</option>
            <option value="length">Sort: shortest record first</option>
            {view.several && <option value="ref">Sort: by reference</option>}
          </select>
          <input className="inp sm" aria-label="Search record ID" placeholder="Search record ID" style={{ flex: "1 1 160px" }} value={search} onChange={(e) => setSearch(e.target.value)} />
        </div>
        <Matrix
          genes={mapRef ? mapRef.genes : view.genes}
          refId={mapRef ? mapRef.id : view.reference?.id ?? ""}
          refLength={mapRef ? mapRef.length : view.reference?.length ?? 0}
          perGene={perGene}
          records={records}
          several={view.several}
          selected={sel}
          focus={focus}
          onSelect={select}
          onFocus={pickColumn}
          height={split.on && sel.record ? split.matrixHeight : undefined}
        />
        <Fold id="matrix-legend" label="Legend and keys">
          <MatrixLegend />
          <p className="s" style={{ marginTop: 6 }}>
            Keys: ↑ ↓ record · ← → gene · J K next flag
          </p>
        </Fold>
      </section>

      {sel.record && (
        <div className="res-right">
          <RecordPanel
            run={run}
            recordId={sel.record}
            gene={sel.gene}
            onPick={(g) => setSel({ record: sel.record, gene: g })}
            nav={{ index, total: records.length, prev: () => stepRecord(-1), next: () => stepRecord(1) }}
            onChanged={() => load().catch(() => {})}
          />
        </div>
      )}
      </div>

      <footer className="foot">
        <button className="btn a" disabled={!exportGene || !!busy} onClick={exportGeneNow}>
          {busy === "export" ? <Spinner /> : null} Export {exportLabel} → FASTA
        </button>
        <a
          href="#"
          style={{ fontSize: 13, fontWeight: 600 }}
          onClick={(e) => {
            e.preventDefault();
            download(`/runs/${run.id}/export/tsv`);
          }}
        >
          TSV report
        </a>
        <a href="#/run/export" style={{ fontSize: 13, fontWeight: 600 }} onClick={(e) => (e.preventDefault(), go("run/export"))}>
          All export options
        </a>
        <span className="s" style={{ marginLeft: "auto" }}>
          {view.approved > 0 && `${view.approved} approved · `}
          {n.review > 0 ? `${fmt(n.review)} unreviewed will be left out` : ""}
        </span>
      </footer>
    </main>
  );
}

function ReferencesUsed({ refs, onOpen, filter, onFilter }: { refs: any; onOpen: (id: string, g?: string) => void; filter: string; onFilter: (l: string) => void }) {
  const cards = refs.cards;
  const [showCompare, setShowCompare] = useState(false);
  const [help, setHelp] = useState(false);
  const total = cards.reduce((n: number, c: any) => n + c.records, 0);
  const recs = (n: number) => `${fmt(n)} record${n === 1 ? "" : "s"}`;
  return (
    <>
      <section className="sec">
        <div className={refs.genes?.length > 0 ? "refs-split" : "col"}>
          <div className="col" style={{ gap: 16 }}>
            <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
              <h2 className="h2">References used</h2>
              <button className="qbtn sm" aria-label="How records and genes are matched to references" aria-haspopup="dialog" onClick={() => setHelp(true)}>
                ?
              </button>
            </div>
            <div className="refs-cards">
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
                    Used by <b>{recs(c.records)}</b> · {Math.round(c.share * 100)}% · median identity <b>{pct(c.median_identity)}</b>
                  </span>
                  {c.closest != null && (
                    <span className="s">
                      Fits best: {recs(c.closest)}
                      {c.closest > c.records ? ` (${fmt(c.closest - c.records)} keep ${cards[0].letter}: within ${fmt(refs.margin ?? 2)} points)` : ""}
                    </span>
                  )}
                  {c.records > 0 && (
                    <button className="linkbtn" style={{ alignSelf: "flex-start" }} onClick={() => onFilter(filter === c.letter ? "all" : c.letter)}>
                      {filter === c.letter ? "Show every record" : `Show ${c.letter}’s records`}
                    </button>
                  )}
                </div>
              ))}
            </div>
            <p className="s" style={{ margin: 0 }}>
              Each record uses the main reference unless another fits at least {fmt(refs.margin ?? 2)} points better.{refs.added > 0 ? ` ${fmt(refs.added)} genes came from another reference.` : ""}
            </p>
            <a href="#" style={{ fontSize: 14, fontWeight: 600, alignSelf: "flex-start" }} onClick={(e) => (e.preventDefault(), setShowCompare(!showCompare))}>
              {showCompare ? "Hide how the references differ" : "How the references differ"}
            </a>
          </div>
          {refs.genes?.length > 0 && <GeneLean genes={refs.genes} cards={cards} total={total} />}
        </div>
        {help && <RefsHelp margin={refs.margin ?? 2} main={cards[0]?.letter} onClose={() => setHelp(false)} />}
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
            (under {refs.far_identity}% protein identity).{" "}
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
            ({refs.boundary.join(", ")}): lengths may differ between references.
          </Banner>
        )}
        {refs.kept_over > 0 && <Banner tone="k">{refs.kept_over} records kept the main reference; another fit only slightly better.</Banner>}
        {refs.split > 0 && (
          <Banner tone="k">
            {refs.split} record{refs.split > 1 ? "s have" : " has"} genes closer to another reference.
          </Banner>
        )}
      </div>
    </>
  );
}

// Over every record: which reference each gene's protein is clearly closer to.
const LEAN_COLORS = ["var(--ink)", "var(--lift)", "var(--signal)", "var(--mute)"];
function GeneLean({ genes, cards }: { genes: any[]; cards: any[]; total: number }) {
  return (
    <div className="col" style={{ gap: 8 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", flexWrap: "wrap", gap: 8 }}>
        <span className="h3">Gene by gene · which reference each gene is closer to</span>
        <span className="legend" style={{ margin: 0 }}>
          {cards.map((c: any, i: number) => (
            <span key={c.letter}>
              <span className="sw" style={{ background: LEAN_COLORS[i % 4] }} /> closer to {c.letter}
            </span>
          ))}
          <span>
            <span className="sw" style={{ background: "var(--hair)", border: "1px solid var(--rule)" }} /> too close to call
          </span>
        </span>
      </div>
      <table className="mx tl lean">
        <thead>
          <tr>
            <th style={{ width: "14%" }}>Gene</th>
            <th>Records</th>
            {cards.map((c: any) => (
              <th key={c.letter} style={{ width: "10%", textAlign: "right" }}>
                {c.letter}
              </th>
            ))}
            <th style={{ width: "14%", textAlign: "right" }}>Too close</th>
          </tr>
        </thead>
        <tbody>
          {genes.map((g) => (
            <tr key={g.gene}>
              <th scope="row" style={{ fontWeight: 600 }}>
                {g.label}
              </th>
              <td>
                <span className="lean-bar" title={`${g.label}: ${cards.map((c: any) => `${g.closer[c.letter] ?? 0} closer to ${c.letter}`).join(", ")}, ${g.tie} too close to call`}>
                  {cards.map((c: any, i: number) =>
                    g.closer[c.letter] ? <b key={c.letter} style={{ width: `${(g.closer[c.letter] / Math.max(1, g.records)) * 100}%`, background: LEAN_COLORS[i % 4] }} /> : null,
                  )}
                  {g.tie > 0 && <b className="tie" style={{ width: `${(g.tie / Math.max(1, g.records)) * 100}%` }} />}
                </span>
              </td>
              {cards.map((c: any) => (
                <td key={c.letter} className="mono" style={{ textAlign: "right" }}>
                  {fmt(g.closer[c.letter] ?? 0)}
                </td>
              ))}
              <td className="mono" style={{ textAlign: "right", color: "var(--grey)" }}>
                {fmt(g.tie)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function RefsHelp({ margin, main, onClose }: { margin: number; main: string; onClose: () => void }) {
  return (
    <Dialog title="How records and genes are matched to references" onClose={onClose} width={560}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
        <h2 className="h2">References used</h2>
        <button className="btn g" onClick={onClose} aria-label="Close">
          Close
        </button>
      </div>
      <div className="help-box">
        <div>
          <b>Used by</b>
          <p>Every record is processed against one reference. It keeps the main reference ({main}) unless another fits it at least {fmt(margin)} points better, on a 0–100 fit of protein length × coverage × identity. The letter in front of each record in the matrix is the one it used.</p>
        </div>
        <div>
          <b>Fits best</b>
          <p>How many records each reference fits best, used or not. When this is higher than “Used by”, those records fit another reference only slightly better and kept {main}: references that close lift a record the same way.</p>
        </div>
        <div>
          <b>Gene by gene</b>
          <p>For each gene, in how many records its protein is clearly closer to one reference: by at least 1 identity point and 3 amino acids. Smaller gaps are “too close to call”. A gene that keeps leaning to another reference is worth a look; this is not a recombination test.</p>
        </div>
        <div>
          <b>Show a reference’s records</b>
          <p>Filters the matrix below to the records that used that reference. The matrix columns are the same genes for every reference, because all references share the run’s gene names.</p>
        </div>
      </div>
    </Dialog>
  );
}

// Side by side from SPLIT_MIN px; the matrix then fills the window's height.
const SPLIT_MIN = 1180;
function useSplit() {
  const read = () => ({
    on: typeof window !== "undefined" && window.innerWidth >= SPLIT_MIN,
    matrixHeight: typeof window !== "undefined" ? Math.max(320, window.innerHeight - 400) : 460,
  });
  const [state, setState] = useState(read);
  useEffect(() => {
    const on = () => setState(read());
    window.addEventListener("resize", on);
    return () => window.removeEventListener("resize", on);
  }, []);
  return state;
}

// A record with a gene flagged fs (frameshift) or stop (early stop codon).
function hasVariant(r: any): boolean {
  return (r.cells ?? []).some((c: any) => c && c[7]);
}
