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
  const doCount = () =>
    act("count", async () => {
      setError(null);
      setCount(await api.post("/crawler/count", body));
    });
  const crawl = () =>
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
      <header className="col" style={{ gap: 10 }}>
        <div className="kick">Data crawler</div>
        <h1 className="h1">Fetch genomes from NCBI</h1>
        <p className="lead">Build a GenBank dataset from NCBI, split it by virus, then send one species file into the pipeline as query input.</p>
      </header>

      <section className="sec">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 12 }}>
          <div>
            <h2 className="h2">NCBI account</h2>
            <p className="s" style={{ margin: "4px 0 0" }}>
              Entrez requires an email; an API key raises the rate limit. Both stay on this computer.
            </p>
          </div>
          <button className="btn g" onClick={() => setAdvanced(!advanced)}>
            {advanced ? "Hide" : "Advanced settings"}
          </button>
        </div>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(280px, 1fr))", gap: "16px 24px" }}>
          <div className="fld">
            <label htmlFor="c1">NCBI email</label>
            <input id="c1" className="inp" type="email" value={form.email} onChange={(e) => set("email", e.target.value)} placeholder="you@example.org" />
          </div>
          <div className="fld">
            <label htmlFor="c2">NCBI API key · optional</label>
            <input id="c2" className="inp" type="password" value={form.api_key} onChange={(e) => set("api_key", e.target.value)} />
          </div>
        </div>
        {advanced && (
          <label style={{ display: "flex", gap: 10, alignItems: "center", fontSize: 14 }}>
            <Check on={form.use_ledger} onChange={(v) => set("use_ledger", v)} label="Skip records already fetched" /> Skip records already fetched (dedup ledger)
          </label>
        )}
      </section>

      <section className="sec">
        <div style={{ display: "flex", gap: 12, alignItems: "baseline" }}>
          <span className="big" style={{ fontSize: 28 }}>
            1
          </span>
          <h2 className="h2">Build the input dataset</h2>
        </div>
        <Seg
          value={form.by}
          onChange={(v) => set("by", v)}
          options={[
            { value: "query", label: "By NCBI query" },
            { value: "accessions", label: "By accession list" },
          ]}
          style={{ alignSelf: "flex-start" }}
        />
        {form.by === "query" ? (
          <>
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))", gap: "20px 24px" }}>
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
                <label htmlFor="c4">NCBI organism name</label>
                <input id="c4" className="inp" value={form.organism} onChange={(e) => set("organism", e.target.value)} />
              </div>
              <div className="fld">
                <label>Dataset type</label>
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
              <div className="fld">
                <label style={{ display: "flex", gap: 8, alignItems: "center" }}>
                  <Check on={form.use_length} onChange={(v) => set("use_length", v)} label="Filter by length" /> Length range (bp)
                </label>
                <div style={{ display: "flex", gap: 12 }}>
                  <input className="inp" aria-label="Min length" disabled={!form.use_length} value={form.min_length} onChange={(e) => set("min_length", e.target.value)} />
                  <input className="inp" aria-label="Max length" disabled={!form.use_length} value={form.max_length} onChange={(e) => set("max_length", e.target.value)} />
                </div>
              </div>
              <div className="fld">
                <label style={{ display: "flex", gap: 8, alignItems: "center" }}>
                  <Check on={form.use_dates} onChange={(v) => set("use_dates", v)} label="Filter by publication date" /> Publication date
                </label>
                <div style={{ display: "flex", gap: 12 }}>
                  <input className="inp" aria-label="From" disabled={!form.use_dates} value={form.date_from} onChange={(e) => set("date_from", e.target.value)} />
                  <input className="inp" aria-label="To" disabled={!form.use_dates} value={form.date_to} onChange={(e) => set("date_to", e.target.value)} />
                </div>
              </div>
              <div className="fld">
                <label htmlFor="c5">Country · optional</label>
                <input id="c5" className="inp" placeholder="e.g. Vietnam" value={form.country} onChange={(e) => set("country", e.target.value)} />
              </div>
              <div className="fld">
                <label htmlFor="c6">Extra NCBI condition</label>
                <input id="c6" className="inp" placeholder="e.g. NOT patent[Title]" value={form.extra} onChange={(e) => set("extra", e.target.value)} />
              </div>
              <div className="fld">
                <label htmlFor="c7">Max records to fetch</label>
                <input id="c7" className="inp" value={form.max_records} onChange={(e) => set("max_records", e.target.value)} />
              </div>
            </div>
            {editing ? (
              <textarea className="ta mono" value={form.manual} onChange={(e) => set("manual", e.target.value)} aria-label="NCBI query" />
            ) : (
              <div className="mono code" style={{ wordBreak: "break-word" }}>
                {query}
              </div>
            )}
            <button
              className="btn g"
              style={{ alignSelf: "flex-start", paddingLeft: 0 }}
              onClick={() => {
                if (!editing) setForm({ ...form, manual: query });
                setEditing(!editing);
              }}
            >
              {editing ? "Back to the form" : "Edit the query manually"}
            </button>
          </>
        ) : (
          <div className="fld">
            <label htmlFor="acc">Accessions · one per line, or separated by commas</label>
            <textarea id="acc" className="ta mono" style={{ minHeight: 140 }} value={form.accessions} onChange={(e) => set("accessions", e.target.value)} placeholder={"MN046228.1\nMZ021334.1"} />
          </div>
        )}
      </section>

      <section className="sec">
        <div style={{ display: "flex", gap: 12, alignItems: "baseline", flexWrap: "wrap" }}>
          <span className="big" style={{ fontSize: 28 }}>
            2
          </span>
          <h2 className="h2">Preview and crawl</h2>
          <span className="s">Check the match count before downloading.</span>
        </div>
        <div style={{ display: "flex", flexWrap: "wrap", gap: 16, alignItems: "center" }}>
          {form.by === "query" && (
            <button className="btn" disabled={!form.email || !!busy} onClick={doCount}>
              {busy === "count" ? <Spinner /> : null} Count records
            </button>
          )}
          {count && (
            <span className="p">
              <b>{fmt(count.count)}</b> records match{count.ledger ? ` · ${fmt(count.ledger)} accessions already in the dedup ledger` : ""}
            </span>
          )}
          {!form.email && <span className="s">Add your NCBI email first.</span>}
          <button className="btn a" style={{ marginLeft: "auto" }} disabled={!form.email || !!busy || (form.by === "accessions" && !form.accessions.trim())} onClick={crawl}>
            {busy === "crawl" ? <Spinner /> : null} Crawl GenBank and split
          </button>
        </div>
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
          <div className="col" style={{ gap: 6 }}>
            <div className="bar">
              <b style={{ width: "100%" }} />
            </div>
            <span className="s">
              Done · {fmt(result.new)} new records downloaded and split by species · {fmt(result.dup_in_ledger)} already fetched · {fmt(result.dup_in_batch)} duplicates in the batch
            </span>
          </div>
        )}
      </section>

      {result && (
        <section className="sec">
          <div style={{ display: "flex", gap: 12, alignItems: "baseline" }}>
            <span className="big" style={{ fontSize: 28 }}>
              3
            </span>
            <h2 className="h2">Use the crawler output</h2>
          </div>
          {result.files.length === 0 && <p className="s">No new records this time.</p>}
          {result.files.map((f: any) => (
            <div key={f.path} style={{ display: "flex", flexWrap: "wrap", gap: 12, alignItems: "center", borderBottom: "1px solid var(--hair)", paddingBottom: 12 }}>
              <div style={{ flex: "1 1 260px" }}>
                <b>{f.label}</b>{" "}
                <span className="s">
                  · {f.file} · {fmt(f.records)} records
                </span>
              </div>
              <button className="btn" onClick={() => download(`/crawler/file?path=${encodeURIComponent(f.path)}`)}>
                Download
              </button>
              {f.key !== "_unmatched" && f.label !== "Unmatched records" && (
                <button className="btn p" onClick={() => send(f.path)}>
                  Send to pipeline →
                </button>
              )}
            </div>
          ))}
          {result.manifest && (
            <button className="btn g" style={{ alignSelf: "flex-start", paddingLeft: 0 }} onClick={() => download(`/crawler/file?path=${encodeURIComponent(result.manifest)}`)}>
              manifest.csv · download
            </button>
          )}
          <p className="s">Saved in {result.folder}</p>
        </section>
      )}
    </main>
  );
}
