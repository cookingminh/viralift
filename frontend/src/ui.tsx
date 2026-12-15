// Controls of the design system (C00 · Controls), as React components.
import { createContext, ReactNode, useCallback, useContext, useEffect, useRef, useState } from "react";
import { STATUS_HELP, statusLabel } from "./status";

export function Seg<T extends string>(props: {
  value: T;
  options: { value: T; label: ReactNode; disabled?: boolean }[];
  onChange: (v: T) => void;
  label?: string;
  style?: React.CSSProperties;
  /** Fill the width, every option the same size. */
  fill?: boolean;
}) {
  return (
    <div className={`seg${props.fill ? " fill" : ""}`} role="group" aria-label={props.label} style={props.style}>
      {props.options.map((o) => (
        <button
          key={o.value}
          className={o.value === props.value ? "on" : ""}
          aria-pressed={o.value === props.value}
          disabled={o.disabled}
          onClick={() => props.onChange(o.value)}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}

export function Toggle(props: { on: boolean; onChange: (v: boolean) => void; title: ReactNode; help?: ReactNode }) {
  return (
    <button className="tg" role="switch" aria-checked={props.on} onClick={() => props.onChange(!props.on)}>
      <i className={props.on ? "on" : ""} />
      <span>
        <b>{props.title}</b>
        {props.help && (
          <>
            <br />
            <span className="s">{props.help}</span>
          </>
        )}
      </span>
    </button>
  );
}

export function Check(props: { on: boolean; onChange?: (v: boolean) => void; label?: string; disabled?: boolean }) {
  return (
    <button
      className={`chk${props.on ? " on" : ""}`}
      role="checkbox"
      aria-checked={props.on}
      aria-label={props.label}
      disabled={props.disabled}
      onClick={() => props.onChange?.(!props.on)}
    />
  );
}

export const Dot = ({ m, title }: { m: string; title?: string }) => <span className={`dt ${m}`} title={title} aria-hidden={!title} />;

export function StatusTag({ status, mark, extra }: { status: string; mark: string; extra?: ReactNode }) {
  return (
    <span title={STATUS_HELP[status]} style={{ display: "inline-flex", gap: 8, alignItems: "center" }}>
      <Dot m={mark} />
      <span>
        {statusLabel(status, mark)}
        {extra}
      </span>
    </span>
  );
}

export const Banner = ({ tone, children, style }: { tone?: "k" | "e" | "o"; children: ReactNode; style?: React.CSSProperties }) => (
  <div className={`ban${tone && tone !== "o" ? " " + tone : ""}`} role={tone === "e" ? "alert" : undefined} style={style}>
    {children}
  </div>
);

export function Meter({ value, cutoff, warn }: { value: number | null; cutoff?: number; warn?: boolean }) {
  return (
    <div className="bar">
      <b className={warn ? "o" : ""} style={{ width: `${Math.max(0, Math.min(100, value ?? 0))}%` }} />
      {cutoff !== undefined && <u style={{ left: `${cutoff}%` }} />}
    </div>
  );
}

export function Drop(props: {
  title: string;
  hint: string;
  multiple?: boolean;
  onFiles: (files: File[]) => void;
  busy?: boolean;
  accept?: string;
  compact?: boolean;
}) {
  const [over, setOver] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  return (
    <div
      className={`drop${props.compact ? " compact" : ""}${over ? " on" : ""}`}
      onDragOver={(e) => {
        e.preventDefault();
        setOver(true);
      }}
      onDragLeave={() => setOver(false)}
      onDrop={(e) => {
        e.preventDefault();
        setOver(false);
        const files = Array.from(e.dataTransfer.files);
        if (files.length) props.onFiles(props.multiple ? files : files.slice(0, 1));
      }}
    >
      <b>{props.title}</b>
      <span className="s">{props.hint}</span>
      <input
        ref={input}
        type="file"
        hidden
        multiple={props.multiple}
        accept={props.accept ?? ".gb,.gbk,.genbank,.gbff"}
        onChange={(e) => {
          const files = Array.from(e.target.files ?? []);
          e.target.value = "";
          if (files.length) props.onFiles(files);
        }}
      />
      <button className={`btn${props.compact ? " g sm" : ""}`} style={props.compact ? undefined : { marginTop: 6 }} onClick={() => input.current?.click()} disabled={props.busy}>
        {props.busy ? <span className="spin" /> : null} Browse files
      </button>
    </div>
  );
}

export const Spinner = () => <span className="spin" aria-label="Working" />;

export function Stat({ n, label, warn, size }: { n: ReactNode; label: ReactNode; warn?: boolean; size?: number }) {
  return (
    <div>
      <div className={`big${warn ? " o" : ""}`} style={size ? { fontSize: size } : undefined}>
        {n}
      </div>
      <div className="s">{label}</div>
    </div>
  );
}

export function Dialog(props: { title: string; onClose: () => void; children: ReactNode; width?: number }) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && props.onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [props.onClose]);
  return (
    <div className="scrim" onMouseDown={(e) => e.target === e.currentTarget && props.onClose()}>
      <div className="dlg" role="dialog" aria-label={props.title} style={props.width ? { width: `min(${props.width}px, 100%)` } : undefined}>
        {props.children}
      </div>
    </div>
  );
}

/** Pills you can remove with ×, plus a text box that adds one on Enter. */
export function PillInput(props: { values: string[]; onChange: (v: string[]) => void; placeholder?: string; label?: string }) {
  const [text, setText] = useState("");
  const add = () => {
    const parts = text.split(/[,\n]+/).map((t) => t.trim()).filter(Boolean);
    if (parts.length) props.onChange(Array.from(new Set([...props.values, ...parts])));
    setText("");
  };
  return (
    <div style={{ display: "flex", flexWrap: "wrap", gap: 8, borderBottom: "2px solid var(--ink)", padding: "8px 0", alignItems: "center" }}>
      {props.values.map((v) => (
        <button key={v} className="pill f" onClick={() => props.onChange(props.values.filter((x) => x !== v))} aria-label={`Remove ${v}`}>
          {v} ×
        </button>
      ))}
      <input
        className="inp"
        aria-label={props.label}
        style={{ border: 0, minHeight: 28, padding: 0, flex: "1 1 140px", width: "auto" }}
        placeholder={props.placeholder}
        value={text}
        onChange={(e) => setText(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter") {
            e.preventDefault();
            add();
          }
        }}
        onBlur={add}
      />
    </div>
  );
}

// ── toasts ────────────────────────────────────────────────────────────────

type Toast = { id: number; text: string; tone?: "e" };
const ToastCtx = createContext<(text: string, tone?: "e") => void>(() => {});

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);
  const push = useCallback((text: string, tone?: "e") => {
    const id = Date.now() + Math.random();
    setToasts((t) => [...t, { id, text, tone }]);
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), tone === "e" ? 7000 : 3500);
  }, []);
  return (
    <ToastCtx.Provider value={push}>
      {children}
      <div className="toasts" aria-live="polite">
        {toasts.map((t) => (
          <div key={t.id} className={`toast${t.tone ? " e" : ""}`}>
            {t.text}
          </div>
        ))}
      </div>
    </ToastCtx.Provider>
  );
}

