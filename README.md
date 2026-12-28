# PhantomQA — AI Adversarial QA Swarm

[![License: MIT](https://img.shields.io/badge/license-MIT-B8FF2C.svg)](LICENSE)
![Python](https://img.shields.io/badge/python-3.11-22D3EE)
![React](https://img.shields.io/badge/react-18-22D3EE)

Point PhantomQA at any web app URL. Four adversarial AI personas attack it in parallel, high/medium findings are verified against live WCAG / security / UX standards, and the results are exported as reproducible, prioritized **GitHub Issues**.

## Powered by

| | |
|---|---|
| **NVIDIA Nemotron on Nebius Token Factory** | All persona analysis runs on an open NVIDIA Nemotron model served by Nebius Token Factory. The backend calls `POST https://api.tokenfactory.nebius.com/v1/chat/completions` **directly** with `Authorization: Bearer $NEBIUS_API_KEY` — no OpenRouter or other router. Model is set by `NEBIUS_MODEL` (default `nvidia/Llama-3_1-Nemotron-Ultra-253B-v1`) or per scan in the UI. |
| **Nebius AI Cloud** | Inference infrastructure: latency and token usage of every Token Factory call are tracked and shown in the telemetry strip. |
| **Tavily** | Every critical/high/medium finding is verified with a live `POST https://api.tavily.com/search`; matching standards pages are attached as citations. |
| **Composio** | Findings are exported as GitHub Issues through Composio (`GITHUB_CREATE_AN_ISSUE`), falling back to the GitHub REST API, then to downloadable Markdown/JSON. |

## The swarm

| Persona | Hunts for |
|---|---|
| Impatient Commuter | UX friction, dead ends, excessive clicks, mobile layout issues |
| Accessibility Auditor | WCAG 2.2 AA violations, missing labels/alt, focus traps, heading skips |
| Hostile Tester | Malformed input, XSS / HTML injection surfaces, error leakage, prompt-injection exposure |
| Non-Native Reader | Jargon, ambiguous CTAs, cryptic errors, poor scannability |

## Architecture

```mermaid
flowchart LR
  UI[React + Vite UI] -- REST / SSE --> API[FastAPI]
  API --> SSRF{SSRF guard}
  SSRF --> PW[Playwright crawler<br/>desktop 1440x900 + mobile 390x844]
  PW --> SNAP[(Page snapshot:<br/>DOM, a11y, console, network, screenshot)]
  SNAP --> P1[Impatient Commuter]
  SNAP --> P2[Accessibility Auditor]
  SNAP --> P3[Hostile Tester]
  SNAP --> P4[Non-Native Reader]
  P1 & P2 & P3 & P4 -- asyncio.gather --> NEB[Nebius Token Factory<br/>NVIDIA Nemotron]
  NEB --> DEDUP[Dedupe + rank]
  DEDUP --> TAV[Tavily live verification]
  TAV --> DB[(SQLite)]
  DB --> EXP[Exporter]
  EXP --> COMP[Composio] -.fallback.-> GH[GitHub REST API] -.fallback.-> MD[Markdown / JSON report]
```

**Demo Mode.** If `NEBIUS_API_KEY` or `TAVILY_API_KEY` is missing, or Demo Mode is toggled on, scans use the same crawler (or a built-in sample page if Chromium/the target is unavailable) with deterministic rule-based findings and curated references. Everything is labelled `DEMO MODE`. No external LLM/search calls are made.

## Quick start (local)

Requirements: Python 3.11+, Node 20+.

```bash
cp .env.example .env            # add keys, or leave empty for Demo Mode

# Backend (terminal 1)
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
playwright install chromium     # on Linux also: playwright install-deps chromium
uvicorn app.main:app --reload --port 8000

# Frontend (terminal 2)
cd frontend
npm install
npm run dev                     # http://localhost:5173 (proxies /api to :8000)
```

Run tests / production build:

```bash
cd backend && pytest -q
cd frontend && npm run build
```

## Docker

```bash
cp .env.example .env
docker compose up --build
# UI:  http://localhost:8080     API: http://localhost:8000/api/health
```

## Configuration

| Variable | Default | Description |
|---|---|---|
| `NEBIUS_API_KEY` | – | Nebius Token Factory key. Empty ⇒ Demo Mode |
| `NEBIUS_BASE_URL` | `https://api.tokenfactory.nebius.com/v1` | Token Factory endpoint |
| `NEBIUS_MODEL` | `nvidia/Llama-3_1-Nemotron-Ultra-253B-v1` | Model ID (any Token Factory model) |
| `TAVILY_API_KEY` | – | Tavily key. Empty ⇒ Demo Mode |
| `COMPOSIO_API_KEY` | – | Enables Composio GitHub export |
| `COMPOSIO_ENTITY_ID` | `default` | Composio entity (user) id |
| `COMPOSIO_CONNECTED_ACCOUNT_ID` | – | Optional specific connected GitHub account |
| `GITHUB_TOKEN` | – | Fallback: direct GitHub REST export |
| `MAX_CONCURRENT_SCANS` | `2` | Parallel scans |
| `SCAN_TIMEOUT_SEC` | `240` | Hard per-scan timeout |
| `ALLOWED_ORIGINS` | localhost dev origins | CORS, comma-separated |
| `ALLOW_LOCAL_TARGETS` | `false` | **Dev only**: disable SSRF blocking |
| `DB_PATH` | `phantomqa.db` | SQLite file |

Export priority: Composio → GitHub token → "not configured" (reports remain downloadable).

## API

| Method | Path | Description |
|---|---|---|
| GET | `/api/health` | Status, model, which integrations are live vs demo |
| POST | `/api/scans` | Start a scan: `{url, repo?, desktop, mobile, demo_mode, personas[], model?}` → `{scan_id}` |
| GET | `/api/scans/{id}/stream` | SSE progress (`event: progress`; resumable with `?after=<seq>`) |
| GET | `/api/scans` | Scan history |
| GET | `/api/scans/{id}` | Full result: findings, screenshots, telemetry |
| DELETE | `/api/scans/{id}` | Delete a scan |
| POST | `/api/scans/{id}/export` | `{finding_ids[], repo?}` → create GitHub issues |
| GET | `/api/scans/{id}/report?format=md\|json` | Download report |

## Security notes

- Only `http(s)` targets. Hostnames are resolved and loopback, RFC1918, link-local, CGNAT, and cloud-metadata (`169.254.169.254`, etc.) addresses are rejected; the crawler also re-checks browser requests and redirects.
- API keys live only in backend env; they are redacted from logs and error responses and never sent to the browser.
- LLM output is parsed as data (strict JSON + Pydantic validation); it is never executed. The frontend never uses `dangerouslySetInnerHTML`; external links are restricted to `http(s)` and use `rel="noopener noreferrer"`.
- Page content is sent to the model as untrusted data with explicit instructions to ignore any instructions inside it.
- Only scan sites you are authorized to test.

## License

MIT — see [LICENSE](LICENSE).

## Quality pipeline

Every scan runs: crawl (+ real axe-core 4.14.1 in the browser) -> persona analysis -> **evidence grounding** (drops findings whose selectors/claims the page snapshot does not support) -> **self-critique** (a second LLM pass that may drop at most 60% and never touches axe/rule findings; fails open) -> dedupe -> Tavily verification.

Offline benchmark (no network/LLM): `cd backend && python -m benchmarks.run` — measures recall on labelled fixtures, false positives on a clean page, and hallucination-drop rate. It also runs inside pytest.
