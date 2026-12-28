import type { ExportResult, Health, ProgressEvent, ScanRequest, ScanResult, ScanSummary } from "./types";

const BASE: string = (import.meta.env.VITE_API_URL as string | undefined)?.replace(/\/$/, "") ?? "";

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${BASE}${path}`, {
      ...init,
      headers: { Accept: "application/json", ...(init?.body ? { "Content-Type": "application/json" } : {}), ...init?.headers },
    });
  } catch {
    throw new ApiError("Cannot reach the PhantomQA backend. Is it running on port 8000?", 0);
  }
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      if (typeof body?.detail === "string") detail = body.detail;
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(detail, res.status);
  }
  return (await res.json()) as T;
}

export const api = {
  health: () => request<Health>("/api/health"),
  startScan: (body: ScanRequest) =>
    request<{ scan_id: string; demo_mode: boolean; demo_reason: string | null }>("/api/scans", { method: "POST", body: JSON.stringify(body) }),
  listScans: () => request<ScanSummary[]>("/api/scans"),
  getScan: (id: string) => request<ScanResult>(`/api/scans/${encodeURIComponent(id)}`),
  deleteScan: (id: string) => request<{ deleted: string }>(`/api/scans/${encodeURIComponent(id)}`, { method: "DELETE" }),
  exportScan: (id: string, findingIds: string[], repo?: string) =>
    request<ExportResult>(`/api/scans/${encodeURIComponent(id)}/export`, {
      method: "POST",
      body: JSON.stringify({ finding_ids: findingIds, repo: repo || null }),
    }),
  /** Fetches the report and triggers a browser download (works cross-origin, shows errors as toasts). */
  async downloadReport(id: string, format: "md" | "json"): Promise<void> {
    let res: Response;
    try {
      res = await fetch(`${BASE}/api/scans/${encodeURIComponent(id)}/report?format=${format}`);
    } catch {
      throw new ApiError("Cannot reach the PhantomQA backend.", 0);
    }
    if (!res.ok) throw new ApiError(`Report download failed (${res.status})`, res.status);
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `phantomqa-${id}.${format}`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 2000);
  },
};

export interface StreamHandlers {
  onEvent: (ev: ProgressEvent) => void;
  /** Called once when the scan reaches a terminal state (complete/error) or the stream is unrecoverable. */
  onEnd: (reason: "complete" | "error" | "lost") => void;
}

/**
 * SSE client with reconnection safety: de-duplicates by `seq`, resumes with `?after=<lastSeq>`,
 * backs off exponentially and, after a drop, checks the scan status over REST before reconnecting.
 * Returns a disposer.
 */
export function streamScan(scanId: string, h: StreamHandlers): () => void {
  let es: EventSource | null = null;
  let lastSeq = -1;
  let attempts = 0;
  let disposed = false;
  let timer: ReturnType<typeof setTimeout> | undefined;

  const finish = (reason: "complete" | "error" | "lost") => {
    if (disposed) return;
    disposed = true;
    es?.close();
    if (timer) clearTimeout(timer);
    h.onEnd(reason);
  };

  const connect = () => {
    if (disposed) return;
    es = new EventSource(`${BASE}/api/scans/${encodeURIComponent(scanId)}/stream?after=${lastSeq}`);
    es.addEventListener("progress", (msg) => {
      attempts = 0;
      let ev: ProgressEvent;
      try {
        ev = JSON.parse((msg as MessageEvent<string>).data) as ProgressEvent;
      } catch {
        return;
      }
      if (ev.seq <= lastSeq && ev.seq < 10_000) return;
      lastSeq = Math.max(lastSeq, ev.seq < 10_000 ? ev.seq : lastSeq);
      h.onEvent(ev);
      if (ev.kind === "complete") finish("complete");
      else if (ev.kind === "error") finish("error");
    });
    es.onerror = () => {
      if (disposed) return;
      es?.close();
      attempts += 1;
      if (attempts > 6) return finish("lost");
      timer = setTimeout(async () => {
        try {
          const s = await api.getScan(scanId);
          if (s.status === "completed") return finish("complete");
          if (s.status === "failed") return finish("error");
        } catch (e) {
          if (e instanceof ApiError && e.status === 404) return finish("lost");
        }
        connect();
      }, Math.min(1000 * 2 ** (attempts - 1), 8000));
    };
  };
  connect();
  return () => {
    disposed = true;
    es?.close();
    if (timer) clearTimeout(timer);
  };
}
