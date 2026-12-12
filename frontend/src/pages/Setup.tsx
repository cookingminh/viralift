// Step 1 · Setup (C01 no files yet · C02 one reference · C03 several references)
import { useEffect, useState } from "react";
import { api, bytes, fmt, pct } from "../api";
import { useAppInfo, useChrome } from "../App";
import { MultiRefMap, RefMap } from "../maps";
import { Banner, Dot, Drop, Seg, Spinner, Toggle, useAction } from "../ui";
import type { RunState } from "./Run";

type Saved = { id: string; virus_name: string; length: number; genes: number; default?: boolean; description?: string };

export function Setup({ run, onState, lost, go }: { run: RunState; onState: (s: RunState) => void; lost: boolean; go: (p: string) => void }) {
  const [view, setView] = useState<any>(null);
  const { busy, run: act } = useAction();
  const chrome = useChrome();
  const info = useAppInfo();
  useEffect(() => chrome({ guide: "setup" }), [chrome]);

  useEffect(() => {
    api.get(`/runs/${run.id}/setup`).then(setView);
  }, [run.id]);

  const put = (body: object) => act("put", async () => setView(await api.put(`/runs/${run.id}/setup`, body)));
  const uploadQuery = (files: File[]) => act("query", async () => setView(await api.upload(`/runs/${run.id}/query`, "file", files)));
  const uploadRefs = (files: File[]) => act("refs", async () => setView(await api.upload(`/runs/${run.id}/references`, "files", files)));
  const forget = (id: string) =>
    act("forget", async () => {
      await api.del(`/references/${encodeURIComponent(id)}`);
      setView(await api.put(`/runs/${run.id}/setup`, { ref_key: null }));
    }, `${id} removed from saved references.`);
  const proceed = () =>
    act("continue", async () => {
      const s = await api.post<RunState>(`/runs/${run.id}/continue`);
      onState(s);
    });

  if (!view) {
    return (
      <main className="wrap">
        <p className="s">
          <Spinner /> Loading…
        </p>
      </main>
    );
  }

  const several = view.mode === "several";
  const query = view.query;
  const preview = view.preview;
  const multi = view.multi;
  const saved: Saved[] = view.saved;
  const savedLabel = (e: Saved) => `${e.virus_name || "Unknown virus"} · ${e.id} · ${fmt(e.length)} bp · ${e.genes} genes${e.default ? " · default" : ""}`;
  const refChoice = view.ref_key?.startsWith("saved:") ? view.ref_key : view.ref_key ? "upload" : "";
  const uploadedRef = view.ref_key?.startsWith("upload:") ? view.uploads.find((u: any) => `upload:${u.id}` === view.ref_key) : null;
  const nothing = !query && !view.ref_key && !(view.ref_keys?.length);

  const hint = (() => {
    if (several) {
      if (view.problems.length) return "Fix the reference problems above to continue.";
      const need = Math.max(0, 2 - (view.ref_keys?.length ?? 0));
      if (need) return `Add ${need} more reference${need > 1 ? "s" : ""}${query ? "" : " and a query file"} to continue.`;
      return query ? "" : "Add a query file to continue.";
    }
    if (!query && !view.ref_key) return "Add a reference and a query file to continue.";
    if (!view.ref_key) return "Add a reference to continue.";
    if (!query) return "Add a query file to continue.";
    return "";
  })();

  return (
    <main className="wrap">
      <header className="col" style={{ gap: 10 }}>
        <div className="kick">Step 1 of 3 · Setup</div>
        <h1 className="h1">Set up a run</h1>
        {nothing && (
          <p className="lead">
            Upload one well-annotated reference and the genomes to standardise. ViraLift picks direct extraction or tblastn lifting per record and only asks about gene names it cannot resolve.
          </p>
        )}
      </header>
      {lost && <Banner tone="k">The app was restarted, so the previous run is gone. This is a fresh one.</Banner>}

      <div className="row" style={{ gap: 48 }}>
        <section className="sec" style={{ flex: "1 1 440px" }}>
          <h2 className="h2">Query records</h2>
          {query ? (
            <>
              <div className="file">
                <div style={{ flex: "1 1 200px", minWidth: 0 }}>
                  <div style={{ fontWeight: 600 }} className="clip">
                    {query.name}
                  </div>
                  <div className="s">
                    {fmt(query.records)} records · {bytes(query.size)}
                  </div>
                </div>
                <label className="btn g" style={{ cursor: "pointer" }}>
                  Use a different file
                  <input type="file" hidden accept=".gb,.gbk,.genbank,.gbff" onChange={(e) => e.target.files?.[0] && uploadQuery([e.target.files[0]])} />
                </label>
              </div>
              {query.virus ? (
                <p className="p">
                  <Dot m="d" />
                  &nbsp; Looks like <b>{query.virus.name}</b> ({query.virus.matched} of the first {query.virus.checked} records).
                </p>
              ) : (
                <p className="s">No registered virus recognised in the first records. You can still run; the reference decides the alias config.</p>
              )}
            </>
          ) : (
            <>
              <Drop title="Drop GenBank files here, or browse" hint="One file with one or more genomes; annotation is optional" onFiles={uploadQuery} busy={busy === "query"} />
              <p className="s">
                No data yet?{" "}
                <a href="#/crawler" onClick={(e) => (e.preventDefault(), go("crawler"))}>
                  Fetch genomes from NCBI in Data crawler →
                </a>
              </p>
            </>
          )}
        </section>

        <section className="sec" style={{ flex: "1 1 440px" }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 12 }}>
            <h2 className="h2">{several ? "References" : "Reference"}</h2>
            <Seg
              label="How many references"
              value={view.mode}
              onChange={(mode) => put({ mode })}
              options={[
                { value: "one", label: "One reference" },
                { value: "several", label: "Several references" },
              ]}
            />
          </div>
          {!several ? (
            <>
              {saved.length > 0 && (
                <div className="fld">
                  <label htmlFor="ref">Saved reference</label>
                  <select
                    id="ref"
                    className="inp"
                    value={refChoice}
                    onChange={(e) => (e.target.value === "upload" || e.target.value === "" ? put({ ref_key: null }) : put({ ref_key: e.target.value }))}
                  >
                    <option value="">Upload a new reference…</option>
                    {uploadedRef && <option value="upload">Uploaded · {uploadedRef.name}</option>}
                    {saved.map((e) => (
                      <option key={e.id} value={`saved:${e.id}`}>
                        {savedLabel(e)}
                      </option>
                    ))}
                  </select>
                </div>
              )}
              {!view.ref_key && <Drop title="Drop a GenBank file here, or browse" hint="One well-annotated GenBank record (.gb, .gbk)" onFiles={uploadRefs} busy={busy === "refs"} />}
              {view.ref_key?.startsWith("saved:") && (
                <div style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap" }}>
                  {preview?.entry?.default && <span className="pill f">default</span>}
                  {view.suggested && view.ref_key === `saved:${view.suggested}` && query?.virus && (
                    <span className="p">Suggested: the query looks like {query.virus.name}, and this is its {preview?.entry?.default ? "default" : "most recent"} reference.</span>
                  )}
                  <button className="btn g" onClick={() => forget(view.ref_key.slice(6))}>
                    Forget
                  </button>
                </div>
              )}
              {uploadedRef && (
                <div className="file">
                  <div style={{ flex: "1 1 200px" }}>
                    <div style={{ fontWeight: 600 }}>{uploadedRef.name}</div>
                    <div className="s">Uploaded · saved to your references after the run</div>
                  </div>
                  <button className="btn g" onClick={() => put({ ref_key: null })}>
                    Use a different file
                  </button>
                </div>
              )}
              {!view.ref_key && <p className="s">The reference is remembered after the run, so next time you only add the query.</p>}
            </>
          ) : (
            <MultiPicker view={view} saved={saved} put={put} upload={uploadRefs} busy={busy === "refs"} />
          )}
        </section>
      </div>

      {!several && preview && <ReferencePreview preview={preview} put={put} />}
      {several && multi && <MultiPreview view={view} />}

      {Boolean(query || view.ref_key || view.ref_keys?.length) && <RunOptions options={view.options} put={put} />}

      {nothing && (
        <aside className="row" style={{ gap: 48 }}>
          <section className="sec" style={{ flex: "1 1 420px" }}>
            <h2 className="h3">How a run works</h2>
            {[
              "Every record is placed against the reference’s genes: copied from its own annotation, or found with tblastn.",
              "Names the alias config does not know are shown to you once. Everything else is renamed silently.",
              "You review the few calls that look off, then export one gene — e.g. ORF5 — as FASTA.",
            ].map((t, i) => (
              <div key={i} style={{ display: "flex", gap: 14 }}>
                <span className="big" style={{ fontSize: 32, width: 28 }}>
                  {i + 1}
                </span>
                <p className="p">{t}</p>
              </div>
            ))}
          </section>
          <section className="sec" style={{ flex: "1 1 340px" }}>
            <h2 className="h3">File requirements</h2>
            <ul className="p" style={{ margin: 0, paddingLeft: 18, display: "flex", flexDirection: "column", gap: 6 }}>
              <li>Reference: exactly one GenBank record with usable CDS or mat_peptide annotations.</li>
              <li>Query: one or more GenBank records; annotations are optional.</li>
              <li>
                Extensions <span className="mono">.gb</span> and <span className="mono">.gbk</span>.
              </li>
              <li>
                The alias config is auto-detected from <span className="mono">virus_alias_registry.json</span>.
              </li>
            </ul>
            {info?.data_dir && <p className="s">Your configs and references are kept in {info.data_dir}.</p>}
          </section>
        </aside>
      )}

      <div className="foot">
        <button className="btn a" disabled={!view.ready || busy === "continue"} onClick={proceed}>
          {busy === "continue" ? <Spinner /> : null} Continue
        </button>
        {view.ready ? (
          <span className="p">
            Ready ·{" "}
            {several ? (
              <>
                {view.ref_keys.length} references (<b>{multi?.cards?.[0]?.label}</b> main) → <b>{query?.name}</b>
              </>
            ) : (
              <>
                <b>{preview?.id}</b> → <b>{query?.name}</b> · {view.options.use_ref_names ? "the reference’s names" : "canonical names"}
              </>
            )}
          </span>
        ) : (
          <span className="s">{hint}</span>
        )}
        {several && view.ready && <span className="s" style={{ marginLeft: "auto" }}>Records without annotation are lifted against every reference: about {view.ref_keys.length}× the time.</span>}
      </div>
    </main>
  );
}

