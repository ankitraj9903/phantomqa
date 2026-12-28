import { CheckCircle2, X, XCircle, Info } from "lucide-react";
import { safeHref } from "../lib/meta";

export interface Toast { id: number; kind: "ok" | "err" | "info"; text: string; links?: { label: string; url: string }[] }

export function Toasts({ toasts, dismiss }: { toasts: Toast[]; dismiss: (id: number) => void }) {
  return (
    <div className="pointer-events-none fixed bottom-4 right-4 z-50 flex w-[min(380px,calc(100vw-2rem))] flex-col gap-2" aria-live="polite">
      {toasts.map((t) => (
        <div key={t.id} role="status" className={`pointer-events-auto animate-rise rounded-lg border bg-card p-3 text-sm shadow-xl ${t.kind === "ok" ? "border-lime/40" : t.kind === "err" ? "border-coral/50" : "border-cyan/40"}`}>
          <div className="flex items-start gap-2">
            {t.kind === "ok" ? <CheckCircle2 size={16} className="mt-0.5 shrink-0 text-lime" /> : t.kind === "err" ? <XCircle size={16} className="mt-0.5 shrink-0 text-coral" /> : <Info size={16} className="mt-0.5 shrink-0 text-cyan" />}
            <p className="min-w-0 flex-1 break-words text-slate-200">{t.text}</p>
            <button onClick={() => dismiss(t.id)} aria-label="Dismiss" className="text-slate-500 hover:text-white"><X size={14} /></button>
          </div>
          {t.links && t.links.length > 0 && (
            <ul className="mt-2 max-h-28 space-y-1 overflow-y-auto pl-6 font-mono text-xs">
              {t.links.map((l) => {
                const href = safeHref(l.url);
                return <li key={l.url} className="truncate">{href ? <a href={href} target="_blank" rel="noopener noreferrer" className="text-cyan hover:underline">{l.label}</a> : l.label}</li>;
              })}
            </ul>
          )}
        </div>
      ))}
    </div>
  );
}
