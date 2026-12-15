// Feedback: a dialog that sends a message, a screenshot of the app and any
// images the user adds to the ViraLift team (web/feedback.py → Apps Script →
// email + Google Sheet). Open it from the top bar, or from anywhere with
// openFeedback({ type, message }).
import { useEffect, useRef, useState } from "react";
import { domToJpeg } from "modern-screenshot";
import { api } from "./api";
import { Check, Dialog, Seg, Spinner, useToast } from "./ui";

type Kind = "bug" | "alias" | "idea";
type Draft = { type?: Kind; message?: string };
const EVENT = "viralift:feedback";
const MAX_IMAGES = 4;
const MAX_SIDE = 1600;

export function openFeedback(draft: Draft = {}) {
  window.dispatchEvent(new CustomEvent(EVENT, { detail: draft }));
}

/** Shrink an image to at most MAX_SIDE px and re-encode it as JPEG. */
function shrink(src: string): Promise<string> {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => {
      const scale = Math.min(1, MAX_SIDE / Math.max(img.width, img.height));
      const canvas = document.createElement("canvas");
      canvas.width = Math.round(img.width * scale);
      canvas.height = Math.round(img.height * scale);
      const ctx = canvas.getContext("2d")!;
      ctx.fillStyle = "#fff";
      ctx.fillRect(0, 0, canvas.width, canvas.height);
      ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
      resolve(canvas.toDataURL("image/jpeg", 0.85));
    };
    img.onerror = () => reject(new Error("Not an image"));
    img.src = src;
  });
}

const readFile = (file: File) =>
  new Promise<string>((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result));
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(file);
  });

/** The app as it looks now: the page under the dialog, at screen size. */
async function capture(): Promise<string | null> {
  const root = document.getElementById("root");
  if (!root) return null;
  try {
    const bg = getComputedStyle(document.body).backgroundColor || "#fff";
    const shot = await domToJpeg(root, {
      quality: 0.85,
      scale: 1,
      backgroundColor: bg,
      width: window.innerWidth,
      height: window.innerHeight,
      style: { transform: `translateY(-${window.scrollY}px)` },
      // The page only: not the dialog or toasts drawn over it.
      filter: (node) => !(node instanceof Element && (node.classList.contains("scrim") || node.classList.contains("toasts"))),
    });
    return await shrink(shot);
  } catch {
    return null;
  }
}

export function FeedbackHost() {
  const [open, setOpen] = useState<Draft | null>(null);
  const [shot, setShot] = useState<string | null | "pending">(null);
  useEffect(() => {
    const onOpen = async (e: Event) => {
      setShot("pending");
      setOpen((e as CustomEvent<Draft>).detail || {});
      setShot(await capture()); // the page under the dialog
    };
    window.addEventListener(EVENT, onOpen);
    return () => window.removeEventListener(EVENT, onOpen);
  }, []);
  if (!open) return null;
  return <FeedbackDialog draft={open} shot={shot} onClose={() => setOpen(null)} />;
}

