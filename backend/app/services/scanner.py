"""Scan orchestration: crawl -> 4 personas (parallel) -> dedupe -> Tavily verify -> persist, with an SSE event hub."""
from __future__ import annotations

import asyncio
import time
import uuid
from typing import AsyncIterator, Optional

from ..config import Settings, redact
from ..models import (
    Finding, PersonaId, PersonaState, RawFinding, ScanProgressEvent, ScanRequest, ScanResult, Severity, Stage,
    Telemetry, utcnow,
)
from .axe_findings import axe_findings
from .critic import critique
from .grounding import ground
from .crawler import CrawlError, TargetNotAllowed, BrowserUnavailable, crawl_target, sample_pages
from .nebius_client import NebiusClient
from .personas import PersonaRun, run_swarm
from .store import ScanStore
from .tavily_verifier import TavilyVerifier, deduplicate, verify_demo

DEMO_MODEL = "demo-rules (deterministic, no LLM)"


class EventHub:
    """Replayable per-scan event log with live subscribers."""

    def __init__(self) -> None:
        self.events: list[ScanProgressEvent] = []
        self._subs: set[asyncio.Queue[Optional[ScanProgressEvent]]] = set()
        self.closed = False

    def publish(self, ev: ScanProgressEvent) -> None:
        self.events.append(ev)
        for q in list(self._subs):
            q.put_nowait(ev)

    def close(self) -> None:
        self.closed = True
        for q in list(self._subs):
            q.put_nowait(None)

    async def subscribe(self, after: int = -1) -> AsyncIterator[Optional[ScanProgressEvent]]:
        """Yields replayed events, then live ones; yields None as a heartbeat tick, returns when closed."""
        q: asyncio.Queue[Optional[ScanProgressEvent]] = asyncio.Queue()
        self._subs.add(q)
        try:
            backlog = [e for e in self.events if e.seq > after]
            last = backlog[-1].seq if backlog else after
            for e in backlog:
                yield e
            if self.closed:
                return
            while True:
                try:
                    item = await asyncio.wait_for(q.get(), timeout=15)
                except asyncio.TimeoutError:
                    yield None
                    continue
                if item is None:
                    return
                if item.seq <= last:
                    continue
                last = item.seq
                yield item
        finally:
            self._subs.discard(q)


