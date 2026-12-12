// Settings: the NCBI email and API key (Data crawler), the optional LLM alias
// review, updates, and where ViraLift keeps its files.
import { ReactNode, useEffect, useState } from "react";
import { api } from "../api";
import { useAppInfo, useChrome } from "../App";
import { Spinner, Toggle, useAction } from "../ui";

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

export function Settings() {
  const chrome = useChrome();
  useEffect(() => chrome({ guide: "settings" }), [chrome]);
  const [view, setView] = useState<SettingsView | null>(null);
  useEffect(() => {
    api.get<SettingsView>("/settings").then(setView);
  }, []);

  return (
    <main className="wrap">
      <header className="col" style={{ gap: 6 }}>
        <div className="kick">Settings</div>
        <h1 className="h1">App settings</h1>
      </header>
      {view && (
        <div className="settings">
          <NcbiSection view={view} onSaved={setView} />
          <LlmSection view={view} onSaved={setView} />
          <UpdateSection />
          <FilesSection view={view} />
        </div>
      )}
    </main>
  );
}

function Section({ title, note, children }: { title: string; note?: ReactNode; children: ReactNode }) {
  return (
    <section className="sec">
      <div className="sec-head">
        <h2 className="h2">{title}</h2>
        {note && <span className="s">{note}</span>}
      </div>
      {children}
    </section>
  );
}

/** A saved key is never shown: only whether it is set, where from, and its last
 * four characters. Replace opens an empty field; Remove deletes the saved one. */
function SecretField(props: { id: string; label: string; secret: Secret; value: string | undefined; onChange: (v: string | undefined) => void; onRemove: () => void; placeholder?: string }) {
  const { id, label, secret, value, onChange, onRemove } = props;
  const editing = value !== undefined || !secret.set;
  return (
    <div className="fld">
      <label htmlFor={id}>{label}</label>
      {editing ? (
        <div className="row" style={{ gap: 10 }}>
          <input id={id} className="inp" style={{ flex: 1 }} type="password" autoComplete="off" spellCheck={false} value={value ?? ""} placeholder={props.placeholder} onChange={(e) => onChange(e.target.value)} />
          {secret.set && (
            <button className="btn g" onClick={() => onChange(undefined)}>
              Cancel
            </button>
          )}
        </div>
      ) : (
        <div className="secret">
          <span className="mono">•••• {secret.last4}</span>
          <span className="s">{secret.source === "environment" ? "from the environment (.env)" : "saved"}</span>
          <button className="btn g" onClick={() => onChange("")}>
            Replace
          </button>
          {secret.source === "settings" && (
            <button className="btn g quiet-danger" onClick={onRemove}>
              Remove
            </button>
          )}
        </div>
      )}
    </div>
  );
}

function SaveRow({ dirty, busy, onSave }: { dirty: boolean; busy: boolean; onSave: () => void }) {
  return (
    dirty ? (
      <div className="row" style={{ gap: 12 }}>
        <button className="btn p" onClick={onSave} disabled={busy}>
          {busy ? <Spinner /> : null} Save
        </button>
      </div>
    ) : null
  );
}

function NcbiSection({ view, onSaved }: { view: SettingsView; onSaved: (v: SettingsView) => void }) {
  const [email, setEmail] = useState(view.ncbi_email);
  const [key, setKey] = useState<string | undefined>(undefined);
  const { busy, run } = useAction();
  const dirty = email.trim() !== view.ncbi_email || (key !== undefined && key.trim() !== "");
  const save = () =>
    run(
      "save",
      async () => {
        const out = await api.put<SettingsView>("/settings", { ncbi_email: email, ...(key?.trim() ? { ncbi_api_key: key } : {}) });
        onSaved(out);
        setEmail(out.ncbi_email);
        setKey(undefined);
      },
      "NCBI settings saved",
    );
  const remove = () =>
    run("remove", async () => {
      onSaved(await api.put<SettingsView>("/settings", { ncbi_api_key: "" }));
      setKey(undefined);
    }, "API key removed");
  return (
    <Section title="NCBI" note="Used by the Data crawler">
      <div className="settings-fields">
        <div className="fld">
          <label htmlFor="ncbi-email">Email · required by NCBI</label>
          <input id="ncbi-email" className="inp" type="email" value={email} placeholder="you@example.org" onChange={(e) => setEmail(e.target.value)} onKeyDown={(e) => e.key === "Enter" && dirty && save()} />
        </div>
        <SecretField id="ncbi-key" label="API key · optional, allows faster downloads" secret={view.ncbi_api_key} value={key} onChange={setKey} onRemove={remove} />
      </div>
      <p className="s">
        NCBI asks every client for a contact email. An API key raises the limit from 3 to 10 requests a second; create one under{" "}
        <a href="https://account.ncbi.nlm.nih.gov/settings/" target="_blank" rel="noreferrer">
          NCBI account settings
        </a>
        .
      </p>
      <SaveRow dirty={dirty} busy={busy === "save"} onSave={save} />
    </Section>
  );
}

