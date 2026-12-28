import { FileJson, FileText, Github, Loader2 } from "lucide-react";
import type { Health } from "../lib/types";

export function ExportToolbar({ health, selectedCount, repo, onRepo, scanRepo, busy, onExport, onDownload }: {
  health: Health | null; selectedCount: number; repo: string; onRepo: (v: string) => void; scanRepo: string | null; busy: boolean;
  onExport: () => void; onDownload: (f: "md" | "json") => void;
}) {
  const method = health?.export_method ?? "none";
  const label = method === "composio" ? "via Composio" : method === "github" ? "via GitHub API" : "not configured";
  return (
    <div className="flex flex-wrap items-center gap-2" aria-label="Export toolbar">
      {!scanRepo && (
        <input className="input w-44 py-2 font-mono text-xs" placeholder="owner/repo" value={repo} onChange={(e) => onRepo(e.target.value)} aria-label="Target GitHub repository" spellCheck={false} />
      )}
      <button className="btn-lime" onClick={onExport} disabled={busy || selectedCount === 0} title={`GitHub export ${label}`}>
        {busy ? <Loader2 size={16} className="animate-spin" /> : <Github size={16} />}
        Export Selected to GitHub ({selectedCount})
      </button>
      <span className="hidden font-mono text-[11px] text-slate-500 lg:inline">{label}</span>
      <button className="btn-ghost ml-auto" onClick={() => onDownload("md")}><FileText size={16} /> Download Markdown</button>
      <button className="btn-ghost" onClick={() => onDownload("json")}><FileJson size={16} /> Download JSON</button>
    </div>
  );
}
