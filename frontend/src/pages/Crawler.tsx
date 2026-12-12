// Data crawler (C12)
import { useEffect, useMemo, useState } from "react";
import { api, download, fmt, waitJob, type Job } from "../api";
import { useChrome } from "../App";
import { Banner, Check, Seg, Spinner, useAction } from "../ui";

const today = () => new Date().toISOString().slice(0, 10).replace(/-/g, "/");
const STORE = "viralift.crawler";

export function Crawler({ go }: { go: (p: string) => void }) {
  const chrome = useChrome();
  useEffect(() => chrome({ guide: "crawler" }), [chrome]);
  const saved = JSON.parse(localStorage.getItem(STORE) || "{}");
  const [viruses, setViruses] = useState<{ virus: string; organism: string }[]>([]);
  const [form, setForm] = useState<any>({
    email: saved.email ?? "",
    api_key: saved.api_key ?? "",
    by: "query",
    virus: "",
    organism: "",
    dataset: "complete",
    use_length: true,
    min_length: 14000,
    max_length: 16000,
    use_dates: true,
    date_from: "2019/01/01",
    date_to: today(),
    country: "",
    extra: "",
    max_records: 1000,
    accessions: "",
    manual: "",
    use_ledger: true,
  });
  const [query, setQuery] = useState("");
  const [editing, setEditing] = useState(false);
  const [count, setCount] = useState<any>(null);
  const [job, setJob] = useState<Job | null>(null);
  const [result, setResult] = useState<any>(null);
  const [error, setError] = useState<string | null>(null);
  const [advanced, setAdvanced] = useState(false);
  const { busy, run: act } = useAction();

  useEffect(() => {
    api.get("/crawler").then((c) => {
      setViruses(c.viruses);
      if (c.viruses[0]) setForm((f: any) => ({ ...f, virus: f.virus || c.viruses[0].virus, organism: f.organism || c.viruses[0].organism }));
    });
  }, []);
  useEffect(() => {
    localStorage.setItem(STORE, JSON.stringify({ email: form.email, api_key: form.api_key }));
  }, [form.email, form.api_key]);
  const body = useMemo(() => ({ ...form, manual: editing ? form.manual : "" }), [form, editing]);
  useEffect(() => {
    if (editing) return;
    const t = setTimeout(() => api.post("/crawler/query", body).then((q) => setQuery(q.query)), 200);
    return () => clearTimeout(t);
  }, [body, editing]);

  const set = (k: string, v: any) => {
    setForm({ ...form, [k]: v });
    setCount(null);
  };
  // Fetching needs the NCBI email: say so where it is typed instead of greying
  // the buttons out.
  const [needEmail, setNeedEmail] = useState(false);
  const needsEmail = () => {
    if (form.email.trim()) return false;
    setNeedEmail(true);
    document.getElementById("c1")?.focus();
    return true;
  };
  const doCount = () =>
    !needsEmail() &&
    act("count", async () => {
      setError(null);
      setCount(await api.post("/crawler/count", body));
    });
  const crawl = () =>
    !needsEmail() &&
    act("crawl", async () => {
      setError(null);
      setResult(null);
      const { job: id } = await api.post("/crawler/crawl", body);
      const done = await waitJob(id, setJob, 800);
      setJob(null);
      if (done.state === "error") {
        setError(done.error ?? "Crawl failed");
        return;
      }
      setResult(done.result);
    });
  const send = (path: string) => {
    sessionStorage.setItem("viralift.crawler_file", path);
    go("run");
  };

  return (
    <main className="wrap">
      <header className="col" style={{ gap: 6 }}>
        <div className="kick">Data crawler</div>
        <h1 className="h1">Fetch genomes from NCBI</h1>
      </header>

      <div className="crawl-cols">
        <section className="sec">
          <div className="sec-head">
            <h2 className="h2">What to fetch</h2>
            <Seg
              value={form.by}
              onChange={(v) => set("by", v)}
              options={[
                { value: "query", label: "By query" },
                { value: "accessions", label: "By accession list" },
              ]}
            />
          </div>
          {form.by === "query" ? (
            <>
              <div className="form-grid">
                <div className="fld">
                  <label htmlFor="c3">Virus</label>
                  <select
                    id="c3"
                    className="inp"
                    value={form.virus}
                    onChange={(e) => {
                      const v = viruses.find((x) => x.virus === e.target.value);
                      setForm({ ...form, virus: e.target.value, organism: v?.organism ?? form.organism });
                    }}
                  >
                    {viruses.map((v) => (
                      <option key={v.virus} value={v.virus}>
                        {v.virus}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="fld">
                  <label>Dataset</label>
                  <Seg
                    value={form.dataset}
                    onChange={(v) => set("dataset", v)}
                    options={[
                      { value: "complete", label: "Complete genomes" },
                      { value: "fragments", label: "Fragments" },
                      { value: "both", label: "Both" },
                    ]}
                  />
                </div>
                <div className="fld span2">
                  <label htmlFor="c4">NCBI organism</label>
                  <input id="c4" className="inp" value={form.organism} onChange={(e) => set("organism", e.target.value)} />
                </div>
                <div className="fld">
                  <label style={{ display: "flex", gap: 8, alignItems: "center" }}>
                    <Check on={form.use_length} onChange={(v) => set("use_length", v)} label="Filter by length" /> Length (bp)
                  </label>
                  <div className="pair">
                    <input className="inp" aria-label="Min length" disabled={!form.use_length} value={form.min_length} onChange={(e) => set("min_length", e.target.value)} />
                    <span className="s">–</span>
                    <input className="inp" aria-label="Max length" disabled={!form.use_length} value={form.max_length} onChange={(e) => set("max_length", e.target.value)} />
                  </div>
                </div>
                <div className="fld">
                  <label style={{ display: "flex", gap: 8, alignItems: "center" }}>
                    <Check on={form.use_dates} onChange={(v) => set("use_dates", v)} label="Filter by publication date" /> Published
                  </label>
                  <div className="pair">
                    <input className="inp" aria-label="From" disabled={!form.use_dates} value={form.date_from} onChange={(e) => set("date_from", e.target.value)} />
                    <span className="s">–</span>
                    <input className="inp" aria-label="To" disabled={!form.use_dates} value={form.date_to} onChange={(e) => set("date_to", e.target.value)} />
                  </div>
                </div>
                <div className="fld">
                  <label htmlFor="c5">Country</label>
                  <input id="c5" className="inp" placeholder="any" value={form.country} onChange={(e) => set("country", e.target.value)} />
                </div>
                <div className="fld">
                  <label htmlFor="c7">Max records</label>
                  <input id="c7" className="inp" value={form.max_records} onChange={(e) => set("max_records", e.target.value)} />
                </div>
              </div>
              <details className="more" open={advanced} onToggle={(e) => setAdvanced((e.target as HTMLDetailsElement).open)}>
                <summary>NCBI query and advanced options</summary>
                <div className="col" style={{ gap: 10, paddingTop: 10 }}>
                  <div className="fld">
                    <label htmlFor="c6">Extra NCBI condition</label>
                    <input id="c6" className="inp" placeholder="e.g. NOT patent[Title]" value={form.extra} onChange={(e) => set("extra", e.target.value)} />
                  </div>
                  {editing ? (
                    <textarea className="ta mono" value={form.manual} onChange={(e) => set("manual", e.target.value)} aria-label="NCBI query" />
                  ) : (
                    <div className="mono code" style={{ wordBreak: "break-word" }}>
                      {query}
                    </div>
                  )}
                  <div style={{ display: "flex", gap: 16, flexWrap: "wrap", alignItems: "center" }}>
                    <button
                      className="btn g"
                      style={{ paddingLeft: 0 }}
                      onClick={() => {
                        if (!editing) setForm({ ...form, manual: query });
                        setEditing(!editing);
                      }}
                    >
                      {editing ? "Back to the form" : "Edit the query by hand"}
                    </button>
                    <label style={{ display: "flex", gap: 8, alignItems: "center", fontSize: 13 }}>
                      <Check on={form.use_ledger} onChange={(v) => set("use_ledger", v)} label="Skip records already fetched" /> Skip records already fetched
                    </label>
                  </div>
                </div>
              </details>
            </>
          ) : (
            <div className="fld">
              <label htmlFor="acc">Accessions · one per line, or comma-separated</label>
              <textarea id="acc" className="ta mono" style={{ minHeight: 160 }} value={form.accessions} onChange={(e) => set("accessions", e.target.value)} placeholder={"MN046228.1\nMZ021334.1"} />
            </div>
          )}
        </section>

        <aside className="sec crawl-side">
          <div className="sec-head">
            <h2 className="h2">Fetch</h2>
          </div>
          <div className="fld">
            <label htmlFor="c1">NCBI email · required by NCBI</label>
            <input id="c1" className="inp" type="email" value={form.email} onChange={(e) => set("email", e.target.value)} placeholder="you@example.org" />
          </div>
          <div className="fld">
            <label htmlFor="c2">API key · optional, faster</label>
            <input id="c2" className="inp" type="password" value={form.api_key} onChange={(e) => set("api_key", e.target.value)} />
          </div>
          <div style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap" }}>
            {form.by === "query" && (
              <button className="btn" disabled={!!busy} onClick={doCount}>
                {busy === "count" ? <Spinner /> : null} Count
              </button>
            )}
            <button className="btn a" style={{ flex: 1 }} disabled={!!busy || (form.by === "accessions" && !form.accessions.trim())} onClick={crawl}>
              {busy === "crawl" ? <Spinner /> : null} Download and split
            </button>
          </div>
          {count && (
            <p className="p">
              <b>{fmt(count.count)}</b> records match{count.ledger ? ` · ${fmt(count.ledger)} already fetched` : ""}
            </p>
          )}
          {!form.email && <p className={needEmail ? "o-text" : "s"} style={{ fontSize: 12.5 }}>NCBI asks for an email to fetch records. It stays on this computer.</p>}
          {job && (
            <div className="col" style={{ gap: 6 }}>
              <div className={`bar${job.total ? "" : " ind"}`}>
                <b style={{ width: job.total ? `${(100 * job.done) / job.total}%` : undefined }} />
              </div>
              <span className="s">{job.message}</span>
            </div>
          )}
          {error && (
            <Banner tone="e">
              <b>Crawl failed:</b> {error}
            </Banner>
          )}
          {result && (
            <div className="col" style={{ gap: 8, borderTop: "1px solid var(--rule)", paddingTop: 10 }}>
              <span className="s">
                {fmt(result.new)} new · {fmt(result.dup_in_ledger)} already fetched · {fmt(result.dup_in_batch)} duplicates
              </span>
              {result.files.length === 0 && <p className="s">No new records this time.</p>}
              {result.files.map((f: any) => (
                <div key={f.path} className="out-file">
                  <div style={{ minWidth: 0, flex: 1 }}>
                    <div className="clip" style={{ fontWeight: 600 }}>
                      {f.label}
                    </div>
                    <div className="s clip">
                      {fmt(f.records)} records · {f.file}
                    </div>
                  </div>
                  <button className="btn sm" onClick={() => download(`/crawler/file?path=${encodeURIComponent(f.path)}`)} title="Download the GenBank file">
                    ↓
                  </button>
                  {f.key !== "_unmatched" && f.label !== "Unmatched records" && (
                    <button className="btn p sm" onClick={() => send(f.path)}>
                      Use as query →
                    </button>
                  )}
                </div>
              ))}
              <div style={{ display: "flex", gap: 12, flexWrap: "wrap", alignItems: "baseline" }}>
                {result.manifest && (
                  <button className="btn g" style={{ paddingLeft: 0 }} onClick={() => download(`/crawler/file?path=${encodeURIComponent(result.manifest)}`)}>
                    manifest.csv
                  </button>
                )}
                <span className="s clip" title={result.folder}>
                  {result.folder}
                </span>
              </div>
            </div>
          )}
        </aside>
      </div>
    </main>
  );
}
