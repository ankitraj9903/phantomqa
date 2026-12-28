import { Search } from "lucide-react";
import { useMemo, useState } from "react";
import { PERSONAS, SEVERITIES, sevRank, sevStyle } from "../lib/meta";
import type { Finding, PersonaId, Severity } from "../lib/types";
import { FindingCard } from "./FindingCard";

type Sort = "severity" | "confidence" | "persona";

export function FindingsWorkspace({ findings, selected, setSelected, onCopyResult }: {
  findings: Finding[]; selected: Set<string>; setSelected: (s: Set<string>) => void; onCopyResult: (ok: boolean) => void;
}) {
  const [q, setQ] = useState("");
  const [sev, setSev] = useState<Severity | "all">("all");
  const [persona, setPersona] = useState<PersonaId | "all">("all");
  const [sort, setSort] = useState<Sort>("severity");

  const shown = useMemo(() => {
    const needle = q.trim().toLowerCase();
    const list = findings.filter((f) =>
      (sev === "all" || f.severity === sev) &&
      (persona === "all" || f.persona === persona || f.also_found_by.includes(persona)) &&
      (!needle || [f.title, f.description, f.affected_element, f.category].some((t) => t.toLowerCase().includes(needle))),
    );
    return list.sort((a, b) =>
      sort === "confidence" ? b.confidence - a.confidence : sort === "persona" ? a.persona.localeCompare(b.persona) || sevRank[a.severity] - sevRank[b.severity] : sevRank[a.severity] - sevRank[b.severity] || b.confidence - a.confidence);
  }, [findings, q, sev, persona, sort]);

  const count = (s: Severity) => findings.filter((f) => f.severity === s).length;
  const allShownSelected = shown.length > 0 && shown.every((f) => selected.has(f.id));
  const toggleAll = () => {
    const next = new Set(selected);
    shown.forEach((f) => (allShownSelected ? next.delete(f.id) : next.add(f.id)));
    setSelected(next);
  };

  return (
    <div>
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <label className="relative min-w-[200px] flex-1">
          <span className="sr-only">Search findings</span>
          <Search size={14} className="pointer-events-none absolute left-3 top-3 text-slate-500" />
          <input className="input py-2 pl-9" placeholder="Search findings…" value={q} onChange={(e) => setQ(e.target.value)} />
        </label>
        <label className="text-xs text-slate-400">
          <span className="sr-only">Sort</span>
          <select className="input w-auto py-2" value={sort} onChange={(e) => setSort(e.target.value as Sort)}>
            <option value="severity">Sort: severity</option>
            <option value="confidence">Sort: confidence</option>
            <option value="persona">Sort: persona</option>
          </select>
        </label>
      </div>
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <button className={`chip ${sev === "all" ? "border-lime/50 bg-lime/10 text-lime" : "chip-off"}`} onClick={() => setSev("all")}>All ({findings.length})</button>
        {SEVERITIES.map((s) => (
          <button key={s} className={`chip capitalize ${sev === s ? sevStyle[s] : "chip-off"}`} onClick={() => setSev(sev === s ? "all" : s)}>{s} ({count(s)})</button>
        ))}
        <span className="mx-1 h-4 w-px bg-line" />
        <button className={`chip ${persona === "all" ? "border-cyan/50 bg-cyan/10 text-cyan" : "chip-off"}`} onClick={() => setPersona("all")}>All personas</button>
        {PERSONAS.map((p) => (
          <button key={p.id} className={`chip ${persona === p.id ? "border-cyan/50 bg-cyan/10 text-cyan" : "chip-off"}`} onClick={() => setPersona(persona === p.id ? "all" : p.id)}>
            <p.icon size={12} /> {p.name}
          </button>
        ))}
      </div>
      <div className="mb-2 flex items-center gap-3 font-mono text-[11px] text-slate-500">
        <label className="flex cursor-pointer items-center gap-2">
          <input type="checkbox" className="accent-[#B8FF2C]" checked={allShownSelected} onChange={toggleAll} disabled={shown.length === 0} /> select all shown
        </label>
        <span>{shown.length} of {findings.length} shown · {selected.size} selected</span>
      </div>
      <div className="space-y-2">
        {shown.map((f) => (
          <FindingCard key={f.id} f={f} selected={selected.has(f.id)} onCopyResult={onCopyResult}
            onSelect={(v) => { const n = new Set(selected); if (v) n.add(f.id); else n.delete(f.id); setSelected(n); }} />
        ))}
        {shown.length === 0 && <p className="rounded-lg border border-dashed border-line p-8 text-center text-sm text-slate-500">{findings.length ? "No findings match these filters." : "No findings were reported for this scan."}</p>}
      </div>
    </div>
  );
}
