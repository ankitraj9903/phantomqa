"""Evidence grounding: reject or down-weight LLM findings the page snapshot does not support.

A finding is only as good as its evidence. We build an index of everything that was really
observed (selectors, visible text, console lines, failed URLs, axe nodes) and score each
finding against it. Invented selectors are dropped; claims that need data the crawler did not
collect (e.g. contrast ratios, missing alt) are penalised.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Callable

from ..models import CapturedPage, RawFinding

PAGE_LEVEL = {"", "html", "body", "document", "page", "viewport", "*", "n/a", "none", "head", ":root", "window", "site", "whole page"}
_TOKEN = re.compile(r"([#.])([A-Za-z_][\w-]*)")
_QUOTED = re.compile(r"[\"'\u2018\u2019\u201c\u201d]([^\"'\u2018\u2019\u201c\u201d]{4,80})[\"'\u2018\u2019\u201c\u201d]")
_WORD = re.compile(r"[a-z0-9]{4,}")


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.strip().lower())


@dataclass
class Evidence:
    selectors: set[str] = field(default_factory=set)
    selector_blob: str = ""
    text_blob: str = ""
    has_contrast: bool = False
    has_missing_alt: bool = False
    has_console: bool = False
    has_failed_requests: bool = False
    has_overflow: bool = False
    has_forms: bool = False
    axe_rules: set[str] = field(default_factory=set)


def build_evidence(pages: list[CapturedPage]) -> Evidence:
    ev = Evidence()
    text: list[str] = []
    for p in pages:
        sels = [e.selector for e in p.elements] + [h.selector for h in p.headings] + [i.selector for i in p.images_missing_alt]
        sels += [f.selector for f in p.forms] + [c.selector for c in p.contrast_issues]
        for v in p.axe_violations:
            ev.axe_rules.add(v.id)
            sels += [n.selector for n in v.nodes]
        ev.selectors.update(_norm(s) for s in sels if s)
        text += [p.visible_text, p.title, p.final_url, p.url, " ".join(p.console_errors)]
        text += [h.text for h in p.headings]
        text += [f"{e.label} {e.text} {e.placeholder or ''} {e.name or ''} {e.href or ''} {e.tag} {e.role or ''}" for e in p.elements]
        text += [r.url for r in p.failed_requests] + [c.text for c in p.contrast_issues]
        ev.has_contrast |= bool(p.contrast_issues)
        ev.has_missing_alt |= bool(p.images_missing_alt)
        ev.has_console |= bool(p.console_errors)
        ev.has_failed_requests |= bool(p.failed_requests)
        ev.has_overflow |= p.horizontal_overflow
        ev.has_forms |= bool(p.forms) or any(e.tag in ("input", "textarea", "select") for e in p.elements)
    ev.selector_blob = " ".join(sorted(ev.selectors))
    ev.text_blob = _norm(" ".join(text))
    return ev


_SEL_PART = re.compile(r"^[a-z][\w-]*$|^[a-z]*(?:[#.][\w-]+|\[[^\]]+\]|:[\w-]+(?:\([^)]*\))?)+$", re.I)


def _is_selector_like(el: str) -> bool:
    """True for 'form#signup > button', '.cta', 'input[type=email]'; False for prose like 'the signup button'."""
    parts = [p for p in re.split(r"\s*[>+~]\s*|\s+", el.strip()) if p]
    if not parts or len(parts) > 6 or not all(_SEL_PART.match(p) for p in parts):
        return False
    return any(re.search(r"[#.\[:]", p) for p in parts) or len(parts) > 1 and ">" in el


def element_score(el_raw: str, ev: Evidence) -> tuple[float, bool]:
    """Return (score 0..1, selector_like). Page-level references are neutral (0.6)."""
    el = _norm(el_raw)
    if el in PAGE_LEVEL:
        return 0.6, False
    if _is_selector_like(el):
        if el in ev.selectors:
            return 1.0, True
        if any(el in s or s in el for s in ev.selectors if len(s) >= 3):
            return 0.85, True
        last = re.split(r"\s*[>+~ ]\s*", el)[-1]
        if last and any(s.endswith(last) for s in ev.selectors):
            return 0.8, True
        tokens = [m.group(0) for m in _TOKEN.finditer(el)]
        if tokens:
            hit = sum(1 for t in tokens if t in ev.selector_blob)
            return (0.8 if hit == len(tokens) else 0.5 if hit else 0.0), True
        return 0.0, True
    words = set(_WORD.findall(el))
    if not words:
        return 0.4, False
    overlap = sum(1 for w in words if w in ev.text_blob or w in ev.selector_blob) / len(words)
    return (0.7 if overlap >= 0.5 else 0.3), False


# (pattern on title+category, predicate that must hold on the evidence, reason)
Claim = tuple["re.Pattern[str]", Callable[[Evidence], bool], str]
# Claims the crawler measures exhaustively: absence of data is real evidence, so penalise hard.
HARD_REASONS = ("console-error claim", "failed-request claim", "overflow claim")
CLAIMS: list[Claim] = [
    (re.compile(r"contrast", re.I), lambda e: e.has_contrast or "color-contrast" in e.axe_rules, "contrast claim without measured contrast data"),
    (re.compile(r"\balt\b|alt text|alternative text", re.I), lambda e: e.has_missing_alt or "image-alt" in e.axe_rules or "alt" in e.text_blob, "alt-text claim but no image lacks alt"),
    (re.compile(r"console|javascript error|uncaught", re.I), lambda e: e.has_console, "console-error claim but none were captured"),
    (re.compile(r"\b404\b|\b500\b|failed request|broken (link|resource|image)|network error", re.I), lambda e: e.has_failed_requests or e.has_console, "failed-request claim but none were captured"),
    (re.compile(r"horizontal(ly)? scroll|scrolls? horizontal|overflow", re.I), lambda e: e.has_overflow, "overflow claim but no horizontal overflow measured"),
]


@dataclass
class GroundingResult:
    kept: list[RawFinding]
    dropped: list[tuple[RawFinding, str]]
    checked: int = 0


def ground(findings: list[RawFinding], pages: list[CapturedPage], *, min_confidence: float = 0.35) -> GroundingResult:
    """Score LLM findings against the observed page; only `origin == 'llm'` findings are checked."""
    ev = build_evidence(pages)
    kept: list[RawFinding] = []
    dropped: list[tuple[RawFinding, str]] = []
    checked = 0
    for f in findings:
        if f.origin != "llm":
            kept.append(f)
            continue
        checked += 1
        score, selector_like = element_score(f.affected_element, ev)
        if selector_like and score == 0.0:
            dropped.append((f, f"selector '{f.affected_element[:60]}' not present on the page"))
            continue
        quoted = [q for q in (_norm(m) for m in _QUOTED.findall(f.title + " " + f.description)) if len(q) >= 4]
        if quoted and not any(q in ev.text_blob or q in ev.selector_blob for q in quoted):
            score *= 0.5
        reason = ""
        probe = f"{f.title} {f.category}"
        for pat, ok, why in CLAIMS:
            if pat.search(probe) and not ok(ev):
                score *= 0.15 if why.startswith(HARD_REASONS) else 0.6
                reason = why
                break
        f.evidence_score = round(score, 2)
        f.confidence = round(max(0.0, min(1.0, f.confidence)) * (0.6 + 0.4 * score), 2)
        if f.confidence < min_confidence or score < 0.2:
            dropped.append((f, reason or "weak evidence in the page snapshot"))
        else:
            kept.append(f)
    return GroundingResult(kept=kept, dropped=dropped, checked=checked)