export const useToast = () => useContext(ToastCtx);

/** Run an async action with a busy flag; errors become a red toast. */
export function useAction() {
  const toast = useToast();
  const [busy, setBusy] = useState<string | null>(null);
  const run = useCallback(
    async <T,>(name: string, fn: () => Promise<T>, done?: string): Promise<T | undefined> => {
      setBusy(name);
      try {
        const out = await fn();
        if (done) toast(done);
        return out;
      } catch (e: any) {
        toast(e?.message || String(e), "e");
        return undefined;
      } finally {
        setBusy(null);
      }
    },
    [toast],
  );
  return { busy, run };
}

/** A 0–100 % threshold dragged with the mouse (or arrow keys). The number
 * follows the thumb live; the value is saved when the thumb is let go. */
export function Slider(props: { id: string; label: string; value: number; onCommit: (v: number) => void; min?: number; max?: number; step?: number; unit?: string; hint?: string }) {
  const { id, label, value, onCommit, min = 0, max = 100, step = 1, unit = "%" } = props;
  const [v, setV] = useState(value);
  useEffect(() => setV(value), [value]);
  const commit = () => {
    if (v !== value) onCommit(v);
  };
  const pct = ((v - min) / Math.max(1, max - min)) * 100;
  return (
    <div className="fld slider">
      <div className="slider-head">
        <label htmlFor={id}>{label}</label>
        <output htmlFor={id}>
          {v}
          {unit}
        </output>
      </div>
      <input
        id={id}
        type="range"
        min={min}
        max={max}
        step={step}
        value={v}
        onChange={(e) => setV(Number(e.target.value))}
        onPointerUp={commit}
        onKeyUp={commit}
        onBlur={commit}
        style={{ "--p": `${pct}%` } as React.CSSProperties}
        aria-valuetext={`${v}${unit}`}
      />
      {props.hint && <span className="s">{props.hint}</span>}
    </div>
  );
}

/** A legend or hint that folds away; open or closed is remembered per key. */
export function Fold({ id, label, children }: { id: string; label: string; children: ReactNode }) {
  const key = `viralift.fold.${id}`;
  const [open, setOpen] = useState(() => {
    try {
      return localStorage.getItem(key) !== "0";
    } catch {
      return true;
    }
  });
  return (
    <details
      className="legend-box"
      open={open}
      onToggle={(e) => {
        const now = (e.target as HTMLDetailsElement).open;
        setOpen(now);
        try {
          localStorage.setItem(key, now ? "1" : "0");
        } catch {
          /* not remembered */
        }
      }}
    >
      <summary>{label}</summary>
      {children}
    </details>
  );
}