function LlmSection({ view, onSaved }: { view: SettingsView; onSaved: (v: SettingsView) => void }) {
  const [key, setKey] = useState<string | undefined>(undefined);
  const [model, setModel] = useState(view.llm_model);
  const { busy, run } = useAction();
  const dirty = model.trim() !== view.llm_model || (key !== undefined && key.trim() !== "");
  const put = (body: Record<string, unknown>, done: string) =>
    run(
      "save",
      async () => {
        const out = await api.put<SettingsView>("/settings", body);
        onSaved(out);
        setModel(out.llm_model);
        setKey(undefined);
      },
      done,
    );
  const ready = view.llm_enabled && view.openai_api_key.set;
  return (
    <Section title="LLM alias review" note={ready ? "On" : view.llm_enabled ? "On · needs an API key" : "Off"}>
      <Toggle
        on={view.llm_enabled}
        onChange={(v) => put({ llm_enabled: v }, v ? "LLM review turned on" : "LLM review turned off")}
        title="Review uncertain names with an LLM"
        help="Adds a Suggest with LLM button on the Names step. Only the uncertain name rows are sent, never sequences or GenBank records."
      />
      <div className="settings-fields">
        <SecretField id="openai-key" label="OpenAI API key" secret={view.openai_api_key} value={key} onChange={setKey} onRemove={() => put({ openai_api_key: "" }, "API key removed")} placeholder="sk-…" />
        <div className="fld">
          <label htmlFor="llm-model">Model</label>
          <input id="llm-model" className="inp mono" value={model} onChange={(e) => setModel(e.target.value)} />
        </div>
      </div>
      <SaveRow dirty={dirty} busy={busy === "save"} onSave={() => put({ llm_model: model, ...(key?.trim() ? { openai_api_key: key } : {}) }, "LLM settings saved")} />
    </Section>
  );
}

function UpdateSection() {
  const info = useAppInfo();
  const [check, setCheck] = useState<UpdateCheck | null>(null);
  const { busy, run } = useAction();
  const desktop = !!info?.desktop;
  const doCheck = () => run("check", async () => setCheck(await api.get<UpdateCheck>("/update")));
  // The desktop app intercepts this address and runs its own updater: it
  // downloads, verifies the signature, installs and restarts.
  const install = () => {
    window.location.href = "/__desktop/check-update";
  };
  return (
    <Section title="Updates" note={desktop ? "ViraLift also checks each time it starts" : undefined}>
      <p className="p" style={{ margin: 0 }}>
        <b>ViraLift {info?.version ?? ""}</b> <span className="s">· {desktop ? "desktop app" : "web app"}</span>
      </p>
      <div className="row" style={{ gap: 12, flexWrap: "wrap" }}>
        <button className="btn" onClick={doCheck} disabled={busy === "check"}>
          {busy === "check" ? <Spinner /> : null} Check for updates
        </button>
        {check && !check.error && !check.available && <span className="s">You have the newest version.</span>}
        {check?.error && <span className="s">{check.error}</span>}
      </div>
      {check?.available && (
        <div className="update-box">
          <p className="p" style={{ margin: 0 }}>
            <b>ViraLift {check.latest}</b> is out{check.published ? ` (${check.published.slice(0, 10)})` : ""}.
          </p>
          {check.notes && <p className="s" style={{ whiteSpace: "pre-line", margin: 0 }}>{check.notes}</p>}
          {desktop ? (
            <div className="row" style={{ gap: 12 }}>
              <button className="btn a" onClick={install}>
                Install update…
              </button>
              <span className="s">ViraLift restarts when it is done. Your settings and alias configs are kept.</span>
            </div>
          ) : (
            <p className="s" style={{ margin: 0 }}>
              Download the app from the{" "}
              <a href={check.url} target="_blank" rel="noreferrer">
                release page
              </a>
              , or update a source checkout with <span className="mono">git pull</span> and rebuild the UI.
            </p>
          )}
        </div>
      )}
    </Section>
  );
}

function FilesSection({ view }: { view: SettingsView }) {
  const info = useAppInfo();
  return (
    <Section title="Files">
      <dl className="kv">
        {info?.data_dir && (
          <>
            <dt>Data folder</dt>
            <dd className="mono">{info.data_dir}</dd>
          </>
        )}
        <dt>Alias registry</dt>
        <dd className="mono">{info?.registry}</dd>
        <dt>Settings file</dt>
        <dd className="mono">{view.path}</dd>
      </dl>
      <p className="s">Updating or reinstalling ViraLift never touches these. The settings file holds your API keys and is readable only by your user account.</p>
    </Section>
  );
}