function FeedbackDialog({ draft, shot, onClose }: { draft: Draft; shot: string | null | "pending"; onClose: () => void }) {
  const toast = useToast();
  const [type, setType] = useState<Kind>(draft.type ?? "bug");
  const [message, setMessage] = useState(draft.message ?? "");
  const [email, setEmail] = useState("");
  const [images, setImages] = useState<string[]>([]);
  // The screenshot arrives a moment after the dialog opens.
  useEffect(() => {
    if (shot && shot !== "pending") setImages((cur) => (cur.includes(shot) ? cur : [shot, ...cur].slice(0, MAX_IMAGES)));
  }, [shot]);
  const [log, setLog] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [pasted, setPasted] = useState(0);
  useEffect(() => {
    if (!pasted) return;
    const t = window.setTimeout(() => setPasted(0), 2000);
    return () => window.clearTimeout(t);
  }, [pasted]);
  const file = useRef<HTMLInputElement>(null);

  useEffect(() => {
    api
      .get<any>("/settings")
      .then((s) => setEmail((e) => e || s.ncbi_email || ""))
      .catch(() => {});
  }, []);

  const addFiles = async (files: FileList | File[]): Promise<number> => {
    const list = Array.from(files).filter((f) => f.type.startsWith("image/"));
    const room = MAX_IMAGES - images.length;
    if (!list.length) return 0;
    if (room <= 0) {
      setError(`Up to ${MAX_IMAGES} images: remove one first.`);
      return 0;
    }
    try {
      const added = await Promise.all(list.slice(0, room).map(async (f) => shrink(await readFile(f))));
      setImages((cur) => [...cur, ...added].slice(0, MAX_IMAGES));
      setError(list.length > room ? `Up to ${MAX_IMAGES} images: ${list.length - room} not added.` : null);
      return added.length;
    } catch {
      setError("That file could not be read as an image.");
      return 0;
    }
  };

  // An image on the clipboard (a screenshot copied with Cmd+Ctrl+Shift+4 or
  // Win+Shift+S, or an image copied from another app) pasted anywhere in the
  // dialog, the message box included, is attached instead of typed.
  useEffect(() => {
    const onPaste = (e: ClipboardEvent) => {
      const data = e.clipboardData;
      if (!data) return;
      // Safari and the desktop app's webview list a pasted image under items
      // rather than files.
      const fromItems = Array.from(data.items ?? [])
        .filter((item) => item.kind === "file" && item.type.startsWith("image/"))
        .map((item) => item.getAsFile())
        .filter((f): f is File => !!f);
      const images = fromItems.length ? fromItems : Array.from(data.files ?? []).filter((f) => f.type.startsWith("image/"));
      if (!images.length) return;
      e.preventDefault(); // no file name typed into the message
      addFiles(images).then((n) => n && setPasted(Date.now()));
    };
    window.addEventListener("paste", onPaste);
    return () => window.removeEventListener("paste", onPaste);
  });

  const send = async () => {
    if (!message.trim()) return setError("Write a message first.");
    setBusy(true);
    setError(null);
    try {
      await api.post("/feedback", { type, message, email, images, include_log: log, page: location.hash || "#/" });
      toast("Thanks · feedback sent");
      onClose();
    } catch (e: any) {
      setError(e?.message || String(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog title="Send feedback" onClose={busy ? () => {} : onClose} width={620}>
      <div
        className="fb"
        onDragOver={(e) => e.preventDefault()}
        onDrop={(e) => {
          e.preventDefault();
          addFiles(e.dataTransfer.files);
        }}
      >
        <h2 className="h2">Send feedback</h2>
        <Seg<Kind>
          fill
          label="Kind of feedback"
          value={type}
          onChange={setType}
          options={[
            { value: "bug", label: "Bug" },
            { value: "alias", label: "Alias request" },
            { value: "idea", label: "Idea" },
          ]}
        />
        <div className="fld">
          <label htmlFor="fb-msg">Message</label>
          <textarea
            id="fb-msg"
            className="ta"
            rows={5}
            autoFocus
            value={message}
            onChange={(e) => setMessage(e.target.value)}
            placeholder={(type === "bug" ? "What happened, and what did you expect?" : type === "alias" ? "Gene names to add or fix, and for which virus" : "What would help?") + " Paste a screenshot here to attach it."}
          />
        </div>
        <div className="fld">
          <label htmlFor="fb-email">Reply to · optional</label>
          <input id="fb-email" className="inp" type="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="you@example.org" />
        </div>
        <div className="fld">
          <label>
            Images · {images.length}/{MAX_IMAGES} <span className={`saved${pasted ? " on" : ""}`}>✓ Image pasted</span>
          </label>
          <div className="fb-images">
            {images.map((src, i) => (
              <figure key={i} className="fb-thumb">
                <img src={src} alt={i === 0 && shot === src ? "Screenshot of ViraLift" : `Image ${i + 1}`} />
                {i === 0 && shot === src && <figcaption>Screenshot</figcaption>}
                <button className="fb-x" aria-label="Remove image" title="Remove" onClick={() => setImages(images.filter((_, j) => j !== i))}>
                  ×
                </button>
              </figure>
            ))}
            {shot === "pending" && (
              <figure className="fb-thumb pending">
                <Spinner />
                <figcaption>Screenshot…</figcaption>
              </figure>
            )}
            {images.length < MAX_IMAGES && (
              <button className="fb-add" onClick={() => file.current?.click()}>
                + Add image
                <span className="s">or paste / drop</span>
              </button>
            )}
          </div>
          <input
            ref={file}
            type="file"
            accept="image/png,image/jpeg,image/webp"
            multiple
            hidden
            onChange={(e) => {
              if (e.target.files) addFiles(e.target.files);
              e.target.value = "";
            }}
          />
        </div>
        <label className="row" style={{ gap: 10, alignItems: "center", fontSize: 13 }}>
          <Check on={log} onChange={setLog} label="Include the app log" /> Include the app log
        </label>
        <p className="s" style={{ margin: 0 }}>
          Sent to the ViraLift team with the app version and OS. Sequences and GenBank files are never sent.
        </p>
        {error && <p className="o-text" style={{ margin: 0, fontSize: 13 }}>{error}</p>}
        <div className="row" style={{ gap: 8 }}>
          <button className="btn a" onClick={send} disabled={busy}>
            {busy ? <Spinner /> : null} Send
          </button>
          <button className="btn" onClick={onClose} disabled={busy}>
            Cancel
          </button>
        </div>
      </div>
    </Dialog>
  );
}
