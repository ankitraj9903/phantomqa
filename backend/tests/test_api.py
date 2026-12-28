import json
import time


def wait_done(client, sid, timeout=20):
    end = time.time() + timeout
    while time.time() < end:
        s = client.get(f"/api/scans/{sid}").json()
        if s["status"] in ("completed", "failed"):
            return s
        time.sleep(0.1)
    raise AssertionError("scan did not finish")


def test_health_reports_demo_when_no_keys(client):
    h = client.get("/api/health").json()
    assert h["status"] == "ok" and h["demo_forced"] is True and h["integrations"]["nebius"] == "demo"
    assert "key" not in json.dumps(h).lower().replace("api_key", "")


def test_full_demo_scan_flow(client):
    r = client.post("/api/scans", json={"url": "https://example.com", "repo": "octo/demo"})
    assert r.status_code == 202
    sid = r.json()["scan_id"]
    assert r.json()["demo_mode"] is True

    # SSE replay (stream is closed once the scan is finished or completes)
    with client.stream("GET", f"/api/scans/{sid}/stream") as resp:
        assert resp.headers["content-type"].startswith("text/event-stream")
        events = [json.loads(l[6:]) for l in resp.iter_lines() if l.startswith("data: ")]
    kinds = [e["kind"] for e in events]
    assert kinds[0] == "scan" and kinds[-1] == "complete"
    stages = {e["stage"] for e in events}
    assert {"crawling", "analyzing", "verifying", "done"} <= stages
    assert [e["seq"] for e in events] == sorted(e["seq"] for e in events)

    scan = wait_done(client, sid)
    assert scan["status"] == "completed" and scan["demo_mode"] is True
    fs = scan["findings"]
    assert len(fs) >= 8 and all(f["demo"] for f in fs)
    assert {f["persona"] for f in fs} == {"impatient_commuter", "accessibility_auditor", "hostile_tester", "non_native_reader"}
    assert any(f["citations"] for f in fs if f["severity"] in ("high", "medium"))
    assert scan["pages"][0]["screenshot_b64"] and len(scan["pages"]) == 2
    assert scan["telemetry"]["total_findings"] == len(fs)

    lst = client.get("/api/scans").json()
    assert lst[0]["id"] == sid and lst[0]["total_findings"] == len(fs)

    md = client.get(f"/api/scans/{sid}/report?format=md")
    assert md.status_code == 200 and "DEMO MODE" in md.text and "attachment" in md.headers["content-disposition"]
    js = client.get(f"/api/scans/{sid}/report?format=json").json()
    assert js["id"] == sid and len(js["findings"]) == len(fs)
    assert client.get(f"/api/scans/{sid}/report?format=xml").status_code == 422

    ex = client.post(f"/api/scans/{sid}/export", json={"finding_ids": [fs[0]["id"]]})
    assert ex.status_code == 200 and ex.json()["configured"] is False and ex.json()["skipped"] == 1
    assert client.post(f"/api/scans/{sid}/export", json={"finding_ids": ["nope"]}).status_code == 404

    assert client.delete(f"/api/scans/{sid}").status_code == 200
    assert client.get(f"/api/scans/{sid}").status_code == 404
    assert client.delete(f"/api/scans/{sid}").status_code == 404


def test_persona_selection_and_viewport(client):
    sid = client.post("/api/scans", json={"url": "example.com", "personas": ["hostile_tester"], "mobile": False}).json()["scan_id"]
    s = wait_done(client, sid)
    assert {f["persona"] for f in s["findings"]} <= {"hostile_tester"} and len(s["pages"]) == 1
    assert s["target_url"] == "https://example.com"


def test_rejects_bad_input(client):
    for body, code in [
        ({"url": "http://169.254.169.254/latest"}, 400), ({"url": "http://localhost:9000"}, 400), ({"url": "ftp://x.com"}, 422),
        ({"url": "https://a.com", "repo": "bad repo"}, 422), ({"url": "https://a.com", "personas": []}, 422),
        ({"url": "https://a.com", "desktop": False, "mobile": False}, 422), ({"url": "https://a.com", "evil": 1}, 422),
    ]:
        r = client.post("/api/scans", json=body)
        assert r.status_code == code, (body, r.text)
        assert isinstance(r.json()["detail"], str)


def test_unknown_scan_404(client):
    assert client.get("/api/scans/nope").status_code == 404
    assert client.get("/api/scans/nope/stream").status_code == 404
