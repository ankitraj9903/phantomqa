import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, api, streamScan } from "./lib/api";
import type { Health, PersonaState, ProgressEvent, ScanRequest, ScanResult, ScanSummary } from "./lib/types";
import { Header } from "./components/Header";
import { LaunchBar } from "./components/LaunchBar";
import { SwarmMonitor } from "./components/SwarmMonitor";
import { TelemetryStrip } from "./components/TelemetryStrip";
import { FindingsWorkspace } from "./components/FindingsWorkspace";
import { ScreenshotPanel } from "./components/ScreenshotPanel";
import { ExportToolbar } from "./components/ExportToolbar";
import { HistoryDrawer } from "./components/HistoryDrawer";
import { Toasts, type Toast } from "./components/Toasts";

const errMsg = (e: unknown) => (e instanceof ApiError ? e.message : e instanceof Error ? e.message : "Unexpected error");

export default function App() {
  const [health, setHealth] = useState<Health | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);
  const [scan, setScan] = useState<ScanResult | null>(null);
  const [states, setStates] = useState<PersonaState[]>([]);
  const [log, setLog] = useState<string[]>([]);
  const [running, setRunning] = useState(false);
  const [history, setHistory] = useState<ScanSummary[]>([]);
  const [drawer, setDrawer] = useState(false);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [tab, setTab] = useState<"findings" | "evidence">("findings");
  const [repo, setRepo] = useState("");
  const [exporting, setExporting] = useState(false);
  const [toasts, setToasts] = useState<Toast[]>([]);
  const stop = useRef<(() => void) | null>(null);
  const toastId = useRef(0);

  const toast = useCallback((kind: Toast["kind"], text: string, links?: Toast["links"]) => {
    const id = ++toastId.current;
    setToasts((t) => [...t.slice(-3), { id, kind, text, links }]);
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), links?.length ? 12000 : 5000);
  }, []);

  const refreshHistory = useCallback(async () => {
    try { setHistory(await api.listScans()); } catch { /* history is best-effort */ }
  }, []);

  useEffect(() => {
    api.health().then(setHealth).catch((e) => setHealthError(errMsg(e)));
    refreshHistory();
    return () => stop.current?.();
  }, [refreshHistory]);

  const applyEvent = useCallback((ev: ProgressEvent) => {
    if (ev.message) setLog((l) => [...l, ev.message]);
    if (ev.kind === "persona" && ev.persona) {
      setStates((prev) => prev.map((s) => s.persona !== ev.persona ? s : {
        ...s,
        stage: ev.stage ?? s.stage,
        latency_ms: ev.latency_ms ?? s.latency_ms,
        finding_count: ev.finding_count ?? s.finding_count,
        error: ev.stage === "error" ? ev.message : s.error,
      }));
    } else if (ev.kind === "stage" && ev.stage) {
      setStates((prev) => prev.map((s) => s.stage === "done" || s.stage === "error" ? s : { ...s, stage: ev.stage! }));
    }
  }, []);

  const loadScan = useCallback(async (id: string) => {
    try {
      const s = await api.getScan(id);
      setScan(s);
      setStates(s.persona_states);
      setLog(s.notes);
      setSelected(new Set(s.findings.filter((f) => (f.severity === "critical" || f.severity === "high") && !f.exported).map((f) => f.id)));
      setRepo(s.repo ?? "");
      return s;
    } catch (e) {
      toast("err", errMsg(e));
      return null;
    }
  }, [toast]);

  const launch = async (req: ScanRequest) => {
    stop.current?.();
    setScan(null);
    setSelected(new Set());
    setLog([]);
    setStates(req.personas.map((p) => ({ persona: p, stage: "queued", latency_ms: 0, finding_count: 0, error: null })));
    setRunning(true);
    try {
      const { scan_id, demo_mode, demo_reason } = await api.startScan(req);
      if (demo_mode && demo_reason) toast("info", `DEMO MODE: ${demo_reason}`);
      stop.current = streamScan(scan_id, {
        onEvent: applyEvent,
        onEnd: async (reason) => {
          setRunning(false);
          const s = await loadScan(scan_id);
          refreshHistory();
          if (reason === "lost" && s?.status !== "completed") toast("err", "Lost connection to the scan stream.");
          else if (s?.status === "failed") toast("err", s.error ?? "Scan failed.");
          else if (s) toast("ok", `Scan complete: ${s.findings.length} findings.`);
        },
      });
    } catch (e) {
      setRunning(false);
      setStates([]);
      toast("err", errMsg(e));
    }
  };

  const openScan = async (id: string) => {
    stop.current?.();
    setRunning(false);
    setDrawer(false);
    await loadScan(id);
  };

  const removeScan = async (id: string) => {
    try {
      await api.deleteScan(id);
      if (scan?.id === id) { setScan(null); setStates([]); setLog([]); setSelected(new Set()); }
      toast("ok", "Scan deleted.");
      refreshHistory();
    } catch (e) { toast("err", errMsg(e)); }
  };

  const doExport = async () => {
    if (!scan) return;
    const target = (scan.repo ?? repo).trim();
    if (!target && health?.export_method !== "none") return toast("err", "Enter a target repository as owner/repo first.");
    setExporting(true);
    try {
      const r = await api.exportScan(scan.id, [...selected], target || undefined);
      const links = r.items.filter((i) => i.url).map((i) => ({ label: i.title, url: i.url as string }));
      const failed = r.items.filter((i) => i.status === "failed");
      toast(r.created > 0 ? "ok" : "err", r.message, links);
      failed.slice(0, 2).forEach((i) => toast("err", `${i.title}: ${i.error ?? "failed"}`));
      await loadScan(scan.id);
    } catch (e) { toast("err", errMsg(e)); }
    finally { setExporting(false); }
  };

  const download = async (f: "md" | "json") => {
    if (!scan) return;
    try { await api.downloadReport(scan.id, f); toast("ok", `${f === "md" ? "Markdown" : "JSON"} report downloaded.`); }
    catch (e) { toast("err", errMsg(e)); }
  };

  return (
    <div className="min-h-screen">
      <Header health={health} healthError={healthError} historyCount={history.length} onHistory={() => { refreshHistory(); setDrawer(true); }} />
      <main className="mx-auto max-w-7xl space-y-4 px-4 py-5">
        <LaunchBar health={health} busy={running} onLaunch={launch} />
        {(running || states.length > 0) && <SwarmMonitor states={states} running={running} log={log} />}

        {scan && scan.status === "failed" && (
          <p role="alert" className="rounded-lg border border-coral/40 bg-coral/10 p-4 text-sm text-coral">Scan failed: {scan.error ?? "unknown error"}</p>
        )}

        {scan && scan.status === "completed" && (
          <>
            {scan.demo_mode && (
              <p className="rounded-lg border border-amber/30 bg-amber/10 px-4 py-2 font-mono text-xs text-amber">DEMO MODE — {scan.demo_reason ?? "deterministic findings"}. Findings are rule-based, not LLM-generated.</p>
            )}
            <TelemetryStrip scan={scan} />
            <section className="glass animate-rise p-4 sm:p-5">
              <div className="mb-4 flex flex-wrap items-center gap-2">
                <div role="tablist" className="flex gap-2">
                  <button role="tab" aria-selected={tab === "findings"} className={`chip ${tab === "findings" ? "border-lime/50 bg-lime/10 text-lime" : "chip-off"}`} onClick={() => setTab("findings")}>Findings ({scan.findings.length})</button>
                  <button role="tab" aria-selected={tab === "evidence"} className={`chip ${tab === "evidence" ? "border-cyan/50 bg-cyan/10 text-cyan" : "chip-off"}`} onClick={() => setTab("evidence")}>Evidence &amp; screenshots</button>
                </div>
                <span className="ml-auto truncate font-mono text-xs text-slate-500">{scan.target_url}</span>
              </div>
              <div className="mb-4 border-b border-line pb-4">
                <ExportToolbar health={health} selectedCount={selected.size} repo={repo} onRepo={setRepo} scanRepo={scan.repo} busy={exporting} onExport={doExport} onDownload={download} />
              </div>
              {tab === "findings" ? (
                <FindingsWorkspace findings={scan.findings} selected={selected} setSelected={setSelected} onCopyResult={(ok) => toast(ok ? "ok" : "err", ok ? "Suggested fix copied." : "Copy failed.")} />
              ) : (
                <ScreenshotPanel pages={scan.pages} />
              )}
            </section>
          </>
        )}

        {!scan && !running && states.length === 0 && (
          <p className="py-10 text-center text-sm text-slate-500">Paste a URL above and unleash four adversarial personas on it.</p>
        )}
      </main>
      <HistoryDrawer open={drawer} scans={history} activeId={scan?.id ?? null} onClose={() => setDrawer(false)} onOpen={openScan} onDelete={removeScan} />
      <Toasts toasts={toasts} dismiss={(id) => setToasts((t) => t.filter((x) => x.id !== id))} />
    </div>
  );
}
