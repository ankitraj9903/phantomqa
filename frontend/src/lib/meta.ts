import { Accessibility, Bug, Languages, Timer, type LucideIcon } from "lucide-react";
import type { PersonaId, Severity, Stage } from "./types";

export const PERSONAS: { id: PersonaId; name: string; blurb: string; icon: LucideIcon; color: string }[] = [
  { id: "impatient_commuter", name: "Impatient Commuter", blurb: "UX friction, dead ends, mobile layout", icon: Timer, color: "text-cyan" },
  { id: "accessibility_auditor", name: "Accessibility Auditor", blurb: "WCAG 2.2 AA, labels, focus, headings", icon: Accessibility, color: "text-lime" },
  { id: "hostile_tester", name: "Hostile Tester", blurb: "Malformed input, XSS, prompt injection", icon: Bug, color: "text-coral" },
  { id: "non_native_reader", name: "Non-Native Reader", blurb: "Jargon, ambiguous CTAs, cryptic errors", icon: Languages, color: "text-amber" },
];

export const personaMeta = (id: PersonaId) => PERSONAS.find((p) => p.id === id) ?? PERSONAS[0];

export const SEVERITIES: Severity[] = ["critical", "high", "medium", "low"];
export const sevRank: Record<Severity, number> = { critical: 0, high: 1, medium: 2, low: 3 };

export const sevStyle: Record<Severity, string> = {
  critical: "bg-coral/20 text-coral border-coral/50",
  high: "bg-coral/10 text-coral border-coral/30",
  medium: "bg-amber/10 text-amber border-amber/30",
  low: "bg-cyan/10 text-cyan border-cyan/30",
};

export const STAGES: Stage[] = ["queued", "crawling", "analyzing", "verifying", "done"];

export const stageStyle: Record<Stage, string> = {
  queued: "text-slate-400 border-line",
  crawling: "text-cyan border-cyan/40 bg-cyan/10",
  analyzing: "text-lime border-lime/40 bg-lime/10",
  verifying: "text-amber border-amber/40 bg-amber/10",
  done: "text-lime border-lime/60 bg-lime/15",
  error: "text-coral border-coral/50 bg-coral/10",
};

export const fmtMs = (ms: number) => (ms >= 1000 ? `${(ms / 1000).toFixed(1)}s` : `${ms}ms`);

export function hostOf(url: string): string {
  try {
    return new URL(url).host;
  } catch {
    return url;
  }
}

export function safeHref(url: string): string | undefined {
  try {
    const u = new URL(url);
    return u.protocol === "http:" || u.protocol === "https:" ? u.toString() : undefined;
  } catch {
    return undefined;
  }
}
