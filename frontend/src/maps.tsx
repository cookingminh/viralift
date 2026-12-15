// Genome maps in the Swiss data-ink style. Geometry follows the canvas
// (gm.py, from the old ViraLift_Genome_Map.html): reading-frame lanes, arrow
// genes, ribbons reference → record, a raw-hit lane, leader labels.
import { ReactNode, useCallback, useEffect, useMemo, useRef, useState } from "react";

const C = {
  ink: "var(--ink)",
  grey: "var(--grey)",
  lift: "var(--lift-map)",
  ref: "var(--ref)",
  hair: "var(--rule)",
  org: "var(--signal)",
  orgText: "var(--signal-text)",
  paper: "var(--paper)",
  wash: "var(--map-band)",
  orgWash: "var(--signal-wash)",
};

export type Gene = { name: string; label?: string; start: number; end: number; strand: string };

const r1 = (v: number) => Math.round(v * 10) / 10;

export function niceStep(span: number, px: number, every = 100) {
  const target = span / Math.max(1, px / every);
  const p = 10 ** Math.floor(Math.log10(Math.max(target, 1e-9)));
  for (const m of [1, 2, 5, 10]) if (m * p >= target) return m * p;
  return 10 * p;
}

const tick = (v: number, step: number) => (step >= 1000 ? `${+(v / 1000).toFixed(2)} kb` : v.toLocaleString("en-US"));

export function arrow(xa: number, xb: number, y: number, h: number, strand = "+") {
  const w = Math.max(xb - xa, 1.5);
  const tip = Math.min(7, w * 0.4);
  xb = xa + w;
  if (strand === "-")
    return `M${r1(xa + tip)},${y}L${r1(xb)},${y}L${r1(xb)},${y + h}L${r1(xa + tip)},${y + h}L${r1(xa)},${y + h / 2}Z`;
  return `M${r1(xa)},${y}L${r1(xb - tip)},${y}L${r1(xb)},${y + h / 2}L${r1(xb - tip)},${y + h}L${r1(xa)},${y + h}Z`;
}

const fits = (name: string, w: number, per = 6.4) => w >= name.length * per + 12;

type LaneItem<T> = { s: number; e: number; pref: number; ord?: number; item: T; lane?: number };

export function lanes<T>(items: LaneItem<T>[], base = 3): LaneItem<T>[] {
  const occ: Record<number, [number, number][]> = {};
  const sorted = [...items].sort((a, b) => a.s - b.s || (a.ord ?? 0) - (b.ord ?? 0));
  for (const it of sorted) {
    const free = (l: number) => !(occ[l] ?? []).some(([a, b]) => it.s <= b && it.e >= a);
    let l = it.pref;
    if (!free(l)) {
      l = base;
      while (!free(l)) l++;
    }
    (occ[l] ??= []).push([it.s, it.e]);
    it.lane = l;
  }
  return sorted;
}

const frame = (start: number) => (((start - 1) % 3) + 3) % 3;

function Axis({ sx, y, a, b, x0, x1, down, maxv, minv = 1, pos }: { sx: (v: number) => number; y: number; a: number; b: number; x0: number; x1: number; down?: boolean; maxv: number; minv?: number; pos?: (v: number) => number }) {
  // `pos` maps a tick value to the drawing's axis (a record drawn aligned on
  // its reference), so labels read in the track's own coordinates.
  const to = pos ?? ((v: number) => v);
  const step = niceStep(b - a, x1 - x0, 100);
  const ticks: ReactNode[] = [];
  const first = Math.max(step, Math.ceil(Math.min(a, b) / step) * step);
  const lineA = Math.max(x0, Math.min(sx(to(minv)), sx(to(maxv))));
  const lineB = Math.min(x1, Math.max(sx(to(minv)), sx(to(maxv))));
  for (let t = pos ? step : first; t <= maxv; t += step) {
    const x = r1(sx(to(t)));
    if (x < x0 - 0.5 || x > x1 + 0.5) continue;
    ticks.push(
      <g key={t}>
        <line x1={x} x2={x} y1={down ? y : y - 4} y2={down ? y + 4 : y} stroke={C.ink} />
        <text x={x} y={down ? y + 15 : y - 8} textAnchor="middle" fontSize={10} fill={C.grey}>
          {tick(t, step)}
        </text>
      </g>,
    );
  }
  return (
    <g>
      {lineB > lineA && <line x1={r1(lineA)} x2={r1(lineB)} y1={y} y2={y} stroke={C.ink} strokeWidth={1} />}
      {ticks}
    </g>
  );
}

