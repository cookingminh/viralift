// Records × genes, drawn like the Streamlit genome map (ui/genome_map.js): the
// reference bar on top with a fan from each gene to its column, then one row per
// record with a rectangle per gene call. Only the rows in view are in the DOM, so
// thousands of records scroll as lightly as a few dozen.
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { lanes, niceStep } from "./maps";
import { HEALTH_LABEL, shortGene, STATUS_HELP, statusLabel } from "./status";

export type MatrixGene = { name: string; label: string; start: number; end: number; ref?: string | null };
export type MatrixRecord = {
  id: string;
  health: string;
  ref?: string | null;
  cells: (null | [string, string, number | null, number | null, string | null, number?, number?, (string | null)?])[];
  extra: string[];
  passed: number;
  total: number;
  length?: number | null;
  error?: string | null;
};

const ROW_H = 24;
const MARGIN_ROWS = 12;
const r1 = (v: number) => Math.round(v * 10) / 10;
const tick = (v: number, step: number) => (step >= 1000 ? `${+(v / 1000).toFixed(2)} kb` : v.toLocaleString("en-US"));

const HEALTH_TONE: Record<string, string> = {
  passed: "var(--ink)",
  partial: "var(--mute)",
  needs_review: "var(--signal)",
  no_genes: "var(--signal)",
  failed: "var(--error)",
  empty: "var(--grey)",
};

