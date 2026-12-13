// Step 1 · Setup: a query file and one to four references (several when more than one)
import { useEffect, useRef, useState } from "react";
import { api, bytes, fmt, pct } from "../api";
import { useChrome } from "../App";
import { ReferenceCompare } from "../compare";
import { RefMap } from "../maps";
import { Banner, Dot, Drop, Slider, Spinner, Toggle, useAction } from "../ui";
import type { RunState } from "./Run";

type Saved = { id: string; virus_name: string; length: number; genes: number; default?: boolean; description?: string };
type Ref = { key: string; name: string; file?: string; virus?: string; length?: number; genes?: number; default?: boolean; saved?: boolean; error?: string };

export function Setup({ run, onState, lost, go }: { run: RunState; onState: (s: RunState) => void; lost: boolean; go: (p: string) => void }) {
  const [view, setView] = useState<any>(null);
  const { busy, run: act } = useAction();
  const chrome = useChrome();
  useEffect(() => chrome({ guide: "setup" }), [chrome]);

  useEffect(() => {
    api.get(`/runs/${run.id}/setup`).then(setView);
  }, [run.id]);

  const put = (body: object) => act("put", async () => setView(await api.put(`/runs/${run.id}/setup`, body)));
  const uploadQuery = (files: File[]) => act("query", async () => setView(await api.upload(`/runs/${run.id}/query`, "file", files)));
  const uploadRefs = (files: File[]) => act("refs", async () => setView(await api.upload(`/runs/${run.id}/references`, "files", files)));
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

  const refs: Ref[] = view.refs ?? [];
  const several = refs.length > 1;
  const query = view.query;
  const preview = view.preview;
  const multi = view.multi;
  const saved: Saved[] = view.saved;
  const setRefs = (keys: string[]) => put({ ref_keys: keys });

  const hint = (() => {
    if (!query && !refs.length) return "Add a query file and a reference to continue.";
    if (!refs.length) return "Add a reference to continue.";
    if (view.problems.length || refs.some((r) => r.error)) return "Fix the reference problems above to continue.";
    if (!query) return "Add a query file to continue.";
    return "";
  })();

  return (
    <main className="wrap">
      <header className="col" style={{ gap: 10 }}>
        <div className="kick">Step 1 of 3 · Setup</div>
        <h1 className="h1">Set up a run</h1>
      </header>
      {lost && <Banner tone="k">The app restarted. Starting a new run.</Banner>}

      <div className="setup-cols">
        <section className="sec">
          <div className="sec-head">
            <h2 className="h2">Query records</h2>
            {!query && (
              <a href="#/crawler" className="s" onClick={(e) => (e.preventDefault(), go("crawler"))}>
                Fetch from NCBI →
              </a>
            )}
          </div>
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
                <p className="s">Virus not recognised. The reference decides the alias config.</p>
              )}
            </>
          ) : (
            <>
              <Drop title="Drop GenBank files here, or browse" hint=".gb / .gbk · one or more genomes · annotation optional" onFiles={uploadQuery} busy={busy === "query"} />
            </>
          )}
        </section>

        <RefPicker view={view} refs={refs} saved={saved} setRefs={setRefs} put={put} upload={uploadRefs} busy={busy === "refs"} go={go} />
      </div>

      {!several && preview && <ReferencePreview preview={preview} put={put} />}
      {several && multi?.cards?.length > 1 && multi.pairs && <ReferenceCompare cards={multi.cards} pairs={multi.pairs} min={multi.boundary_min_nt ?? 15} query={multi.query} />}

      {Boolean(query || refs.length) && <RunOptions options={view.options} put={put} />}

      <div className="foot">
        <button className="btn a" disabled={!view.ready || busy === "continue"} onClick={proceed}>
          {busy === "continue" ? <Spinner /> : null} Continue
        </button>
        {view.ready ? (
          <span className="p">
            Ready ·{" "}
            {several ? (
              <>
                {refs.length} references, <b>{multi?.cards?.[0]?.label}</b> main → <b>{query?.name}</b>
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
        {several && view.ready && <span className="s" style={{ marginLeft: "auto" }}>Lifting runs against every reference: about {refs.length}× the time.</span>}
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
          <button className="btn" onClick={() => put({ ref_keys: [] })}>
            Choose another reference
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
          This reference is <b>{preview.mismatch.ref}</b>, but the query looks like <b>{preview.mismatch.query}</b>.
        </Banner>
      )}
      <div style={{ overflowX: "auto" }}>
        <RefMap length={preview.length} genes={preview.genes} label={`Reference gene map, ${preview.id}`} />
      </div>
      <p className="p">
        {preview.genes.length} {preview.feature_type} genes ·{" "}
        {preview.alias ? (
          <>
            alias config <span className="mono">{preview.alias}</span>
          </>
        ) : (
          <>no alias config yet (set up next)</>
        )}
      </p>
      {preview.raw?.length > 0 && <p className="s">Not in the alias config: {preview.raw.slice(0, 8).join(", ")}.</p>}
      {preview.query && (
        <p className="s">
          Query: {fmt(preview.query.records)} records · {fmt(preview.query.full)} near full length · {fmt(preview.query.partial)} partial (under {pct(preview.query.share * 100, 0)} of reference length).
          
        </p>
      )}
    </section>
  );
}