function ReferencePreview({ preview, put }: { preview: any; put: (b: object) => void }) {
  if (preview.error) {
    return (
      <section className="sec e">
        <Banner tone="e">
          <b>We could not load this reference.</b> {preview.error}
        </Banner>
        <div>
          <button className="btn" onClick={() => put({ ref_key: null })}>
            Choose another file
          </button>
        </div>
      </section>
    );
  }
  return (
    <section className="sec">
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", flexWrap: "wrap", gap: 8 }}>
        <h2 className="h2">What this reference will look for</h2>
        <span className="s">
          {preview.strain !== preview.id ? `${preview.strain} · ` : ""}
          {preview.id} · {fmt(preview.length)} bp
        </span>
      </div>
      {preview.mismatch && (
        <Banner>
          This reference is <b>{preview.mismatch.ref}</b>, but the query looks like <b>{preview.mismatch.query}</b>. Pick a {preview.mismatch.query} reference unless this is on purpose.
        </Banner>
      )}
      <div style={{ overflowX: "auto" }}>
        <RefMap length={preview.length} genes={preview.genes} label={`Reference gene map, ${preview.id}`} />
      </div>
      <p className="p">
        {preview.genes.length} {preview.feature_type} genes, drawn by reading frame so overlapping ORFs stay apart,{" "}
        {preview.alias ? (
          <>
            named by the alias config <span className="mono">{preview.alias}</span>
          </>
        ) : (
          <>with no alias config yet: you will set one up next</>
        )}
        . Every query record is placed against this map.
      </p>
      {preview.raw?.length > 0 && <p className="s">Named raw (not in the alias config): {preview.raw.slice(0, 8).join(", ")}. You can add them as canonical names in the next step.</p>}
      {preview.query && (
        <p className="s">
          Query: {fmt(preview.query.records)} records · {fmt(preview.query.full)} near full length · {fmt(preview.query.partial)} partial (under {pct(preview.query.share * 100, 0)} of the reference length).
          {preview.query.partial > 0 && " Genes outside a partial record show as Not in sequence."}
        </p>
      )}
    </section>
  );
}

