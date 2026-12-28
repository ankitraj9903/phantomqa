import json
from pathlib import Path

from app.models import CapturedPage, PersonaId, RawFinding, Severity
from app.services.axe_findings import axe_findings, wcag_criteria
from app.services.critic import apply_verdicts
from app.services.crawler import sample_pages
from app.services.grounding import ground
from benchmarks.run import FIXTURES, evaluate

FX = json.loads((FIXTURES / "shop-checkout.json").read_text())


def pages():
    return [CapturedPage(**p) for p in FX["snapshot"]]


def raw(title, el, **k):
    return RawFinding(persona=PersonaId.accessibility_auditor, origin="llm", title=title, affected_element=el, **k)


def test_axe_findings_merge_and_order():
    out = axe_findings(pages())
    assert [f.origin for f in out] == ["axe", "axe"]
    assert out[0].severity == Severity.critical
    assert out[0].category == "axe-label" and out[0].affected_element == "#zip"
    assert "WCAG" in out[0].standards_query


def test_wcag_criteria_parses_tags():
    assert wcag_criteria(["wcag2aa", "wcag143"]) == ["1.4.3"]


def test_grounding_drops_invented_selector():
    r = ground([raw("Checkout button unreachable", "#ghost-btn", severity=Severity.high, confidence=0.9)], pages())
    assert not r.kept and "not present" in r.dropped[0][1]


def test_grounding_keeps_real_selector():
    r = ground([raw("Zip field lacks label", "input#zip", severity=Severity.high, confidence=0.9)], pages())
    assert len(r.kept) == 1 and r.kept[0].evidence_score >= 0.5


def test_grounding_never_touches_rules_or_axe():
    f = RawFinding(persona=PersonaId.accessibility_auditor, origin="axe", title="axe thing", affected_element="#nope")
    assert ground([f], pages()).kept == [f]


def test_critic_cap_and_adjust():
    fs = [raw(f"finding {i}", "", confidence=0.1 * (i + 1)) for i in range(5)]
    data = {"verdicts": [{"index": i, "verdict": "drop", "reason": "x"} for i in range(5)]}
    res = apply_verdicts(fs, data)
    assert len(res.dropped) == 3 and len(res.kept) == 2  # 60% cap
    assert all("doubted" in f.critic_note for f in res.kept)


def test_critic_ignores_garbage_and_limits_upgrade():
    f = raw("a finding", "", severity=Severity.low)
    assert apply_verdicts([f], "nonsense").kept == [f]
    res = apply_verdicts([f], [{"index": 0, "verdict": "adjust", "severity": "critical", "reason": "r"}])
    assert res.kept[0].severity == Severity.medium


def test_benchmark_thresholds():
    for p in sorted(Path(FIXTURES).glob("*.json")):
        r = evaluate(json.loads(p.read_text()))
        assert r["hits"] == r["expected"], r
        assert r["false_positives"] == 0, r
        assert r["real_kept"] == r["real"] and r["fake_dropped"] == r["fake"], r
