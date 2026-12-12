// Step 2 · Which virus (C04) · New virus alias config (C05) · Review names (C06)
import { useEffect, useMemo, useState } from "react";
import { api, fmt, waitJob, type Job } from "../api";
import { useAppInfo, useChrome } from "../App";
import { ReviewMap } from "../maps";
import { Banner, Check, Dot, PillInput, Seg, Spinner, useAction, useToast } from "../ui";
import type { RunState } from "./Run";

// ── which virus is this? ─────────────────────────────────────────────────

export function VirusReview({ run, onState }: { run: RunState; onState: (s: RunState) => void }) {
  const [view, setView] = useState<any>(null);
  const [choice, setChoice] = useState<"existing" | "new">("existing");
  const [config, setConfig] = useState("");
  const [keywords, setKeywords] = useState<string[]>([]);
  const [custom, setCustom] = useState("");
  const { busy, run: act } = useAction();
  const chrome = useChrome();
  useEffect(() => chrome({ guide: "virus" }), [chrome]);
  useEffect(() => {
    api.get(`/runs/${run.id}/virus`).then((v) => {
      setView(v);
      setConfig(v.viruses[0]?.alias_config ?? "");
      const organism = v.metadata.find((m: any) => m.field === "organism");
      setKeywords(organism ? [organism.value] : []);
      if (!v.viruses.length) setChoice("new");
    });
  }, [run.id]);
  if (!view) return <Loading />;
  const use = () =>
    act("use", async () => onState(await api.post(`/runs/${run.id}/virus/use`, { alias_config: config, keywords: [...keywords, ...(custom.trim() ? [custom.trim()] : [])] })));
  const createNew = () => act("new", async () => onState(await api.post(`/runs/${run.id}/virus/new`)));
  const back = () => act("back", async () => onState(await api.post(`/runs/${run.id}/back`)));
  const picked = view.viruses.find((v: any) => v.alias_config === config);
  return (
    <main className="wrap">
      <header className="col" style={{ gap: 10 }}>
        <div className="kick o">Step 2 of 3 · Virus not recognised</div>
        <h1 className="h1">Which virus is this?</h1>
        <p className="lead">No alias config matched this reference’s metadata. Pick the config to use, or start a new one — you only do this once per virus.</p>
      </header>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))", gap: 24, borderTop: "2px solid var(--ink)", borderBottom: "1px solid var(--rule)", padding: "16px 0" }}>
        <div>
          <div className="kick">Reference</div>
          <div className="h3" style={{ marginTop: 4 }}>
            {view.reference.id} · {fmt(view.reference.length)} bp
          </div>
        </div>
        <div>
          <div className="kick">Suggested name</div>
          <div className="h3" style={{ marginTop: 4 }}>
            {view.guess}
          </div>
        </div>
        <div>
          <div className="kick">Metadata candidates</div>
          <div className="h3" style={{ marginTop: 4 }}>
            {view.metadata.length}
          </div>
        </div>
      </div>
      <Seg
        label="Config choice"
        value={choice}
        onChange={setChoice}
        options={[
          { value: "existing", label: "Use an existing virus config", disabled: !view.viruses.length },
          { value: "new", label: "Create a new virus config" },
        ]}
        style={{ alignSelf: "flex-start" }}
      />
      <div className="row" style={{ gap: 48 }}>
        {choice === "existing" ? (
          <section className="sec" style={{ flex: "999 1 520px" }}>
            <div>
              <h2 className="h2">Reuse a registered virus</h2>
              <p className="s" style={{ margin: "4px 0 0" }}>
                Its alias config is applied to this run.
              </p>
            </div>
            <div className="fld">
              <label htmlFor="v1">Existing virus</label>
              <select id="v1" className="inp" value={config} onChange={(e) => setConfig(e.target.value)}>
                {view.viruses.map((v: any) => (
                  <option key={v.alias_config} value={v.alias_config}>
                    {v.virus} · {v.config} · {v.canonicals} canonical names
                  </option>
                ))}
              </select>
            </div>
            <div className="fld">
              <label>Save a metadata value as a new keyword</label>
              <div style={{ display: "flex", flexWrap: "wrap", gap: 8, borderBottom: "2px solid var(--ink)", padding: "8px 0" }}>
                {view.metadata.map((m: any) => {
                  const on = keywords.includes(m.value);
                  return (
                    <button key={m.field + m.value} className={`pill${on ? " f" : " g"}`} onClick={() => setKeywords(on ? keywords.filter((k) => k !== m.value) : [...keywords, m.value])}>
                      {m.value}
                      {on ? " ×" : ""}
                    </button>
                  );
                })}
              </div>
            </div>
            <div className="fld">
              <label htmlFor="v2">Or type a custom keyword</label>
              <input id="v2" className="inp" placeholder={`e.g. ${picked?.virus ?? "PEDV"}`} value={custom} onChange={(e) => setCustom(e.target.value)} />
            </div>
            <p className="s">Next time a reference with this keyword in its metadata is detected as {picked?.virus ?? "this virus"} automatically.</p>
          </section>
        ) : (
          <section className="sec" style={{ flex: "999 1 520px" }}>
            <h2 className="h2">Start a new alias config</h2>
            <p className="p">
              Canonical names are seeded from the reference’s {view.seed.feature_type} genes ({view.seed.canonicals.length}): {view.seed.canonicals.slice(0, 10).join(", ")}
              {view.seed.canonicals.length > 10 ? "…" : ""}. Then tblastn coordinates suggest which query names are safe aliases, and you confirm each one.
            </p>
          </section>
        )}
        <section className="sec" style={{ flex: "1 1 340px" }}>
          <h2 className="h3">Reference metadata · {view.metadata.length}</h2>
          <table className="mx tl">
            <thead>
              <tr>
                <th style={{ width: "36%" }}>Field</th>
                <th>Value</th>
              </tr>
            </thead>
            <tbody>
              {view.metadata.map((m: any) => (
                <tr key={m.field + m.value}>
                  <td className="s">{m.field}</td>
                  <td className={m.field === "db_xref" ? "mono" : ""}>{m.value}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      </div>
      <div className="foot">
        <button className="btn" onClick={back}>
          ← Back
        </button>
        {choice === "existing" ? (
          <button className="btn a" disabled={!config || !!busy} onClick={use}>
            {busy === "use" ? <Spinner /> : null} Use this config →
          </button>
        ) : (
          <button className="btn a" disabled={!!busy} onClick={createNew}>
            Set up the new virus →
          </button>
        )}
        <span className="s">Then: unknown gene names, if any.</span>
      </div>
    </main>
  );
}

// ── new virus: alias config ──────────────────────────────────────────────

export function Bootstrap({ run, onState }: { run: RunState; onState: (s: RunState) => void }) {
  const [view, setView] = useState<any>(null);
  const [name, setName] = useState("");
  const [keywords, setKeywords] = useState<string[]>([]);
  const [canonicals, setCanonicals] = useState<string[]>([]);
  const [newCanonical, setNewCanonical] = useState("");
  const [rows, setRows] = useState<any[]>([]);
  const [job, setJob] = useState<Job | null>(null);
  const { busy, run: act } = useAction();
  const info = useAppInfo();
  const chrome = useChrome();
  useEffect(() => chrome({ guide: "bootstrap" }), [chrome]);
  const load = async () => {
    const v = await api.get(`/runs/${run.id}/virus`);
    setView(v);
    setRows(v.suggestions.map((r: any) => ({ ...r, action: r.default_action })));
    return v;
  };
  useEffect(() => {
    load().then((v) => {
      setName(v.guess);
      setKeywords([v.guess]);
      setCanonicals(v.seed.canonicals);
    });
  }, [run.id]);
  if (!view) return <Loading />;
  const generate = () =>
    act("generate", async () => {
      const { job: id } = await api.post(`/runs/${run.id}/bootstrap/suggest`, { canonicals, virus: name });
      const done = await waitJob(id, setJob, 500);
      setJob(null);
      if (done.state === "error") throw new Error(done.error);
      await load();
    });
  const save = () =>
    act("save", async () => onState(await api.post(`/runs/${run.id}/bootstrap/save`, { virus: name, keywords, canonicals, rows })), "Alias config saved");
  const diag = view.diagnostics ?? {};
  const toSave = rows.filter((r) => r.action === "save").length;
  const left = rows.length - toSave;
  return (
    <main className="wrap">
      <header className="col" style={{ gap: 10 }}>
        <div className="kick o">Step 2 of 3 · New virus setup</div>
        <h1 className="h1">Create an alias config for a new virus</h1>
        <p className="lead">Seed canonical names from the reference, then let tblastn coordinates suggest which query names are safe aliases. You confirm every one.</p>
      </header>
      <div className="row" style={{ gap: 48 }}>
        <section className="sec" style={{ flex: "1 1 420px" }}>
          <div style={{ display: "flex", gap: 12, alignItems: "baseline" }}>
            <span className="big" style={{ fontSize: 21 }}>
              1
            </span>
            <h2 className="h2">Virus registry entry</h2>
          </div>
          <div className="fld">
            <label htmlFor="n1">Virus name</label>
            <input id="n1" className="inp" value={name} onChange={(e) => setName(e.target.value)} />
          </div>
          <div className="fld">
            <label>Registry keywords</label>
            <PillInput values={keywords} onChange={setKeywords} placeholder="add a keyword…" label="Add a registry keyword" />
          </div>
          <p className="s">Used to recognise this virus in reference metadata next time.</p>
        </section>
        <section className="sec" style={{ flex: "1 1 420px" }}>
          <div style={{ display: "flex", gap: 12, alignItems: "baseline" }}>
            <span className="big" style={{ fontSize: 21 }}>
              2
            </span>
            <h2 className="h2">Reference canonical names</h2>
          </div>
          <p className="s">
            {view.seed.feature_type} · {canonicals.length} seed canonicals from the reference
          </p>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
            {canonicals.map((c) => (
              <span key={c} className="pill">
                {c}
              </span>
            ))}
          </div>
          <div style={{ display: "flex", gap: 12, alignItems: "flex-end", flexWrap: "wrap" }}>
            <div className="fld" style={{ flex: "1 1 200px" }}>
              <label htmlFor="n2">Add canonical target</label>
              <input id="n2" className="inp" placeholder="e.g. ORF1ab" value={newCanonical} onChange={(e) => setNewCanonical(e.target.value)} />
            </div>
            <button
              className="btn"
              disabled={!newCanonical.trim()}
              onClick={() => {
                setCanonicals(Array.from(new Set([...canonicals, newCanonical.trim()])));
                setNewCanonical("");
              }}
            >
              Add canonical
            </button>
          </div>
        </section>
      </div>
      <section className="sec">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 12 }}>
          <div style={{ display: "flex", gap: 12, alignItems: "baseline" }}>
            <span className="big" style={{ fontSize: 21 }}>
              3
            </span>
            <h2 className="h2">Alias suggestions</h2>
          </div>
          <button className={rows.length ? "btn" : "btn p"} disabled={!!busy || !info?.blast} onClick={generate}>
            {busy === "generate" ? <Spinner /> : null} {rows.length ? "Generate again" : "Generate suggestions"}
          </button>
        </div>
        {!info?.blast && <Banner>tblastn is not available, so suggestions cannot be generated. You can still save the seed canonicals and continue.</Banner>}
        {job && (
          <div className="col" style={{ gap: 6 }}>
            <div className={`bar${job.total ? "" : " ind"}`}>
              <b style={{ width: job.total ? `${(100 * job.done) / job.total}%` : undefined }} />
            </div>
            <span className="s">{job.message || "Running tblastn and matching query annotations…"}</span>
          </div>
        )}
        {(rows.length > 0 || diag.records_tblastn_run !== undefined) && (
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(150px, 1fr))", gap: 16 }}>
            <div>
              <div className="big" style={{ fontSize: 26 }}>
                {fmt(view.records)}
              </div>
              <div className="s">records</div>
            </div>
            {diag.lifted_features_total !== undefined && (
              <div>
                <div className="big" style={{ fontSize: 26 }}>
                  {fmt(diag.lifted_features_total)}
                </div>
                <div className="s">lifted features</div>
              </div>
            )}
            {diag.matched_query_features_total !== undefined && (
              <div>
                <div className="big" style={{ fontSize: 26 }}>
                  {fmt(diag.matched_query_features_total)}
                </div>
                <div className="s">matched features</div>
              </div>
            )}
            <div>
              <div className="big o" style={{ fontSize: 26 }}>
                {rows.length}
              </div>
              <div className="s">suggestions</div>
            </div>
          </div>
        )}
        {diag.llm_review?.status && <p className="s">LLM review: {diag.llm_review.status}. It sees names, qualifiers, record IDs and coordinates — never sequences.</p>}
        {rows.length > 0 ? (
          <div style={{ overflowX: "auto" }}>
            <table className="mx tl">
              <thead>
                <tr>
                  <th style={{ width: "11%" }}>Action</th>
                  <th style={{ width: "25%" }}>Raw query name</th>
                  <th style={{ width: "22%" }}>Canonical</th>
                  <th style={{ width: "10%" }}>Confidence</th>
                  <th style={{ width: "8%" }}>Support</th>
                  <th>LLM</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r, i) => (
                  <tr key={r.raw_value + i}>
                    <td>
                      <select className="inp sm" aria-label={`Action for ${r.raw_value}`} value={r.action} onChange={(e) => setRows(rows.map((x, j) => (j === i ? { ...x, action: e.target.value } : x)))}>
                        <option value="save">Save</option>
                        <option value="ignore">Exclude</option>
                        <option value="skip">Skip</option>
                      </select>
                    </td>
                    <td>{r.raw_value}</td>
                    <td>
                      <select className="inp sm" aria-label={`Canonical for ${r.raw_value}`} value={r.canonical_name ?? ""} onChange={(e) => setRows(rows.map((x, j) => (j === i ? { ...x, canonical_name: e.target.value } : x)))}>
                        {canonicals.map((c) => (
                          <option key={c} value={c}>
                            {c}
                          </option>
                        ))}
                      </select>
                    </td>
                    <td className={r.confidence === "high" ? "" : "o-text"}>{r.confidence ?? "—"}</td>
                    <td>{r.support ?? r.support_count ?? "—"}</td>
                    <td className={r.llm_reviewed ? "" : "s"}>{r.llm_reviewed ? `${r.llm_action} → ${r.llm_canonical_name ?? "—"} · ${r.llm_reason ?? ""}` : "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          !job && <p className="s">Suggestions appear only when a query annotation overlaps a tblastn-lifted reference gene with IoU ≥ 0.90. Duplicates across records merge into one row with a support count.</p>
        )}
      </section>
      <div className="foot">
        <button className="btn" onClick={() => act("back", async () => onState(await api.post(`/runs/${run.id}/back`)))}>
          ← Back
        </button>
        <button className="btn a" disabled={!name.trim() || !!busy} onClick={save}>
          {busy === "save" ? <Spinner /> : null} Save alias config and continue →
        </button>
        <span className="s">
          {toSave} alias{toSave === 1 ? "" : "es"} will be saved{rows.length ? ` · ${left} left out of this run` : ""}
        </span>
      </div>
    </main>
  );
}

