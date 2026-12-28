import { Ghost, History } from "lucide-react";
import type { Health } from "../lib/types";

function Pill({ label, state }: { label: string; state: "live" | "demo" | "off" }) {
  const style =
    state === "live"
      ? "border-lime/40 bg-lime/10 text-lime"
      : state === "demo"
        ? "border-amber/40 bg-amber/10 text-amber"
        : "border-line text-slate-500";
  const dot = state === "live" ? "bg-lime" : state === "demo" ? "bg-amber" : "bg-slate-600";
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 font-mono text-[11px] ${style}`} title={`${label}: ${state}`}>
      <span className={`h-1.5 w-1.5 rounded-full ${dot}`} />
      {label}
    </span>
  );
}

export function Header({ health, healthError, onHistory, historyCount }: { health: Health | null; healthError: string | null; onHistory: () => void; historyCount: number }) {
  return (
    <header className="sticky top-0 z-30 border-b border-line bg-canvas/85 backdrop-blur">
      <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-3 px-4 py-3">
        <div className="flex items-center gap-2.5">
          <div className="grid h-9 w-9 place-items-center rounded-lg bg-lime text-canvas">
            <Ghost size={20} strokeWidth={2.5} />
          </div>
          <div>
            <h1 className="text-lg font-bold leading-none tracking-tight">
              Phantom<span className="text-lime">QA</span>
            </h1>
            <p className="mt-0.5 font-mono text-[10px] uppercase tracking-widest text-slate-500">adversarial qa swarm</p>
          </div>
        </div>
        <div className="ml-auto flex flex-wrap items-center gap-2" aria-label="Integration status">
          {health ? (
            <>
              <Pill label="Nebius Token Factory" state={health.integrations.nebius} />
              <Pill label="Tavily" state={health.integrations.tavily} />
              <Pill label="Composio" state={health.integrations.composio === "live" ? "live" : health.integrations.github === "live" ? "off" : "off"} />
              {health.integrations.github === "live" && <Pill label="GitHub API" state="live" />}
              {health.demo_forced && <Pill label="Demo Mode" state="demo" />}
            </>
          ) : (
            <span className="rounded-full border border-coral/40 bg-coral/10 px-2.5 py-1 font-mono text-[11px] text-coral">
              {healthError ?? "connecting…"}
            </span>
          )}
          <button className="btn-ghost" onClick={onHistory}>
            <History size={16} /> History
            {historyCount > 0 && <span className="rounded bg-line px-1.5 font-mono text-xs">{historyCount}</span>}
          </button>
        </div>
      </div>
    </header>
  );
}
