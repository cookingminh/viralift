// Alias manager (C13 canonical aliases · C14 other tabs and dialogs)
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { api, download, fmt } from "../api";
import { useAppInfo, useChrome } from "../App";
import { openFeedback } from "../Feedback";
import { lanes } from "../maps";
import { Check, Dialog, Drop, Seg, Spinner, useAction, useToast } from "../ui";

type Tab = "aliases" | "references" | "keywords" | "excluded" | "settings";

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
      <header className="col" style={{ gap: 6 }}>
        <div className="kick">Alias manager</div>
        <h1 className="h1">Alias database</h1>
      </header>
      {viruses.length === 0 ? (
        <div className="empty">
          <span className="h3">No viruses registered</span>
          <p className="p">Viruses are added from Run pipeline.</p>
          <button className="btn" style={{ alignSelf: "flex-start" }} onClick={() => go("run")}>
            Go to Run pipeline
          </button>
        </div>
      ) : (
        <div className="alias-page">
          <nav aria-label="Viruses" className="col alias-nav" style={{ gap: 0 }}>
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
              New viruses are added from Run pipeline.
            </p>
          </nav>
          <div className="col" style={{ gap: 20, minWidth: 0 }}>
            {!detail ? (
              <p className="s">
                <Spinner /> Loading…
              </p>
            ) : (
              <>
                <div className="col" style={{ gap: 4 }}>
                  <h2 className="h2" style={{ fontSize: 22 }}>
                    {detail.virus}
                  </h2>
                  <span className="s">
                    {fmt(detail.counts.canonical)} genes · {fmt(detail.counts.aliases)} aliases · {fmt(detail.counts.references)} reference{detail.counts.references === 1 ? "" : "s"} ·{" "}
                    <span className="mono" title={detail.path}>
                      {detail.config}
                    </span>{" "}
                    · changes save automatically
                  </span>
                </div>
                {detail.pack && <PackBar virus={detail.virus} pack={detail.pack} edit={edit} busy={busy} />}
                <div className="tabs" role="tablist">
                  {(
                    [
                      ["aliases", "Canonical names"],
                      ["references", `References · ${detail.counts.references}`],
                      ["keywords", `Keywords · ${detail.counts.keywords}`],
                      ["excluded", `Excluded · ${detail.counts.excluded}`],
                      ["settings", "Settings"],
                    ] as [Tab, string][]
                  ).map(([k, label]) => (
                    <button key={k} role="tab" aria-selected={tab === k} className={tab === k ? "on" : ""} onClick={() => setTab(k)}>
                      {label}
                    </button>
                  ))}
                </div>
                {tab === "aliases" && <AliasesTab detail={detail} edit={edit} busy={busy} />}
                {tab === "references" && <ReferencesTab detail={detail} edit={edit} onDetail={setDetail} setViruses={setViruses} />}
                {tab === "keywords" && <KeywordsTab detail={detail} edit={edit} busy={busy} />}
                {tab === "excluded" && <ExcludedTab detail={detail} edit={edit} busy={busy} />}
                {tab === "settings" && (
                  <>
                    <section className="sec">
                      <div className="sec-head">
                        <h2 className="h2">Config file</h2>
                      </div>
                      <p className="p">
                        <span className="mono">{detail.path}</span>
                      </p>
                      <button className="btn sm" style={{ alignSelf: "flex-start" }} onClick={() => download(`/aliases/${encodeURIComponent(detail.virus)}/config`)}>
                        Download the raw JSON
                      </button>
                    </section>
                    <RenameVirus key={detail.virus} detail={detail} edit={edit} busy={busy} />
                    <Danger detail={detail} edit={edit} busy={busy} />
                  </>
                )}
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

// One gene per row on the left, the picked gene's aliases as a plain list on
// the right. Aliases that differ only in letter case share a row (the config
// matches names case-insensitively, so removing one removes them all).
function groupAliases(aliases: string[]) {
  const groups = new Map<string, string[]>();
  for (const a of aliases) {
    const k = a.trim().toLowerCase();
    groups.set(k, [...(groups.get(k) ?? []), a]);
  }
  return [...groups.values()].sort((x, y) => x[0].localeCompare(y[0], undefined, { sensitivity: "base" }));
}

function Highlight({ text, q }: { text: string; q: string }) {
  if (!q) return <>{text}</>;
  const i = text.toLowerCase().indexOf(q);
  if (i < 0) return <>{text}</>;
  return (
    <>
      {text.slice(0, i)}
      <mark className="hl">{text.slice(i, i + q.length)}</mark>
      {text.slice(i + q.length)}
    </>
  );
}

function GeneStrip({ map, names, picked, onPick }: { map: any; names: Set<string>; picked: string | null; onPick: (n: string) => void }) {
  // Drawn at the panel's real width so labels keep their size in a narrow window.
  const box = useRef<HTMLDivElement>(null);
  const [W, setW] = useState(1000);
  useLayoutEffect(() => {
    const el = box.current;
    if (!el) return;
    const measure = () => setW(Math.max(320, Math.floor(el.clientWidth)));
    measure();
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  const x0 = 4;
  const x1 = W - 4;
  const sx = (v: number) => x0 + ((v - 1) / Math.max(1, map.length - 1)) * (x1 - x0);
  const placed = lanes(map.genes.map((g: any, i: number) => ({ s: g.start, e: g.end, pref: 0, ord: i, item: g })), 0);
  const nL = Math.max(1, ...placed.map((p: any) => (p.lane ?? 0) + 1));
  const laneH = 20;
  const H = nL * (laneH + 4) + 20;
  return (
    <div ref={box}>
    <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} style={{ display: "block" }} role="img" aria-label={`Genes of ${map.id}`}>
      {placed.map((p: any) => {
        const g = p.item;
        const y = (p.lane ?? 0) * (laneH + 4);
        const x = sx(g.start);
        const w = Math.max(3, sx(g.end) - x - 1.5);
        const known = names.has(g.name);
        const on = g.name === picked;
        return (
          <g key={g.name + g.start} onClick={() => known && onPick(g.name)} style={{ cursor: known ? "pointer" : "default" }}>
            <rect x={x} y={y} width={w} height={laneH} className={`gs${on ? " on" : ""}${known ? "" : " unknown"}`} />
            {w > g.name.length * 7 + 8 && (
              <text x={x + w / 2} y={y + 14} textAnchor="middle" className={`gs-label${on ? " on" : ""}`}>
                {g.name}
              </text>
            )}
            <title>{known ? `${g.name} · ${g.start.toLocaleString("en-US")}–${g.end.toLocaleString("en-US")}` : `${g.name}: not a canonical name of this config`}</title>
          </g>
        );
      })}
      <text x={x0} y={H - 4} className="gs-axis">
        {map.id} · {map.length.toLocaleString("en-US")} bp · click a gene
      </text>
    </svg>
    </div>
  );
}

/** Where this virus's aliases stand against the ViraLift alias pack: the
 * user's changes, what the last update brought, and conflicts to decide. */
function PackBar({ virus, pack, edit, busy }: { virus: string; pack: any; edit: (op: string, b?: object) => Promise<any>; busy: string | null }) {
  const [confirm, setConfirm] = useState(false);
  const info = useAppInfo();
  // The user's changes, as text the team can apply to the pack.
  const suggest = () => {
    const lines: string[] = [];
    for (const [gene, names] of Object.entries(pack.yours as Record<string, string[]>)) lines.push(`${gene}: + ${names.join(" · ")}`);
    for (const [gene, names] of Object.entries(pack.removed as Record<string, string[]>)) lines.push(`${gene}: − ${names.join(" · ")}`);
    for (const gene of pack.genes_yours as string[]) lines.push(`New gene: ${gene}`);
    openFeedback({ type: "alias", message: `Alias changes for ${virus} (pack ${pack.version ?? "?"}):\n${lines.join("\n")}\n\nWhy: ` });
  };
  const u = pack.update;
  const parts = u
    ? [
        u.added && `+${u.added} alias${u.added > 1 ? "es" : ""}`,
        u.genes && `+${u.genes} gene${u.genes > 1 ? "s" : ""}`,
        u.moved && `${u.moved} moved`,
        u.removed && `${u.removed} removed`,
        u.renamed && `${u.renamed} renamed`,
      ].filter(Boolean)
    : [];
  return (
    <div className="pack">
      <div className="pack-line">
        <span>
          <b>ViraLift alias pack{pack.version ? ` ${pack.version}` : ""}</b>
          <span className="s"> · {pack.changes ? `${pack.changes} change${pack.changes > 1 ? "s" : ""} of yours` : "no changes of yours"}</span>
        </span>
        {pack.changes > 0 && (
          <span className="row" style={{ gap: 4 }}>
            {info?.feedback && (
              <button className="btn g" onClick={suggest}>
                Suggest to ViraLift
              </button>
            )}
            <button className="btn g" onClick={() => setConfirm(true)} disabled={!!busy}>
              Revert all to ViraLift
            </button>
          </span>
        )}
      </div>
      {u && parts.length > 0 && (
        <div className="pack-note">
          <span>
            Updated with ViraLift {u.version}: {parts.join(" · ")}. New aliases are marked <span className="mini-tag new">New</span>
          </span>
          <button className="btn g" onClick={() => edit("dismiss_update")}>
            Dismiss
          </button>
        </div>
      )}
      {pack.conflicts.length > 0 && (
        <div className="pack-conflicts">
          <b>
            {pack.conflicts.length} need{pack.conflicts.length > 1 ? "" : "s"} your decision
          </b>
          <span className="s">Your mapping is used until you choose.</span>
          {pack.conflicts.map((c: any) => (
            <div key={c.name} className="conflict-row">
              <span className="mono">{c.name}</span>
              <span>
                Yours: <b>{c.mine ?? "removed"}</b>
              </span>
              <span>
                ViraLift: <b>{c.viralift}</b>
              </span>
              <span className="conflict-actions">
                <button className="btn sm" disabled={!!busy} onClick={() => edit("resolve_conflict", { name: c.name, choice: "mine" })}>
                  Keep mine
                </button>
                <button className="btn sm" disabled={!!busy} onClick={() => edit("resolve_conflict", { name: c.name, choice: "viralift" })}>
                  Use ViraLift’s
                </button>
              </span>
            </div>
          ))}
        </div>
      )}
      {confirm && (
        <Dialog title="Revert to ViraLift?" onClose={() => setConfirm(false)} width={480}>
          <h2 className="h2">Revert all to ViraLift?</h2>
          <p className="p">
            Your {pack.changes} change{pack.changes > 1 ? "s" : ""} to this virus’s aliases are undone. A backup is kept.
          </p>
          <div style={{ display: "flex", gap: 8 }}>
            <button
              className="btn a"
              onClick={async () => {
                await edit("revert_virus");
                setConfirm(false);
              }}
            >
              Revert
            </button>
            <button className="btn" onClick={() => setConfirm(false)}>
              Cancel
            </button>
          </div>
        </Dialog>
      )}
    </div>
  );
}

function AliasesTab({ detail, edit, busy }: { detail: any; edit: (op: string, b?: object) => Promise<any>; busy: string | null }) {
  const [q, setQ] = useState("");
  const [picked, setPicked] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  const [newName, setNewName] = useState("");
  const [newAliases, setNewAliases] = useState("");
  const [aliasText, setAliasText] = useState("");
  const [ticked, setTicked] = useState<Set<string>>(new Set());
  const [target, setTarget] = useState("");
  const [undo, setUndo] = useState<{ canonical: string; names: string[] } | null>(null);
  const [confirm, setConfirm] = useState<string | null>(null);
  const query = q.trim().toLowerCase();

  // Reference order when there is a map, else most aliases first.
  const order = useMemo(() => {
    const pos = new Map<string, number>((detail.map?.genes ?? []).map((g: any, i: number) => [g.name, i]));
    return [...detail.canonicals].sort((a: any, b: any) => (pos.get(a.name) ?? 999) - (pos.get(b.name) ?? 999) || b.aliases.length - a.aliases.length);
  }, [detail]);
  const shown = useMemo(
    () => (query ? order.filter((c: any) => c.name.toLowerCase().includes(query) || c.aliases.some((a: string) => a.toLowerCase().includes(query))) : order),
    [order, query],
  );
  const names = useMemo(() => new Set<string>(detail.canonicals.map((c: any) => c.name)), [detail]);
  useEffect(() => {
    if (!shown.length) return;
    if (!picked || !shown.some((c: any) => c.name === picked)) setPicked(shown[0].name);
  }, [shown, picked]);
  useEffect(() => {
    setTicked(new Set());
    setTarget("");
  }, [picked]);

  const current = detail.canonicals.find((c: any) => c.name === picked);
  // Against the ViraLift alias pack (desktop / data folder only).
  const pack = detail.pack;
  const changed = (gene: string) => !!pack && ((pack.yours[gene]?.length ?? 0) > 0 || (pack.removed[gene]?.length ?? 0) > 0);
  const yours = useMemo(() => new Set<string>(current && pack ? pack.yours[current.name] ?? [] : []), [pack, current]);
  const fresh = useMemo(() => new Set<string>(pack ? pack.new : []), [pack]);
  const removedHere: string[] = current && pack ? pack.removed[current.name] ?? [] : [];
  const groups = current ? groupAliases(current.aliases) : [];
  const visible = query && current && !current.name.toLowerCase().includes(query) ? groups.filter((g) => g.some((a) => a.toLowerCase().includes(query))) : groups;
  const tickedNames = groups.filter((g) => ticked.has(g[0])).flat();

  const remove = async (list: string[]) => {
    if (!current || !list.length) return;
    if (await edit("remove_aliases", { canonical: current.name, names: list })) {
      setUndo({ canonical: current.name, names: list });
      setTicked(new Set());
    }
  };

  return (
    <>
      {detail.map && (
        <section className="sec">
          <div className="sec-head">
            <h2 className="h2">Genes on the reference</h2>
            <span className="s">Dashed: no canonical name</span>
          </div>
          <GeneStrip map={detail.map} names={names} picked={picked} onPick={setPicked} />
        </section>
      )}

      <div className="alias-cols">
        <section className="sec">
          <div className="sec-head">
            <h2 className="h2">Genes · {detail.canonicals.length}</h2>
            <button className="btn sm" onClick={() => setAdding(!adding)}>
              {adding ? "Cancel" : "+ Add gene"}
            </button>
          </div>
          {adding && (
            <div className="col" style={{ gap: 8, borderBottom: "1px solid var(--rule)", paddingBottom: 12 }}>
              <div className="fld">
                <label htmlFor="cn">Canonical name</label>
                <input id="cn" className="inp" value={newName} onChange={(e) => setNewName(e.target.value)} placeholder="ORF5a" />
              </div>
              <div className="fld">
                <label htmlFor="ca">Aliases · one per line, optional</label>
                <textarea id="ca" className="ta" value={newAliases} onChange={(e) => setNewAliases(e.target.value)} />
              </div>
              <button
                className="btn p sm"
                style={{ alignSelf: "flex-start" }}
                disabled={!newName.trim() || !!busy}
                onClick={async () => {
                  if (await edit("add_canonical", { canonical: newName.trim(), names: lines(newAliases) })) {
                    setPicked(newName.trim());
                    setNewName("");
                    setNewAliases("");
                    setAdding(false);
                  }
                }}
              >
                Save gene
              </button>
            </div>
          )}
          <input className="inp sm" aria-label="Search genes and aliases" placeholder="Search genes and aliases" value={q} onChange={(e) => setQ(e.target.value)} />
          <div className="gene-list" role="listbox" aria-label="Canonical names">
            {shown.map((c: any) => {
              const hits = query ? c.aliases.filter((a: string) => a.toLowerCase().includes(query)).length : 0;
              return (
                <button key={c.name} role="option" aria-selected={c.name === picked} className={`gene-row${c.name === picked ? " on" : ""}`} onClick={() => setPicked(c.name)}>
                  <span className="gene-name">
                    <Highlight text={c.name} q={query} />
                    {pack && (pack.genes_yours.includes(c.name) ? <span className="mini-tag yours">Yours</span> : changed(c.name) ? <span className="mini-dot" title="Changed by you" /> : null)}
                  </span>
                  <span className="s">{query && hits ? `${hits} match${hits > 1 ? "es" : ""}` : c.aliases.length}</span>
                </button>
              );
            })}
            {shown.length === 0 && <p className="s">No gene or alias contains “{q}”.</p>}
          </div>
        </section>

        <section className="sec">
          {!current ? (
            <p className="s">Pick a gene on the left.</p>
          ) : (
            <>
              <div className="sec-head">
                <h2 className="h2">
                  {current.name} <span className="s" style={{ fontWeight: 400 }}>· {current.aliases.length} aliases</span>
                </h2>
                <div style={{ display: "flex", gap: 12, alignItems: "center" }}>
                  {undo && undo.canonical === current.name && (
                    <button
                      className="btn g"
                      onClick={async () => {
                        if (await edit("add_aliases", { canonical: undo.canonical, names: undo.names })) setUndo(null);
                      }}
                    >
                      Undo remove
                    </button>
                  )}
                  {pack && changed(current.name) && !pack.genes_yours.includes(current.name) && (
                    <button className="btn g" onClick={() => edit("revert_gene", { canonical: current.name })} disabled={!!busy}>
                      Revert to ViraLift
                    </button>
                  )}
                  <button className="btn g quiet-danger" onClick={() => setConfirm(current.name)}>
                    Delete gene
                  </button>
                </div>
              </div>
              <div style={{ display: "flex", gap: 8, alignItems: "flex-end" }}>
                <textarea
                  className="ta"
                  aria-label={`Add aliases to ${current.name}`}
                  placeholder={`Add aliases to ${current.name} · one per line`}
                  style={{ minHeight: 38, flex: 1 }}
                  rows={1}
                  value={aliasText}
                  onChange={(e) => setAliasText(e.target.value)}
                />
                <button
                  className="btn sm"
                  disabled={!aliasText.trim() || !!busy}
                  onClick={async () => {
                    if (await edit("add_aliases", { canonical: current.name, names: lines(aliasText) })) setAliasText("");
                  }}
                >
                  Add
                </button>
              </div>
              {ticked.size > 0 && (
                <div className="bulk">
                  <b>{ticked.size} selected</b>
                  <button className="btn sm e" onClick={() => remove(tickedNames)} disabled={!!busy}>
                    Remove
                  </button>
                  <select className="inp sm" aria-label="Move to gene" value={target} onChange={(e) => setTarget(e.target.value)} style={{ width: 150 }}>
                    <option value="">Move to…</option>
                    {order
                      .filter((c: any) => c.name !== current.name)
                      .map((c: any) => (
                        <option key={c.name} value={c.name}>
                          {c.name}
                        </option>
                      ))}
                  </select>
                  <button
                    className="btn sm"
                    disabled={!target || !!busy}
                    onClick={async () => {
                      if (await edit("move_aliases", { canonical: current.name, target, names: tickedNames })) setTicked(new Set());
                    }}
                  >
                    Move
                  </button>
                  <button className="btn g" onClick={() => setTicked(new Set())}>
                    Clear
                  </button>
                </div>
              )}
              <div className="alias-list">
                {visible.map((g) => {
                  const on = ticked.has(g[0]);
                  return (
                    <div key={g[0]} className={`alias-row${on ? " on" : ""}`}>
                      <label>
                        <input
                          type="checkbox"
                          checked={on}
                          onChange={() => {
                            const next = new Set(ticked);
                            if (on) next.delete(g[0]);
                            else next.add(g[0]);
                            setTicked(next);
                          }}
                        />
                        <span>
                          <Highlight text={g[0]} q={query} />
                          {g.length > 1 && <span className="s"> · {g.slice(1).join(" · ")}</span>}
                          {pack && !pack.genes_yours.includes(current.name) && g.some((a) => yours.has(a)) && <span className="mini-tag yours">Yours</span>}
                          {pack && g.some((a) => fresh.has(a)) && <span className="mini-tag new">New</span>}
                        </span>
                      </label>
                      <button className="btn g row-action" onClick={() => remove(g)} disabled={!!busy}>
                        Remove
                      </button>
                    </div>
                  );
                })}
                {visible.length === 0 && <p className="s">{current.aliases.length ? "No alias of this gene matches the search." : "No aliases yet: add the names labs use for this gene."}</p>}
              </div>
              {removedHere.length > 0 && (
                <div className="removed-list">
                  <span className="lbl">Removed by you · {removedHere.length}</span>
                  {removedHere.map((a: string) => (
                    <div key={a} className="alias-row removed">
                      <span>{a}</span>
                      <button className="btn g row-action" onClick={() => edit("restore_aliases", { names: [a] })} disabled={!!busy}>
                        Restore
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </>
          )}
        </section>
      </div>

      {confirm && (
        <Dialog title="Delete gene?" onClose={() => setConfirm(null)} width={480}>
          <h2 className="h2">Delete {confirm}?</h2>
          <p className="p">
            Its {detail.canonicals.find((c: any) => c.name === confirm)?.aliases.length ?? 0} aliases are deleted with it.
          </p>
          <div style={{ display: "flex", gap: 8 }}>
            <button
              className="btn a"
              onClick={async () => {
                await edit("delete_canonical", { canonical: confirm });
                setConfirm(null);
                setPicked(null);
              }}
            >
              Delete gene
            </button>
            <button className="btn" onClick={() => setConfirm(null)}>
              Cancel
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
                  <button className="btn g quiet-danger" onClick={() => edit("remove_reference", { ref_id: r.id })}>
                    Remove
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : (
        <p className="s" style={{ margin: 0 }}>No saved references yet. References used in a run are saved here.</p>
      )}
      <Drop
        compact={detail.references.length > 0}
        title={detail.references.length ? "Add a reference" : "Drop a GenBank file here, or browse"}
        hint={detail.references.length ? "Drop a file or browse" : ".gb / .gbk · one annotated genome"}
        onFiles={upload}
        busy={!!busy}
      />
      <p className="s" style={{ margin: 0 }}>The default is used for new {detail.virus} runs.</p>
    </section>
  );
}

// The list pattern of the Canonical names tab, for any list of names: paste to
// add, search, Remove on hover, tick to remove several, Undo the last removal.
function NameList(props: {
  title: string;
  help: string;
  items: string[];
  noun: string;
  busy: string | null;
  onAdd: (names: string[]) => Promise<any>;
  onRemove: (names: string[]) => Promise<any>;
}) {
  const { items, noun, busy } = props;
  const [q, setQ] = useState("");
  const [text, setText] = useState("");
  const [ticked, setTicked] = useState<Set<string>>(new Set());
  const [undo, setUndo] = useState<string[] | null>(null);
  const query = q.trim().toLowerCase();
  const shown = [...items].sort((x, y) => x.localeCompare(y, undefined, { sensitivity: "base" })).filter((n) => !query || n.toLowerCase().includes(query));
  const remove = async (names: string[]) => {
    if (await props.onRemove(names)) {
      setUndo(names);
      setTicked(new Set());
    }
  };
  return (
    <section className="sec">
      <div className="sec-head">
        <h2 className="h2">
          {props.title} <span className="s" style={{ fontWeight: 400 }}>· {items.length}</span>
        </h2>
        {undo && (
          <button
            className="btn g"
            onClick={async () => {
              if (await props.onAdd(undo)) setUndo(null);
            }}
          >
            Undo remove
          </button>
        )}
      </div>
      <p className="s">{props.help}</p>
      <div style={{ display: "flex", gap: 8, alignItems: "flex-end" }}>
        <textarea className="ta" aria-label={`Add ${noun}s`} placeholder={`Add ${noun}s · one per line`} style={{ minHeight: 38, flex: 1 }} rows={1} value={text} onChange={(e) => setText(e.target.value)} />
        {text.trim() && (
          <button
            className="btn sm"
            disabled={!!busy}
            onClick={async () => {
              if (await props.onAdd(lines(text))) setText("");
            }}
          >
            Add
          </button>
        )}
      </div>
      {items.length > 8 && <input className="inp sm" aria-label={`Search ${noun}s`} placeholder={`Search ${noun}s`} value={q} onChange={(e) => setQ(e.target.value)} />}
      {ticked.size > 0 && (
        <div className="bulk">
          <b>{ticked.size} selected</b>
          <button className="btn sm e" disabled={!!busy} onClick={() => remove([...ticked])}>
            Remove
          </button>
          <button className="btn g" onClick={() => setTicked(new Set())}>
            Clear
          </button>
        </div>
      )}
      <div className="alias-list">
        {shown.map((n) => {
          const on = ticked.has(n);
          return (
            <div key={n} className={`alias-row${on ? " on" : ""}`}>
              <label>
                <input
                  type="checkbox"
                  checked={on}
                  onChange={() => {
                    const next = new Set(ticked);
                    if (on) next.delete(n);
                    else next.add(n);
                    setTicked(next);
                  }}
                />
                <span>
                  <Highlight text={n} q={query} />
                </span>
              </label>
              <button className="btn g row-action" disabled={!!busy} onClick={() => remove([n])}>
                Remove
              </button>
            </div>
          );
        })}
        {shown.length === 0 && <p className="s">{items.length ? `No ${noun} contains “${q}”.` : `No ${noun}s yet.`}</p>}
      </div>
    </section>
  );
}

function KeywordsTab({ detail, edit, busy }: { detail: any; edit: (op: string, b?: object) => Promise<any>; busy: string | null }) {
  return (
    <NameList
      title="Detection keywords"
      help={`Words in a reference's description or organism that identify ${detail.virus}. Setup and the crawler use them to recognise this virus.`}
      items={detail.keywords}
      noun="keyword"
      busy={busy}
      onAdd={(names) => edit("add_keywords", { names })}
      onRemove={(names) => edit("remove_keywords", { names })}
    />
  );
}

function ExcludedTab({ detail, edit, busy }: { detail: any; edit: (op: string, b?: object) => Promise<any>; busy: string | null }) {
  return (
    <NameList
      title="Excluded names"
      help="Never treated as a gene, e.g. precursors or labels shared by several genes."
      items={detail.excluded}
      noun="excluded name"
      busy={busy}
      onAdd={(names) => edit("add_excluded", { names })}
      onRemove={(names) => edit("remove_excluded", { names })}
    />
  );
}

function RenameVirus({ detail, edit, busy }: { detail: any; edit: (op: string, b?: object) => Promise<any>; busy: string | null }) {
  const [name, setName] = useState(detail.virus);
  return (
    <section className="sec">
      <div className="sec-head">
        <h2 className="h2">Virus name</h2>
      </div>
      <div style={{ display: "flex", gap: 10, alignItems: "flex-end", flexWrap: "wrap" }}>
        <div className="fld" style={{ flex: "1 1 260px" }}>
          <label htmlFor="k1">Name in the registry</label>
          <input id="k1" className="inp" value={name} onChange={(e) => setName(e.target.value)} />
        </div>
        {name.trim() && name !== detail.virus && (
          <button className="btn sm" disabled={!!busy} onClick={() => edit("rename", { name: name.trim() })}>
            Rename
          </button>
        )}
      </div>
    </section>
  );
}

function Danger({ detail, edit, busy }: { detail: any; edit: (op: string, b?: object) => Promise<any>; busy: string | null }) {
  const [archive, setArchive] = useState(false);
  const [confirm, setConfirm] = useState(false);
  return (
    <div className="sec e">
      <h2 className="h3" style={{ color: "var(--error)" }}>
        Danger zone · delete this virus
      </h2>
      <p className="p">Removes {detail.virus} from the registry. A backup is kept.</p>
      <label style={{ display: "flex", gap: 10, alignItems: "center", fontSize: 14 }}>
        <Check on={archive} onChange={setArchive} label="Also archive the alias config file" /> Also archive the alias config file
      </label>
      <button className="btn e" style={{ alignSelf: "flex-start" }} disabled={!!busy} onClick={() => setConfirm(true)}>
        Delete virus from Alias manager
      </button>
      {confirm && (
        <Dialog title="Delete virus?" onClose={() => setConfirm(false)} width={520}>
          <h2 className="h2">Delete {detail.virus}?</h2>
          <p className="p">
            {detail.virus} is removed from the registry{archive ? " and its alias config archived" : ""}. A backup is kept.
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
