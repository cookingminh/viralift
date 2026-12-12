import { createContext, ReactNode, useContext, useEffect, useState } from "react";
import { api } from "./api";
import { Guide } from "./Guide";
import { AliasManager } from "./pages/Aliases";
import { Crawler } from "./pages/Crawler";
import { RunFlow } from "./pages/Run";

// ── tiny hash router ─────────────────────────────────────────────────────

export function useHash(): [string[], (path: string) => void] {
  const read = () => (window.location.hash.replace(/^#\/?/, "") || "run").split("/").map(decodeURIComponent);
  const [parts, setParts] = useState(read);
  useEffect(() => {
    const on = () => {
      setParts(read());
      window.scrollTo({ top: 0 });
    };
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  const go = (path: string) => {
    const next = "#/" + path.replace(/^#?\/?/, "");
    if (window.location.hash !== next) window.location.hash = next;
  };
  return [parts, go];
}

// The top bar's context line and step, set by whichever page is open.
type Chrome = { context: string; step: number; guide: string };
const ChromeCtx = createContext<(c: Partial<Chrome>) => void>(() => {});
export const useChrome = () => useContext(ChromeCtx);

export type AppInfo = { version: string; data_dir: string | null; blast: boolean; llm: boolean; registry: string };
const InfoCtx = createContext<AppInfo | null>(null);
export const useAppInfo = () => useContext(InfoCtx);

export default function App() {
  const [parts, go] = useHash();
  const [chrome, setChrome] = useState<Chrome>({ context: "", step: 1, guide: "setup" });
  const [guide, setGuide] = useState(false);
  const [info, setInfo] = useState<AppInfo | null>(null);
  const mode = parts[0] === "crawler" ? "crawler" : parts[0] === "aliases" ? "alias" : "run";

  useEffect(() => {
    api.get<AppInfo>("/app").then(setInfo).catch(() => setInfo(null));
  }, []);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement;
      if (e.key === "?" && !["INPUT", "TEXTAREA", "SELECT"].includes(t.tagName)) setGuide((g) => !g);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
  useEffect(() => {
    document.title = chrome.context ? `ViraLift · ${chrome.context}` : "ViraLift";
  }, [chrome.context]);

  const update = (c: Partial<Chrome>) => setChrome((old) => ({ ...old, ...c }));

  return (
    <InfoCtx.Provider value={info}>
      <ChromeCtx.Provider value={update}>
        <div className="vl">
          <TopBar mode={mode} step={mode === "run" ? chrome.step : 0} context={mode === "run" ? chrome.context : ""} onGuide={() => setGuide(true)} go={go} />
          {info && !info.blast && (
            <div className="update" role="status">
              <b>BLAST+ is not installed.</b> Records without annotation cannot be lifted, and the position check is off. Install NCBI BLAST+ (tblastn on PATH) and restart ViraLift.
            </div>
          )}
          {mode === "crawler" ? <Crawler go={go} /> : mode === "alias" ? <AliasManager parts={parts} go={go} /> : <RunFlow parts={parts} go={go} />}
          {guide && <Guide page={mode === "run" ? chrome.guide : mode} onClose={() => setGuide(false)} />}
        </div>
      </ChromeCtx.Provider>
    </InfoCtx.Provider>
  );
}

function TopBar({ mode, step, context, onGuide, go }: { mode: string; step: number; context: string; onGuide: () => void; go: (p: string) => void }) {
  const st = (n: number) => (n === step ? "now" : n < step ? "past" : "");
  const tab = (key: string, path: string, label: ReactNode) => (
    <a
      href={`#/${path}`}
      className={`tab${mode === key ? " on" : ""}`}
      onClick={(e) => {
        e.preventDefault();
        go(path);
      }}
    >
      {label}
    </a>
  );
  return (
    <nav className="nav" aria-label="ViraLift">
      <a className="brand" href="#/run" onClick={(e) => (e.preventDefault(), go("run"))}>
        ViraLift
      </a>
      {tab("run", "run", "Run pipeline")}
      {tab("crawler", "crawler", "Data crawler")}
      {tab("alias", "aliases", "Alias manager")}
      <div className="right">
        {context && <span className="s">{context}</span>}
        {mode === "run" && step > 0 && (
          <span className="steps">
            <span className={st(1)}>1 Setup</span>
            <span>—</span>
            <span className={st(2)}>2 Names</span>
            <span>—</span>
            <span className={st(3)}>3 Results</span>
          </span>
        )}
        <button className="qbtn" aria-label="Guide" title="Guide (?)" onClick={onGuide}>
          ?
        </button>
      </div>
    </nav>
  );
}
