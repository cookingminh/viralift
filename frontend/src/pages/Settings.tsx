// Settings: NCBI (Sequence crawler), the optional LLM alias review, updates and
// where ViraLift keeps its files. Text fields save when they lose focus; an
// API key is saved with the button next to it.
import { ReactNode, useEffect, useRef, useState } from "react";
import { api } from "../api";
import { useAppInfo, useChrome } from "../App";
import { Spinner, Toggle, useAction, useToast } from "../ui";

type Secret = { set: boolean; source: "settings" | "environment" | null; last4: string };
type SettingsView = {
  path: string;
  ncbi_email: string;
  ncbi_api_key: Secret;
  llm_enabled: boolean;
  openai_api_key: Secret;
  llm_model: string;
};
type UpdateCheck = { current: string; latest: string | null; available: boolean; url: string; notes?: string; published?: string; error?: string };
type TestResult = { ok: boolean; message: string };

const MODELS = ["gpt-5.4-mini", "gpt-5.4"];
const EMAIL = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

export function Settings() {
  const chrome = useChrome();
  const info = useAppInfo();
  useEffect(() => chrome({ guide: "settings" }), [chrome]);
  const [view, setView] = useState<SettingsView | null>(null);
  useEffect(() => {
    api.get<SettingsView>("/settings").then(setView);
  }, []);
  const save = async (body: Record<string, unknown>) => {
    const out = await api.put<SettingsView>("/settings", body);
    setView(out);
    return out;
  };

  return (
    <main className="wrap">
      <header className="col" style={{ gap: 6 }}>
        <div className="kick">ViraLift {info?.version ?? ""}</div>
        <h1 className="h1">Settings</h1>
      </header>
      {view && (
        <div className="settings">
          <Ncbi view={view} save={save} />
          <Llm view={view} save={save} />
          <Updates />
          <Files view={view} />
        </div>
      )}
    </main>
  );
}

function Row({ title, desc, aside, children }: { title: string; desc?: ReactNode; aside?: ReactNode; children: ReactNode }) {
  return (
    <section className="set-row">
      <div className="set-label">
        <div className="set-title">
          <h2 className="h2">{title}</h2>
          {aside}
        </div>
        {desc && <p className="s">{desc}</p>}
      </div>
      <div className="set-body">{children}</div>
    </section>
  );
}

/** "✓ Saved" for a moment after a field saves. */
function useSaved(): [boolean, () => void] {
  const [on, setOn] = useState(false);
  const timer = useRef<number>();
  return [
    on,
    () => {
      setOn(true);
      window.clearTimeout(timer.current);
      timer.current = window.setTimeout(() => setOn(false), 1800);
    },
  ];
}

function Saved({ on }: { on: boolean }) {
  return <span className={`saved${on ? " on" : ""}`}>✓ Saved</span>;
}

/** A text field that saves when it loses focus or on Enter. */
function AutoField(props: { id: string; label: string; value: string; placeholder?: string; type?: string; mono?: boolean; validate?: (v: string) => string | null; onSave: (v: string) => Promise<unknown> }) {
  const [value, setValue] = useState(props.value);
  const [error, setError] = useState<string | null>(null);
  const [saved, flash] = useSaved();
  useEffect(() => setValue(props.value), [props.value]);
  const commit = async () => {
    const v = value.trim();
    if (v === props.value) return setError(null);
    const problem = props.validate?.(v) ?? null;
    setError(problem);
    if (problem) return;
    try {
      await props.onSave(v);
      flash();
    } catch (e: any) {
      setError(e?.message || String(e));
    }
  };
  return (
    <div className="fld">
      <label htmlFor={props.id}>
        {props.label} <Saved on={saved} />
      </label>
      <input
        id={props.id}
        className={`inp${props.mono ? " mono" : ""}${error ? " bad" : ""}`}
        type={props.type ?? "text"}
        value={value}
        placeholder={props.placeholder}
        onChange={(e) => setValue(e.target.value)}
        onBlur={commit}
        onKeyDown={(e) => e.key === "Enter" && (e.currentTarget as HTMLInputElement).blur()}
      />
      {error && <span className="o-text" style={{ fontSize: 12.5 }}>{error}</span>}
    </div>
  );
}

/** An API key. A saved one shows as a locked field with its last four
 * characters; Replace opens an empty field with Save next to it. Test checks
 * the typed key, or the saved one. */
