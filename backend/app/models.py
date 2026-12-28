"""Strict Pydantic v2 schemas shared by the API, services and the store."""
from __future__ import annotations

import re
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class PersonaId(str, Enum):
    impatient_commuter = "impatient_commuter"
    accessibility_auditor = "accessibility_auditor"
    hostile_tester = "hostile_tester"
    non_native_reader = "non_native_reader"


class Severity(str, Enum):
    critical = "critical"
    high = "high"
    medium = "medium"
    low = "low"

    @property
    def rank(self) -> int:
        return {"critical": 0, "high": 1, "medium": 2, "low": 3}[self.value]


class Stage(str, Enum):
    queued = "queued"
    crawling = "crawling"
    analyzing = "analyzing"
    verifying = "verifying"
    done = "done"
    error = "error"


ViewportName = Literal["desktop", "mobile"]

REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
MODEL_RE = re.compile(r"^[A-Za-z0-9_.\-/:]{2,128}$")


class ScanRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    url: str = Field(min_length=3, max_length=2048)
    repo: Optional[str] = None
    desktop: bool = True
    mobile: bool = True
    demo_mode: bool = False
    personas: list[PersonaId] = Field(default_factory=lambda: list(PersonaId))
    model: Optional[str] = None

    @field_validator("url")
    @classmethod
    def _url(cls, v: str) -> str:
        if "://" not in v:
            v = "https://" + v
        if not v.lower().startswith(("http://", "https://")):
            raise ValueError("Only http:// and https:// URLs are supported")
        return v

    @field_validator("repo")
    @classmethod
    def _repo(cls, v: Optional[str]) -> Optional[str]:
        if v is None or v == "":
            return None
        if not REPO_RE.match(v):
            raise ValueError("Repository must look like owner/repo")
        return v

    @field_validator("model")
    @classmethod
    def _model(cls, v: Optional[str]) -> Optional[str]:
        if v is None or v == "":
            return None
        if not MODEL_RE.match(v):
            raise ValueError("Invalid model id")
        return v

    @field_validator("personas")
    @classmethod
    def _personas(cls, v: list[PersonaId]) -> list[PersonaId]:
        if not v:
            raise ValueError("Select at least one persona")
        return list(dict.fromkeys(v))

    def viewports(self) -> list[ViewportName]:
        out: list[ViewportName] = []
        if self.desktop:
            out.append("desktop")
        if self.mobile:
            out.append("mobile")
        return out


class InteractiveElement(BaseModel):
    model_config = ConfigDict(extra="ignore")
    tag: str
    selector: str
    label: str = ""
    text: str = ""
    role: Optional[str] = None
    type: Optional[str] = None
    name: Optional[str] = None
    placeholder: Optional[str] = None
    autocomplete: Optional[str] = None
    href: Optional[str] = None
    required: bool = False
    disabled: bool = False
    tabindex: Optional[int] = None
    maxlength: Optional[int] = None
    pattern: Optional[str] = None
    aria: dict[str, str] = Field(default_factory=dict)
    width: float = 0
    height: float = 0


class Heading(BaseModel):
    model_config = ConfigDict(extra="ignore")
    level: int
    text: str
    selector: str = ""


class MissingAlt(BaseModel):
    model_config = ConfigDict(extra="ignore")
    selector: str
    src: str = ""


class FormClue(BaseModel):
    model_config = ConfigDict(extra="ignore")
    selector: str
    action: str = ""
    method: str = "get"
    field_count: int = 0
    novalidate: bool = False
    has_submit: bool = True
    fields: list[str] = Field(default_factory=list)


class ContrastIssue(BaseModel):
    model_config = ConfigDict(extra="ignore")
    selector: str
    text: str = ""
    ratio: float
    required: float
    fg: str = ""
    bg: str = ""


class FailedRequest(BaseModel):
    url: str
    status: int


class AxeNode(BaseModel):
    model_config = ConfigDict(extra="ignore")
    selector: str = ""
    html: str = ""
    summary: str = ""


class AxeViolation(BaseModel):
    """One axe-core rule violation (https://github.com/dequelabs/axe-core) on a page."""

    model_config = ConfigDict(extra="ignore")
    id: str
    impact: Optional[str] = None
    help: str = ""
    help_url: str = ""
    tags: list[str] = Field(default_factory=list)
    nodes: list[AxeNode] = Field(default_factory=list)


class CapturedPage(BaseModel):
    model_config = ConfigDict(extra="ignore")
    viewport: ViewportName
    width: int
    height: int
    url: str
    final_url: str = ""
    title: str = ""
    lang: Optional[str] = None
    status: Optional[int] = None
    meta_viewport: Optional[str] = None
    visible_text: str = ""
    headings: list[Heading] = Field(default_factory=list)
    elements: list[InteractiveElement] = Field(default_factory=list)
    images_missing_alt: list[MissingAlt] = Field(default_factory=list)
    forms: list[FormClue] = Field(default_factory=list)
    console_errors: list[str] = Field(default_factory=list)
    failed_requests: list[FailedRequest] = Field(default_factory=list)
    contrast_issues: list[ContrastIssue] = Field(default_factory=list)
    horizontal_overflow: bool = False
    axe_violations: list[AxeViolation] = Field(default_factory=list)
    axe_ran: bool = False
    load_ms: int = 0
    source: Literal["playwright", "sample"] = "playwright"
    screenshot_b64: Optional[str] = None


class VerifiedCitation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str
    url: str
    snippet: str = ""
    source: Literal["tavily", "curated"] = "tavily"