const Hatch = ({ id }: { id: string }) => (
  <defs>
    <pattern id={id} width={5} height={5} patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
      <rect width={5} height={5} fill={C.paper} />
      <line x1={0} y1={0} x2={0} y2={5} stroke={C.grey} strokeWidth={1.4} />
    </pattern>
  </defs>
);

// ── 1. reference map: Setup preview + Export picker ──────────────────────

export function RefMap(props: {
  length: number;
  genes: Gene[];
  selected?: Set<string> | null;
  counts?: Record<string, number>;
  onPick?: (name: string) => void;
  W?: number;
  label?: string;
}) {
  const W = props.W ?? 1104;
  const x0 = 34;
  const x1 = W - 8;
  const sx = (v: number) => x0 + ((v - 1) / Math.max(1, props.length - 1)) * (x1 - x0);
  const items = lanes(props.genes.map((g) => ({ s: g.start, e: g.end, pref: frame(g.start), item: g })));
  const laneH = 20;
  const gap = 6;
  const labelTop = 30;
  const laneTop = labelTop + 3 * 15 + 6;
  const nL = Math.max(3, ...items.map((i) => (i.lane ?? 0) + 1));
  const H = laneTop + nL * (laneH + gap) + 18;
  const rowEnd = [-1e9, -1e9, -1e9];
  const body: ReactNode[] = [];
  for (const it of items) {
    const g = it.item;
    const name = g.label ?? g.name;
    const y = laneTop + (it.lane ?? 0) * (laneH + gap);
    const xa = sx(g.start);
    const xb = sx(g.end + 1);
    let fill = C.ref;
    let stroke = "none";
    let dash: string | undefined;
    let lab = C.ink;
    if (props.selected) {
      if (props.selected.has(name)) {
        fill = C.ink;
        stroke = C.ink;
        lab = C.paper;
      } else {
        fill = C.paper;
        stroke = "var(--lift)";
        dash = "3 2";
      }
    }
    const text = name + (props.counts && props.counts[name] !== undefined ? ` · ${props.counts[name]}` : "");
    const click = props.onPick ? () => props.onPick!(name) : undefined;
    body.push(
      <g key={`${g.name}-${g.start}`} onClick={click} style={click ? { cursor: "pointer" } : undefined}>
        <title>{`${name} · ${g.start.toLocaleString()}–${g.end.toLocaleString()} (${g.strand}) · ${(g.end - g.start + 1).toLocaleString()} nt`}</title>
        <path d={arrow(xa, xb, y, laneH, g.strand)} fill={fill} stroke={stroke} strokeWidth={1} strokeDasharray={dash} />
        {fits(text, xb - xa) && (
          <text x={r1((xa + xb) / 2)} y={y + 14} textAnchor="middle" fontSize={11} fontWeight={600} fill={lab}>
            {text}
          </text>
        )}
      </g>,
    );
    if (!fits(text, xb - xa)) {
      const mx = (xa + xb) / 2;
      const w = name.length * 7.4;
      let row = rowEnd.findIndex((e) => mx - w / 2 > e + 4);
      if (row < 0) row = rowEnd.indexOf(Math.min(...rowEnd));
      rowEnd[row] = mx + w / 2;
      const ly = labelTop + row * 15 + 10;
      body.push(
        <g key={`${g.name}-${g.start}-l`} onClick={click} style={click ? { cursor: "pointer" } : undefined}>
          <line x1={r1(mx)} x2={r1(mx)} y1={ly + 3} y2={y} stroke={C.hair} />
          <text x={r1(mx)} y={ly} textAnchor="middle" fontSize={11} fontWeight={600} fill={props.selected?.has(name) ? C.orgText : C.ink}>
            {name}
          </text>
        </g>,
      );
    }
  }
  return (
    <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={props.label ?? "Reference gene map"} style={{ display: "block", width: "100%", height: "auto" }}>
      <Axis sx={sx} y={18} a={1} b={props.length} x0={x0} x1={x1} maxv={props.length} />
      {[0, 1, 2].map((l) => (
        <text key={l} x={x0 - 8} y={laneTop + l * (laneH + gap) + 14} textAnchor="end" fontSize={10} fill={C.grey}>
          +{l + 1}
        </text>
      ))}
      {body}
      <text x={x1} y={H - 4} textAnchor="end" fontSize={10} fill={C.grey}>
        lanes: reading frame +1 / +2 / +3
      </text>
    </svg>
  );
}

// ── 2. record map: reference → record with ribbons, zoom and pan ────────