function MultiPicker({ view, saved, put, upload, busy }: { view: any; saved: Saved[]; put: (b: object) => void; upload: (f: File[]) => void; busy: boolean }) {
  const keys: string[] = view.ref_keys ?? [];
  const nameOf = (key: string) => {
    if (key.startsWith("saved:")) return key.slice(6);
    return view.uploads.find((u: any) => `upload:${u.id}` === key)?.name ?? key;
  };
  const toggle = (key: string) => put({ ref_keys: keys.includes(key) ? keys.filter((k) => k !== key) : [...keys, key] });
  const letters = "ABCD";
  const uploads = view.uploads.map((u: any) => `upload:${u.id}`);
  const pool = Array.from(new Set([...saved.map((s) => `saved:${s.id}`), ...uploads]));
  return (
    <>
      <p className="p">
        A record is processed with another reference when it is clearly closer to it than the main one, and a gene only one reference has is still found. Worth it when the query spans lineages one reference does not represent.
      </p>
      <div className="fld">
        <label>Saved references · 2 to {view.max_references}</label>
        <div style={{ display: "flex", flexWrap: "wrap", gap: 8, borderBottom: "2px solid var(--ink)", padding: "8px 0" }}>
          {pool.length === 0 && <span className="s">No saved references yet: upload GenBank files.</span>}
          {pool.map((key) => {
            const i = keys.indexOf(key);
            const entry = saved.find((s) => `saved:${s.id}` === key);
            return (
              <button key={key} className={`pill${i === 0 ? " f" : i > 0 ? "" : " g"}`} onClick={() => toggle(key)} title={entry ? `${entry.virus_name} · ${fmt(entry.length)} bp` : "uploaded"}>
                {i >= 0 ? `${letters[i]} · ` : "+ "}
                {nameOf(key)}
              </button>
            );
          })}
        </div>
      </div>
      <div className="row" style={{ gap: 24, alignItems: "flex-end" }}>
        {keys.length >= 2 && (
          <div className="fld" style={{ flex: "1 1 240px" }}>
            <label htmlFor="main">Main reference (A)</label>
            <select id="main" className="inp" value={keys[0]} onChange={(e) => put({ main: e.target.value })}>
              {keys.map((k) => (
                <option key={k} value={k}>
                  {nameOf(k)}
                </option>
              ))}
            </select>
          </div>
        )}
        <label className="btn" style={{ cursor: "pointer" }}>
          {busy ? <Spinner /> : null} Or upload GenBank files
          <input type="file" hidden multiple accept=".gb,.gbk,.genbank,.gbff" onChange={(e) => e.target.files && upload(Array.from(e.target.files))} />
        </label>
      </div>
      {view.query?.virus && keys.some((k) => k.startsWith("saved:")) && <p className="s">Pre-selected: the saved {view.query.virus.name} references, the default one as main.</p>}
      {view.problems.map((p: string) => (
        <Banner key={p}>{p}</Banner>
      ))}
    </>
  );
}

