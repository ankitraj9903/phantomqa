"""axe-core integration: the injected script and conversion of its violations into findings.

axe-core (MPL-2.0, vendored in app/vendor/) gives exact, repeatable accessibility results. The
LLM personas then focus on what rule engines cannot catch.
"""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

from ..models import AxeViolation, CapturedPage, PersonaId, RawFinding, Severity

AXE_PATH = Path(__file__).resolve().parent.parent / "vendor" / "axe.min.js"

RUN_AXE_JS = """() => axe.run(document, { resultTypes: ['violations'] }).then(r => r.violations.slice(0, 40).map(v => ({
  id: v.id, impact: v.impact, help: v.help, help_url: v.helpUrl, tags: v.tags,
  nodes: v.nodes.slice(0, 5).map(n => ({ selector: (n.target || []).join(' '), html: (n.html || '').slice(0, 200), summary: (n.failureSummary || '').slice(0, 300) }))
})))"""

_IMPACT = {"critical": Severity.critical, "serious": Severity.high, "moderate": Severity.medium, "minor": Severity.low}
_WCAG_TAG = re.compile(r"^wcag(\d)(\d)(\d{1,2})$")


@lru_cache(maxsize=1)
def axe_source() -> str:
    return AXE_PATH.read_text(encoding="utf-8")


def wcag_criteria(tags: list[str]) -> list[str]:
    """['wcag143', 'wcag2aa'] -> ['1.4.3']."""
    out = []
    for t in tags:
        m = _WCAG_TAG.match(t)
        if m:
            out.append(".".join(m.groups()))
    return out


def axe_findings(pages: list[CapturedPage]) -> list[RawFinding]:
    """One finding per axe rule (merged across viewports), highest impact first."""
    merged: dict[str, tuple[AxeViolation, set[str], list[str]]] = {}
    for p in pages:
        for v in p.axe_violations:
            if v.id not in merged:
                merged[v.id] = (v, set(), [])
            _, vps, sels = merged[v.id]
            vps.add(p.viewport)
            for n in v.nodes:
                if n.selector and n.selector not in sels:
                    sels.append(n.selector)
    out: list[RawFinding] = []
    for rule_id, (v, vps, sels) in merged.items():
        sev = _IMPACT.get((v.impact or "").lower(), Severity.medium)
        crit = wcag_criteria(v.tags)
        crit_txt = f"WCAG 2.2 SC {crit[0]}" if crit else "WCAG 2.2"
        first = v.nodes[0] if v.nodes else None
        fix_lines = [ln.strip() for ln in (first.summary if first else "").splitlines() if ln.strip() and not ln.lower().startswith("fix")]
        fix = " ".join(fix_lines)[:400] or f"See {v.help_url}"
        out.append(RawFinding(
            persona=PersonaId.accessibility_auditor, severity=sev, title=v.help[:190] or rule_id,
            category=f"axe-{rule_id}", affected_element=(sels[0] if sels else "")[:300],
            description=(f"axe-core rule '{rule_id}' ({v.impact or 'unknown'} impact) failed on {len(sels)} element(s) "
                         f"at {', '.join(sorted(vps))} viewport. Affected: {', '.join(sels[:4])}. Details: {fix}"),
            repro_steps=[f"Open {pages[0].final_url or pages[0].url}", f"Run axe-core (rule '{rule_id}') or inspect: {sels[0] if sels else 'the page'}"],
            suggested_fix=fix, standards_query=f"{crit_txt} {v.help}", confidence=0.95, origin="axe",
        ))
    out.sort(key=lambda f: f.severity.rank)
    return out


def axe_summary(page: CapturedPage, limit: int = 12) -> list[str]:
    """Compact lines for the LLM snapshot so personas do not repeat what axe already reported."""
    return [f"{v.id} ({v.impact}) x{len(v.nodes)}: {v.nodes[0].selector if v.nodes else ''}"[:160] for v in page.axe_violations[:limit]]
