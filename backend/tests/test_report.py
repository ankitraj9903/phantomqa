import httpx
import pytest

from app.config import Settings
from app.models import Finding, PersonaId, ScanResult, Severity, VerifiedCitation
from app.services.exporter import Exporter, build_json_report, build_markdown_report, format_issue_body, issue_labels, issue_title


def scan(demo=False):
    f = Finding(id="F-001", persona=PersonaId.hostile_tester, severity=Severity.high, title="Reflected XSS in search", category="xss",
                affected_element="input#q", description="Unescaped echo.", repro_steps=["Type <b>x</b>", "Submit"],
                suggested_fix="Encode output.", confidence=0.9, demo=demo,
                citations=[VerifiedCitation(title="OWASP XSS", url="https://owasp.org/xss", snippet="Encode\noutput")])
    s = ScanResult(id="abc", target_url="https://t.example", status="completed", demo_mode=demo, findings=[f])
    s.telemetry.total_findings, s.telemetry.high, s.telemetry.model = 1, 1, "nvidia/x"
    return s


def test_issue_markdown_contents():
    s = scan()
    body = format_issue_body(s.findings[0], s)
    for needle in ("HIGH", "Hostile Tester", "input#q", "1. Type <b>x</b>", "2. Submit", "Suggested fix", "[OWASP XSS](https://owasp.org/xss)", "Nebius Token Factory", "Tavily"):
        assert needle in body
    assert "DEMO MODE" not in body
    assert issue_title(s.findings[0]) == "[HIGH] Reflected XSS in search"
    assert "severity:high" in issue_labels(s.findings[0])


def test_demo_label_present():
    s = scan(demo=True)
    assert "DEMO MODE" in format_issue_body(s.findings[0], s)
    assert issue_title(s.findings[0]).startswith("[DEMO]")
    assert "DEMO MODE" in build_markdown_report(s)


def test_report_and_json_bundle():
    s = scan()
    md = build_markdown_report(s)
    assert md.startswith("# PhantomQA Report") and "## 1. [HIGH]" in md
    assert build_json_report(s)["findings"][0]["id"] == "F-001"


def settings(**kw):
    base = dict(NEBIUS_API_KEY="", TAVILY_API_KEY="", COMPOSIO_API_KEY="", GITHUB_TOKEN="")
    return Settings(_env_file=None, **{**base, **kw})


@pytest.mark.asyncio
async def test_export_unconfigured_falls_back():
    s = scan()
    r = await Exporter(settings()).export(s, s.findings, "o/r")
    assert r.method == "none" and not r.configured and r.skipped == 1 and "Download" in r.message


@pytest.mark.asyncio
async def test_export_github_rest():
    seen = []

    def h(req: httpx.Request):
        seen.append(req)
        return httpx.Response(201, json={"html_url": "https://github.com/o/r/issues/7"})

    s = scan()
    r = await Exporter(settings(GITHUB_TOKEN="ghp_secret1"), httpx.MockTransport(h)).export(s, s.findings, "o/r")
    assert r.created == 1 and r.items[0].url.endswith("/issues/7") and r.method == "github"
    assert str(seen[0].url) == "https://api.github.com/repos/o/r/issues"
    assert seen[0].headers["authorization"] == "Bearer ghp_secret1"


@pytest.mark.asyncio
async def test_export_composio_then_github_fallback():
    def h(req: httpx.Request):
        if "composio" in req.url.host:
            assert req.headers["x-api-key"] == "cmp_key_1"
            return httpx.Response(200, json={"successful": False, "error": "no connected account"})
        return httpx.Response(201, json={"html_url": "https://github.com/o/r/issues/9"})

    s = scan()
    r = await Exporter(settings(COMPOSIO_API_KEY="cmp_key_1", GITHUB_TOKEN="ghp_secret1"), httpx.MockTransport(h)).export(s, s.findings, "o/r")
    assert r.created == 1 and r.items[0].method == "github"


@pytest.mark.asyncio
async def test_export_composio_success_and_failure_redacted():
    ok = lambda req: httpx.Response(200, json={"successful": True, "data": {"response_data": {"html_url": "https://github.com/o/r/issues/3"}}})
    s = scan()
    r = await Exporter(settings(COMPOSIO_API_KEY="cmp_key_1"), httpx.MockTransport(ok)).export(s, s.findings, "o/r")
    assert r.items[0].method == "composio" and r.items[0].url.endswith("/3")
    bad = await Exporter(settings(GITHUB_TOKEN="ghp_secret1"), httpx.MockTransport(lambda q: httpx.Response(404))).export(s, s.findings, "o/r")
    assert bad.failed == 1 and "ghp_secret1" not in bad.model_dump_json()