function MultiPreview({ view }: { view: any }) {
  const multi = view.multi;
  const cards = multi.cards ?? [];
  const pairs = multi.pairs ?? [];
  const [pairKey, setPairKey] = useState<string>("");
  const [onlyDiff, setOnlyDiff] = useState(true);
  const pair = pairs.find((p: any) => `${p.a}${p.b}` === pairKey) ?? pairs[0];
  const diffGenes = pair ? pair.genes.filter((g: any) => g.kind !== "same") : [];
  const shown = pair ? (onlyDiff ? diffGenes : pair.genes) : [];
  const shownRefs = pair ? cards.filter((c: any) => c.letter === pair.a || c.letter === pair.b) : cards;
  return (
    <section className="sec">
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", flexWrap: "wrap", gap: 8 }}>
        <h2 className="h2">Your references and how they differ</h2>
        <span className="s">
          {cards.length} references · {cards[0]?.feature_type} genes · named by {cards[0]?.alias ?? "no alias config yet"}
        </span>
      </div>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", gap: 24 }}>
        {cards.map((c: any, i: number) => (
          <div key={c.letter} className="col" style={{ gap: 4 }}>
            <div style={{ display: "flex", gap: 8, alignItems: "baseline" }}>
              <span className="big" style={{ fontSize: 32 }}>
                {c.letter}
              </span>
              <span className={`pill ${i === 0 ? "f" : "g"}`}>{i === 0 ? "Main" : "Extra"}</span>
            </div>
            <b>{c.strain !== c.label ? `${c.strain} · ${c.label}` : c.label}</b>
            <span className="s">
              {c.genes.length} {c.feature_type} genes · {fmt(c.length)} bp
            </span>
          </div>
        ))}
      </div>
      {cards.length < 2 && <Banner tone="k">Add at least one more reference to compare them.</Banner>}
      {pair && (
        <>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 16, alignItems: "center" }}>
            <span className="lbl">Pair to compare</span>
            <Seg value={`${pair.a}${pair.b}`} onChange={setPairKey} options={pairs.map((p: any) => ({ value: `${p.a}${p.b}`, label: `${p.a} · ${p.b}` }))} />
            <span className="lbl" style={{ marginLeft: 16 }}>
              Show
            </span>
            <Seg
              value={onlyDiff ? "diff" : "all"}
              onChange={(v) => setOnlyDiff(v === "diff")}
              options={[
                { value: "diff", label: `Differences · ${diffGenes.length}` },
                { value: "all", label: `All genes · ${pair.genes.length}` },
              ]}
            />
          </div>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))", gap: 16 }}>
            <div>
              <div className="big">{pair.identity != null ? pct(pair.identity * 100) : "—"}</div>
              <div className="s">protein identity over the shared genes</div>
            </div>
            <div>
              <div className="big">{pair.shared}</div>
              <div className="s">genes in both</div>
            </div>
            <div>
              <div className={`big${pair.boundary.length ? " o" : ""}`}>{pair.boundary.length}</div>
              <div className="s">gene{pair.boundary.length === 1 ? "" : "s"} with different boundaries</div>
            </div>
            <div>
              <div className="big">{pair.only_a.length + pair.only_b.length}</div>
              <div className="s">genes only one has</div>
            </div>
          </div>
          <div className="col" style={{ gap: 8 }}>
            <div style={{ overflowX: "auto" }}>
              <MultiRefMap refs={shownRefs} pairs={pairs} diff={pair.boundary} />
            </div>
            <div className="legend">
              <span>One row per reference, lined up on the main one.</span>
              <span>Ribbons join the same gene: darker = closer proteins.</span>
              <span style={{ color: "var(--signal-text)", fontWeight: 600 }}>Orange: the gene starts or ends somewhere else.</span>
              <span>Hover a gene for its coordinates.</span>
            </div>
          </div>
          {shown.length > 0 ? (
            <div style={{ overflowX: "auto" }}>
              <table className="mx tl">
                <thead>
                  <tr>
                    <th style={{ width: "20%" }}>Gene</th>
                    <th style={{ width: "20%" }}>Protein identity</th>
                    <th>Difference</th>
                  </tr>
                </thead>
                <tbody>
                  {shown.map((g: any) => (
                    <tr key={g.name}>
                      <th scope="row" style={{ fontWeight: 600 }}>
                        {g.name}
                      </th>
                      <td>{g.identity != null ? pct(g.identity * 100) : "—"}</td>
                      <td>
                        <Dot m={g.kind === "boundary" || g.kind.startsWith("only") ? "l" : g.kind === "same" ? "d" : "t"} />
                        &nbsp; {g.kind === "boundary" ? "Different boundaries — " : g.kind === "divergent" ? "Sequence differs — " : ""}
                        {g.describe}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p className="s">No differences beyond sequence identity for this pair.</p>
          )}
          {pair.boundary.length > 0 && (
            <Banner>
              {pair.boundary.length} gene{pair.boundary.length > 1 ? "s start or end" : " starts or ends"} at different places in {pair.a} and {pair.b}: <b>{pair.boundary.join(", ")}</b>. A record lifted against {pair.a} gets {pair.a}’s boundaries, one lifted against {pair.b} gets {pair.b}’s, so{" "}
              {pair.boundary.length > 1 ? "these genes" : pair.boundary[0]} can differ in length between records. If the output must be uniform, use references that agree on this boundary, or one reference.
            </Banner>
          )}
          {pair.redundant && <Banner tone="k">{pair.a} and {pair.b} are nearly identical: the second adds little to the run.</Banner>}
          {multi.query && (
            <p className="s">
              Query: {fmt(multi.query.records)} records · {fmt(multi.query.full)} near full length · {fmt(multi.query.partial)} partial.
            </p>
          )}
        </>
      )}
    </section>
  );
}

