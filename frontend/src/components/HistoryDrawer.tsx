import { Trash2, X } from "lucide-react";
import { hostOf } from "../lib/meta";
import type { ScanSummary } from "../lib/types";

export function HistoryDrawer({ open, scans, activeId, onClose, onOpen, onDelete }: {
  open: boolean; scans: ScanSummary[]; activeId: string | null; onClose: () => void; onOpen: (id: string) => void; onDelete: (id: string) => void;
}) {
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-40" role="dialog" aria-modal="true" aria-label="Scan history">
      <button className="absolute inset-0 bg-black/60" onClick={onClose} aria-label="Close history" />
      <aside className="absolute right-0 top-0 flex h-full w-[min(420px,100vw)] flex-col border-l border-line bg-card">
        <div className="flex items-center justify-between border-b border-line p-4">
          <h2 className="font-mono text-xs uppercase tracking-widest text-slate-400">Scan history ({scans.length})</h2>
          <button onClick={onClose} aria-label="Close" className="text-slate-400 hover:text-white"><X size={18} /></button>
        </div>
        <ul className="flex-1 space-y-2 overflow-y-auto p-3">
          {scans.length === 0 && <li className="p-6 text-center text-sm text-slate-500">No scans yet. Unleash the swarm.</li>}
          {scans.map((s) => (
            <li key={s.id} className={`flex gap-3 rounded-lg border p-2 ${s.id === activeId ? "border-lime/50" : "border-line"}`}>
              <button className="flex min-w-0 flex-1 gap-3 text-left" onClick={() => onOpen(s.id)}>
                <div className="h-14 w-20 shrink-0 overflow-hidden rounded bg-canvas">
                  {s.thumbnail_b64 && <img src={`data:image/png;base64,${s.thumbnail_b64}`} alt="" className="h-full w-full object-cover object-top" />}
                </div>
                <div className="min-w-0">
                  <div className="truncate font-mono text-sm text-slate-100">{hostOf(s.target_url)}</div>
                  <div className="text-[11px] text-slate-500">{new Date(s.created_at).toLocaleString()}</div>
                  <div className="mt-0.5 flex flex-wrap gap-2 font-mono text-[11px]">
                    <span className={s.status === "failed" ? "text-coral" : s.status === "completed" ? "text-lime" : "text-amber"}>{s.status}</span>
                    <span className="text-slate-400">{s.total_findings} findings</span>
                    {s.critical + s.high > 0 && <span className="text-coral">{s.critical + s.high} crit/high</span>}
                    {s.demo_mode && <span className="text-amber">DEMO</span>}
                  </div>
                </div>
              </button>
              <button onClick={() => onDelete(s.id)} aria-label={`Delete scan of ${hostOf(s.target_url)}`} className="self-center rounded p-2 text-slate-500 hover:bg-coral/10 hover:text-coral"><Trash2 size={16} /></button>
            </li>
          ))}
        </ul>
      </aside>
    </div>
  );
}
