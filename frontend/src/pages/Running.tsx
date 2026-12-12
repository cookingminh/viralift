// Step 3 · Running (C07)
import { useEffect, useState } from "react";
import { api, fmt, waitJob, type Job } from "../api";
import { useChrome } from "../App";
import { Banner, Dot, useToast } from "../ui";
import type { RunState } from "./Run";

export function Running({ run, onState, go }: { run: RunState; onState: (s: RunState) => void; go: (p: string) => void }) {
  const [job, setJob] = useState<Job | null>(null);
  const [error, setError] = useState<string | null>(null);
  const toast = useToast();
  const chrome = useChrome();
  useEffect(() => chrome({ guide: "running" }), [chrome]);

  useEffect(() => {
    let live = true;
    (async () => {
      const s = await api.post<RunState>(`/runs/${run.id}/run`);
      const done = await waitJob(s.run_job!, (j) => live && setJob(j), 400);
      if (!live) return;
      if (done.state === "error") {
        setError(done.error ?? "The run failed.");
        return;
      }
      const next = await api.get<RunState>(`/runs/${run.id}`);
      go("run/results");
      onState(next);
    })().catch((e) => toast(e.message, "e"));
    return () => {
      live = false;
    };
  }, [run.id]);

  const total = job?.total || 0;
  const done = job?.done ?? 0;
  const x = job?.extra ?? {};
  const eta = typeof x.eta === "number" && x.eta > 0 ? (x.eta > 90 ? `about ${Math.round(x.eta / 60)} min left` : `about ${Math.max(1, Math.round(x.eta))} s left`) : "";
  const latest: any[] = x.latest ?? [];

  return (
    <main className="wrap">
      <header className="col" style={{ gap: 10 }}>
        <div className="kick">Step 3 of 3 · Running</div>
        <h1 className="h1">Running annotation</h1>
        <p className="lead">Each query record is routed independently. Records that fail are logged and listed in the results.</p>
      </header>
      {error && (
        <Banner tone="e">
          <b>The run stopped:</b> {error}
        </Banner>
      )}
      <section className="col" style={{ gap: 14 }}>
        <div style={{ display: "flex", alignItems: "baseline", gap: 16, flexWrap: "wrap" }}>
          <span className="hero" style={{ fontSize: 120, lineHeight: 0.9 }}>
            {fmt(done)}
          </span>
          <span className="h2" style={{ color: "var(--grey)" }}>
            / {total ? fmt(total) : "…"} records
          </span>
          <span className="s" style={{ marginLeft: "auto" }}>
            {eta}
          </span>
        </div>
        <div className={`bar${total ? "" : " ind"}`} style={{ height: 10 }}>
          <b style={{ width: total ? `${(100 * done) / total}%` : undefined }} />
        </div>
        <div className="mono" style={{ color: "var(--ink-4)" }}>
          {job?.message && job.message !== "done" ? job.message : " "}
        </div>
      </section>
      <div className="stat-grid">
        <div>
          <div className="big">{fmt(x.direct ?? 0)}</div>
          <div className="s">
            <Dot m="d" />
            &nbsp; direct from annotation
          </div>
        </div>
        <div>
          <div className="big">{fmt(x.lifted ?? 0)}</div>
          <div className="s">
            <Dot m="t" />
            &nbsp; lifted with tblastn
          </div>
        </div>
        <div>
          <div className={`big${x.failed ? " o" : ""}`}>{fmt(x.failed ?? 0)}</div>
          <div className="s">
            <Dot m="n" />
            &nbsp; failed
          </div>
        </div>
        <div>
          <div className="big">{fmt(Math.max(0, total - done))}</div>
          <div className="s">waiting</div>
        </div>
      </div>
      <section className="sec">
        <h2 className="h3">Latest records</h2>
        <table className="mx tl">
          <thead>
            <tr>
              <th style={{ width: "28%" }}>Record</th>
              <th style={{ width: "20%" }}>Route</th>
              <th style={{ width: "34%" }}>Genes</th>
              <th style={{ width: "18%" }}>Time</th>
            </tr>
          </thead>
          <tbody>
            {latest.length === 0 && (
              <tr>
                <td colSpan={4} className="s">
                  Starting…
                </td>
              </tr>
            )}
            {latest.map((r) => (
              <tr key={r.id}>
                <td className="mono">{r.id}</td>
                <td>{r.route}</td>
                <td>
                  {r.error ? (
                    <span className="o-text">{r.error}</span>
                  ) : (
                    <>
                      {r.placed} / {r.expected}
                      {r.review > 0 && <span className="o-text"> · {r.review} to review</span>}
                      {r.partial && <span className="s"> · partial record</span>}
                    </>
                  )}
                </td>
                <td className="mono">{r.time.toFixed(1)} s</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </main>
  );
}
