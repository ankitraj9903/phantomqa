"""Offline benchmark: measures deterministic detection (rules + axe) and evidence grounding.

Usage: python -m benchmarks.run [--min-recall 0.9 --min-ground 0.9]
No network or LLM needed. Exit code 1 when a threshold is missed.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from app.models import CapturedPage, PersonaId, RawFinding
from app.services.axe_findings import axe_findings
from app.services.crawler import sample_pages
from app.services.demo_rules import run_rules
from app.services.grounding import ground

FIXTURES = Path(__file__).parent / "fixtures"


def load_pages(fx: dict) -> list[CapturedPage]:
    if fx.get("sample"):
        return sample_pages("https://x.test", ["desktop", "mobile"])
    return [CapturedPage(**p) for p in fx["snapshot"]]


def haystack(f: RawFinding) -> str:
    return f"{f.title} {f.category} {f.description}".lower()


def evaluate(fx: dict) -> dict:
    pages = load_pages(fx)
    found: list[RawFinding] = []
    for p in PersonaId:
        found.extend(run_rules(p, pages))
    found.extend(axe_findings(pages))
    hits, missed = 0, []
    for exp in fx["expected"]:
        if any(any(k in haystack(f) for k in exp["any_of"]) for f in found):
            hits += 1
        else:
            missed.append(exp["id"])
    false_pos = len(found) if fx["traps"] else 0
    real = [c for c in fx["candidates"] if c["label"] == "real"]
    fake = [c for c in fx["candidates"] if c["label"] == "hallucinated"]

    def mk(c: dict) -> RawFinding:
        return RawFinding(persona=PersonaId.accessibility_auditor, origin="llm", **c["finding"])

    kept_titles = {f.title for f in ground([mk(c) for c in real + fake], pages).kept}
    real_kept = sum(1 for c in real if c["finding"]["title"] in kept_titles)
    fake_dropped = sum(1 for c in fake if c["finding"]["title"] not in kept_titles)
    return {
        "name": fx["name"], "expected": len(fx["expected"]), "hits": hits, "missed": missed,
        "false_positives": false_pos, "real": len(real), "real_kept": real_kept,
        "fake": len(fake), "fake_dropped": fake_dropped,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--min-recall", type=float, default=0.9)
    ap.add_argument("--min-ground", type=float, default=0.8)
    a = ap.parse_args()
    rows = [evaluate(json.loads(p.read_text())) for p in sorted(FIXTURES.glob("*.json"))]
    for r in rows:
        print(f"{r['name']}: recall {r['hits']}/{r['expected']} missed={r['missed']} fp={r['false_positives']} "
              f"real_kept {r['real_kept']}/{r['real']} fake_dropped {r['fake_dropped']}/{r['fake']}")
    exp = sum(r["expected"] for r in rows); hit = sum(r["hits"] for r in rows)
    real = sum(r["real"] for r in rows); rk = sum(r["real_kept"] for r in rows)
    fake = sum(r["fake"] for r in rows); fd = sum(r["fake_dropped"] for r in rows)
    fp = sum(r["false_positives"] for r in rows)
    recall = hit / exp if exp else 1.0
    keep = rk / real if real else 1.0
    drop = fd / fake if fake else 1.0
    print(f"TOTAL recall={recall:.2f} real_kept={keep:.2f} hallucination_dropped={drop:.2f} false_positives={fp}")
    ok = recall >= a.min_recall and keep >= a.min_ground and drop >= a.min_ground and fp == 0
    print("PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
