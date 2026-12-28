import httpx
import pytest

from app.models import PersonaId, RawFinding, Severity
from app.services.tavily_verifier import TavilyVerifier, curated_citations, deduplicate


def rf(title, persona, sev="medium", el="#x", cat="form-label", conf=0.6):
    return RawFinding(title=title, persona=persona, severity=sev, affected_element=el, category=cat, confidence=conf)


def test_dedupe_merges_across_personas_keeps_highest_severity():
    a = rf("Form field has no accessible label", PersonaId.accessibility_auditor, "high", conf=0.9)
    b = rf("Placeholders are the only field labels", PersonaId.non_native_reader, "medium")  # same element+category
    c = rf("Page has no h1 heading", PersonaId.accessibility_auditor, el="body", cat="headings")
    out = deduplicate([b, a, c])
    assert len(out) == 2
    merged = next(f for f in out if f.category == "form-label")
    assert merged.severity == Severity.high and merged.persona == PersonaId.accessibility_auditor
    assert merged.also_found_by == [PersonaId.non_native_reader]


def test_dedupe_keeps_distinct():
    out = deduplicate([rf("Missing alt text", PersonaId.accessibility_auditor, el="img", cat="alt"),
                       rf("Slow page load", PersonaId.impatient_commuter, el="html", cat="perf")])
    assert len(out) == 2


@pytest.mark.asyncio
async def test_tavily_parallel_cache_and_severity_filter():
    seen = []

    def handler(req: httpx.Request):
        seen.append(req)
        return httpx.Response(200, json={"results": [{"title": "WCAG", "url": "https://w3.org/x", "content": "snippet"}, {"title": "bad", "url": "javascript:x"}]})

    v = TavilyVerifier("tvly-key", transport=httpx.MockTransport(handler))
    fs = [rf("aaa", None, "high"), rf("bbb", None, "medium"), rf("ccc", None, "low")]
    for f in fs:
        f.standards_query = "WCAG 2.2 1.1.1"
    out = await v.verify(fs)
    assert set(out) == {0, 1}  # low not verified
    assert len(seen) == 1 and v.stats.queries == 1 and v.stats.cache_hits == 1
    assert str(seen[0].url) == "https://api.tavily.com/search"
    assert seen[0].headers["authorization"] == "Bearer tvly-key"
    assert [c.url for c in out[0]] == ["https://w3.org/x"]


@pytest.mark.asyncio
async def test_tavily_failure_degrades_gracefully():
    v = TavilyVerifier("k", transport=httpx.MockTransport(lambda r: httpx.Response(500)))
    f = rf("aaa", None, "high")
    assert (await v.verify([f])) == {0: []} and v.stats.errors == 1


def test_curated_fallback():
    assert "contrast-minimum" in curated_citations("WCAG 1.4.3 contrast")[0].url
    assert curated_citations("zzz")[0].url.endswith("quickref/")
