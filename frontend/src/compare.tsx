// How several references differ (Setup): one lane per reference, lined up on a
// base reference. Click a lane to compare the others with it: the lane moves to
// the top and every number is worked out again from that reference.
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { fmt } from "./api";

type Gene = { name: string; start: number; end: number };
type Card = { letter: string; label: string; strain: string; length: number; genes: Gene[]; feature_type: string; alias: string | null };
type Span = [number, number, string?];
type PairGene = {
  name: string;
  kind: string;
  identity: number | null;
  a: Span | null;
  b: Span | null;
  start_shift_nt: number;
  end_shift_nt: number;
  a_holders?: string[];
  b_holders?: string[];
};
type Pair = { a: string; b: string; identity: number | null; offset: number; redundant?: boolean; genes: PairGene[] };
// One other reference seen from the base: "base" is the base's side.
type Side = { name: string; kind: string; identity: number | null; base: Span | null; other: Span | null; start: number; end: number; holdBase: string[]; holdOther: string[] };
type Seen = { identity: number | null; offset: number; redundant: boolean; genes: Map<string, Side> };
type Diff = { key: string; gene: string; refs: string[]; text: string; short: string; lo: number; hi: number; kind: string };

const reduceMotion = () => typeof window !== "undefined" && window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

function seenFrom(pairs: Pair[], base: string, other: string): Seen | null {
  const p = pairs.find((x) => x.a === base && x.b === other);
  if (p) {
    return {
      identity: p.identity,
      offset: p.offset,
      redundant: !!p.redundant,
      genes: new Map(p.genes.map((g) => [g.name, { name: g.name, kind: g.kind, identity: g.identity, base: g.a, other: g.b, start: g.start_shift_nt, end: g.end_shift_nt, holdBase: g.a_holders ?? [], holdOther: g.b_holders ?? [] }])),
    };
  }
  const q = pairs.find((x) => x.a === other && x.b === base);
  if (!q) return null;
  const flip = (k: string) => (k === "only_a" ? "only_b" : k === "only_b" ? "only_a" : k);
  return {
    identity: q.identity,
    offset: -q.offset,
    redundant: !!q.redundant,
    genes: new Map(q.genes.map((g) => [g.name, { name: g.name, kind: flip(g.kind), identity: g.identity, base: g.b, other: g.a, start: -g.start_shift_nt, end: -g.end_shift_nt, holdBase: g.b_holders ?? [], holdOther: g.a_holders ?? [] }])),
  };
}

const who = (refs: string[]) => (refs.length < 3 ? refs.join(" and ") : `${refs.slice(0, -1).join(", ")} and ${refs[refs.length - 1]}`);

function differences(cards: Card[], seen: Map<string, Seen>, base: string, min: number): Diff[] {
  const groups = new Map<string, Diff & { sides: Side[] }>();
  for (const c of cards) {
    if (c.letter === base) continue;
    const s = seen.get(c.letter);
    if (!s) continue;
    for (const g of s.genes.values()) {
      const moved = g.kind === "boundary" && (Math.abs(g.start) >= min || Math.abs(g.end) >= min);
      if (!moved && g.kind !== "only_a" && g.kind !== "only_b") continue;
      const key = [g.name, g.kind, moved ? g.start : 0, moved ? g.end : 0, g.holdBase.join("+")].join("|");
      const hit = groups.get(key);
      if (hit) {
        hit.refs.push(c.letter);
        hit.sides.push(g);
        continue;
      }
      // where it is, in the base's coordinates
      let lo = 0;
      let hi = 0;
      if (g.kind === "only_b" && g.other) {
        lo = g.other[0] - s.offset;
        hi = g.other[1] - s.offset;
      } else if (g.base) {
        [lo, hi] = [g.base[0], g.base[1]];
        if (moved) {
          const edge = Math.abs(g.start) >= min ? g.base[0] : g.base[1];
          const shift = Math.abs(g.start) >= min ? g.start : -g.end;
          lo = Math.min(edge, edge - shift);
          hi = Math.max(edge, edge - shift);
        }
      }
      groups.set(key, { key, gene: g.name, refs: [c.letter], text: "", short: "", lo, hi, kind: moved ? "boundary" : g.kind, sides: [g] });
    }
  }
  const out: Diff[] = [];
  for (const d of groups.values()) {
    const g = d.sides[0];
    const w = who(d.refs);
    if (d.kind === "boundary") {
      const parts: string[] = [];
      if (Math.abs(g.start) >= min) parts.push(`starts ${fmt(Math.abs(g.start))} nt ${g.start > 0 ? "earlier" : "later"}`);
      if (Math.abs(g.end) >= min) parts.push(`ends ${fmt(Math.abs(g.end))} nt ${g.end > 0 ? "later" : "earlier"}`);
      let text = `${parts.join(" and ")} in ${w}.`;
      if (g.holdBase.length) text += ` In ${base} that stretch is in ${g.holdBase.join(", ")}.`;
      if (g.holdOther.length) text += ` In ${w} it is in ${g.holdOther.join(", ")}.`;
      d.text = text;
      d.short = `${d.gene} ${parts.map((p) => p.replace(/ \d[\d,]* nt/, "")).join(" and ")} in ${w}`;
    } else if (d.kind === "only_a") {
      d.text = `is not in ${w}.`;
      d.short = `${w} ${d.refs.length > 1 ? "have" : "has"} no ${d.gene}`;
    } else {
      d.text = `is only in ${w}.`;
      d.short = `${d.gene} only in ${w}`;
    }
    out.push(d);
  }
  return out.sort((x, y) => x.lo - y.lo);
}