function KeyField(props: { id: string; label: string; secret: Secret; placeholder?: string; service: "ncbi" | "openai"; model?: string; onSave: (key: string) => Promise<unknown>; onRemove: () => Promise<unknown> }) {
  const { secret } = props;
  const [editing, setEditing] = useState(!secret.set);
  const [value, setValue] = useState("");
  const [test, setTest] = useState<TestResult | null>(null);
  const [saved, flash] = useSaved();
  const { busy, run } = useAction();
  useEffect(() => {
    if (!secret.set) setEditing(true);
  }, [secret.set]);
  const save = () =>
    run("save", async () => {
      await props.onSave(value.trim());
      setValue("");
      setEditing(false);
      flash();
    });
  const doTest = () =>
    run("test", async () => {
      setTest(null);
      setTest(await api.post<TestResult>("/settings/test", { service: props.service, key: editing ? value.trim() : "", model: props.model }));
    });
  const canTest = editing ? !!value.trim() : secret.set;
  return (
    <div className="fld">
      <label htmlFor={props.id}>
        {props.label} <Saved on={saved} />
      </label>
      <div className="key-row">
        {editing ? (
          <input
            id={props.id}
            className="inp mono"
            type="password"
            autoComplete="off"
            spellCheck={false}
            value={value}
            placeholder={props.placeholder}
            onChange={(e) => (setValue(e.target.value), setTest(null))}
            onKeyDown={(e) => e.key === "Enter" && value.trim() && save()}
          />
        ) : (
          <div className="inp mono locked" id={props.id} aria-label={`${props.label}, saved, ends in ${secret.last4}`}>
            ••••••••{secret.last4}
            {secret.source === "environment" && <span className="s"> · from .env</span>}
          </div>
        )}
        {editing && value.trim() && (
          <button className="btn p" disabled={busy === "save"} onClick={save}>
            {busy === "save" ? <Spinner /> : null} Save
          </button>
        )}
        {canTest && (
          <button className="btn" disabled={busy === "test"} onClick={doTest}>
            {busy === "test" ? <Spinner /> : null} Test
          </button>
        )}
        {!editing && (
          <button className="btn g" onClick={() => (setEditing(true), setTest(null))}>
            Replace
          </button>
        )}
        {editing && secret.set && (
          <button className="btn g" onClick={() => (setEditing(false), setValue(""), setTest(null))}>
            Cancel
          </button>
        )}
        {!editing && secret.source === "settings" && (
          <button className="btn g quiet-danger" onClick={() => run("remove", props.onRemove)}>
            Remove
          </button>
        )}
      </div>
      {test && <span className={test.ok ? "ok-text" : "o-text"} style={{ fontSize: 12.5 }}>{(test.ok ? "✓ " : "✗ ") + test.message}</span>}
    </div>
  );
}

function Ncbi({ view, save }: { view: SettingsView; save: (b: Record<string, unknown>) => Promise<SettingsView> }) {
  return (
    <Row
      title="NCBI"
      desc={
        <>
          Used by the Sequence crawler. An API key allows faster downloads:{" "}
          <a href="https://account.ncbi.nlm.nih.gov/settings/" target="_blank" rel="noreferrer">
            create one
          </a>
          .
        </>
      }
    >
      <AutoField
        id="ncbi-email"
        label="Email"
        type="email"
        value={view.ncbi_email}
        placeholder="you@example.org"
        validate={(v) => (v && !EMAIL.test(v) ? "Not a valid email address." : null)}
        onSave={(v) => save({ ncbi_email: v })}
      />
      <KeyField id="ncbi-key" label="API key · optional" service="ncbi" secret={view.ncbi_api_key} onSave={(k) => save({ ncbi_api_key: k })} onRemove={() => save({ ncbi_api_key: "" })} />
    </Row>
  );
}

