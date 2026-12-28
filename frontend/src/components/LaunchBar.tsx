import { Github, Globe, Loader2, Rocket, Smartphone, Monitor, ChevronDown } from "lucide-react";
import { useState } from "react";
import { PERSONAS } from "../lib/meta";
import type { Health, PersonaId, ScanRequest } from "../lib/types";

function Toggle({ checked, onChange, label, icon, disabled, hint }: { checked: boolean; onChange: (v: boolean) => void; label: string; icon?: React.ReactNode; disabled?: boolean; hint?: string }) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      disabled={disabled}
      title={hint}
      onClick={() => onChange(!checked)}
      className="group flex items-center gap-2 text-sm text-slate-300 disabled:cursor-not-allowed disabled:opacity-60"
    >
      <span className={`relative h-5 w-9 rounded-full border transition ${checked ? "border-lime bg-lime/25" : "border-line bg-canvas"}`}>
        <span className={`absolute top-0.5 h-3.5 w-3.5 rounded-full transition-all ${checked ? "left-[18px] bg-lime" : "left-0.5 bg-slate-500"}`} />
      </span>
      {icon}
      {label}
    </button>
  );
}

export function LaunchBar({ health, busy, onLaunch }: { health: Health | null; busy: boolean; onLaunch: (req: ScanRequest) => void }) {
  const [url, setUrl] = useState("");
  const [repo, setRepo] = useState("");
  const [desktop, setDesktop] = useState(true);
  const [mobile, setMobile] = useState(true);
  const [live, setLive] = useState(true);
  const [personas, setPersonas] = useState<PersonaId[]>(PERSONAS.map((p) => p.id));
  const [model, setModel] = useState("");
  const [advanced, setAdvanced] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const forcedDemo = health ? health.demo_forced : false;
  const demo = forcedDemo || !live;

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    const u = url.trim();
    if (!u) return setError("Enter the URL of the web app you want to attack.");
    if (/^[a-z][a-z0-9+.-]*:/i.test(u) && !/^https?:\/\//i.test(u)) return setError("Only http:// and https:// URLs are supported.");
    if (repo.trim() && !/^[\w.-]+\/[\w.-]+$/.test(repo.trim())) return setError("Repository must look like owner/repo.");
    if (!desktop && !mobile) return setError("Enable at least one viewport.");
    if (personas.length === 0) return setError("Select at least one persona.");
    setError(null);
    onLaunch({ url: u, repo: repo.trim() || null, desktop, mobile, demo_mode: demo, personas, model: model.trim() || null });
  };

  return (
    <form onSubmit={submit} className="glass animate-rise p-4 sm:p-5" aria-label="Launch a scan">
      <div className="grid gap-3 md:grid-cols-[2fr_1fr_auto]">
        <label className="relative block">
          <span className="sr-only">Target URL</span>
          <Globe size={16} className="pointer-events-none absolute left-3 top-3.5 text-slate-500" />
          <input className="input pl-9 font-mono" placeholder="https://your-app.com" value={url} onChange={(e) => setUrl(e.target.value)} spellCheck={false} autoComplete="url" />
        </label>
        <label className="relative block">
          <span className="sr-only">GitHub repository (optional)</span>
          <Github size={16} className="pointer-events-none absolute left-3 top-3.5 text-slate-500" />
          <input className="input pl-9 font-mono" placeholder="owner/repo (optional)" value={repo} onChange={(e) => setRepo(e.target.value)} spellCheck={false} />
        </label>
        <button type="submit" className="btn-lime px-6 py-2.5 text-base" disabled={busy}>
          {busy ? <Loader2 size={18} className="animate-spin" /> : <Rocket size={18} />}
          {busy ? "Swarm running…" : "Unleash Swarm"}
        </button>
      </div>

      <div className="mt-4 flex flex-wrap items-center gap-x-6 gap-y-3">
        <Toggle checked={desktop} onChange={setDesktop} label="Desktop 1440×900" icon={<Monitor size={14} className="text-slate-500" />} />
        <Toggle checked={mobile} onChange={setMobile} label="Mobile 390×844" icon={<Smartphone size={14} className="text-slate-500" />} />
        <Toggle
          checked={!demo}
          onChange={(v) => setLive(v)}
          disabled={forcedDemo}
          label={demo ? "Demo Mode" : "Live API"}
          hint={forcedDemo ? "NEBIUS_API_KEY and/or TAVILY_API_KEY are not configured on the server" : "Switch between live Nebius + Tavily and deterministic demo"}
        />
        {demo && (
          <span className="rounded border border-amber/30 bg-amber/10 px-2 py-0.5 font-mono text-[11px] text-amber">
            {forcedDemo ? "DEMO MODE — add API keys to .env for live scans" : "DEMO MODE — deterministic findings, no LLM calls"}
          </span>
        )}
        <button type="button" className="ml-auto flex items-center gap-1 text-xs text-slate-500 hover:text-slate-300" onClick={() => setAdvanced((a) => !a)} aria-expanded={advanced}>
          Advanced <ChevronDown size={14} className={advanced ? "rotate-180" : ""} />
        </button>
      </div>

      <fieldset className="mt-4">
        <legend className="mb-2 font-mono text-[11px] uppercase tracking-widest text-slate-500">Personas</legend>
        <div className="flex flex-wrap gap-2">
          {PERSONAS.map((p) => {
            const on = personas.includes(p.id);
            return (
              <label key={p.id} className={`chip ${on ? "border-lime/50 bg-lime/10 text-lime" : "chip-off"}`} title={p.blurb}>
                <input type="checkbox" className="sr-only" checked={on} onChange={() => setPersonas(on ? personas.filter((x) => x !== p.id) : [...personas, p.id])} />
                <p.icon size={13} /> {p.name}
              </label>
            );
          })}
        </div>
      </fieldset>

      {advanced && (
        <label className="mt-4 block">
          <span className="mb-1 block font-mono text-[11px] uppercase tracking-widest text-slate-500">Nebius model override</span>
          <input className="input font-mono" placeholder={health?.model ?? "nvidia/Llama-3_1-Nemotron-Ultra-253B-v1"} value={model} onChange={(e) => setModel(e.target.value)} spellCheck={false} />
        </label>
      )}
      {error && (
        <p role="alert" className="mt-3 rounded-lg border border-coral/40 bg-coral/10 px-3 py-2 text-sm text-coral">
          {error}
        </p>
      )}
    </form>
  );
}
