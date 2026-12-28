import { Check, ChevronRight, Copy, ExternalLink, ShieldCheck } from "lucide-react";
import { useState } from "react";
import { personaMeta, safeHref, sevStyle } from "../lib/meta";
import type { Finding } from "../lib/types";

export async function copyText(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    let ok = false;
    try {
      ok = document.execCommand("copy");
    } catch {
      ok = false;
    }
    ta.remove();
    return ok;
  }
}

export function FindingCard({ f, selected, onSelect, onCopyResult }: { f: Finding; selected: boolean; onSelect: (v: boolean) => void; onCopyResult: (ok: boolean) => void }) {
  const [open, setOpen] = useState(false);
  const [copied, setCopied] = useState(false);
  const p = personaMeta(f.persona);
  const issueHref = f.issue_url ? safeHref(f.issue_url) : undefined;

  const copy = async () => {
    const ok = await copyText(f.suggested_fix);
    onCopyResult(ok);
    if (ok) {
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    }
  };

  return (
    <article className={`rounded-lg border bg-canvas/60 transition ${selected ? "border-lime/50" : "border-line"}`}>
      <div className="flex items-start gap-3 p-3">
        <input type="checkbox" className="mt-1.5 h-4 w-4 accent-[#B8FF2C]" checked={selected} onChange={(e) => onSelect(e.target.checked)} aria-label={`Select finding ${f.title} for export`} />
        <button className="flex min-w-0 flex-1 items-start gap-2 text-left" onClick={() => setOpen(!open)} aria-expanded={open}>
          <ChevronRight size={16} className={`mt-1 shrink-0 text-slate-500 transition ${open ? "rotate-90" : ""}`} />
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <span className={`rounded border px-1.5 py-0.5 font-mono text-[10px] font-bold uppercase ${sevStyle[f.severity]}`}>{f.severity}</span>
              <span className={`flex items-center gap-1 text-xs ${p.color}`}><p.icon size={12} /> {p.name}</span>
              {f.demo && <span className="rounded border border-amber/40 bg-amber/10 px-1.5 py-0.5 font-mono text-[10px] text-amber">DEMO MODE</span>}
              {f.origin === "axe" && <span className="rounded border border-cyan/40 bg-cyan/10 px-1.5 py-0.5 font-mono text-[10px] text-cyan" title="Detected by the axe-core engine in a real browser">AXE-CORE</span>}
              {f.origin === "llm" && f.evidence_score != null && <span className="font-mono text-[10px] text-slate-400" title={f.critic_note || "Share of the claim backed by the page snapshot"}>evidence {Math.round(f.evidence_score * 100)}%</span>}
              {f.verified && <span className="flex items-center gap-1 text-[11px] text-lime"><ShieldCheck size={12} /> verified</span>}
              {f.exported && <span className="rounded border border-lime/40 bg-lime/10 px-1.5 py-0.5 text-[10px] text-lime">exported</span>}
            </div>
            <h3 className="mt-1 text-sm font-semibold text-slate-100">{f.title}</h3>
            {f.affected_element && <code className="mt-1 block truncate font-mono text-xs text-cyan">{f.affected_element}</code>}
          </div>
        </button>
        <span className="hidden shrink-0 font-mono text-[11px] text-slate-500 sm:block" title="Model confidence">{Math.round(f.confidence * 100)}%</span>
      </div>

      {open && (
        <div className="space-y-4 border-t border-line px-4 py-4 text-sm">
          <p className="whitespace-pre-wrap text-slate-300">{f.description}</p>
          {f.also_found_by.length > 0 && (
            <p className="text-xs text-slate-500">Also reported by: {f.also_found_by.map((a) => personaMeta(a).name).join(", ")}</p>
          )}
          <div>
            <h4 className="mb-1 font-mono text-[11px] uppercase tracking-widest text-slate-500">Steps to reproduce</h4>
            {f.repro_steps.length ? (
              <ol className="list-decimal space-y-1 pl-5 text-slate-300">{f.repro_steps.map((s, i) => <li key={i}>{s}</li>)}</ol>
            ) : (
              <p className="text-slate-500">None provided.</p>
            )}
          </div>
          <div>
            <div className="mb-1 flex items-center justify-between">
              <h4 className="font-mono text-[11px] uppercase tracking-widest text-slate-500">Suggested fix</h4>
              <button className="btn-ghost px-2 py-1 text-xs" onClick={copy} disabled={!f.suggested_fix}>
                {copied ? <Check size={12} className="text-lime" /> : <Copy size={12} />} {copied ? "Copied" : "Copy"}
              </button>
            </div>
            <p className="rounded-lg border border-line bg-card p-3 text-slate-200">{f.suggested_fix || "None provided."}</p>
          </div>
          {f.citations.length > 0 && (
            <div>
              <h4 className="mb-1 font-mono text-[11px] uppercase tracking-widest text-slate-500">
                Verified references <span className="normal-case text-slate-600">({f.citations[0].source === "tavily" ? "live via Tavily" : "curated, demo"})</span>
              </h4>
              <ul className="space-y-1.5">
                {f.citations.map((c) => {
                  const href = safeHref(c.url);
                  return (
                    <li key={c.url}>
                      {href ? (
                        <a href={href} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 text-cyan hover:underline">
                          {c.title} <ExternalLink size={12} />
                        </a>
                      ) : (
                        <span>{c.title}</span>
                      )}
                      {c.snippet && <p className="line-clamp-2 text-xs text-slate-500">{c.snippet}</p>}
                    </li>
                  );
                })}
              </ul>
            </div>
          )}
          {issueHref && (
            <a href={issueHref} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 text-lime hover:underline">
              GitHub issue <ExternalLink size={12} />
            </a>
          )}
        </div>
      )}
    </article>
  );
}