class RawFinding(BaseModel):
    """Lenient shape produced by an LLM / rules; normalised into Finding."""

    model_config = ConfigDict(extra="ignore")
    persona: Optional[PersonaId] = None
    severity: Severity = Severity.medium
    title: str = Field(min_length=3, max_length=200)
    category: str = "general"
    affected_element: str = ""
    description: str = ""
    repro_steps: list[str] = Field(default_factory=list)
    suggested_fix: str = ""
    standards_query: str = ""
    confidence: float = 0.6
    also_found_by: list[PersonaId] = Field(default_factory=list)
    origin: Literal["llm", "rules", "axe"] = "llm"
    evidence_score: Optional[float] = None
    critic_note: str = ""

    @field_validator("severity", mode="before")
    @classmethod
    def _sev(cls, v: Any) -> Any:
        if isinstance(v, str):
            v = v.strip().lower()
            return {"major": "high", "minor": "low", "moderate": "medium", "blocker": "critical"}.get(v, v)
        return v

    @field_validator("persona", mode="before")
    @classmethod
    def _persona(cls, v: Any) -> Any:
        if isinstance(v, str):
            return v.strip().lower().replace(" ", "_").replace("-", "_") or None
        return v

    @field_validator("repro_steps", mode="before")
    @classmethod
    def _steps(cls, v: Any) -> Any:
        if v is None:
            return []
        if isinstance(v, str):
            return [s.strip() for s in re.split(r"\n+", v) if s.strip()]
        if isinstance(v, list):
            return [str(s) for s in v]
        return v

    @field_validator("confidence", mode="before")
    @classmethod
    def _conf(cls, v: Any) -> Any:
        try:
            f = float(v)
        except (TypeError, ValueError):
            return 0.6
        if f > 1:
            f = f / 100.0
        return max(0.0, min(1.0, f))

    @field_validator("category", "affected_element", "description", "suggested_fix", "standards_query", mode="before")
    @classmethod
    def _str(cls, v: Any) -> Any:
        return "" if v is None else str(v)


class Finding(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    persona: PersonaId
    severity: Severity
    title: str
    category: str = "general"
    affected_element: str = ""
    description: str = ""
    repro_steps: list[str] = Field(default_factory=list)
    suggested_fix: str = ""
    standards_query: str = ""
    confidence: float = 0.6
    also_found_by: list[PersonaId] = Field(default_factory=list)
    citations: list[VerifiedCitation] = Field(default_factory=list)
    verified: bool = False
    demo: bool = False
    exported: bool = False
    issue_url: Optional[str] = None
    origin: Literal["llm", "rules", "axe"] = "llm"
    evidence_score: Optional[float] = None
    critic_note: str = ""


class PersonaState(BaseModel):
    persona: PersonaId
    stage: Stage = Stage.queued
    latency_ms: int = 0
    finding_count: int = 0
    error: Optional[str] = None


class ScanProgressEvent(BaseModel):
    scan_id: str
    seq: int
    kind: Literal["scan", "stage", "persona", "note", "complete", "error"]
    stage: Optional[Stage] = None
    persona: Optional[PersonaId] = None
    message: str = ""
    latency_ms: Optional[int] = None
    finding_count: Optional[int] = None
    ts: datetime = Field(default_factory=utcnow)


class Telemetry(BaseModel):
    total_findings: int = 0
    critical: int = 0
    high: int = 0
    medium: int = 0
    low: int = 0
    model: str = ""
    nebius_latency_ms: int = 0
    nebius_calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    tavily_queries: int = 0
    tavily_sources: int = 0
    crawl_ms: int = 0
    total_ms: int = 0
    axe_findings: int = 0
    grounding_checked: int = 0
    grounding_dropped: int = 0
    critic_reviewed: int = 0
    critic_dropped: int = 0
    critic_adjusted: int = 0


ScanStatus = Literal["queued", "running", "completed", "failed"]


class ScanResult(BaseModel):
    id: str
    target_url: str
    repo: Optional[str] = None
    status: ScanStatus = "queued"
    demo_mode: bool = False
    demo_reason: Optional[str] = None
    created_at: datetime = Field(default_factory=utcnow)
    completed_at: Optional[datetime] = None
    personas: list[PersonaId] = Field(default_factory=list)
    viewports: list[ViewportName] = Field(default_factory=list)
    persona_states: list[PersonaState] = Field(default_factory=list)
    pages: list[CapturedPage] = Field(default_factory=list)
    findings: list[Finding] = Field(default_factory=list)
    telemetry: Telemetry = Field(default_factory=Telemetry)
    notes: list[str] = Field(default_factory=list)
    error: Optional[str] = None


class ScanSummary(BaseModel):
    id: str
    target_url: str
    repo: Optional[str] = None
    status: ScanStatus
    demo_mode: bool
    created_at: datetime
    total_findings: int = 0
    critical: int = 0
    high: int = 0
    thumbnail_b64: Optional[str] = None


class ExportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    finding_ids: Optional[list[str]] = None  # None / empty => all findings
    repo: Optional[str] = None  # overrides the scan's repo

    @field_validator("repo")
    @classmethod
    def _repo(cls, v: Optional[str]) -> Optional[str]:
        if v is None or v == "":
            return None
        if not REPO_RE.match(v):
            raise ValueError("Repository must look like owner/repo")
        return v


class ExportItem(BaseModel):
    finding_id: str
    title: str
    status: Literal["created", "failed", "skipped"]
    method: Literal["composio", "github", "none"] = "none"
    url: Optional[str] = None
    error: Optional[str] = None


class ExportResult(BaseModel):
    scan_id: str
    repo: Optional[str] = None
    method: Literal["composio", "github", "none"] = "none"
    configured: bool = False
    created: int = 0
    failed: int = 0
    skipped: int = 0
    items: list[ExportItem] = Field(default_factory=list)
    message: str = ""