const LETTERS = "ABCD";

function RefPicker(props: { view: any; refs: Ref[]; saved: Saved[]; setRefs: (k: string[]) => void; put: (b: object) => void; upload: (f: File[]) => void; busy: boolean; go: (p: string) => void }) {
  const { view, refs, saved, setRefs, upload, busy } = props;
  const keys = refs.map((r) => r.key);
  const max: number = view.max_references;
  const several = refs.length > 1;
  const remove = (key: string) => setRefs(keys.filter((k) => k !== key));
  const virus = view.query?.virus?.name;
  return (
    <section className="sec">
      <div className="sec-head">
        <h2 className="h2">{several ? "References" : "Reference"}</h2>
        <LibraryMenu saved={saved} uploads={view.uploads} keys={keys} max={max} virus={virus} onChange={setRefs} go={props.go} />
      </div>
      {refs.length > 0 && (
        <ol className="refs" aria-label="References">
          {refs.map((r, i) => (
            <li key={r.key} className={`ref-row${r.error ? " e" : ""}`}>
              {several && <span className="ref-letter">{LETTERS[i]}</span>}
              <div className="ref-main">
                <div className="ref-name">
                  <b className="clip">{r.name}</b>
                  {several && i === 0 && <span className="pill f">Main</span>}
                  {i > 0 && !r.error && r.virus && refs[0].virus && r.virus !== refs[0].virus && <span className="pill o">Other virus</span>}
                  {r.default && <span className="pill g">Default</span>}
                </div>
                <div className="s clip">
                  {r.error
                    ? r.error
                    : [r.virus || "Unknown virus", r.length ? `${fmt(r.length)} bp` : null, r.genes != null ? `${r.genes} genes` : null, view.ref_suggested ? `suggested for ${virus}` : r.saved ? "saved" : "uploaded"]
                        .filter(Boolean)
                        .join(" · ")}
                </div>
              </div>
              <div className="ref-acts">
                {several && i > 0 && !r.error && (
                  <button className="btn g sm" onClick={() => props.put({ main: r.key })}>
                    Make main
                  </button>
                )}
                <button className="x" aria-label={`Remove ${r.name}`} title="Remove" onClick={() => remove(r.key)}>
                  ×
                </button>
              </div>
            </li>
          ))}
        </ol>
      )}
      {refs.length === 0 ? (
        <Drop title="Drop GenBank files here, or browse" hint={`.gb / .gbk · one annotated genome per reference · up to ${max}`} multiple onFiles={upload} busy={busy} />
      ) : refs.length < max ? (
        <Drop compact title={several ? "Add another reference" : "Add references to compare lineages"} hint="Drop files or browse" multiple onFiles={upload} busy={busy} />
      ) : (
        <p className="s">{max} references: the most a run can use.</p>
      )}
      {several && <p className="s">Each record uses its closest reference. Make main the one whose names and coordinates lead.</p>}
      {view.problems.map((p: string) => (
        <Banner key={p}>{p}</Banner>
      ))}
    </section>
  );
}