class ScanManager:
    def __init__(self, settings: Settings, store: ScanStore):
        self.settings = settings
        self.store = store
        self.hubs: dict[str, EventHub] = {}
        self.tasks: dict[str, asyncio.Task] = {}
        self._sem = asyncio.Semaphore(settings.MAX_CONCURRENT_SCANS)

    # ------------------------------------------------------------ public API

    def decide_mode(self, req: ScanRequest) -> tuple[bool, Optional[str]]:
        if req.demo_mode:
            return True, "Demo Mode enabled by the user."
        missing = [n for n, ok in (("NEBIUS_API_KEY", self.settings.has_nebius), ("TAVILY_API_KEY", self.settings.has_tavily)) if not ok]
        if missing:
            return True, f"Missing {' and '.join(missing)} — running deterministic Demo Mode."
        return False, None

    def create(self, req: ScanRequest) -> ScanResult:
        demo, reason = self.decide_mode(req)
        scan = ScanResult(
            id=uuid.uuid4().hex[:12], target_url=req.url, repo=req.repo, status="queued", demo_mode=demo, demo_reason=reason,
            personas=req.personas, viewports=req.viewports(),
            persona_states=[PersonaState(persona=p) for p in req.personas],
        )
        scan.telemetry.model = DEMO_MODEL if demo else (req.model or self.settings.NEBIUS_MODEL)
        self.store.save(scan)
        hub = EventHub()
        self.hubs[scan.id] = hub
        self.tasks[scan.id] = asyncio.create_task(self._run(scan, req, hub))
        return scan

    def hub_for(self, scan_id: str) -> Optional[EventHub]:
        return self.hubs.get(scan_id)

    async def shutdown(self) -> None:
        for t in self.tasks.values():
            t.cancel()
        await asyncio.gather(*self.tasks.values(), return_exceptions=True)

    # ---------------------------------------------------------------- pipeline

    async def _run(self, scan: ScanResult, req: ScanRequest, hub: EventHub) -> None:
        seq = 0

        def emit(kind, message="", *, stage=None, persona=None, latency_ms=None, finding_count=None) -> None:
            nonlocal seq
            if persona is not None:
                st = next((s for s in scan.persona_states if s.persona == persona), None)
                if st:
                    if stage:
                        st.stage = stage
                    if latency_ms is not None:
                        st.latency_ms = latency_ms
                    if finding_count is not None:
                        st.finding_count = finding_count
                    if stage == Stage.error:
                        st.error = message
            hub.publish(ScanProgressEvent(scan_id=scan.id, seq=seq, kind=kind, stage=stage, persona=persona, message=message,
                                          latency_ms=latency_ms, finding_count=finding_count))
            seq += 1

        started = time.perf_counter()
        try:
            async with self._sem:
                scan.status = "running"
                self.store.save(scan)
                emit("scan", "Scan started" + (" (DEMO MODE)" if scan.demo_mode else ""), stage=Stage.queued)
                await asyncio.wait_for(self._pipeline(scan, req, emit), timeout=self.settings.SCAN_TIMEOUT_SEC)
            scan.status = "completed"
            scan.completed_at = utcnow()
            scan.telemetry.total_ms = int((time.perf_counter() - started) * 1000)
            self.store.save(scan)
            emit("complete", f"Scan complete: {scan.telemetry.total_findings} findings", stage=Stage.done, finding_count=scan.telemetry.total_findings)
        except asyncio.TimeoutError:
            await self._fail(scan, emit, f"The scan exceeded the {self.settings.SCAN_TIMEOUT_SEC}s time limit.")
        except (TargetNotAllowed, CrawlError) as exc:
            await self._fail(scan, emit, str(exc))
        except asyncio.CancelledError:
            scan.status, scan.error = "failed", "The scan was cancelled."
            self.store.save(scan)
            emit("error", scan.error, stage=Stage.error)
            raise
        except Exception as exc:  # noqa: BLE001 - last-resort guard, message is redacted
            await self._fail(scan, emit, "Unexpected error: " + redact(type(exc).__name__, self.settings))
        finally:
            hub.close()
            self.tasks.pop(scan.id, None)

    async def _fail(self, scan: ScanResult, emit, message: str) -> None:
        scan.status, scan.error = "failed", redact(message, self.settings)
        scan.completed_at = utcnow()
        for st in scan.persona_states:
            if st.stage not in (Stage.done, Stage.error):
                st.stage, st.error = Stage.error, scan.error
        self.store.save(scan)
        emit("error", scan.error, stage=Stage.error)

    async def _pipeline(self, scan: ScanResult, req: ScanRequest, emit) -> None:
        s, demo = self.settings, scan.demo_mode
        # 1) crawl ------------------------------------------------------------------
        for p in scan.personas:
            emit("persona", "Crawling target", stage=Stage.crawling, persona=p)
        emit("stage", "Crawling target with Playwright", stage=Stage.crawling)
        t0 = time.perf_counter()
        try:
            pages = await crawl_target(req.url, scan.viewports, timeout_sec=min(45, s.SCAN_TIMEOUT_SEC), allow_local=s.ALLOW_LOCAL_TARGETS)
        except TargetNotAllowed:
            raise
        except CrawlError as exc:
            if not demo:
                raise
            note = f"Could not crawl the live target ({exc}); using the built-in sample snapshot instead."
            scan.notes.append(note)
            emit("note", note, stage=Stage.crawling)
            pages = sample_pages(req.url, scan.viewports)
        scan.pages = pages
        scan.telemetry.crawl_ms = int((time.perf_counter() - t0) * 1000)
        self.store.save(scan)

        # 2) personas -----------------------------------------------------------------
        emit("stage", "Dispatching adversarial personas in parallel", stage=Stage.analyzing)
        client = None
        if not demo:
            client = NebiusClient(s.NEBIUS_API_KEY, s.NEBIUS_BASE_URL, s.NEBIUS_MODEL)

        async def on_stage(pid: PersonaId, st: str) -> None:
            emit("persona", "Analyzing snapshot", stage=Stage.analyzing, persona=pid)

        runs: list[PersonaRun] = await run_swarm(scan.personas, pages, client=client, model=req.model, on_stage=on_stage)
        raw: list[RawFinding] = []
        for r in runs:
            scan.telemetry.nebius_latency_ms += r.latency_ms if not demo else 0
            scan.telemetry.nebius_calls += r.calls
            scan.telemetry.prompt_tokens += r.prompt_tokens
            scan.telemetry.completion_tokens += r.completion_tokens
            if r.error:
                note = f"{r.persona.value}: {r.error}"
                scan.notes.append(note)
                emit("persona", r.error, stage=Stage.error, persona=r.persona, latency_ms=r.latency_ms, finding_count=0)
            else:
                emit("persona", f"{len(r.findings)} raw findings", stage=Stage.verifying, persona=r.persona,
                     latency_ms=r.latency_ms, finding_count=len(r.findings))
            raw.extend(r.findings)
        if runs and all(r.error for r in runs):
            raise CrawlError("All personas failed: " + (runs[0].error or "unknown error"))

        # 3) quality filters: ground in evidence -> self-critique -> add deterministic axe-core findings --
        t = scan.telemetry
        if not demo:
            grounded = ground(raw, pages)
            t.grounding_checked, t.grounding_dropped = grounded.checked, len(grounded.dropped)
            raw = grounded.kept
            if grounded.dropped:
                note = f"Evidence check dropped {len(grounded.dropped)} of {grounded.checked} AI findings the page did not support."
                scan.notes.append(note)
                emit("note", note, stage=Stage.verifying)
            if client is not None and any(f.origin == "llm" for f in raw):
                emit("stage", "Self-critique: a skeptical reviewer pass over the findings", stage=Stage.verifying)
                crit = await critique(client, raw, pages, model=req.model)
                raw = crit.kept
                t.critic_reviewed, t.critic_dropped, t.critic_adjusted = crit.reviewed, len(crit.dropped), crit.adjusted
                t.nebius_latency_ms += crit.latency_ms
                t.nebius_calls += crit.calls
                t.prompt_tokens += crit.prompt_tokens
                t.completion_tokens += crit.completion_tokens
                if crit.error:
                    scan.notes.append(crit.error)
                    emit("note", crit.error, stage=Stage.verifying)
                elif crit.dropped or crit.adjusted:
                    note = f"Self-critique dropped {len(crit.dropped)} and re-rated {crit.adjusted} findings."
                    scan.notes.append(note)
                    emit("note", note, stage=Stage.verifying)
        if PersonaId.accessibility_auditor in scan.personas:
            axe = axe_findings(pages)
            t.axe_findings = len(axe)
            raw.extend(axe)
            if axe:
                emit("note", f"axe-core reported {len(axe)} accessibility rule violations", stage=Stage.verifying)
            elif not any(p.axe_ran for p in pages) and any(p.source == "playwright" for p in pages):
                scan.notes.append("axe-core could not run on this page (blocked or failed); accessibility findings come from the AI persona only.")

        # 4) dedupe + verify ---------------------------------------------------------
        merged = deduplicate(raw)
        merged.sort(key=lambda f: (f.severity.rank, -f.confidence))
        emit("stage", f"Verifying {sum(1 for f in merged if f.severity != Severity.low)} findings against live standards", stage=Stage.verifying)
        if demo:
            cites, stats = await verify_demo(merged)
        else:
            verifier = TavilyVerifier(s.TAVILY_API_KEY, s.TAVILY_BASE_URL)
            cites = await verifier.verify(merged)
            stats = verifier.stats
            if stats.errors:
                scan.notes.append(f"Tavily verification failed for {stats.errors} quer{'y' if stats.errors == 1 else 'ies'}; those findings have no citations.")
        scan.telemetry.tavily_queries = stats.queries
        scan.telemetry.tavily_sources = stats.sources

        findings: list[Finding] = []
        for i, f in enumerate(merged):
            c = cites.get(i, [])
            findings.append(Finding(
                id=f"F-{i + 1:03d}", persona=f.persona or scan.personas[0], severity=f.severity, title=f.title[:200], category=f.category[:80],
                affected_element=f.affected_element[:300], description=f.description, repro_steps=f.repro_steps[:12],
                suggested_fix=f.suggested_fix, standards_query=f.standards_query, confidence=f.confidence,
                also_found_by=f.also_found_by, citations=c, verified=bool(c), demo=demo,
                origin=f.origin, evidence_score=f.evidence_score, critic_note=f.critic_note,
            ))
        scan.findings = findings
        t.total_findings = len(findings)
        t.critical = sum(f.severity == Severity.critical for f in findings)
        t.high = sum(f.severity == Severity.high for f in findings)
        t.medium = sum(f.severity == Severity.medium for f in findings)
        t.low = sum(f.severity == Severity.low for f in findings)
        for r in runs:
            if not r.error:
                emit("persona", "Done", stage=Stage.done, persona=r.persona, latency_ms=r.latency_ms,
                     finding_count=sum(1 for f in findings if f.persona == r.persona))