function RunOptions({ options, put }: { options: any; put: (b: object) => void }) {
  const [draft, setDraft] = useState({
    min_coverage: String(Math.round(options.min_coverage * 100)),
    min_identity: String(Math.round(options.min_identity * 100)),
    evalue: String(options.evalue),
    rescue_window: String(options.rescue_window),
  });
  const commit = () => {
    const next = {
      min_coverage: Math.max(0, Math.min(100, Number(draft.min_coverage))) / 100,
      min_identity: Math.max(0, Math.min(100, Number(draft.min_identity))) / 100,
      evalue: Number(draft.evalue),
      rescue_window: Math.max(10, Math.min(500, Math.round(Number(draft.rescue_window)))),
    };
    if (Object.values(next).some((v) => Number.isNaN(v))) return;
    put({ options: next });
  };
  const field = (key: keyof typeof draft, label: string) => (
    <div className="fld">
      <label htmlFor={key}>{label}</label>
      <input id={key} className="inp" inputMode="decimal" value={draft[key]} onChange={(e) => setDraft({ ...draft, [key]: e.target.value })} onBlur={commit} onKeyDown={(e) => e.key === "Enter" && commit()} />
    </div>
  );
  return (
    <section className="sec">
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", flexWrap: "wrap", gap: 8 }}>
        <h2 className="h2">Run options</h2>
        <span className="s">Defaults suit most viral datasets.</span>
      </div>
      <div className="row" style={{ gap: 32 }}>
        <div className="col" style={{ flex: "1 1 420px", gap: 18 }}>
          <Toggle
            on={options.lift_missing}
            onChange={(v) => put({ options: { lift_missing: v } })}
            title="Lift genes the annotation is missing"
            help="Genes a record does not name (precursors, short peptides) are searched with tblastn. Annotated genes stay as they are."
          />
          <Toggle
            on={options.check_annotations}
            onChange={(v) => put({ options: { check_annotations: v } })}
            title="Check annotations against the reference"
            help="Each annotated gene is aligned to the reference protein, so a 69 nt “VP1” fragment shows 11%, not 100%."
          />
          <Toggle
            on={options.use_ref_names}
            onChange={(v) => put({ options: { use_ref_names: v } })}
            title="Output the reference’s own gene names"
            help="Off: canonical names from the alias config (e.g. ORF5). On: the reference’s original name."
          />
        </div>
        <div className="col" style={{ flex: "1 1 380px", gap: 12 }}>
          <span className="lbl">Thresholds · tblastn and annotation check</span>
          <div className="grid2">
            {field("min_coverage", "Min coverage (%)")}
            {field("min_identity", "Min identity (%)")}
            {field("evalue", "E-value")}
            {field("rescue_window", "Rescue window (bp)")}
          </div>
          <span className="s">Permissive by default for divergent viral genomes. Tighten for higher-confidence extraction.</span>
        </div>
      </div>
    </section>
  );
}