function Llm({ view, save }: { view: SettingsView; save: (b: Record<string, unknown>) => Promise<SettingsView> }) {
  const toast = useToast();
  const state = !view.llm_enabled ? "off" : view.openai_api_key.set ? "on" : "key";
  const custom = !MODELS.includes(view.llm_model);
  const [customModel, setCustomModel] = useState(custom);
  return (
    <Row
      title="LLM alias review"
      aside={<span className={`tag ${state}`}>{state === "on" ? "On" : state === "off" ? "Off" : "Needs API key"}</span>}
      desc="Adds Suggest with LLM to the Names step. Only uncertain names are sent, never sequences."
    >
      <Toggle on={view.llm_enabled} onChange={(v) => save({ llm_enabled: v }).catch((e) => toast(e.message, "e"))} title="Enable LLM review" />
      <div className={`set-dim${view.llm_enabled ? "" : " off"}`}>
        <KeyField id="openai-key" label="OpenAI API key" service="openai" model={view.llm_model} placeholder="sk-…" secret={view.openai_api_key} onSave={(k) => save({ openai_api_key: k })} onRemove={() => save({ openai_api_key: "" })} />
        <div className="fld">
          <label htmlFor="llm-model">Model</label>
          <select
            id="llm-model"
            className="inp"
            value={customModel ? "__custom__" : view.llm_model}
            onChange={(e) => {
              if (e.target.value === "__custom__") return setCustomModel(true);
              setCustomModel(false);
              save({ llm_model: e.target.value }).catch((err) => toast(err.message, "e"));
            }}
          >
            {MODELS.map((m) => (
              <option key={m} value={m}>
                {m}
              </option>
            ))}
            <option value="__custom__">Custom…</option>
          </select>
        </div>
        {customModel && <AutoField id="llm-model-custom" label="Custom model" mono value={custom ? view.llm_model : ""} placeholder="model name" onSave={(v) => save({ llm_model: v })} />}
      </div>
    </Row>
  );
}

function Updates() {
  const info = useAppInfo();
  const [check, setCheck] = useState<(UpdateCheck & { at: Date }) | null>(null);
  const { busy, run } = useAction();
  const desktop = !!info?.desktop;
  const doCheck = () =>
    run("check", async () => {
      setCheck(null);
      setCheck({ ...(await api.get<UpdateCheck>("/update")), at: new Date() });
    });
  const time = check?.at.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  return (
    <Row title="Updates" desc={desktop ? "Also checked at launch." : undefined}>
      <div className="row" style={{ gap: 14, alignItems: "center" }}>
        <button className="btn" onClick={doCheck} disabled={busy === "check"}>
          {busy === "check" ? <Spinner /> : null} Check for updates
        </button>
        {check && !check.error && !check.available && (
          <span className="p">
            <span className="ok-text">✓ ViraLift is up to date</span> <span className="s">· checked {time}</span>
          </span>
        )}
        {check?.error && <span className="o-text" style={{ fontSize: 13 }}>{check.error}</span>}
      </div>
      {check?.available && (
        <div className="update-box">
          <p className="p" style={{ margin: 0 }}>
            <b>ViraLift {check.latest}</b> is available{check.published ? ` · ${check.published.slice(0, 10)}` : ""}.{" "}
            <a href={check.url} target="_blank" rel="noreferrer">
              Release notes
            </a>
          </p>
          {desktop ? (
            <div className="row" style={{ gap: 12, alignItems: "center" }}>
              <button className="btn a" onClick={() => (window.location.href = "/__desktop/check-update")}>
                Install update
              </button>
              <span className="s">ViraLift restarts after installing.</span>
            </div>
          ) : (
            <p className="s" style={{ margin: 0 }}>
              Update with <span className="mono">git pull</span>, then rebuild the UI.
            </p>
          )}
        </div>
      )}
    </Row>
  );
}

function Files({ view }: { view: SettingsView }) {
  const info = useAppInfo();
  const toast = useToast();
  const copy = (text: string) =>
    navigator.clipboard
      .writeText(text)
      .then(() => toast("Path copied"))
      .catch(() => toast("Could not copy the path", "e"));
  const rows: [string, string | null | undefined][] = [
    ["Data folder", info?.data_dir],
    ["Alias registry", info?.registry],
    ["Settings file", view.path],
  ];
  return (
    <Row title="Files" desc="Kept across updates. API keys are readable only by your user account.">
      <div className="paths">
        {rows
          .filter(([, p]) => p)
          .map(([label, p]) => (
            <div key={label} className="path-row">
              <span className="lbl">{label}</span>
              <span className="mono">{p}</span>
              <span className="path-actions">
                {label === "Data folder" && info?.desktop && (
                  <button className="btn g" onClick={() => (window.location.href = "/__desktop/open-data-folder")}>
                    Open
                  </button>
                )}
                <button className="btn g" onClick={() => copy(p!)}>
                  Copy
                </button>
              </span>
            </div>
          ))}
      </div>
    </Row>
  );
}
