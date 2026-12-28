import { useState } from "react";
import { AlertOctagon, ImageOff, Monitor, Smartphone } from "lucide-react";
import type { CapturedPage } from "../lib/types";
import { fmtMs } from "../lib/meta";

function Stat({ label, value, bad }: { label: string; value: string | number; bad?: boolean }) {
  return (
    <div className="rounded-lg border border-line bg-canvas/60 px-3 py-2">
      <dt className="font-mono text-[10px] uppercase tracking-widest text-slate-500">{label}</dt>
      <dd className={`font-mono text-sm ${bad ? "text-coral" : "text-slate-200"}`}>{value}</dd>
    </div>
  );
}

export function ScreenshotPanel({ pages }: { pages: CapturedPage[] }) {
  const [vp, setVp] = useState<"desktop" | "mobile">(pages[0]?.viewport ?? "desktop");
  const page = pages.find((p) => p.viewport === vp) ?? pages[0];
  if (!page) return <p className="p-6 text-center text-sm text-slate-500">No page snapshot captured.</p>;
  return (
    <div>
      <div className="mb-3 flex items-center gap-2" role="tablist">
        {(pages.some((p) => p.viewport === "desktop") ? ["desktop"] : []).concat(pages.some((p) => p.viewport === "mobile") ? ["mobile"] : []).map((v) => (
          <button key={v} role="tab" aria-selected={page.viewport === v} onClick={() => setVp(v as "desktop" | "mobile")} className={`chip ${page.viewport === v ? "border-cyan/50 bg-cyan/10 text-cyan" : "chip-off"}`}>
            {v === "desktop" ? <Monitor size={13} /> : <Smartphone size={13} />} {v === "desktop" ? "Desktop" : "Mobile"}
          </button>
        ))}
        <span className="ml-auto font-mono text-[11px] text-slate-500">
          {page.width}×{page.height} · {page.source === "sample" ? "built-in sample snapshot" : "live Playwright capture"}
        </span>
      </div>
      <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
        <div className="overflow-hidden rounded-lg border border-line bg-canvas">
          {page.screenshot_b64 ? (
            <img src={`data:image/png;base64,${page.screenshot_b64}`} alt={`${page.viewport} screenshot of ${page.final_url || page.url}`} className="mx-auto max-h-[560px] w-auto max-w-full object-contain" />
          ) : (
            <div className="grid h-60 place-items-center text-slate-500"><ImageOff /></div>
          )}
        </div>
        <div className="space-y-3">
          <dl className="grid grid-cols-2 gap-2">
            <Stat label="HTTP status" value={page.status ?? "—"} bad={(page.status ?? 200) >= 400} />
            <Stat label="Load" value={fmtMs(page.load_ms)} />
            <Stat label="Imgs w/o alt" value={page.images_missing_alt.length} bad={page.images_missing_alt.length > 0} />
            <Stat label="Contrast fails" value={page.contrast_issues.length} bad={page.contrast_issues.length > 0} />
            <Stat label="Interactive" value={page.elements.length} />
            <Stat label="H-overflow" value={page.horizontal_overflow ? "yes" : "no"} bad={page.horizontal_overflow} />
          </dl>
          <div>
            <h4 className="mb-1 flex items-center gap-1.5 font-mono text-[11px] uppercase tracking-widest text-slate-500"><AlertOctagon size={12} /> Console errors ({page.console_errors.length})</h4>
            {page.console_errors.length ? (
              <ul className="max-h-32 space-y-1 overflow-y-auto font-mono text-[11px] text-coral">{page.console_errors.map((e, i) => <li key={i} className="break-all">{e}</li>)}</ul>
            ) : <p className="text-xs text-slate-500">None</p>}
          </div>
          <div>
            <h4 className="mb-1 font-mono text-[11px] uppercase tracking-widest text-slate-500">Failed requests ({page.failed_requests.length})</h4>
            {page.failed_requests.length ? (
              <ul className="max-h-32 space-y-1 overflow-y-auto font-mono text-[11px] text-amber">{page.failed_requests.map((r, i) => <li key={i} className="break-all">{r.status} {r.url}</li>)}</ul>
            ) : <p className="text-xs text-slate-500">None</p>}
          </div>
          <div>
            <h4 className="mb-1 font-mono text-[11px] uppercase tracking-widest text-slate-500">Headings ({page.headings.length})</h4>
            <ul className="max-h-28 space-y-0.5 overflow-y-auto font-mono text-[11px] text-slate-400">
              {page.headings.slice(0, 12).map((h, i) => <li key={i} style={{ paddingLeft: (h.level - 1) * 10 }}>h{h.level} {h.text}</li>)}
            </ul>
          </div>
        </div>
      </div>
    </div>
  );
}
