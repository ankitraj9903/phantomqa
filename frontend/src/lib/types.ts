export type PersonaId = "impatient_commuter" | "accessibility_auditor" | "hostile_tester" | "non_native_reader";
export type Severity = "critical" | "high" | "medium" | "low";
export type Stage = "queued" | "crawling" | "analyzing" | "verifying" | "done" | "error";
export type ViewportName = "desktop" | "mobile";

export interface Health {
  status: string;
  version: string;
  live_ready: boolean;
  demo_forced: boolean;
  model: string;
  export_method: "composio" | "github" | "none";
  integrations: { nebius: "live" | "demo"; tavily: "live" | "demo"; composio: "live" | "off"; github: "live" | "off" };
}

export interface ScanRequest {
  url: string;
  repo?: string | null;
  desktop: boolean;
  mobile: boolean;
  demo_mode: boolean;
  personas: PersonaId[];
  model?: string | null;
}

export interface Citation { title: string; url: string; snippet: string; source: "tavily" | "curated" }

export interface Finding {
  id: string;
  persona: PersonaId;
  severity: Severity;
  title: string;
  category: string;
  affected_element: string;
  description: string;
  repro_steps: string[];
  suggested_fix: string;
  standards_query: string;
  confidence: number;
  also_found_by: PersonaId[];
  citations: Citation[];
  verified: boolean;
  demo: boolean;
  exported: boolean;
  issue_url: string | null;
  origin?: "llm" | "rules" | "axe";
  evidence_score?: number | null;
  critic_note?: string;
}

export interface PersonaState { persona: PersonaId; stage: Stage; latency_ms: number; finding_count: number; error: string | null }

export interface CapturedPage {
  viewport: ViewportName;
  width: number;
  height: number;
  url: string;
  final_url: string;
  title: string;
  lang: string | null;
  status: number | null;
  visible_text: string;
  headings: { level: number; text: string; selector: string }[];
  elements: { tag: string; selector: string }[];
  images_missing_alt: { selector: string; src: string }[];
  forms: { selector: string; field_count: number }[];
  console_errors: string[];
  failed_requests: { url: string; status: number }[];
  contrast_issues: { selector: string; text: string; ratio: number; required: number }[];
  horizontal_overflow: boolean;
  load_ms: number;
  source: "playwright" | "sample";
  screenshot_b64: string | null;
}

export interface Telemetry {
  total_findings: number; critical: number; high: number; medium: number; low: number;
  model: string; nebius_latency_ms: number; nebius_calls: number; prompt_tokens: number; completion_tokens: number;
  tavily_queries: number; tavily_sources: number; crawl_ms: number; total_ms: number;
  axe_findings?: number; grounding_checked?: number; grounding_dropped?: number;
  critic_reviewed?: number; critic_dropped?: number; critic_adjusted?: number;
}

export interface ScanResult {
  id: string;
  target_url: string;
  repo: string | null;
  status: "queued" | "running" | "completed" | "failed";
  demo_mode: boolean;
  demo_reason: string | null;
  created_at: string;
  completed_at: string | null;
  personas: PersonaId[];
  viewports: ViewportName[];
  persona_states: PersonaState[];
  pages: CapturedPage[];
  findings: Finding[];
  telemetry: Telemetry;
  notes: string[];
  error: string | null;
}

export interface ScanSummary {
  id: string; target_url: string; repo: string | null; status: ScanResult["status"]; demo_mode: boolean;
  created_at: string; total_findings: number; critical: number; high: number; thumbnail_b64: string | null;
}

export interface ProgressEvent {
  scan_id: string; seq: number; kind: "scan" | "stage" | "persona" | "note" | "complete" | "error";
  stage: Stage | null; persona: PersonaId | null; message: string; latency_ms: number | null; finding_count: number | null; ts: string;
}

export interface ExportItem { finding_id: string; title: string; status: "created" | "failed" | "skipped"; method: string; url: string | null; error: string | null }
export interface ExportResult {
  scan_id: string; repo: string | null; method: string; configured: boolean; created: number; failed: number; skipped: number; items: ExportItem[]; message: string;
}
