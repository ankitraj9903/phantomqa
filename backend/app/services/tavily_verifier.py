"""Tavily live verification + cross-persona deduplication."""
from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass
from typing import Optional

import httpx

from ..models import RawFinding, Severity, VerifiedCitation

VERIFY_SEVERITIES = {Severity.critical, Severity.high, Severity.medium}

# --------------------------------------------------------------------- dedupe

_WORD = re.compile(r"[a-z0-9]+")
_STOP = {"the", "a", "an", "of", "on", "in", "to", "and", "for", "has", "have", "no", "is", "are", "with", "or", "px", "s"}


def _tokens(text: str) -> set[str]:
    return {w for w in _WORD.findall(text.lower()) if w not in _STOP and not w.isdigit()}


def similarity(a: RawFinding, b: RawFinding) -> float:
    ta, tb = _tokens(a.title), _tokens(b.title)
    if not ta or not tb:
        return 0.0
    jac = len(ta & tb) / len(ta | tb)
    same_el = bool(a.affected_element) and a.affected_element.strip().lower() == b.affected_element.strip().lower()
    same_cat = a.category.strip().lower() == b.category.strip().lower()
    if same_el and same_cat:
        jac = max(jac, 0.5) + 0.25
    return jac


def deduplicate(findings: list[RawFinding], threshold: float = 0.7) -> list[RawFinding]:
    """Merge near-identical findings (across personas or viewports).
    Keeps the highest severity (ties: highest confidence) and records `also_found_by`."""
    kept: list[RawFinding] = []
    for f in findings:
        for idx, k in enumerate(kept):
            if similarity(f, k) >= threshold:
                winner, loser = (f, k) if (f.severity.rank, -f.confidence) < (k.severity.rank, -k.confidence) else (k, f)
                also = list(dict.fromkeys(winner.also_found_by + loser.also_found_by))
                if loser.persona and loser.persona != winner.persona and loser.persona not in also:
                    also.append(loser.persona)
                winner.also_found_by = also
                if not winner.repro_steps and loser.repro_steps:
                    winner.repro_steps = loser.repro_steps
                kept[idx] = winner
                break
        else:
            kept.append(f)
    return kept


# --------------------------------------------------------------------- curated

CURATED: list[tuple[tuple[str, ...], str, str, str]] = [
    (("1.1.1", "alt text"), "Understanding SC 1.1.1: Non-text Content (WCAG 2.2)", "https://www.w3.org/WAI/WCAG22/Understanding/non-text-content.html", "Provide text alternatives for any non-text content so it can be changed into other forms people need."),
    (("1.4.3", "contrast"), "Understanding SC 1.4.3: Contrast (Minimum)", "https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html", "Text and images of text need a contrast ratio of at least 4.5:1 (3:1 for large text)."),
    (("1.4.10", "reflow"), "Understanding SC 1.4.10: Reflow", "https://www.w3.org/WAI/WCAG22/Understanding/reflow.html", "Content must reflow without two-dimensional scrolling at 320 CSS px width."),
    (("1.3.5", "autocomplete"), "Understanding SC 1.3.5: Identify Input Purpose", "https://www.w3.org/WAI/WCAG22/Understanding/identify-input-purpose.html", "The purpose of input fields collecting user data can be programmatically determined."),
    (("1.3.1", "heading", "form label"), "Understanding SC 1.3.1: Info and Relationships", "https://www.w3.org/WAI/WCAG22/Understanding/info-and-relationships.html", "Structure and relationships conveyed visually must be programmatically determinable."),
    (("3.3.2", "labels"), "Understanding SC 3.3.2: Labels or Instructions", "https://www.w3.org/WAI/WCAG22/Understanding/labels-or-instructions.html", "Labels or instructions are provided when content requires user input."),
    (("3.3.1", "error"), "Understanding SC 3.3.1: Error Identification", "https://www.w3.org/WAI/WCAG22/Understanding/error-identification.html", "If an input error is detected, the item in error is identified and the error is described to the user in text."),
    (("2.5.8", "target size"), "Understanding SC 2.5.8: Target Size (Minimum)", "https://www.w3.org/WAI/WCAG22/Understanding/target-size-minimum.html", "The size of the target for pointer inputs is at least 24 by 24 CSS pixels."),
    (("3.1.1", "lang"), "Understanding SC 3.1.1: Language of Page", "https://www.w3.org/WAI/WCAG22/Understanding/language-of-page.html", "The default human language of each page can be programmatically determined."),
    (("3.1.5", "plain language", "reading level"), "Understanding SC 3.1.5: Reading Level", "https://www.w3.org/WAI/WCAG22/Understanding/reading-level.html", "Provide supplemental content when text requires reading ability beyond lower secondary education."),
    (("2.4.4", "link purpose"), "Understanding SC 2.4.4: Link Purpose (In Context)", "https://www.w3.org/WAI/WCAG22/Understanding/link-purpose-in-context.html", "The purpose of each link can be determined from the link text alone or its context."),
    (("2.4.3", "focus order", "tabindex"), "Understanding SC 2.4.3: Focus Order", "https://www.w3.org/WAI/WCAG22/Understanding/focus-order.html", "Focusable components receive focus in an order that preserves meaning and operability."),
    (("2.1.1", "keyboard"), "Understanding SC 2.1.1: Keyboard", "https://www.w3.org/WAI/WCAG22/Understanding/keyboard.html", "All functionality is operable through a keyboard interface."),
    (("4.1.2", "accessible name"), "Understanding SC 4.1.2: Name, Role, Value", "https://www.w3.org/WAI/WCAG22/Understanding/name-role-value.html", "For all UI components, name and role can be programmatically determined."),
    (("llm01", "prompt injection"), "OWASP Top 10 for LLM Applications: LLM01 Prompt Injection", "https://genai.owasp.org/llmrisk/llm01-prompt-injection/", "Crafted inputs can manipulate an LLM into ignoring instructions or leaking data; apply least privilege and treat output as untrusted."),
    (("xss", "injection", "output encoding"), "OWASP Cross Site Scripting Prevention Cheat Sheet", "https://cheatsheetseries.owasp.org/cheatsheets/Cross_Site_Scripting_Prevention_Cheat_Sheet.html", "Encode output contextually and validate input to prevent cross-site scripting."),
    (("error handling", "stack trace", "leakage"), "OWASP Error Handling Cheat Sheet", "https://cheatsheetseries.owasp.org/cheatsheets/Error_Handling_Cheat_Sheet.html", "Do not expose stack traces or internal details to users."),
    (("https", "transport"), "OWASP Transport Layer Security Cheat Sheet", "https://cheatsheetseries.owasp.org/cheatsheets/Transport_Layer_Security_Cheat_Sheet.html", "Serve all authenticated and sensitive content over TLS."),
    (("viewport", "responsive", "mobile"), "Using the viewport meta tag (MDN)", "https://developer.mozilla.org/en-US/docs/Web/HTML/Viewport_meta_tag", "Set width=device-width so pages render at the device width on mobile."),
]
GENERIC = ("WCAG 2.2 Quick Reference", "https://www.w3.org/WAI/WCAG22/quickref/", "Checklist of WCAG 2.2 success criteria with techniques.")


