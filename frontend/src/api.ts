// Thin client for the FastAPI backend (web/api.py).

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

async function handle<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let message = `${res.status} ${res.statusText}`;
    try {
      const body = await res.json();
      message = body.error || body.detail || message;
    } catch {
      /* not JSON */
    }
    throw new ApiError(message, res.status);
  }
  return res.json() as Promise<T>;
}

export const api = {
  get: <T = any>(path: string) => fetch(`/api${path}`).then((r) => handle<T>(r)),
  post: <T = any>(path: string, body?: unknown) =>
    fetch(`/api${path}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body ?? {}),
    }).then((r) => handle<T>(r)),
  put: <T = any>(path: string, body: unknown) =>
    fetch(`/api${path}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }).then((r) => handle<T>(r)),
  del: <T = any>(path: string) => fetch(`/api${path}`, { method: "DELETE" }).then((r) => handle<T>(r)),
  upload: <T = any>(path: string, field: string, files: File[]) => {
    const form = new FormData();
    files.forEach((f) => form.append(field, f, f.name));
    return fetch(`/api${path}`, { method: "POST", body: form }).then((r) => handle<T>(r));
  },
};

export type Job = {
  id: string;
  state: "running" | "done" | "error";
  done: number;
  total: number;
  message: string;
  extra: Record<string, any>;
  error?: string;
  elapsed: number;
  result?: any;
};

/** Poll a background job until it finishes; `onTick` gets every update. */
export async function waitJob(id: string, onTick?: (job: Job) => void, every = 600): Promise<Job> {
  for (;;) {
    const job = await api.get<Job>(`/jobs/${id}`);
    onTick?.(job);
    if (job.state !== "running") return job;
    await new Promise((r) => setTimeout(r, every));
  }
}

/** Trigger a browser download of a GET endpoint. */
export function download(path: string) {
  const a = document.createElement("a");
  a.href = `/api${path}`;
  a.rel = "noopener";
  document.body.appendChild(a);
  a.click();
  a.remove();
}

export const fmt = (n: number | null | undefined, digits = 0) =>
  n === null || n === undefined || Number.isNaN(n)
    ? "—"
    : n.toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits });

export const pct = (n: number | null | undefined, digits = 1) => (n === null || n === undefined ? "—" : `${fmt(n, digits)}%`);

export const bytes = (n: number) =>
  n > 1e6 ? `${(n / 1e6).toFixed(1)} MB` : n > 1e3 ? `${Math.round(n / 1e3)} KB` : `${n} B`;
