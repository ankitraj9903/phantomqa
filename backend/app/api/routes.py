"""REST + SSE API."""
from __future__ import annotations

import json
from typing import AsyncIterator, Literal, Optional

from fastapi import APIRouter, Header, HTTPException, Query, Request
from fastapi.responses import Response, StreamingResponse

from .. import __version__
from ..models import ExportRequest, ExportResult, ScanProgressEvent, ScanRequest, ScanResult, ScanSummary, Stage
from ..services.crawler import TargetNotAllowed, validate_target_url
from ..services.exporter import Exporter, build_json_report, build_markdown_report

router = APIRouter(prefix="/api")


def _state(request: Request):
    return request.app.state


def _get_scan(request: Request, scan_id: str) -> ScanResult:
    scan = _state(request).store.get(scan_id)
    if scan is None:
        raise HTTPException(404, "Scan not found.")
    return scan


@router.get("/health")
async def health(request: Request) -> dict:
    s = _state(request).settings
    exp = Exporter(s)
    return {
        "status": "ok",
        "version": __version__,
        "live_ready": s.live_ready,
        "demo_forced": not s.live_ready,
        "model": s.NEBIUS_MODEL,
        "export_method": exp.method,
        "integrations": {
            "nebius": "live" if s.has_nebius else "demo",
            "tavily": "live" if s.has_tavily else "demo",
            "composio": "live" if s.has_composio else "off",
            "github": "live" if s.has_github else "off",
        },
    }


@router.post("/scans", status_code=202)
async def start_scan(req: ScanRequest, request: Request) -> dict:
    st = _state(request)
    try:
        req.url = validate_target_url(req.url, st.settings.ALLOW_LOCAL_TARGETS)
    except TargetNotAllowed as exc:
        raise HTTPException(400, str(exc))
    if not req.viewports():
        raise HTTPException(422, "Enable at least one viewport (Desktop or Mobile).")
    scan = st.manager.create(req)
    return {"scan_id": scan.id, "demo_mode": scan.demo_mode, "demo_reason": scan.demo_reason}


@router.get("/scans", response_model=list[ScanSummary])
async def list_scans(request: Request) -> list[ScanSummary]:
    return _state(request).store.list()


@router.get("/scans/{scan_id}", response_model=ScanResult)
async def get_scan(scan_id: str, request: Request) -> ScanResult:
    return _get_scan(request, scan_id)


@router.delete("/scans/{scan_id}")
async def delete_scan(scan_id: str, request: Request) -> dict:
    st = _state(request)
    task = st.manager.tasks.get(scan_id)
    if task:
        task.cancel()
    if not st.store.delete(scan_id):
        raise HTTPException(404, "Scan not found.")
    st.manager.hubs.pop(scan_id, None)
    return {"deleted": scan_id}


def _sse(ev: ScanProgressEvent) -> str:
    return f"id: {ev.seq}\nevent: progress\ndata: {ev.model_dump_json()}\n\n"


@router.get("/scans/{scan_id}/stream")
async def stream_scan(
    scan_id: str,
    request: Request,
    after: Optional[int] = Query(default=None, ge=-1),
    last_event_id: Optional[str] = Header(default=None),
) -> StreamingResponse:
    st = _state(request)
    scan = _get_scan(request, scan_id)
    cursor = after if after is not None else (int(last_event_id) if last_event_id and last_event_id.lstrip("-").isdigit() else -1)
    hub = st.manager.hub_for(scan_id)

    async def gen() -> AsyncIterator[str]:
        yield "retry: 3000\n\n"
        if hub is None:  # finished in a previous process: synthesise the terminal event
            kind = "complete" if scan.status == "completed" else "error"
            yield _sse(ScanProgressEvent(
                scan_id=scan_id, seq=10_000, kind=kind, stage=Stage.done if kind == "complete" else Stage.error,
                message=scan.error or f"Scan {scan.status}", finding_count=scan.telemetry.total_findings))
            return
        async for ev in hub.subscribe(cursor):
            if await request.is_disconnected():
                return
            yield ": ping\n\n" if ev is None else _sse(ev)

    return StreamingResponse(gen(), media_type="text/event-stream", headers={
        "Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no", "Connection": "keep-alive"})


@router.post("/scans/{scan_id}/export", response_model=ExportResult)
async def export_scan(scan_id: str, body: ExportRequest, request: Request) -> ExportResult:
    st = _state(request)
    scan = _get_scan(request, scan_id)
    if scan.status != "completed":
        raise HTTPException(409, "The scan has not completed yet.")
    wanted = set(body.finding_ids or [])
    findings = [f for f in scan.findings if not wanted or f.id in wanted]
    if wanted and len(findings) != len(wanted):
        raise HTTPException(404, "One or more selected findings do not exist.")
    if not findings:
        raise HTTPException(422, "There are no findings to export.")
    repo = body.repo or scan.repo
    result = await Exporter(st.settings).export(scan, findings, repo)
    # reload to avoid clobbering concurrent changes, then persist export status
    fresh = st.store.get(scan_id) or scan
    by_id = {i.finding_id: i for i in result.items if i.status == "created"}
    for f in fresh.findings:
        if f.id in by_id:
            f.exported, f.issue_url = True, by_id[f.id].url
    if repo and not fresh.repo:
        fresh.repo = repo
    st.store.save(fresh)
    return result


@router.get("/scans/{scan_id}/report")
async def report(scan_id: str, request: Request, format: Literal["md", "json"] = "md") -> Response:
    scan = _get_scan(request, scan_id)
    base = f"phantomqa-{scan.id}"
    if format == "json":
        body = json.dumps(build_json_report(scan), indent=2)
        return Response(body, media_type="application/json", headers={"Content-Disposition": f'attachment; filename="{base}.json"'})
    return Response(build_markdown_report(scan), media_type="text/markdown; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{base}.md"'})