def curated_citations(query: str, limit: int = 2) -> list[VerifiedCitation]:
    q = query.lower()
    hits = [(t, u, s) for keys, t, u, s in CURATED if any(k in q for k in keys)]
    if not hits:
        hits = [GENERIC]
    return [VerifiedCitation(title=t, url=u, snippet=s, source="curated") for t, u, s in hits[:limit]]


# ---------------------------------------------------------------------- Tavily


@dataclass
class VerifyStats:
    queries: int = 0
    sources: int = 0
    cache_hits: int = 0
    errors: int = 0


class TavilyVerifier:
    def __init__(
        self,
        api_key: str,
        base_url: str = "https://api.tavily.com",
        *,
        concurrency: int = 4,
        timeout: float = 25.0,
        transport: Optional[httpx.AsyncBaseTransport] = None,
    ):
        self._key = api_key.strip()
        self.base_url = base_url.rstrip("/")
        self._sem = asyncio.Semaphore(concurrency)
        self._cache: dict[str, asyncio.Future] = {}
        self._timeout = timeout
        self._transport = transport
        self.stats = VerifyStats()

    async def search(self, query: str, client: httpx.AsyncClient) -> list[VerifiedCitation]:
        """Cached per query; concurrent identical queries share one in-flight request."""
        key = query.strip().lower()
        task = self._cache.get(key)
        if task is not None:
            self.stats.cache_hits += 1
        else:
            task = asyncio.ensure_future(self._fetch(query, client))
            self._cache[key] = task
        return await task

    async def _fetch(self, query: str, client: httpx.AsyncClient) -> list[VerifiedCitation]:
        async with self._sem:
            self.stats.queries += 1
            try:
                resp = await client.post(
                    f"{self.base_url}/search",
                    headers={"Authorization": f"Bearer {self._key}", "Content-Type": "application/json"},
                    json={"query": query[:380], "search_depth": "basic", "max_results": 3, "include_answer": False},
                )
                resp.raise_for_status()
                results = resp.json().get("results", [])
            except (httpx.HTTPError, ValueError):
                self.stats.errors += 1
                return []
        return [
            VerifiedCitation(title=(r.get("title") or r.get("url", ""))[:160], url=r["url"], snippet=(r.get("content") or "")[:300], source="tavily")
            for r in results
            if isinstance(r, dict) and str(r.get("url", "")).startswith(("http://", "https://"))
        ]

    async def verify(self, findings: list[RawFinding]) -> dict[int, list[VerifiedCitation]]:
        """Verify high/critical/medium findings in parallel. Returns {index: citations}."""
        targets = [(i, f) for i, f in enumerate(findings) if f.severity in VERIFY_SEVERITIES]
        out: dict[int, list[VerifiedCitation]] = {}
        async with httpx.AsyncClient(timeout=self._timeout, transport=self._transport) as client:
            async def one(i: int, f: RawFinding) -> None:
                q = f.standards_query.strip() or f"{f.category} {f.title} WCAG OWASP best practice"
                out[i] = await self.search(q, client)

            await asyncio.gather(*(one(i, f) for i, f in targets))
        self.stats.sources = sum(len(v) for v in out.values())
        return out


async def verify_demo(findings: list[RawFinding]) -> tuple[dict[int, list[VerifiedCitation]], VerifyStats]:
    """Demo Mode: attach curated W3C/OWASP references (labelled source='curated')."""
    out = {i: curated_citations(f.standards_query or f.category) for i, f in enumerate(findings) if f.severity in VERIFY_SEVERITIES}
    return out, VerifyStats(queries=0, sources=sum(len(v) for v in out.values()))