// A number that runs to its new value.
function Num({ value, suffix = "%" }: { value: number | null; suffix?: string }) {
  const [shown, setShown] = useState(value);
  const from = useRef(value);
  useEffect(() => {
    if (value == null || from.current == null || reduceMotion()) {
      setShown(value);
      from.current = value;
      return;
    }
    const a = from.current;
    const t0 = performance.now();
    let raf = 0;
    const tick = (t: number) => {
      const k = Math.min(1, (t - t0) / 450);
      setShown(a + (value - a) * (1 - Math.pow(1 - k, 3)));
      if (k < 1) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => {
      cancelAnimationFrame(raf);
      from.current = value;
    };
  }, [value]);
  return <>{shown == null ? "—" : `${shown.toFixed(1)}${suffix}`}</>;
}

export function ReferenceCompare({ cards, pairs, min, query }: { cards: Card[]; pairs: Pair[]; min: number; query?: { records: number; full: number; partial: number } | null }) {
  const main = cards[0]?.letter;
  const [base, setBase] = useState(main);
  const [pick, setPick] = useState(0);
  useEffect(() => {
    if (!cards.some((c) => c.letter === base)) setBase(main);
  }, [cards, base, main]);
  useEffect(() => setPick(0), [base, cards.length]);

  const order = useMemo(() => [...cards].sort((x, y) => (x.letter === base ? -1 : y.letter === base ? 1 : x.letter.localeCompare(y.letter))), [cards, base]);
  const seen = useMemo(() => new Map(cards.filter((c) => c.letter !== base).map((c) => [c.letter, seenFrom(pairs, base, c.letter)] as const).filter((e): e is [string, Seen] => !!e[1])), [cards, pairs, base]);
  const diffs = useMemo(() => differences(order, seen, base, min), [order, seen, base, min]);
  const offset = (l: string) => (l === base ? 0 : seen.get(l)?.offset ?? 0);
  const lo = Math.min(1, ...cards.map((c) => 1 - offset(c.letter)));
  const hi = Math.max(...cards.map((c) => c.length - offset(c.letter)));
  const X = (v: number) => ((v - lo) / Math.max(1, hi - lo)) * 100;

  // lanes slide to their new place when the base changes
  const rows = useRef(new Map<string, HTMLElement>());
  const tops = useRef(new Map<string, number>());
  useLayoutEffect(() => {
    rows.current.forEach((el, key) => {
      const top = el.offsetTop;
      const prev = tops.current.get(key);
      if (prev != null && prev !== top && !reduceMotion()) {
        el.animate([{ transform: `translateY(${prev - top}px)` }, { transform: "translateY(0)" }], { duration: 450, easing: "cubic-bezier(.2,.7,.2,1)" });
      }
      tops.current.set(key, top);
    });
  }, [base]);

  const baseCard = cards.find((c) => c.letter === base)!;
  const step = hi - lo > 20000 ? 5000 : hi - lo > 8000 ? 2000 : 1000;
  const ticks: number[] = [];
  for (let t = step; t < hi; t += step) ticks.push(t);
  const marks = diffs.map((d) => X((d.lo + d.hi) / 2));
  const smalls = baseCard.genes.filter((g) => X(g.end) - X(g.start) < 4.2);
  const redundant = [...seen.entries()].filter(([, s]) => s.redundant).map(([l]) => l);

  const verdict =
    diffs.length === 0 ? (
      <>Same {baseCard.genes.length} genes in every reference. They differ only in sequence.</>
    ) : (
      <>
        {diffs.length === 1 ? "One difference" : `${diffs.length} differences`} from {base}. <span className="o">{diffs.map((d) => d.short).join("; ")}.</span>
      </>
    );

  const sel = diffs[Math.min(pick, diffs.length - 1)];
  return (
    <section className="sec cmp">
      <div className="sec-head">
        <h2 className="h2">Reference differences</h2>
        <span className="s">
          {cards.length} references · {baseCard.feature_type} genes · named by {cards[0]?.alias ?? "no alias config yet"}
        </span>
      </div>
      <p className="cmp-verdict">{verdict}</p>

      <div className="cmp-map">
        <div className="cmp-axis">
          {ticks.map((t) => (
            <span key={t} className="tick" style={{ left: `${X(t)}%` }}>
              {marks.every((m) => Math.abs(m - X(t)) > 2.5) && <i>{t / 1000} kb</i>}
            </span>
          ))}
          {diffs.map((d, i) => (
            <button key={d.key} className={`mark${i === pick ? " on" : ""}`} style={{ left: `${marks[i]}%` }} onClick={() => setPick(i)} aria-label={`Difference ${i + 1}: ${d.gene}`}>
              {i + 1}
            </button>
          ))}
        </div>
        <div className="cmp-smalls" aria-hidden="true">
          {smalls.map((g, i) => (
            <span key={g.name} className={i % 2 ? "up" : ""} style={{ left: `${X((g.start + g.end) / 2)}%` }}>
              {g.name}
            </span>
          ))}
        </div>
        <ol className="cmp-lanes">
          {order.map((c) => {
            const isBase = c.letter === base;
            const s = seen.get(c.letter);
            const off = offset(c.letter);
            const names = new Set(c.genes.map((g) => g.name));
            const missing = isBase ? [] : baseCard.genes.filter((g) => !names.has(g.name));
            return (
              <li key={c.letter} ref={(el) => (el ? rows.current.set(c.letter, el) : rows.current.delete(c.letter))}>
                <button className={`cmp-row${isBase ? " base" : ""}`} aria-pressed={isBase} onClick={() => setBase(c.letter)} title={isBase ? "The others are compared with this one" : `Compare the others with ${c.letter}`}>
                  <span className="cmp-who">
                    <b>{c.letter}</b>
                    <span className="clip">
                      {c.label}
                      <small>{c.letter === main ? `main · ${c.strain}` : c.strain}</small>
                    </span>
                  </span>
                  <span className="cmp-track">
                    {missing.map((g) => (
                      <span key={`m-${g.name}`} className="g miss" style={{ left: `${X(g.start)}%`, width: `${X(g.end) - X(g.start)}%` }} title={`${g.name}: not in ${c.letter}`} />
                    ))}
                    {c.genes.map((g) => {
                      const info = s?.genes.get(g.name);
                      const moved = !!info && info.kind === "boundary" && (Math.abs(info.start) >= min || Math.abs(info.end) >= min);
                      const extra = info?.kind === "only_b";
                      const w = X(g.end - off) - X(g.start - off);
                      const id = info?.identity != null ? info.identity * 100 : null;
                      const label = isBase ? (w > 4.2 ? g.name : "") : w > 9 && id != null ? `${g.name} · ${id.toFixed(1)}%` : w > 4.2 && id != null ? `${id.toFixed(1)}%` : w > 4.2 ? g.name : "";
                      return (
                        <span
                          key={g.name}
                          className={`g${isBase ? " b" : ""}${moved || extra ? " d" : ""}`}
                          style={{ left: `${X(g.start - off)}%`, width: `${w}%` }}
                          title={`${g.name} · ${fmt(g.start)}–${fmt(g.end)}${id != null && !isBase ? ` · ${id.toFixed(1)}% protein identity with ${base}` : ""}`}
                        >
                          {label}
                        </span>
                      );
                    })}
                  </span>
                  <span className="cmp-pct">{isBase ? <span className="pill f">Base</span> : <Num value={s?.identity != null ? s.identity * 100 : null} />}</span>
                </button>
              </li>
            );
          })}
        </ol>
        <div className="legend">
          <span>
            <i className="sw g-base" /> Base ({base})
          </span>
          <span>
            <i className="sw g-same" /> Same start and end
          </span>
          <span>
            <i className="sw g-moved" /> Starts or ends elsewhere
          </span>
          <span>
            <i className="sw g-miss" /> Missing
          </span>
          <span>
            <b className="mono">%</b> Protein identity with {base}
          </span>
          <span>
            <svg width="11" height="13" viewBox="0 0 11 13" aria-hidden="true">
              <path d="M1 1v10l2.6-2.4L5.6 12l1.8-.9-2-3.4H9z" fill="none" stroke="currentColor" strokeWidth="1.3" strokeLinejoin="round" />
            </svg>{" "}
            Click a row to make it the base
          </span>
          {base !== main && (
            <button className="linkbtn" onClick={() => setBase(main)}>
              Back to {main} (main)
            </button>
          )}
        </div>
      </div>

      <div className="cmp-diffs">
        <div className="cmp-list">
          <span className="lbl">
            {diffs.length === 1 ? "Difference" : "Differences"} · {diffs.length}
          </span>
          {diffs.map((d, i) => (
            <button key={d.key} className={`cmp-item${i === pick ? " on" : ""}`} onClick={() => setPick(i)} aria-pressed={i === pick}>
              <span className="n">{i + 1}</span>
              <span>
                <b>{d.gene}</b> {d.text}
              </span>
            </button>
          ))}
          <span className="s" style={{ padding: "6px 12px" }}>
            {diffs.length ? "Every other gene starts and ends at the same place." : "Every gene starts and ends at the same place."}
            {redundant.length > 0 && ` ${who(redundant)} ${redundant.length > 1 ? "are" : "is"} nearly identical to ${base}.`}
          </span>
        </div>
        {sel && <Zoom diff={sel} order={order} base={base} seen={seen} min={min} />}
      </div>
      {query && (
        <p className="s">
          Query: {fmt(query.records)} records · {fmt(query.full)} near full length · {fmt(query.partial)} partial.
        </p>
      )}
    </section>
  );
}

function Zoom({ diff, order, base, seen, min }: { diff: Diff; order: Card[]; base: string; seen: Map<string, Seen>; min: number }) {
  const span = Math.max(diff.hi - diff.lo, 1);
  const pad = Math.max(90, span * (diff.kind === "boundary" ? 0.8 : 0.12));
  const z0 = Math.max(1, Math.round(diff.lo - pad));
  const z1 = Math.round(diff.hi + pad);
  const W = 760;
  const L = 34;
  const zx = (v: number) => L + ((Math.min(Math.max(v, z0), z1) - z0) / (z1 - z0)) * (W - L - 16);
  const sub = 16;
  const gap = 4;
  const raw = (z1 - z0) / 5;
  const mag = Math.pow(10, Math.floor(Math.log10(raw)));
  const step = [1, 2, 5, 10].map((m) => m * mag).find((s) => s >= raw) ?? raw;
  const ticks: number[] = [];
  for (let t = Math.ceil(z0 / step) * step; t < z1; t += step) ticks.push(t);
  const baseGene = order[0].genes.find((g) => g.name === diff.gene);
  const parts: JSX.Element[] = [];
  let y = 28;
  for (const c of order) {
    const off = c.letter === base ? 0 : seen.get(c.letter)?.offset ?? 0;
    const inside = c.genes.filter((g) => g.end - off > z0 && g.start - off < z1).sort((a, b) => a.start - b.start);
    const slots: number[] = [];
    const slot = new Map<string, number>();
    for (const g of inside) {
      let k = slots.findIndex((end) => g.start - off >= end);
      if (k < 0) k = slots.push(0) - 1;
      slots[k] = g.end - off;
      slot.set(g.name, k);
    }
    const missing = c.letter !== base && !c.genes.some((g) => g.name === diff.gene) && baseGene && diff.kind === "only_a";
    if (missing) slots.push(0);
    parts.push(
      <text key={`l-${c.letter}`} x={0} y={y + 14} className="zl">
        {c.letter}
      </text>,
    );
    const info = seen.get(c.letter)?.genes.get(diff.gene);
    for (const g of inside) {
      const gy = y + (slot.get(g.name) ?? 0) * (sub + gap);
      const a = zx(g.start - off);
      const b = zx(g.end - off);
      const hot = g.name === diff.gene && diff.refs.includes(c.letter);
      const s = g.start - off;
      const e = g.end - off;
      const label = s > z0 && s < z1 ? `${fmt(g.start)} → ${g.name}` : e > z0 && e < z1 ? `${g.name} → ${fmt(g.end)}` : g.name;
      const endOnly = !(s > z0 && s < z1) && e > z0 && e < z1;
      const room = b - a - 12;
      const text = label.length * 6.4 <= room ? label : g.name.length * 6.4 <= room ? g.name : "";
      parts.push(
        <g key={`${c.letter}-${g.name}`}>
          <rect x={a} y={gy} width={Math.max(1, b - a)} height={sub} className={hot ? "zd" : c.letter === base ? "zb" : "zo"} />
          <text x={endOnly ? b - 6 : a + 6} y={gy + 12} textAnchor={endOnly ? "end" : "start"} className={hot ? "zt w" : c.letter === base ? "zt inv" : "zt"}>
            {text}
          </text>
        </g>,
      );
      if (hot && info && baseGene && diff.kind === "boundary") {
        for (const [edge, shift] of [
          [g.start - off, info.start],
          [g.end - off, -info.end],
        ] as const) {
          if (Math.abs(shift) < min) continue;
          const xa = zx(edge);
          const xb = zx(edge + shift);
          parts.push(<path key={`br-${c.letter}-${edge}`} d={`M${Math.min(xa, xb)} ${gy + sub + 2}v4H${Math.max(xa, xb)}v-4`} className="zbr" />);
        }
      }
    }
    if (missing && baseGene) {
      const gy = y + (slots.length - 1) * (sub + gap);
      parts.push(
        <g key={`miss-${c.letter}`}>
          <rect x={zx(baseGene.start)} y={gy + 0.5} width={zx(baseGene.end) - zx(baseGene.start)} height={sub - 1} className="zm" />
          <text x={zx(baseGene.start) + 6} y={gy + 12} className="zt o">
            no {diff.gene}
          </text>
        </g>,
      );
    }
    y += Math.max(1, slots.length) * (sub + gap) + 10;
  }
  const guides = baseGene ? [baseGene.start, baseGene.end].filter((v) => v > z0 && v < z1) : [];
  const facts = order.map((c) => {
    const isBase = c.letter === base;
    const info = seen.get(c.letter)?.genes.get(diff.gene);
    const own = isBase ? c.genes.find((g) => g.name === diff.gene) : null;
    const span = isBase ? (own ? `${fmt(own.start)}–${fmt(own.end)}` : "not annotated") : info?.other ? `${fmt(info.other[0])}–${fmt(info.other[1])}` : "not annotated";
    return { letter: c.letter, isBase, span, hot: diff.refs.includes(c.letter), id: info?.identity };
  });
  const amount = diff.kind === "boundary" ? Math.round(diff.hi - diff.lo) : null;
  return (
    <div className="cmp-zoom">
      <div className="cmp-zoom-head">
        <span className="cmp-gene">{diff.gene}</span>
        <span className="s">
          Zoom · {fmt(z0)}–{fmt(z1)} nt in {base}
        </span>
      </div>
      <svg viewBox={`0 0 ${W} ${y + (amount ? 14 : 0)}`} role="img" aria-label={`${diff.gene} in every reference, nucleotides ${z0} to ${z1}`}>
        <line x1={L} y1={16} x2={W - 16} y2={16} className="za" />
        {ticks.map((t) => (
          <g key={t}>
            <line x1={zx(t)} y1={12} x2={zx(t)} y2={16} className="za" />
            <text x={zx(t)} y={8} textAnchor="middle" className="ztk">
              {fmt(t)}
            </text>
          </g>
        ))}
        {parts}
        {guides.map((v) => (
          <line key={v} x1={zx(v)} y1={22} x2={zx(v)} y2={y - 6} className="zg" />
        ))}
        {amount != null && (
          <text x={(zx(diff.lo) + zx(diff.hi)) / 2} y={y + 8} textAnchor="middle" className="zt o b">
            {fmt(amount)} nt
          </text>
        )}
      </svg>
      <div className="cmp-facts">
        {facts.map((f) => (
          <div key={f.letter} className="row">
            <span className="s">
              {f.letter}
              {f.isBase ? " (base)" : ""}
            </span>
            <span className={`mono${f.hot ? " o" : ""}`}>{f.span}</span>
            <span className="s mono">{f.id != null && !f.isBase ? `${(f.id * 100).toFixed(1)}%` : ""}</span>
          </div>
        ))}
      </div>
    </div>
  );
}