function LibraryMenu(props: { saved: Saved[]; uploads: { id: string; name: string }[]; keys: string[]; max: number; virus?: string; onChange: (k: string[]) => void; go: (p: string) => void }) {
  const { saved, keys, max, virus } = props;
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState("");
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent) => box.current && !box.current.contains(e.target as Node) && setOpen(false);
    const esc = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", esc);
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("keydown", esc);
    };
  }, [open]);
  const extraUploads = props.uploads.filter((u) => !keys.includes(`upload:${u.id}`));
  if (!saved.length && !extraUploads.length) return null;
  const needle = q.trim().toLowerCase();
  const match = (e: Saved) => !needle || `${e.id} ${e.virus_name} ${e.description ?? ""}`.toLowerCase().includes(needle);
  const same = saved.filter((e) => match(e) && (!virus || e.virus_name === virus));
  const other = saved.filter((e) => match(e) && virus && e.virus_name !== virus);
  const full = keys.length >= max;
  const toggle = (key: string) => props.onChange(keys.includes(key) ? keys.filter((k) => k !== key) : [...keys, key]);
  const item = (key: string, title: string, meta: string, tag?: string) => {
    const on = keys.includes(key);
    return (
      <button key={key} role="menuitemcheckbox" aria-checked={on} className={`lib-item${on ? " on" : ""}`} disabled={!on && full} onClick={() => toggle(key)}>
        <span className="box" aria-hidden="true">{on ? "✓" : ""}</span>
        <span className="lib-text">
          <span className="lib-title">
            {title}
            {tag && <span className="pill g">{tag}</span>}
          </span>
          <span className="s">{meta}</span>
        </span>
      </button>
    );
  };
  const row = (e: Saved) => item(`saved:${e.id}`, e.id, `${e.virus_name || "Unknown virus"} · ${fmt(e.length)} bp · ${e.genes} genes`, e.default ? "Default" : undefined);
  return (
    <div className="lib" ref={box}>
      <button className="linkbtn" aria-haspopup="menu" aria-expanded={open} onClick={() => setOpen(!open)}>
        Saved references ▾
      </button>
      {open && (
        <div className="lib-menu" role="menu">
          {saved.length > 6 && <input className="inp" placeholder="Search saved references" value={q} autoFocus onChange={(e) => setQ(e.target.value)} />}
          <div className="lib-list">
            {same.length > 0 && virus && <div className="lbl">{virus}</div>}
            {same.map(row)}
            {other.length > 0 && <div className="lbl">Other viruses</div>}
            {other.map(row)}
            {extraUploads.length > 0 && !needle && <div className="lbl">Uploaded in this run</div>}
            {!needle && extraUploads.map((u) => item(`upload:${u.id}`, u.name, "not saved yet"))}
            {needle && !same.length && !other.length && <p className="s">No saved reference matches “{q}”.</p>}
          </div>
          <div className="lib-foot">
            <span className="s">{full ? `${max} selected: the most a run can use.` : `Pick up to ${max}.`}</span>
            <a href="#/aliases" className="s" onClick={(e) => (e.preventDefault(), props.go("aliases"))}>
              Manage →
            </a>
          </div>
        </div>
      )}
    </div>
  );
}

function RunOptions({ options, put }: { options: any; put: (b: object) => void }) {
  const [draft, setDraft] = useState({
    evalue: String(options.evalue),
    rescue_window: String(options.rescue_window),
  });
  const commit = () => {
    const next = {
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
            help="Find genes missing from the annotation with tblastn."
          />
          <Toggle
            on={options.check_annotations}
            onChange={(v) => put({ options: { check_annotations: v } })}
            title="Check annotations against the reference"
            help="Align annotated genes to the reference protein to catch fragments."
          />
          <Toggle
            on={options.use_ref_names}
            onChange={(v) => put({ options: { use_ref_names: v } })}
            title="Output the reference’s own gene names"
            help="Instead of the canonical names."
          />
        </div>
        <div className="col" style={{ flex: "1 1 380px", gap: 12 }}>
          <span className="lbl">Thresholds · tblastn and annotation check</span>
          <div className="grid2">
            <Slider id="min_coverage" label="Min coverage" value={Math.round(options.min_coverage * 100)} onCommit={(v) => put({ options: { min_coverage: v / 100 } })} />
            <Slider id="min_identity" label="Min identity" value={Math.round(options.min_identity * 100)} onCommit={(v) => put({ options: { min_identity: v / 100 } })} />
            {field("evalue", "E-value")}
            {field("rescue_window", "Rescue window (bp)")}
          </div>
        </div>
      </div>
    </section>
  );
}

