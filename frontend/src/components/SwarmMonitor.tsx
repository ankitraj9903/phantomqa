import { AlertTriangle, CheckCircle2, Loader2 } from "lucide-react";
import { PERSONAS, STAGES, fmtMs, stageStyle } from "../lib/meta";
import type { PersonaState } from "../lib/types";

export function SwarmMonitor({ states, running, log }: { states: PersonaState[]; running: boolean; log: string[] }) {
  return (
    <section className="glass animate-rise p-4 sm:p-5" aria-label="Live swarm monitor">
      <div className="mb-3 flex items-center gap-2">
        <h2 className="font-mono text-xs uppercase tracking-widest text-slate-400">Live Swarm Monitor</h2>
        {running && (
          <span className="flex items-center gap-1.5 font-mono text-[11px] text-lime">
            <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-lime" /> streaming
          </span>
        )}
      </div>
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {PERSONAS.map((p) => {
          const st = states.find((s) => s.persona === p.id);
          if (!st) {
            return (
              <div key={p.id} className="rounded-lg border border-dashed border-line p-3 opacity-40">
                <div className="flex items-center gap-2 text-sm"><p.icon size={16} /> {p.name}</div>
                <p className="mt-2 font-mono text-[11px] text-slate-500">not selected</p>
              </div>
            );
          }
          const active = running && st.stage !== "done" && st.stage !== "error" && st.stage !== "queued";
          const idx = STAGES.indexOf(st.stage === "error" ? "queued" : st.stage);
          return (
            <div key={p.id} className={`relative overflow-hidden rounded-lg border bg-canvas/60 p-3 transition ${st.stage === "error" ? "border-coral/50" : active ? "border-lime/40" : "border-line"}`}>
              {active && <span className="absolute inset-x-0 top-0 h-0.5 w-1/3 animate-scan bg-gradient-to-r from-transparent via-lime to-transparent" />}
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2 text-sm font-medium">
                  <p.icon size={16} className={p.color} /> {p.name}
                </div>
                <span className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 font-mono text-[10px] uppercase ${stageStyle[st.stage]}`}>
                  {active && <Loader2 size={10} className="animate-spin" />}
                  {st.stage === "done" && <CheckCircle2 size={10} />}
                  {st.stage === "error" && <AlertTriangle size={10} />}
                  {st.stage}
                </span>
              </div>
              <ol className="mt-3 flex gap-1" aria-label="Stage progress">
                {STAGES.map((s, i) => (
                  <li key={s} title={s} className={`h-1 flex-1 rounded-full ${st.stage === "error" ? "bg-coral/40" : i <= idx ? "bg-lime" : "bg-line"} ${active && i === idx ? "animate-pulse" : ""}`} />
                ))}
              </ol>
              <dl className="mt-3 grid grid-cols-2 gap-2 font-mono text-xs">
                <div><dt className="text-slate-500">latency</dt><dd className="text-slate-200">{st.latency_ms ? fmtMs(st.latency_ms) : "—"}</dd></div>
                <div><dt className="text-slate-500">findings</dt><dd className="text-lime">{st.finding_count}</dd></div>
              </dl>
              {st.error && <p className="mt-2 line-clamp-3 text-[11px] text-coral" title={st.error}>{st.error}</p>}
            </div>
          );
        })}
      </div>
      {log.length > 0 && (
        <ul className="mt-3 max-h-24 space-y-0.5 overflow-y-auto rounded-lg bg-canvas/70 p-2 font-mono text-[11px] text-slate-400" aria-live="polite">
          {log.slice(-6).map((l, i) => (
            <li key={i}>› {l}</li>
          ))}
        </ul>
      )}
    </section>
  );
}