export type MapFeature = {
  name: string;
  label: string;
  mark: string;
  status: string;
  start: number | null;
  end: number | null;
  ref_start: number | null;
  ref_end: number | null;
  raw_start?: number | null;
  raw_end?: number | null;
  strand: string;
  method?: string;
  identity?: number | null;
};

const TONE: Record<string, [string, string]> = {
  d: [C.ink, C.paper],   // ink fill: paper text reads in light and dark
  t: [C.lift, "#fff"],
  r: [C.paper, C.ink],
  l: [C.org, "#fff"],
  q: ["url(#hx)", C.ink],
};

export type View = { a: number; b: number } | null;

export function useMapView() {
  const [view, setView] = useState<View>(null);
  return { view, setView };
}

export function RecordMap(props: {
  refLabel: string;
  refLength: number;
  refGenes: Gene[];
  recordId: string;
  recordLength: number;
  features: MapFeature[];
  placement: { offset: number; flipped: boolean };
  aligned: boolean;
  selected?: string | null;
  onSelect?: (name: string) => void;
  view: View;
  setView: (v: View) => void;
  W?: number;
  hatchId?: string;
}) {
  const W = props.W ?? 1104;
  const x0 = 108;
  const x1 = W - 12;
  const { offset, flipped } = props.placement;
  const recLen = props.recordLength;
  // Display coordinates: aligned puts the record on the reference's axis.
  const q = (v: number) => (props.aligned ? (flipped ? recLen - v + 1 : v) + offset : v);
  const recLo = props.aligned ? Math.min(q(1), q(recLen)) : 1;
  const recHi = props.aligned ? Math.max(q(1), q(recLen)) : recLen;
  const lo = Math.min(1, recLo);
  const hi = Math.max(props.refLength, recHi);
  const a = props.view?.a ?? lo;
  const b = props.view?.b ?? hi;
  const sx = (v: number) => x0 + ((v - a) / Math.max(1, b - a)) * (x1 - x0);

  const refItems = lanes(props.refGenes.map((g) => ({ s: g.start, e: g.end, pref: frame(g.start), item: g })));
  const placed = props.features.filter((f) => f.start !== null && f.end !== null);
  const qItems = lanes(
    placed.map((f) => {
      const s = Math.min(q(f.start!), q(f.end!));
      const e = Math.max(q(f.start!), q(f.end!));
      return { s, e, pref: frame(f.start!), ord: f.mark === "q" ? 1 : 0, item: f };
    }),
  );
  const nR = Math.max(3, ...refItems.map((i) => (i.lane ?? 0) + 1));
  const nQ = Math.max(3, ...qItems.map((i) => (i.lane ?? 0) + 1));
  const laneH = 18;
  const gap = 5;
  const refAxis = 26;
  const ref0 = 36;
  const refB = ref0 + nR * (laneH + gap) - gap;
  const ribT = refB + 5;
  const ribB = refB + 83;
  const q0 = ribB + 5;
  const qB = q0 + nQ * (laneH + gap) - gap;
  const sel = props.features.find((f) => f.name === props.selected);
  const raw = sel && sel.raw_start && sel.raw_end && (sel.raw_start !== sel.start || sel.raw_end !== sel.end) ? [sel.raw_start, sel.raw_end] : null;
  const rawY = qB + 12;
  const qAxis = (raw ? rawY + 8 : qB) + 12;
  const H = qAxis + 26;
  const byName = new Map(props.features.filter((f) => f.ref_start !== null).map((f) => [f.name, f]));
  const hx = props.hatchId ?? "hx";
  const ym = (ribT + ribB) / 2;

  const pick = (name: string) => props.onSelect?.(name);

  // zoom & pan
  const svgRef = useRef<SVGSVGElement>(null);
  const drag = useRef<{ x: number; a: number; b: number } | null>(null);
  const [grabbing, setGrabbing] = useState(false);
  const toData = (clientX: number) => {
    const box = svgRef.current!.getBoundingClientRect();
    const x = ((clientX - box.left) / box.width) * W;
    return a + ((x - x0) / (x1 - x0)) * (b - a);
  };
  const clamp = (na: number, nb: number) => {
    const span = Math.max(60, Math.min(hi - lo, nb - na));
    let s = na;
    if (s < lo) s = lo;
    if (s + span > hi) s = hi - span;
    return span >= hi - lo - 1 ? null : { a: s, b: s + span };
  };
  const zoomAt = (center: number, factor: number) => {
    const na = center - (center - a) / factor;
    const nb = center + (b - center) / factor;
    props.setView(clamp(na, nb));
  };
  // Ctrl/⌘ + wheel zooms; a sideways scroll (trackpad, or Shift + wheel) pans.
  // A native listener, so the page itself does not zoom or scroll meanwhile.
  const wrapRef = useRef<HTMLDivElement>(null);
  const wheel = useRef<(e: WheelEvent) => void>();
  wheel.current = (e: WheelEvent) => {
    if (e.ctrlKey || e.metaKey) {
      e.preventDefault();
      zoomAt(toData(e.clientX), e.deltaY < 0 ? 1.5 : 1 / 1.5);
      return;
    }
    if (!props.view) return;
    const dx = Math.abs(e.deltaX) > Math.abs(e.deltaY) ? e.deltaX : e.shiftKey ? e.deltaY : 0;
    if (!dx) return;
    e.preventDefault();
    const box = svgRef.current!.getBoundingClientRect();
    const shift = (((dx / box.width) * W) / (x1 - x0)) * (b - a);
    props.setView(clamp(a + shift, b + shift));
  };
  useEffect(() => {
    const el = wrapRef.current;
    if (!el) return;
    const on = (e: WheelEvent) => wheel.current?.(e);
    el.addEventListener("wheel", on, { passive: false });
    return () => el.removeEventListener("wheel", on);
  }, []);

  return (
    <div ref={wrapRef} className={`map-wrap ${props.view ? (grabbing ? "grabbing" : "grab") : ""}`}>
      <svg
        ref={svgRef}
        viewBox={`0 0 ${W} ${H}`}
        role="img"
        aria-label={`Reference and record gene map, ${props.recordId}`}
        style={{ display: "block", width: "100%", height: "auto" }}
        onDoubleClick={(e) => zoomAt(toData(e.clientX), 2)}
        onMouseDown={(e) => {
          if (!props.view) return;
          drag.current = { x: e.clientX, a, b };
          setGrabbing(true);
        }}
        onMouseMove={(e) => {
          if (!drag.current) return;
          const box = svgRef.current!.getBoundingClientRect();
          const dx = ((e.clientX - drag.current.x) / box.width) * W;
          const shift = (dx / (x1 - x0)) * (drag.current.b - drag.current.a);
          props.setView(clamp(drag.current.a - shift, drag.current.b - shift));
        }}
        onMouseUp={() => {
          drag.current = null;
          setGrabbing(false);
        }}
        onMouseLeave={() => {
          drag.current = null;
          setGrabbing(false);
        }}
      >
        <Hatch id={hx} />
        <clipPath id={`${hx}-clip`}>
          <rect x={x0} y={0} width={x1 - x0} height={H} />
        </clipPath>
        <text x={4} y={ref0 + 12} fontSize={13} fontWeight={700} fill={C.ink}>
          Reference
        </text>
        <text x={4} y={ref0 + 28} fontSize={11.5} fill={C.grey}>
          {props.refLabel.length > 12 ? props.refLabel.slice(0, 11) + "…" : props.refLabel}
        </text>
        <text x={4} y={q0 + 12} fontSize={13} fontWeight={700} fill={C.ink}>
          Record
        </text>
        <text x={4} y={q0 + 28} fontSize={11.5} fill={C.grey}>
          {props.recordId.length > 12 ? props.recordId.slice(0, 11) + "…" : props.recordId}
        </text>
        {raw && (
          <text x={4} y={rawY + 7} fontSize={11.5} fill={C.grey}>
            raw hit
          </text>
        )}
        {[0, 1, 2].map((l) => (
          <g key={l}>
            <text x={x0 - 6} y={ref0 + l * (laneH + gap) + 13} textAnchor="end" fontSize={11} fill={C.grey}>
              +{l + 1}
            </text>
            <text x={x0 - 6} y={q0 + l * (laneH + gap) + 13} textAnchor="end" fontSize={11} fill={C.grey}>
              +{l + 1}
            </text>
          </g>
        ))}
        <Axis sx={sx} y={refAxis} a={a} b={b} x0={x0} x1={x1} maxv={props.refLength} />
        <Axis sx={sx} y={qAxis} a={1} b={recLen * (b - a) / Math.max(1, hi - lo)} x0={x0} x1={x1} down maxv={recLen} pos={q} />
        <g clipPath={`url(#${hx}-clip)`}>
          <rect x={r1(sx(1))} y={ref0 - 3} width={Math.max(0, r1(sx(props.refLength) - sx(1)))} height={refB - ref0 + 6} fill={C.wash} />
          <rect x={r1(sx(recLo))} y={q0 - 3} width={Math.max(0, r1(sx(recHi) - sx(recLo)))} height={qB - q0 + 6} fill={C.wash} />
          {props.features.map((f, i) => {
            if (f.ref_start === null || f.start === null || f.end === null || f.ref_end === null) return null;
            const s = Math.min(q(f.start), q(f.end));
            const e = Math.max(q(f.start), q(f.end));
            const a1 = r1(sx(f.ref_start));
            const b1 = r1(sx(f.ref_end + 1));
            const a2 = r1(sx(s));
            const b2 = r1(sx(e + 1));
            const review = f.mark === "l";
            const col = review ? C.org : C.ink;
            const op = review ? 0.28 : f.name === props.selected ? 0.22 : 0.08;
            return (
              <path
                key={`rb${i}`}
                d={`M${a1},${ribT}C${a1},${ym} ${a2},${ym} ${a2},${ribB}L${b2},${ribB}C${b2},${ym} ${b1},${ym} ${b1},${ribT}Z`}
                fill={col}
                fillOpacity={op}
                stroke={col}
                strokeOpacity={0.45}
                strokeWidth={0.8}
                style={{ cursor: "pointer" }}
                onClick={() => pick(f.name)}
              >
                <title>{f.label}</title>
              </path>
            );
          })}
          {refItems.map((it) => {
            const g = it.item;
            const y = ref0 + (it.lane ?? 0) * (laneH + gap);
            const xa = sx(g.start);
            const xb = sx(g.end + 1);
            const f = byName.get(g.name);
            const label = f?.label ?? g.label ?? g.name;
            const isSel = g.name === props.selected;
            const absent = !f || f.mark === "x";
            const nohit = f && f.mark === "n";
            return (
              <g key={`r-${g.name}-${g.start}`} onClick={() => pick(g.name)} style={{ cursor: "pointer" }} opacity={absent ? 0.35 : 1}>
                <title>{`${label} · reference ${g.start.toLocaleString()}–${g.end.toLocaleString()}${f ? "" : " · not in this record"}`}</title>
                {nohit ? (
                  <path d={arrow(xa, xb, y, laneH, g.strand)} fill={C.paper} stroke={C.org} strokeDasharray="3 2" strokeWidth={isSel ? 2 : 1} />
                ) : (
                  <path d={arrow(xa, xb, y, laneH, g.strand)} fill={C.ref} stroke={isSel ? C.ink : "none"} strokeWidth={2} />
                )}
                {fits(label, xb - xa) && (
                  <text x={r1((xa + xb) / 2)} y={y + 12.5} textAnchor="middle" fontSize={10.5} fontWeight={600} fill={C.ink}>
                    {label}
                  </text>
                )}
              </g>
            );
          })}
          {qItems.map((it, i) => {
            const f = it.item;
            const y = q0 + (it.lane ?? 0) * (laneH + gap);
            const xa = sx(it.s);
            const xb = sx(it.e + 1);
            let [fill, lab] = TONE[f.mark] ?? TONE.d;
            const isSel = f.name === props.selected;
            let stroke: string | undefined;
            let sw = 1;
            let dash: string | undefined;
            if (f.mark === "r") {
              // Adjusted: the method's fill, outlined (paper dashes on an annotated one).
              fill = f.method === "direct" ? C.ink : C.lift;
              lab = f.method === "direct" ? C.paper : "#fff";
              stroke = f.method === "direct" ? C.paper : C.ink;
              sw = 1.5;
              dash = f.method === "direct" ? "3 2" : undefined;
            } else if (f.mark === "q") {
              stroke = C.grey;
              dash = "3 2";
            }
            if (isSel) {
              stroke = C.ink;
              sw = 2;
              dash = undefined;
            }
            const strand = props.aligned && flipped ? (f.strand === "-" ? "+" : "-") : f.strand;
            return (
              <g key={`q${i}`} onClick={() => pick(f.name)} style={{ cursor: "pointer" }}>
                <title>{`${f.label} · ${f.start!.toLocaleString()}–${f.end!.toLocaleString()} (${f.strand})${f.identity != null ? ` · ${f.identity}% identity` : ""}`}</title>
                <path d={arrow(xa, xb, y, laneH, strand)} fill={fill === "url(#hx)" ? `url(#${hx})` : fill} stroke={stroke} strokeWidth={sw} strokeDasharray={dash} />
                {fits(f.label, xb - xa) && (
                  <text x={r1((xa + xb) / 2)} y={y + 12.5} textAnchor="middle" fontSize={10.5} fontWeight={600} fill={f.mark === "q" ? C.ink : lab}>
                    {f.label}
                  </text>
                )}
              </g>
            );
          })}
          {raw && (
            <rect
              x={r1(sx(Math.min(q(raw[0]!), q(raw[1]!))))}
              y={rawY}
              width={Math.max(2, r1(sx(Math.max(q(raw[0]!), q(raw[1]!)) + 1) - sx(Math.min(q(raw[0]!), q(raw[1]!)))))}
              height={8}
              fill={C.orgWash}
              stroke={C.org}
              strokeWidth={1.3}
              strokeDasharray="4 3"
            >
              <title>{`raw tblastn hit ${raw[0]!.toLocaleString()}–${raw[1]!.toLocaleString()}`}</title>
            </rect>
          )}
        </g>
      </svg>
      {props.view && (
        <MapScroll
          lo={lo}
          hi={hi}
          a={a}
          b={b}
          left={(x0 / W) * 100}
          right={((W - x1) / W) * 100}
          genes={props.refGenes}
          onPan={(na) => props.setView(clamp(na, na + (b - a)))}
        />
      )}
    </div>
  );
}