export function Matrix(props: {
  genes: MatrixGene[];
  refId: string;
  refLength: number;
  perGene: { name: string; passed: number; total: number }[];
  records: MatrixRecord[];
  several: boolean;
  selected: { record: string | null; gene: string | null };
  focus: string | null;
  onSelect: (record: string, gene: string | null) => void;
  onFocus: (gene: string | null) => void;
  height?: number;
}) {
  const { genes, records, selected, focus, several } = props;
  // a backend that tags every gene with its reference (older runs) says nothing useful
  const everyRef = genes.length > 0 && genes.every((g) => g.ref);
  const box = useRef<HTMLDivElement>(null);
  const [W, setW] = useState(900);
  const [scroll, setScroll] = useState({ top: 0, h: props.height ?? 460 });

  useLayoutEffect(() => {
    const el = box.current;
    if (!el) return;
    const measure = () => setW(Math.max(480, Math.floor(el.clientWidth)));
    measure();
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  // ── geometry ──
  const L = several ? 150 : 132;
  const R = 54;
  const x0 = L;
  const x1 = W - R;
  const cols = [...genes.map((g) => g.name), "__extra"];
  const colW = (x1 - x0) / cols.length;
  const cx = (i: number) => x0 + i * colW + colW / 2;
  const span = Math.max(props.refLength, ...genes.map((g) => g.end), 1);
  const sx = (v: number) => x0 + ((v - 1) / Math.max(1, span - 1)) * (x1 - x0);
  const refTop = 30;
  const laneH = 6;
  const laneGap = 3;
  const placed = useMemo(() => lanes(genes.map((g, i) => ({ s: g.start, e: g.end, pref: 0, ord: i, item: g })), 0), [genes]);
  const nLanes = Math.max(1, ...placed.map((p) => (p.lane ?? 0) + 1));
  const refBottom = refTop + nLanes * (laneH + laneGap) - laneGap;
  const headY = refBottom + 44;
  const headH = headY + 22;
  const colIndex = useMemo(() => Object.fromEntries(genes.map((g, i) => [g.name, i])), [genes]);
  const fi = focus != null && focus in colIndex ? colIndex[focus] : -1;
  const passOf = useMemo(() => Object.fromEntries(props.perGene.map((g) => [g.name, g])), [props.perGene]);

  // ── keep the selected row in view when it changes from outside ──
  const selIndex = selected.record ? records.findIndex((r) => r.id === selected.record) : -1;
  useEffect(() => {
    const el = box.current;
    if (!el || selIndex < 0) return;
    const top = headH + selIndex * ROW_H;
    const view = el.clientHeight;
    if (top < el.scrollTop + headH || top + ROW_H > el.scrollTop + view) {
      el.scrollTop = Math.max(0, top - headH - (view - headH - ROW_H) / 2);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selected.record, selIndex]);

  // a new filter or sort starts at the top
  const signature = `${records.length}|${records[0]?.id ?? ""}|${records[records.length - 1]?.id ?? ""}`;
  const lastSig = useRef(signature);
  useEffect(() => {
    if (lastSig.current !== signature && box.current && selIndex < 0) box.current.scrollTop = 0;
    lastSig.current = signature;
  }, [signature, selIndex]);

  const from = Math.max(0, Math.floor((scroll.top - headH) / ROW_H) - MARGIN_ROWS);
  const to = Math.min(records.length, Math.ceil((scroll.top + scroll.h) / ROW_H) + MARGIN_ROWS);
  const bodyH = Math.max(records.length, 1) * ROW_H + 6;
  const cellW = Math.max(4, colW - 6);

  // ── header ──
  const step = niceStep(span, x1 - x0, 110);
  const ticks: number[] = [];
  for (let t = step; t < span; t += step) ticks.push(t);
  const ym = (refBottom + headY - 14) / 2;

  const onClick = (e: React.MouseEvent) => {
    const t = (e.target as Element).closest("[data-rec],[data-col]") as HTMLElement | SVGElement | null;
    if (!t) return;
    const col = t.getAttribute("data-col");
    if (col) return props.onFocus(focus === col ? null : col);
    const rec = t.getAttribute("data-rec");
    if (rec) props.onSelect(rec, t.getAttribute("data-gene"));
  };
  const onKey = (e: React.KeyboardEvent) => {
    if (e.key !== "Enter" && e.key !== " ") return;
    e.preventDefault();
    onClick(e as unknown as React.MouseEvent);
  };

  return (
    <div
      ref={box}
      className="mxbox"
      style={{ maxHeight: props.height ?? 460 }}
      onScroll={(e) => {
        const el = e.currentTarget;
        setScroll({ top: el.scrollTop, h: el.clientHeight });
      }}
      onClick={onClick}
      onKeyDown={onKey}
    >
      <svg className="mxhead" width={W} height={headH} viewBox={`0 0 ${W} ${headH}`} role="img" aria-label={`Reference ${props.refId}: each gene joined to its column`}>
        {ticks.map((t) => (
          <g key={t}>
            <line x1={r1(sx(t))} x2={r1(sx(t))} y1={refTop - 10} y2={refTop - 6} stroke="var(--ink)" />
            <text x={r1(sx(t))} y={refTop - 14} textAnchor="middle" className="mx-tick">
              {tick(t, step)}
            </text>
          </g>
        ))}
        <line x1={r1(sx(1))} x2={r1(sx(span))} y1={refTop - 6} y2={refTop - 6} stroke="var(--ink)" />
        <text x={0} y={refTop + 4} className="mx-track">
          Reference
        </text>
        <text x={0} y={refTop + 18} className="mx-sub">
          {props.refId}
        </text>
        {fi >= 0 && <rect x={r1(x0 + fi * colW + 1)} y={headY - 15} width={r1(colW - 2)} height={headH - headY + 15} className="col-band-fill" />}
        {placed.map((p) => {
          const g = p.item;
          const i = colIndex[g.name];
          const y = refTop + (p.lane ?? 0) * (laneH + laneGap);
          const mx = r1((sx(g.start) + sx(g.end)) / 2);
          const c = r1(cx(i));
          const on = focus === g.name || selected.gene === g.name;
          return <path key={g.name + "f"} d={`M${mx},${y + laneH}C${mx},${ym} ${c},${ym} ${c},${headY - 14}`} fill="none" stroke={on ? "var(--ink)" : "var(--dash)"} strokeWidth={on ? 1.4 : 1} />;
        })}
        {placed.map((p) => {
          const g = p.item;
          const y = refTop + (p.lane ?? 0) * (laneH + laneGap);
          const on = focus === g.name || selected.gene === g.name;
          return (
            <rect key={g.name} x={r1(sx(g.start))} y={y} width={r1(Math.max(1.5, sx(g.end) - sx(g.start) - 1))} height={laneH} fill={on ? "var(--ink)" : "var(--mute)"} data-col={g.name}>
              <title>{`${g.label} · ${g.start.toLocaleString("en-US")}–${g.end.toLocaleString("en-US")}`}</title>
            </rect>
          );
        })}
        {genes.map((g, i) => {
          const pg = passOf[g.name];
          const rate = pg && pg.total ? Math.floor((100 * pg.passed) / pg.total) : null;
          const low = rate !== null && rate < 100;
          const on = focus === g.name;
          return (
            <g key={g.name} data-col={g.name} className="mx-col" tabIndex={0} role="button" aria-label={`${g.label}: sort by it and export it`}>
              <rect x={r1(x0 + i * colW)} y={headY - 14} width={r1(colW)} height={34} fill="transparent" />
              <text x={r1(cx(i))} y={headY} textAnchor="middle" className={`mx-col-label${on ? " on" : ""}`}>
                {g.label.length * 7 + 10 <= colW ? g.label : shortGene(g.label)}
                {g.ref && !everyRef ? ` · ${g.ref} only` : ""}
              </text>
              <text x={r1(cx(i))} y={headY + 14} textAnchor="middle" className={`mx-pass${low ? " o" : ""}`}>
                {rate === null ? "—" : `${rate}%`}
              </text>
              <title>{pg ? `${g.label}: ${pg.passed} of ${pg.total} passed` : g.label}</title>
            </g>
          );
        })}
        <text x={r1(cx(cols.length - 1))} y={headY} textAnchor="middle" className="mx-col-label extra">
          extra
        </text>
        <text x={W - 4} y={headY + 14} textAnchor="end" className="mx-pass">
          pass
        </text>
        <line x1={0} x2={W} y1={headH - 1} y2={headH - 1} stroke="var(--ink)" strokeWidth={2} />
      </svg>

      <svg className="mxbody" width={W} height={bodyH} viewBox={`0 0 ${W} ${bodyH}`} role="grid" aria-label="Records by genes">
        <defs>
          <pattern id="mx-hatch-on" width="5" height="5" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
            <line x1="0" y1="0" x2="0" y2="5" stroke="var(--paper)" strokeWidth="1.6" opacity=".5" />
          </pattern>
          <pattern id="mx-hatch-ink" width="5" height="5" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
            <line x1="0" y1="0" x2="0" y2="5" stroke="var(--ink)" strokeWidth="1.4" opacity=".35" />
          </pattern>
        </defs>
        {fi >= 0 && <rect x={r1(x0 + fi * colW + 1)} y={0} width={r1(colW - 2)} height={bodyH} className="col-band-fill" />}
        {records.slice(from, to).map((r, k) => {
          const ri = from + k;
          const y = 3 + ri * ROW_H;
          const sel = r.id === selected.record;
          const flagged = r.health === "needs_review" || r.health === "no_genes" || r.health === "failed";
          return (
            <g key={r.id} className={`mx-row${sel ? " sel" : ""}`}>
              <rect className="mx-band" x={0} y={y} width={W} height={ROW_H} data-rec={r.id} />
              {sel && <rect x={0} y={y} width={3} height={ROW_H} fill="var(--ink)" />}
              <circle cx={12} cy={y + ROW_H / 2} r={3.5} fill={HEALTH_TONE[r.health] ?? "var(--grey)"}>
                <title>{HEALTH_LABEL[r.health] ?? r.health}</title>
              </circle>
              {several && (
                <text x={22} y={y + ROW_H / 2 + 4} className="mx-ref">
                  {r.ref ?? "—"}
                </text>
              )}
              <text
                x={several ? 38 : 22}
                y={y + ROW_H / 2 + 4}
                className={`mx-id${flagged ? " o" : ""}${sel ? " on" : ""}`}
                data-rec={r.id}
                tabIndex={0}
                role="button"
                aria-label={`Open ${r.id}`}
              >
                {r.id}
                <title>{`${HEALTH_LABEL[r.health] ?? r.health}${r.length ? ` · ${r.length.toLocaleString("en-US")} bp` : ""}${r.error ? ` · ${r.error}` : ""}`}</title>
              </text>
              {r.cells.map((c, i) => {
                const x = r1(x0 + i * colW + 3);
                const yy = y + 4;
                const h = ROW_H - 8;
                if (!c) return null;
                const [m, status, identity, coverage, fromRef, blast, short, vflag] = c;
                const g = genes[i];
                const isSel = sel && selected.gene === g.name;
                const tip = `${g.label} · ${statusLabel(status, m)}${identity != null ? ` · ${identity}% identity` : ""}${coverage != null ? ` · ${coverage}% coverage` : ""}${blast ? " · placed by tblastn" : ""}${fromRef ? ` · from reference ${fromRef}` : ""}${short ? " · much shorter than the reference gene" : ""}${vflag === "fs" ? " · frameshift suspected" : vflag === "stop" ? " · early stop codon" : ""}\n${STATUS_HELP[status] ?? ""}`;
                const filled = m === "d" || m === "t" || m === "l";
                return (
                  <g key={i} data-rec={r.id} data-gene={g.name} className="mx-cell">
                    <rect x={x} y={yy} width={r1(cellW)} height={h} className={`c-${m}`} />
                    {blast ? <rect x={x} y={yy} width={r1(cellW)} height={h} fill={`url(#${filled ? "mx-hatch-on" : "mx-hatch-ink"})`} pointerEvents="none" /> : null}
                    {short ? <path d={`M${r1(x + cellW - 7)},${yy}h7v7z`} fill="var(--signal)" pointerEvents="none" /> : null}
                    {vflag ? (
                      <text x={r1(x + 4)} y={yy + h - 4} className={`mx-vflag${filled ? " on" : ""}`} pointerEvents="none">
                        {vflag === "fs" ? "fs" : "stop"}
                      </text>
                    ) : null}
                    {fromRef ? (
                      <text x={r1(x + cellW - 3)} y={yy + h - 3} textAnchor="end" className="mx-from" pointerEvents="none">
                        {fromRef}
                      </text>
                    ) : null}
                    {isSel && <rect x={r1(x - 3)} y={yy - 3} width={r1(cellW + 6)} height={h + 6} fill="none" stroke="var(--ink)" strokeWidth={2} pointerEvents="none" />}
                    <title>{tip}</title>
                  </g>
                );
              })}
              {r.extra.length > 0 && (
                <text x={r1(cx(cols.length - 1))} y={y + ROW_H / 2 + 4} textAnchor="middle" className="mx-extra">
                  +{r.extra.length}
                  <title>{r.extra.join(", ")}</title>
                </text>
              )}
              <text x={W - 6} y={y + ROW_H / 2 + 4} textAnchor="end" className={`mx-stat${r.passed < r.total ? " o" : ""}`}>
                {r.total ? `${r.passed}/${r.total}` : "—"}
              </text>
            </g>
          );
        })}
        {records.length === 0 && (
          <text x={W / 2} y={20} textAnchor="middle" className="mx-sub">
            No records match this filter.
          </text>
        )}
      </svg>
    </div>
  );
}

export function MatrixLegend() {
  const sw = (cls: string, extra?: React.ReactNode) => (
    <svg width="22" height="12" aria-hidden="true" style={{ verticalAlign: "-1px" }}>
      <rect x="0.75" y="0.75" width="20.5" height="10.5" className={cls} />
      {extra}
    </svg>
  );
  return (
    <div className="legend">
      <span>{sw("c-d")} Direct</span>
      <span>
        {sw(
          "c-t",
          <>
            <defs>
              <pattern id="lg-h" width="5" height="5" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
                <line x1="0" y1="0" x2="0" y2="5" stroke="var(--paper)" strokeWidth="1.6" opacity=".5" />
              </pattern>
            </defs>
            <rect x="0.75" y="0.75" width="20.5" height="10.5" fill="url(#lg-h)" />
          </>,
        )}{" "}
        Placed by tblastn
      </span>
      <span>{sw("c-r")} Rescued / adjusted</span>
      <span>
        {sw(
          "c-r",
          <>
            <defs>
              <pattern id="lg-hi" width="5" height="5" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
                <line x1="0" y1="0" x2="0" y2="5" stroke="var(--ink)" strokeWidth="1.4" opacity=".35" />
              </pattern>
            </defs>
            <rect x="0.75" y="0.75" width="20.5" height="10.5" fill="url(#lg-hi)" />
          </>,
        )}{" "}
        Placed by tblastn, then adjusted
      </span>
      <span>{sw("c-l")} Needs review</span>
      <span>{sw("c-n")} No hit</span>
      <span>{sw("c-q")} Not comparable</span>
      <span>{sw("c-x")} Not in sequence</span>
      <span>
        <svg width="12" height="12" aria-hidden="true">
          <path d="M4,0h8v8z" fill="var(--signal)" />
        </svg>{" "}
        Much shorter than the reference gene
      </span>
      <span>
        <b className="mono">fs</b> Frameshift suspected
      </span>
      <span>
        <b className="mono">stop</b> Early stop codon
      </span>
      <span>+n · genes not in the reference</span>
    </div>
  );
}
