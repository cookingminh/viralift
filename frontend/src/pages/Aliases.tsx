// Alias manager (C13 canonical aliases · C14 other tabs and dialogs)
import { useEffect, useMemo, useState } from "react";
import { api, download, fmt } from "../api";
import { useChrome } from "../App";
import { Check, Dialog, Seg, Spinner, useAction, useToast } from "../ui";

type Tab = "aliases" | "references" | "keywords" | "excluded";

export function AliasManager({ parts, go }: { parts: string[]; go: (p: string) => void }) {
  const [viruses, setViruses] = useState<any[] | null>(null);
  const [detail, setDetail] = useState<any>(null);
  const [tab, setTab] = useState<Tab>("aliases");
  const chrome = useChrome();
  const toast = useToast();
  const { busy, run: act } = useAction();
  useEffect(() => chrome({ guide: "alias" }), [chrome]);
  const current = parts[1] ? decodeURIComponent(parts[1]) : viruses?.[0]?.virus;

  useEffect(() => {
    api.get("/aliases").then(setViruses);
  }, []);
  useEffect(() => {
    if (!current) return;
    setDetail(null);
    api.get(`/aliases/${encodeURIComponent(current)}`).then(setDetail).catch((e) => toast(e.message, "e"));
  }, [current, toast]);

  const edit = (op: string, body: object = {}) =>
    act(op, async () => {
      const out = await api.post(`/aliases/${encodeURIComponent(current)}/${op}`, body);
      setViruses(out.viruses);
      if (out.detail) setDetail(out.detail);
      toast(out.message);
      if (op === "rename") go(`aliases/${encodeURIComponent((body as any).name)}`);
      if (op === "delete") go("aliases");
      return out;
    });

  if (!viruses) return null;
  return (
    <main className="wrap">
      <header className="col" style={{ gap: 10 }}>
        <div className="kick">Alias manager</div>
        <h1 className="h1">Alias database</h1>
        <p className="lead">The shared vocabulary every run uses to standardise gene names. Every edit saves immediately and writes a timestamped backup.</p>
      </header>
      {viruses.length === 0 ? (
        <div className="empty">
          <span className="h3">No viruses registered</span>
          <p className="p">New viruses are added from Run pipeline when a reference is not recognised.</p>
          <button className="btn" style={{ alignSelf: "flex-start" }} onClick={() => go("run")}>
            Go to Run pipeline
          </button>
        </div>
      ) : (
        <div className="row" style={{ gap: "40px 48px" }}>
          <nav aria-label="Viruses" className="col" style={{ flex: "1 1 220px", gap: 0 }}>
            <div className="kick" style={{ borderBottom: "2px solid var(--ink)", paddingBottom: 10 }}>
              Viruses · {viruses.length}
            </div>
            {viruses.map((v) => (
              <button key={v.virus} className={`vi${v.virus === current ? " on" : ""}`} onClick={() => go(`aliases/${encodeURIComponent(v.virus)}`)}>
                <span className="clip">{v.virus}</span>
                <span style={{ fontSize: 12, opacity: 0.7 }}>{v.canonicals}</span>
              </button>
            ))}
            <p className="s" style={{ margin: "12px 0 0" }}>
              New viruses are added from Run pipeline when a reference is not recognised.
            </p>
          </nav>
          <div className="col" style={{ flex: "999 1 640px", gap: 24 }}>
            {!detail ? (
              <p className="s">
                <Spinner /> Loading…
              </p>
            ) : (
              <>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", flexWrap: "wrap", gap: 8 }}>
                  <h2 className="h2" style={{ fontSize: 30 }}>
                    {detail.virus}
                  </h2>
                  <span className="mono" style={{ color: "var(--grey)" }} title={detail.path}>
                    {detail.config}
                  </span>
                </div>
                <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(110px, 1fr))", gap: 16, borderTop: "2px solid var(--ink)", paddingTop: 14 }}>
                  {[
                    ["canonical", detail.counts.canonical],
                    ["aliases", detail.counts.aliases],
                    ["references", detail.counts.references],
                    ["excluded", detail.counts.excluded],
                    ["keywords", detail.counts.keywords],
                  ].map(([k, v]) => (
                    <div key={k as string}>
                      <div className="big" style={{ fontSize: 34 }}>
                        {fmt(v as number)}
                      </div>
                      <div className="s">{k}</div>
                    </div>
                  ))}
                </div>
                <Seg
                  value={tab}
                  onChange={setTab}
                  options={[
                    { value: "aliases", label: "Canonical aliases" },
                    { value: "references", label: "Reference genomes" },
                    { value: "keywords", label: "Detection keywords" },
                    { value: "excluded", label: "Excluded names" },
                  ]}
                  style={{ alignSelf: "flex-start" }}
                />
                {tab === "aliases" && <AliasesTab detail={detail} edit={edit} busy={busy} />}
                {tab === "references" && <ReferencesTab detail={detail} edit={edit} onDetail={setDetail} setViruses={setViruses} />}
                {tab === "keywords" && <KeywordsTab detail={detail} edit={edit} busy={busy} />}
                {tab === "excluded" && <ExcludedTab detail={detail} edit={edit} busy={busy} />}
                <Danger detail={detail} edit={edit} busy={busy} />
                <button className="btn g" style={{ alignSelf: "flex-start", paddingLeft: 0 }} onClick={() => download(`/aliases/${encodeURIComponent(detail.virus)}/config`)}>
                  Advanced · download the raw JSON
                </button>
              </>
            )}
          </div>
        </div>
      )}
    </main>
  );
}