// The zoomed window over the whole map: drag it, click the track, or use the arrow keys.
function MapScroll(props: { lo: number; hi: number; a: number; b: number; left: number; right: number; genes: Gene[]; onPan: (a: number) => void }) {
  const { lo, hi, a, b } = props;
  const track = useRef<HTMLDivElement>(null);
  const drag = useRef<{ x: number; a: number } | null>(null);
  const total = Math.max(1, hi - lo);
  const span = b - a;
  const pc = (v: number) => ((v - lo) / total) * 100;
  const perPx = () => total / Math.max(1, track.current?.clientWidth ?? 1);
  return (
    <div
      ref={track}
      className="map-scroll"
      style={{ marginLeft: `${props.left}%`, marginRight: `${props.right}%` }}
      role="scrollbar"
      aria-label="Visible part of the map"
      aria-orientation="horizontal"
      aria-valuemin={Math.round(lo)}
      aria-valuemax={Math.round(hi - span)}
      aria-valuenow={Math.round(a)}
      tabIndex={0}
      onKeyDown={(e) => {
        const step = e.shiftKey ? span : span * 0.2;
        if (e.key === "ArrowLeft") props.onPan(a - step);
        else if (e.key === "ArrowRight") props.onPan(a + step);
        else if (e.key === "Home") props.onPan(lo);
        else if (e.key === "End") props.onPan(hi - span);
        else return;
        e.preventDefault();
      }}
      onPointerDown={(e) => {
        if ((e.target as HTMLElement).classList.contains("thumb")) return;
        const box = track.current!.getBoundingClientRect();
        props.onPan(lo + ((e.clientX - box.left) / box.width) * total - span / 2);
      }}
    >
      {props.genes.map((g) => (
        <span key={`${g.name}-${g.start}`} className="mg" style={{ left: `${pc(g.start)}%`, width: `${pc(g.end) - pc(g.start)}%` }} />
      ))}
      <span
        className="thumb"
        style={{ left: `${pc(a)}%`, width: `${(span / total) * 100}%` }}
        onPointerDown={(e) => {
          e.currentTarget.setPointerCapture(e.pointerId);
          drag.current = { x: e.clientX, a };
        }}
        onPointerMove={(e) => {
          if (drag.current) props.onPan(drag.current.a + (e.clientX - drag.current.x) * perPx());
        }}
        onPointerUp={() => (drag.current = null)}
        onPointerCancel={() => (drag.current = null)}
      />
    </div>
  );
}

