import type { ScanResult } from "../lib/types";
import { fmtMs } from "../lib/meta";

function Cell({ label, value, accent, mono }: { label: string; value: string | number; accent?: string; mono?: boolean }) {
  return (
    <div className="min-w-[110px] flex-1 px-3 py-2">
      <div className="font-mono text-[10px] uppercase tracking-widest text-slate-500">{label}</div>
      <div className={`truncate text-sm font-semibold ${mono ? "font-mono" : ""} ${accent ?? "text-slate-100"}`} title={String(value)}>{value}</div>
    </div>
  );
}

export function TelemetryStrip({ scan }: { scan: ScanResult }) {
  const t = scan.telemetry;
  return (
    <div className="glass flex flex-wrap divide-x divide-line overflow-hidden" aria-label="Telemetry summary">
      <Cell label="Findings" value={t.total_findings} accent="text-lime" />
      <Cell label="Critical / High" value={`${t.critical} / ${t.high}`} accent={t.critical + t.high > 0 ? "text-coral" : undefined} />
      <Cell label="Quality gates" value={`${t.axe_findings ?? 0} axe · ${t.grounding_dropped ?? 0} ungrounded · ${t.critic_dropped ?? 0} critic-dropped`} accent="text-cyan" />
      <Cell label="Model" value={t.model || "—"} mono />
      <Cell label="Token Factory latency" value={scan.demo_mode ? "n/a (demo)" : `${fmtMs(t.nebius_latency_ms)} · ${t.nebius_calls} calls`} accent="text-cyan" />
      <Cell label="Tokens" value={scan.demo_mode ? "—" : (t.prompt_tokens + t.completion_tokens).toLocaleString()} mono />
      <Cell label="Tavily sources" value={scan.demo_mode ? `${t.tavily_sources} (curated)` : `${t.tavily_sources} · ${t.tavily_queries} queries`} />
      <Cell label="Crawl / total" value={`${fmtMs(t.crawl_ms)} / ${fmtMs(t.total_ms)}`} mono />
    </div>
  );
}