function lines(text: string) {
  return text
    .split(/\n+/)
    .map((t) => t.trim())
    .filter(Boolean);
}

function AliasesTab({ detail, edit, busy }: { detail: any; edit: (op: string, b?: object) => Promise<any>; busy: string | null }) {
  const [q, setQ] = useState("");
  const [adding, setAdding] = useState(false);
  const [canonical, setCanonical] = useState("");
  const [aliasText, setAliasText] = useState("");
  const [open, setOpen] = useState<string | null>(null);
  const [rowText, setRowText] = useState("");
  const [confirm, setConfirm] = useState<any>(null);
  const [expanded, setExpanded] = useState<Set<string>>(new Set());
  const rows = useMemo(() => {
    const s = q.trim().toLowerCase();
    const all = [...detail.canonicals].sort((a, b) => b.aliases.length - a.aliases.length);
    if (!s) return all;
    return all.filter((c: any) => c.name.toLowerCase().includes(s) || c.aliases.some((a: string) => a.toLowerCase().includes(s)));
  }, [detail, q]);
  return (
    <>
      <div style={{ display: "flex", flexWrap: "wrap", gap: 12, alignItems: "center" }}>
        <input className="inp" aria-label="Search canonical or alias" placeholder="Search canonical or alias" style={{ flex: "1 1 240px" }} value={q} onChange={(e) => setQ(e.target.value)} />
        <button className="btn p" onClick={() => setAdding(!adding)}>
          + Add canonical
        </button>
      </div>
      {adding && (
        <div className="sec" style={{ gap: 12 }}>
          <div className="row" style={{ gap: 16, alignItems: "flex-end" }}>
            <div className="fld" style={{ flex: "1 1 200px" }}>
              <label htmlFor="cn">Canonical name</label>
              <input id="cn" className="inp" value={canonical} onChange={(e) => setCanonical(e.target.value)} placeholder="e.g. ORF5a" />
            </div>
            <div className="fld" style={{ flex: "2 1 300px" }}>
              <label htmlFor="ca">Aliases · one per line, optional</label>
              <textarea id="ca" className="ta" value={aliasText} onChange={(e) => setAliasText(e.target.value)} />
            </div>
          </div>
          <div>
            <button
              className="btn p"
              disabled={!canonical.trim() || !!busy}
              onClick={async () => {
                if (await edit("add_canonical", { canonical, names: lines(aliasText) })) {
                  setCanonical("");
                  setAliasText("");
                  setAdding(false);
                }
              }}
            >
              Save canonical
            </button>
          </div>
        </div>
      )}
      <div style={{ overflowX: "auto" }}>
        <table className="mx tl">
          <thead>
            <tr>
              <th style={{ width: "16%" }}>Canonical</th>
              <th style={{ width: "58%" }}>Aliases</th>
              <th style={{ width: "7%" }}>n</th>
              <th style={{ width: "19%" }} />
            </tr>
          </thead>
          <tbody>
            {rows.map((c: any) => (
              <tr key={c.name} style={{ verticalAlign: "top" }}>
                <th scope="row" style={{ font: "700 16px 'Inter Tight', sans-serif", paddingTop: 12 }}>
                  {c.name}
                  {c.parent && <div className="s">inside {c.parent}</div>}
                </th>
                <td style={{ paddingTop: 12, paddingBottom: 12 }}>
                  {c.aliases.length ? (
                    <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
                      {(expanded.has(c.name) || q.trim() ? c.aliases : c.aliases.slice(0, 10)).map((a: string) => (
                        <button key={a} className="pill g" title={`${a}\nClick to remove this alias`} onClick={() => setConfirm({ op: "remove_aliases", canonical: c.name, names: [a], text: `Remove alias “${a}” from ${c.name}?` })}>
                          {a.length > 60 ? a.slice(0, 58) + "…" : a} ×
                        </button>
                      ))}
                      {!q.trim() && c.aliases.length > 10 && (
                        <button className="btn g sm" onClick={() => setExpanded((old) => { const next = new Set(old); next.has(c.name) ? next.delete(c.name) : next.add(c.name); return next; })}>
                          {expanded.has(c.name) ? "Show fewer" : `+ ${c.aliases.length - 10} more`}
                        </button>
                      )}
                    </div>
                  ) : (
                    <span className="s">No alias yet</span>
                  )}
                  {open === c.name && (
                    <div className="col" style={{ gap: 8, marginTop: 10 }}>
                      <textarea className="ta" placeholder="One alias per line" value={rowText} onChange={(e) => setRowText(e.target.value)} autoFocus />
                      <div style={{ display: "flex", gap: 8 }}>
                        <button
                          className="btn p sm"
                          disabled={!rowText.trim() || !!busy}
                          onClick={async () => {
                            if (await edit("add_aliases", { canonical: c.name, names: lines(rowText) })) {
                              setRowText("");
                              setOpen(null);
                            }
                          }}
                        >
                          Add aliases
                        </button>
                        <button className="btn g sm" onClick={() => setOpen(null)}>
                          Cancel
                        </button>
                      </div>
                    </div>
                  )}
                </td>
                <td style={{ paddingTop: 12 }}>{c.aliases.length}</td>
                <td style={{ paddingTop: 6 }}>
                  <button
                    className="btn g"
                    onClick={() => {
                      setOpen(open === c.name ? null : c.name);
                      setRowText("");
                    }}
                  >
                    + aliases
                  </button>
                  <button className="btn g o" onClick={() => setConfirm({ op: "delete_canonical", canonical: c.name, text: `Delete canonical ${c.name} and its ${c.aliases.length} aliases?` })}>
                    Delete
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {confirm && (
        <Dialog title="Confirm" onClose={() => setConfirm(null)} width={520}>
          <h2 className="h2">{confirm.op === "delete_canonical" ? "Delete canonical?" : "Remove alias?"}</h2>
          <p className="p">{confirm.text} This cannot be undone from the app, but a backup is written first.</p>
          <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
            <button className="btn" onClick={() => setConfirm(null)}>
              Cancel
            </button>
            <button
              className="btn e p"
              onClick={async () => {
                await edit(confirm.op, { canonical: confirm.canonical, names: confirm.names ?? [] });
                setConfirm(null);
              }}
            >
              {confirm.op === "delete_canonical" ? "Yes, delete canonical" : "Yes, remove"}
            </button>
          </div>
        </Dialog>
      )}
    </>
  );
}

function ReferencesTab({ detail, edit, onDetail, setViruses }: { detail: any; edit: (op: string, b?: object) => Promise<any>; onDetail: (d: any) => void; setViruses: (v: any[]) => void }) {
  const { busy, run: act } = useAction();
  const upload = (files: File[]) =>
    act("upload", async () => {
      const out = await api.upload(`/aliases/${encodeURIComponent(detail.virus)}/references/upload`, "file", files.slice(0, 1));
      onDetail(out.detail);
      setViruses(out.viruses);
      return out;
    }, "Reference saved");
  return (
    <section className="sec">
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 10 }}>
        <h2 className="h2">Reference genomes</h2>
        <label className="btn" style={{ cursor: "pointer" }}>
          {busy ? <Spinner /> : null} Upload GenBank
          <input type="file" hidden accept=".gb,.gbk,.genbank,.gbff" onChange={(e) => e.target.files?.[0] && upload([e.target.files[0]])} />
        </label>
      </div>
      {detail.references.length ? (
        <table className="mx tl">
          <thead>
            <tr>
              <th style={{ width: "30%" }}>Record</th>
              <th style={{ width: "18%" }}>Length</th>
              <th style={{ width: "12%" }}>Genes</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {detail.references.map((r: any) => (
              <tr key={r.id}>
                <td>
                  <b>{r.id}</b> {r.default && <span className="pill f">default</span>}
                  {r.description && <div className="s clip" style={{ maxWidth: 260 }}>{r.description}</div>}
                </td>
                <td className="mono">{fmt(r.length)}</td>
                <td>{r.genes}</td>
                <td>
                  <button className="btn g" onClick={() => download(`/references/${encodeURIComponent(r.id)}/file`)}>
                    Download
                  </button>
                  {!r.default && (
                    <button className="btn g" onClick={() => edit("make_default", { ref_id: r.id })}>
                      Make default
                    </button>
                  )}
                  <button className="btn g o" onClick={() => edit("remove_reference", { ref_id: r.id })}>
                    Remove
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : (
        <p className="s">No saved reference yet. The reference of every run is saved here automatically, or upload one.</p>
      )}
      <p className="s">The default is pre-selected in Setup when a query looks like {detail.virus}.</p>
    </section>
  );
}

function KeywordsTab({ detail, edit, busy }: { detail: any; edit: (op: string, b?: object) => Promise<any>; busy: string | null }) {
  const [name, setName] = useState(detail.virus);
  const [picked, setPicked] = useState<string[]>([]);
  const [text, setText] = useState("");
  return (
    <section className="sec">
      <h2 className="h2">Detection keywords</h2>
      <div style={{ display: "flex", gap: 12, alignItems: "flex-end", flexWrap: "wrap" }}>
        <div className="fld" style={{ flex: "1 1 200px" }}>
          <label htmlFor="k1">Virus name</label>
          <input id="k1" className="inp" value={name} onChange={(e) => setName(e.target.value)} />
        </div>
        <button className="btn" disabled={!name.trim() || name === detail.virus || !!busy} onClick={() => edit("rename", { name: name.trim() })}>
          Save
        </button>
      </div>
      <p className="s">Auto-detection matches these keywords against the reference metadata. Click to select for removal.</p>
      <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
        {detail.keywords.map((k: string) => {
          const on = picked.includes(k);
          return (
            <button key={k} className={`pill${on ? " f" : ""}`} onClick={() => setPicked(on ? picked.filter((x) => x !== k) : [...picked, k])}>
              {k}
              {on ? " ×" : ""}
            </button>
          );
        })}
      </div>
      <div className="fld">
        <label htmlFor="k2">Add detection keywords</label>
        <textarea id="k2" className="ta" placeholder="One keyword per line" value={text} onChange={(e) => setText(e.target.value)} />
      </div>
      <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
        <button
          className="btn"
          disabled={!text.trim() || !!busy}
          onClick={async () => {
            if (await edit("add_keywords", { names: lines(text) })) setText("");
          }}
        >
          Add keywords
        </button>
        <button
          className="btn g o"
          disabled={!picked.length || !!busy}
          onClick={async () => {
            if (await edit("remove_keywords", { names: picked })) setPicked([]);
          }}
        >
          Remove {picked.length} selected
        </button>
      </div>
    </section>
  );
}

function ExcludedTab({ detail, edit, busy }: { detail: any; edit: (op: string, b?: object) => Promise<any>; busy: string | null }) {
  const [text, setText] = useState("");
  const [picked, setPicked] = useState<string[]>([]);
  const [q, setQ] = useState("");
  const shown = detail.excluded.filter((n: string) => n.toLowerCase().includes(q.trim().toLowerCase()));
  return (
    <section className="sec">
      <h2 className="h2">Excluded names</h2>
      <p className="p">Names that never become a gene, even if they look like one — usually precursors or labels shared by several genes.</p>
      <input className="inp" aria-label="Search excluded names" placeholder="Search excluded names" value={q} onChange={(e) => setQ(e.target.value)} />
      <div style={{ overflow: "auto", maxHeight: 360 }}>
        <table className="mx tl">
          <thead>
            <tr>
              <th style={{ width: 40 }} />
              <th>Excluded name</th>
            </tr>
          </thead>
          <tbody>
            {shown.map((n: string) => (
              <tr key={n}>
                <td>
                  <Check on={picked.includes(n)} label={`Select ${n}`} onChange={(v) => setPicked(v ? [...picked, n] : picked.filter((x) => x !== n))} />
                </td>
                <td>{n}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="fld">
        <label htmlFor="x1">Add excluded names</label>
        <textarea id="x1" className="ta" placeholder="One excluded name per line" value={text} onChange={(e) => setText(e.target.value)} />
      </div>
      <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
        <button
          className="btn"
          disabled={!text.trim() || !!busy}
          onClick={async () => {
            if (await edit("add_excluded", { names: lines(text) })) setText("");
          }}
        >
          Add excluded names
        </button>
        <button
          className="btn g o"
          disabled={!picked.length || !!busy}
          onClick={async () => {
            if (await edit("remove_excluded", { names: picked })) setPicked([]);
          }}
        >
          Remove {picked.length} selected
        </button>
      </div>
    </section>
  );
}

function Danger({ detail, edit, busy }: { detail: any; edit: (op: string, b?: object) => Promise<any>; busy: string | null }) {
  const [archive, setArchive] = useState(false);
  const [confirm, setConfirm] = useState(false);
  return (
    <div className="sec e" style={{ marginTop: 16 }}>
      <h2 className="h3" style={{ color: "var(--error)" }}>
        Danger zone · delete this virus
      </h2>
      <p className="p">Removes {detail.virus} from the registry. A backup is written first.</p>
      <label style={{ display: "flex", gap: 10, alignItems: "center", fontSize: 14 }}>
        <Check on={archive} onChange={setArchive} label="Also archive and remove the alias config file" /> Also archive and remove the active alias config file
      </label>
      <button className="btn e" style={{ alignSelf: "flex-start" }} disabled={!!busy} onClick={() => setConfirm(true)}>
        Delete virus from Alias manager
      </button>
      {confirm && (
        <Dialog title="Delete virus?" onClose={() => setConfirm(false)} width={520}>
          <h2 className="h2">Delete {detail.virus}?</h2>
          <p className="p">
            {detail.virus} is removed from the registry{archive ? ", and its alias config is archived to backups/ and removed" : ""}. A backup is written first.
          </p>
          <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
            <button className="btn" onClick={() => setConfirm(false)}>
              Cancel
            </button>
            <button
              className="btn e p"
              onClick={async () => {
                await edit("delete", { archive });
                setConfirm(false);
              }}
            >
              Yes, delete virus
            </button>
          </div>
        </Dialog>
      )}
    </div>
  );
}