export function zoomControls(view: View, setView: (v: View) => void, lo: number, hi: number) {
  const a = view?.a ?? lo;
  const b = view?.b ?? hi;
  const c = (a + b) / 2;
  const set = (span: number) => {
    span = Math.max(60, Math.min(hi - lo, span));
    if (span >= hi - lo - 1) return setView(null);
    let s = c - span / 2;
    s = Math.max(lo, Math.min(hi - span, s));
    setView({ a: s, b: s + span });
  };
  return {
    zoomIn: () => set((b - a) / 2),
    zoomOut: () => set((b - a) * 2),
    fit: () => setView(null),
  };
}

// ── 3. review: where an unknown name sits on the reference ───────────────

export function ReviewMap(props: { genes: Gene[]; a: number; b: number; label: string; hit: string[]; W?: number }) {
  const W = props.W ?? 420;
  const { a, b } = props;
  const touched = props.genes.filter((g) => g.end >= a && g.start <= b);
  let lo = Math.min(a, ...touched.map((g) => g.start));
  let hi = Math.max(b, ...touched.map((g) => g.end));
  const pad = Math.max((hi - lo) * 0.35, 120);
  lo -= pad;
  hi += pad;
  const x0 = 4;
  const x1 = W - 4;
  const sx = (v: number) => x0 + ((v - lo) / (hi - lo)) * (x1 - x0);
  const items = lanes(props.genes.filter((g) => g.end >= lo && g.start <= hi).map((g) => ({ s: g.start, e: g.end, pref: frame(g.start), item: g })));
  const used = Array.from(new Set(items.map((i) => i.lane ?? 0))).sort((x, y) => x - y);
  const laneH = 16;
  const gap = 4;
  const top = 6;
  const refB = top + used.length * (laneH + gap) - gap;
  const annY = refB + 30;
  const H = annY + 30;
  const lx = Math.min(Math.max(sx(a), x0 + 2), x1 - 170);
  return (
    <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`Position of ${props.label} on the reference`} style={{ display: "block", width: "100%", height: "auto" }}>
      <path d={`M${r1(sx(a))},${refB + 2}L${r1(sx(b + 1))},${refB + 2}L${r1(sx(b + 1))},${annY}L${r1(sx(a))},${annY}Z`} fill={C.org} fillOpacity={0.08} stroke={C.org} strokeOpacity={0.5} strokeDasharray="3 2" />
      {items.map((it) => {
        const g = it.item;
        const y = top + used.indexOf(it.lane ?? 0) * (laneH + gap);
        const xa = Math.max(x0, sx(g.start));
        const xb = Math.min(x1, sx(g.end + 1));
        const on = props.hit.includes(g.name);
        const name = g.label ?? g.name;
        return (
          <g key={`${g.name}-${g.start}`}>
            <title>{`${name} · ${g.start.toLocaleString()}–${g.end.toLocaleString()}`}</title>
            <path d={arrow(xa, xb, y, laneH, g.strand)} fill={on ? C.ink : C.ref} />
            {fits(name, xb - xa) && (
              <text x={r1((xa + xb) / 2)} y={y + 11.5} textAnchor="middle" fontSize={10.5} fontWeight={600} fill={on ? C.paper : C.ink}>
                {name}
              </text>
            )}
          </g>
        );
      })}
      <rect x={r1(sx(a))} y={annY} width={Math.max(2, r1(sx(b + 1) - sx(a)))} height={9} fill={C.org} />
      <text x={r1(lx)} y={annY + 23} fontSize={10.5} fontWeight={600} fill={C.ink}>
        “{props.label.length > 30 ? props.label.slice(0, 29) + "…" : props.label}” · {(b - a + 1).toLocaleString()} nt
      </text>
    </svg>
  );
}