// ── review names ─────────────────────────────────────────────────────────

const KEEP = "";
const NEW = "__new__";

export function Names({ run, onState }: { run: RunState; onState: (s: RunState) => void }) {
  const [view, setView] = useState<any>(null);
  const [job, setJob] = useState<Job | null>(null);
  const [map, setMap] = useState<Record<string, string>>({});
  const [save, setSave] = useState<Record<string, string[]>>({});
  const [refAdd, setRefAdd] = useState<string[]>([]);
  const [newCanonical, setNewCanonical] = useState("");
  const [newFor, setNewFor] = useState<string | null>(null);
  const { busy, run: act } = useAction();
  const toast = useToast();
  const chrome = useChrome();
  useEffect(() => chrome({ guide: "names" }), [chrome]);

  const absorb = (v: any, keep = false) => {
    setView(v);
    setRefAdd(v.unknown_ref);
    setMap((old) => {
      const next: Record<string, string> = {};
      for (const r of v.rows) next[r.key] = keep && r.key in old ? old[r.key] : r.suggestion ?? KEEP;
      return next;
    });
    setSave((old) => {
      const next: Record<string, string[]> = {};
      for (const r of v.rows) next[r.key] = keep && r.key in old ? old[r.key] : r.save_default;
      return next;
    });
  };

  useEffect(() => {
    let live = true;
    (async () => {
      let v = await api.get(`/runs/${run.id}/names`);
      if (v.status === "pending" && v.job) {
        await waitJob(v.job, (j) => live && setJob(j), 500);
        v = await api.get(`/runs/${run.id}/names`);
      }
      if (live) {
        setJob(null);
        absorb(v);
      }
    })().catch((e) => toast(e.message, "e"));
    return () => {
      live = false;
    };
  }, [run.id]);

  const refGenes = view?.references?.[0]?.genes ?? [];
  const counts = useMemo(() => {
    const ev = (view?.rows ?? []).map((r: any) => r.evidence?.verdict);
    return { match: ev.filter((v: string) => v === "match").length, spans: ev.filter((v: string) => v === "spans").length, inside: ev.filter((v: string) => v === "inside").length };
  }, [view]);

  if (!view) {
    return (
      <main className="wrap">
        <header className="col" style={{ gap: 10 }}>
          <div className="kick o">Step 2 of 3 · Review names</div>
          <h1 className="h1">Checking names…</h1>
        </header>
        <div className="col" style={{ gap: 8, padding: 20, border: "2px solid var(--ink)" }}>
          <span className="kick">Loading</span>
          <span className="p">Checking where each name sits on the reference…</span>
          <div className={`bar${job?.total ? "" : " ind"}`}>
            <b style={{ width: job?.total ? `${(100 * job.done) / job.total}%` : undefined }} />
          </div>
          <span className="s">{job?.message || "Lifting a few records per name with tblastn"}</span>
        </div>
      </main>
    );
  }

  const rows = view.rows;
  const mapped = rows.filter((r: any) => map[r.key]).length;
  const addCanonicals = (names: string[]) =>
    act(
      "canonical",
      async () => {
        const v = await api.post(`/runs/${run.id}/names/canonical`, { names });
        absorb(v, true);
        return v.added;
      },
      `${names.length} canonical name${names.length > 1 ? "s" : ""} added to the alias config`,
    );
  const llm = () =>
    act("llm", async () => {
      const v = await api.post(`/runs/${run.id}/names/llm`);
      absorb(v, false);
    }, "LLM suggestions applied — you still decide");
  const apply = () =>
    act("apply", async () => {
      const decisions = Object.fromEntries(rows.map((r: any) => [r.key, map[r.key] || null]));
      const out = await api.post(`/runs/${run.id}/names/apply`, { decisions, save });
      if (out.saved) toast(`${out.saved} alias${out.saved > 1 ? "es" : ""} saved to config`);
      if (out.blocked?.length) toast(`Kept raw for this run: ${out.blocked.join(", ")} (mapping them would rename other features too)`, "e");
      onState(out);
    });

  const verdictText = (r: any) => {
    const e = r.evidence ?? {};
    switch (e.verdict) {
      case "match":
        return (
          <>
            <Dot m="d" />
            &nbsp; Matches <b>{e.gene}</b> at {fmt(e.start)}–{fmt(e.end)} · IoU {e.iou} · {e.agree}/{e.checked} records
          </>
        );
      case "spans":
        return (
          <>
            <Dot m="q" />
            &nbsp; Spans {e.genes.length} genes, {e.genes[0]}–{e.genes[e.genes.length - 1]}. A precursor:{" "}
            {view.lift_missing ? "its genes are lifted on their own, so keeping it raw loses nothing." : "keeping it raw is usually right."}
          </>
        );
      case "inside":
        return (
          <>
            <Dot m="q" />
            &nbsp; Lies inside <b>{e.gene}</b>. A sub-part, not a gene of its own.
          </>
        );
      case "overlaps":
        return (
          <>
            <Dot m="l" />
            &nbsp; Partly overlaps <b>{e.gene}</b> · IoU {e.iou}. Check before mapping.
          </>
        );
      case "mixed":
        return (
          <>
            <Dot m="l" />
            &nbsp; Sits in different places on different records ({e.agree}/{e.checked} agree).
          </>
        );
      case "none":
        return (
          <>
            <Dot m="n" />
            &nbsp; Does not overlap any reference gene.
          </>
        );
      default:
        return <span className="s">Position not checked{view.status === "error" ? " (tblastn could not run)" : ""}.</span>;
    }
  };
  const hit = (r: any) => {
    const e = r.evidence ?? {};
    return e.verdict === "spans" ? e.genes : e.gene ? [e.gene] : [];
  };

  return (
    <main className="wrap">
      <header className="col" style={{ gap: 10 }}>
        <div className="kick o">Step 2 of 3 · Review names</div>
        <h1 className="h1">{rows.length ? `${rows.length} name${rows.length > 1 ? "s" : ""} to decide` : "Nothing to decide"}</h1>
        <p className="s">
          {view.virus} · <span className="mono">{view.config}</span> · {view.canonicals.length} canonical names
          {rows.length ? " · map the names you trust; the rest keep their raw name" : " · every query gene name is already known"}
        </p>
      </header>
      {view.status === "error" && <Banner>Position check unavailable (tblastn could not run). Decide from the names, or use the LLM.</Banner>}

      {view.unknown_ref.length > 0 && (
        <section className="sec o">
          <h2 className="h3">
            {view.unknown_ref.length} reference gene{view.unknown_ref.length > 1 ? "s are" : " is"} not in the alias database
          </h2>
          <p className="p">Lifting still works for {view.unknown_ref.length > 1 ? "them" : "it"} (tblastn matches protein, not names), but {view.unknown_ref.length > 1 ? "they" : "it"} will appear with the raw name. Add as canonical names so future runs recognise them.</p>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 12, alignItems: "center" }}>
            {view.unknown_ref.map((n: string) => {
              const on = refAdd.includes(n);
              return (
                <button key={n} className={`pill${on ? " f" : " g"}`} onClick={() => setRefAdd(on ? refAdd.filter((x) => x !== n) : [...refAdd, n])}>
                  {n} {on ? "×" : "+"}
                </button>
              );
            })}
            <button className="btn" disabled={!refAdd.length || !!busy} onClick={() => addCanonicals(refAdd)}>
              Add as canonical name{refAdd.length > 1 ? "s" : ""}
            </button>
          </div>
        </section>
      )}

      {rows.length > 0 ? (
        <section className="sec">
          <div className="sec-head">
            <h2 className="h2">Names to decide</h2>
            {view.status === "ok" ? (
              <span className="s">
                Position check: {counts.match} match one gene · {counts.spans} span several · {counts.inside} lie inside a gene
              </span>
            ) : null}
            {view.llm && (
              <button className="btn sm" disabled={!!busy} onClick={llm}>
                {busy === "llm" ? <Spinner /> : null} Suggest with LLM
              </button>
            )}
          </div>
          {view.llm && <p className="s">The LLM gets names, qualifiers, record IDs, coordinates and canonical names, never sequences. Its suggestions pre-fill the choices; you still decide.</p>}
          {view.llm_diagnostics?.status && view.llm_diagnostics.status !== "reviewed" && <Banner>LLM review {view.llm_diagnostics.status}; the position-based suggestions were kept.</Banner>}
          <div style={{ overflowX: "auto" }}>
            <table className="mx tl" style={{ minWidth: 820 }}>
              <thead>
                <tr>
                  <th style={{ width: "20%" }}>Unknown name</th>
                  <th style={{ width: "9%" }}>Appears in</th>
                  <th style={{ width: "39%" }}>Where it sits on the reference</th>
                  <th style={{ width: "20%" }}>Map to canonical</th>
                  <th style={{ width: "12%" }}>Save to config</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r: any) => {
                  const chosen = map[r.key] ?? KEEP;
                  const disagree = r.llm?.action === "save_alias" && r.evidence?.verdict === "match" && r.llm.canonical_name !== r.evidence.gene;
                  return (
                    <tr key={r.key} style={{ verticalAlign: "top" }}>
                      <td style={{ paddingTop: 14 }}>
                        <b>{r.candidates[0]}</b>
                        {r.candidates.length > 1 && <div className="s">also: {r.candidates.slice(1).join(" · ")}</div>}
                      </td>
                      <td style={{ paddingTop: 14 }} title={r.records.slice(0, 12).join(", ")}>
                        {r.records.length} rec
                      </td>
                      <td style={{ paddingTop: 14, paddingBottom: 14 }}>
                        {r.on_reference && refGenes.length > 0 && (
                          <div style={{ maxWidth: 420 }}>
                            <ReviewMap genes={refGenes} a={r.on_reference.start} b={r.on_reference.end} label={r.candidates[0]} hit={hit(r)} />
                          </div>
                        )}
                        <div style={{ fontSize: 13, marginTop: 6 }}>{verdictText(r)}</div>
                        {r.llm && (
                          <div className="s" style={{ marginTop: 4 }}>
                            LLM: {r.llm.action} → {r.llm.canonical_name ?? "none"} ({r.llm.confidence}). {r.llm.reason}
                            {disagree && ` The coordinates say ${r.evidence.gene}, so the mapping follows them.`}
                          </div>
                        )}
                      </td>
                      <td style={{ paddingTop: 10 }}>
                        <select
                          className="inp"
                          aria-label={`Map ${r.candidates[0]}`}
                          value={chosen}
                          onChange={(e) => {
                            const v = e.target.value;
                            if (v === NEW) {
                              setNewFor(r.key);
                              return;
                            }
                            setMap({ ...map, [r.key]: v });
                            if (!v) setSave({ ...save, [r.key]: [] });
                          }}
                        >
                          <option value={KEEP}>Keep raw name</option>
                          {view.canonicals.map((c: string) => (
                            <option key={c} value={c}>
                              {c}
                            </option>
                          ))}
                          <option value={NEW}>+ New canonical name…</option>
                        </select>
                        {newFor === r.key && (
                          <div style={{ display: "flex", gap: 6, marginTop: 6 }}>
                            <input className="inp sm" autoFocus aria-label="New canonical name" placeholder="ORF5a" value={newCanonical} onChange={(e) => setNewCanonical(e.target.value)} />
                            <button
                              className="btn sm"
                              disabled={!newCanonical.trim() || !!busy}
                              onClick={async () => {
                                const name = newCanonical.trim();
                                await addCanonicals([name]);
                                setMap({ ...map, [r.key]: name });
                                setNewCanonical("");
                                setNewFor(null);
                              }}
                            >
                              Add
                            </button>
                            <button className="btn g" onClick={() => setNewFor(null)}>
                              Cancel
                            </button>
                          </div>
                        )}
                      </td>
                      <td style={{ paddingTop: 14 }}>
                        {chosen ? (
                          <div className="col" style={{ gap: 6 }}>
                            {r.candidates.map((c: string) => {
                              const on = (save[r.key] ?? []).includes(c);
                              const risky = r.shared.includes(c);
                              return (
                                <label key={c} style={{ display: "flex", gap: 8, alignItems: "center", fontSize: 13 }} title={risky ? "Also used by features meant to be something else: saving it would rename those too." : ""}>
                                  <Check on={on} label={`Save ${c}`} onChange={(v) => setSave({ ...save, [r.key]: v ? [...(save[r.key] ?? []), c] : (save[r.key] ?? []).filter((x) => x !== c) })} />
                                  <span className={risky ? "o-text" : ""}>{r.candidates.length > 1 ? c : "Save"}</span>
                                </label>
                              );
                            })}
                          </div>
                        ) : (
                          <span className="s">Kept raw</span>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <p className="s">Ticked names are saved to the alias config so future runs recognise them. Unticked mappings apply to this run only.</p>
        </section>
      ) : (
        <div className="empty">
          <span className="h3">Nothing to decide</span>
          <p className="p">Every query gene name is already in the alias config.</p>
        </div>
      )}

      <div className="foot">
        <button className="btn" onClick={() => act("back", async () => onState(await api.post(`/runs/${run.id}/back`)))}>
          ← Back
        </button>
        <button className="btn a" disabled={!!busy} onClick={apply}>
          {busy === "apply" ? <Spinner /> : null} Run annotation →
        </button>
        {rows.length > 0 && (
          <span className="p">
            <b>{mapped}</b> mapped · <b>{rows.length - mapped}</b> kept raw
          </span>
        )}
      </div>
    </main>
  );
}

export const Loading = () => (
  <main className="wrap">
    <p className="s">
      <Spinner /> Loading…
    </p>
  </main>
);