// ── 4. several references, lined up on the main one ─────────────────────

export type RefRow = { letter: string; label: string; length: number; genes: Gene[] };
export type Pair = { a: string; b: string; offset: number; boundary: string[]; genes: { name: string; identity: number | null; kind: string }[] };

export function MultiRefMap(props: { refs: RefRow[]; pairs: Pair[]; diff?: string[]; W?: number; onGene?: (name: string) => void }) {
  const W = props.W ?? 1104;
  const x0 = 120;
  const x1 = W - 8;
  const main = props.refs[0]?.letter;
  // Each extra reference is shifted by its median offset to the main one.
  const shift = (l: string) => {
    if (l === main) return 0;
    const p = props.pairs.find((p) => p.a === main && p.b === l);
    return p ? -p.offset : 0;
  };
  const lo = Math.min(1, ...props.refs.map((r) => 1 + shift(r.letter)));
  const hi = Math.max(...props.refs.map((r) => r.length + shift(r.letter)));
  const sx = (v: number) => x0 + ((v - lo) / Math.max(1, hi - lo)) * (x1 - x0);
  const laneH = 12;
  const gap = 3;
  const rowGap = 64;
  const blockH = 3 * (laneH + gap) - gap;
  const tops: number[] = [];
  let y = 30;
  for (const _ of props.refs) {
    tops.push(y);
    y += blockH + rowGap;
  }
  const H = (tops[tops.length - 1] ?? 30) + blockH + 10;
  const diff = new Set(props.diff ?? []);
  const ident = (la: string, lb: string) => {
    const p = props.pairs.find((p) => (p.a === la && p.b === lb) || (p.a === lb && p.b === la));
    return new Map((p?.genes ?? []).map((g) => [g.name, g]));
  };
  return (
    <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="References lined up on the main one" style={{ display: "block", width: "100%", height: "auto" }}>
      <Axis sx={sx} y={18} a={lo} b={hi} x0={x0} x1={x1} maxv={hi} />
      {props.refs.slice(0, -1).map((ra, i) => {
        const rb = props.refs[i + 1];
        const ga = new Map(ra.genes.map((g) => [g.name, g]));
        const gb = new Map(rb.genes.map((g) => [g.name, g]));
        const id = ident(ra.letter, rb.letter);
        const yT = tops[i] + blockH + 3;
        const yB = tops[i + 1] - 3;
        const ymid = (yT + yB) / 2;
        const sa = shift(ra.letter);
        const sb = shift(rb.letter);
        return Array.from(ga.entries()).map(([n, g]) => {
          const h = gb.get(n);
          if (!h) return null;
          const a1 = r1(sx(g.start + sa));
          const b1 = r1(sx(g.end + 1 + sa));
          const a2 = r1(sx(h.start + sb));
          const b2 = r1(sx(h.end + 1 + sb));
          const info = id.get(n);
          const isDiff = diff.has(n) || info?.kind === "boundary";
          const identity = info?.identity ?? 0.9;
          const op = isDiff ? 0.45 : Math.max(0.06, Math.min(0.5, 0.08 + ((identity * 100 - 78) / 20) * 0.42));
          return (
            <path key={`${i}-${n}`} d={`M${a1},${yT}C${a1},${ymid} ${a2},${ymid} ${a2},${yB}L${b2},${yB}C${b2},${ymid} ${b1},${ymid} ${b1},${yT}Z`} fill={isDiff ? C.org : C.ink} fillOpacity={op}>
              <title>{`${n} · ${info?.identity != null ? Math.round(info.identity * 1000) / 10 + "% protein identity" : ""}`}</title>
            </path>
          );
        });
      })}
      {props.refs.map((r, i) => {
        const t = tops[i];
        const s = shift(r.letter);
        const items = lanes(r.genes.map((g) => ({ s: g.start, e: g.end, pref: frame(g.start), item: g })));
        return (
          <g key={r.letter}>
            <text x={0} y={t + 15} fontSize={18} fontWeight={800} fill={C.ink} fontFamily="'Inter Tight', sans-serif">
              {r.letter}
            </text>
            <text x={22} y={t + 12} fontSize={11.5} fontWeight={700} fill={C.ink}>
              {r.label.length > 13 ? r.label.slice(0, 12) + "…" : r.label}
            </text>
            <text x={22} y={t + 26} fontSize={10} fill={C.grey}>
              {r.length.toLocaleString()} bp
            </text>
            <line x1={r1(sx(1 + s))} x2={r1(sx(r.length + s))} y1={t + blockH + 1} y2={t + blockH + 1} stroke={C.hair} />
            {items.map((it) => {
              const g = it.item;
              const yy = t + Math.min(it.lane ?? 0, 2) * (laneH + gap);
              const xa = sx(g.start + s);
              const xb = sx(g.end + 1 + s);
              const fill = diff.has(g.name) && i > 0 ? C.org : i === 0 ? C.ink : "var(--ink-4)";
              const name = g.label ?? g.name;
              return (
                <g key={`${g.name}-${g.start}`} onClick={props.onGene ? () => props.onGene!(g.name) : undefined}>
                  <title>{`${name} · ${r.label} ${g.start.toLocaleString()}–${g.end.toLocaleString()}`}</title>
                  <path d={arrow(xa, xb, yy, laneH, g.strand)} fill={fill} />
                  {fits(name, xb - xa, 6) && (
                    <text x={r1((xa + xb) / 2)} y={yy + 9.5} textAnchor="middle" fontSize={9.5} fontWeight={600} fill={C.paper}>
                      {name}
                    </text>
                  )}
                </g>
              );
            })}
          </g>
        );
      })}
    </svg>
  );
}

/** Compact span bar used in the annotation-check comparison. */
export function SpanTrack({ lo, hi, span, fill, text, color }: { lo: number; hi: number; span: [number, number] | null; fill: string; text: string; color?: string }) {
  const left = span ? ((Math.min(span[0], span[1]) - lo) / Math.max(1, hi - lo)) * 100 : 0;
  const width = span ? ((Math.abs(span[1] - span[0]) + 1) / Math.max(1, hi - lo)) * 100 : 0;
  return (
    <div className="trk" style={{ flex: 1 }}>
      {span ? (
        <span style={{ left: `${Math.max(0, left)}%`, width: `${Math.max(2, Math.min(100 - left, width))}%`, background: fill, color: color ?? "#fff" }}>{text}</span>
      ) : (
        <span style={{ left: 0, color: "var(--grey)" }}>{text}</span>
      )}
    </div>
  );
}

export const useStableCallback = <T extends (...args: any[]) => any>(fn: T) => {
  const ref = useRef(fn);
  ref.current = fn;
  return useCallback((...args: Parameters<T>) => ref.current(...args), []) as T;
};

export const useMemoMap = useMemo;
