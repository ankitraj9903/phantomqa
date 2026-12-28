# PhantomQA

**PhantomQA** is an AI adversarial QA swarm for testing websites through the eyes of four distinct users. Each persona explores a target experience, reports friction and defects with reproducible evidence, and helps teams catch issues before real users do.

## Project overview

The swarm coordinates four adversarial AI user personas:

- **Impatient Commuter** — moves quickly, uses a small screen, and tests whether key journeys still work when attention and time are limited.
- **Accessibility Auditor** — probes keyboard navigation, focus behavior, labels, contrast, semantic structure, and other accessibility barriers.
- **Hostile Tester** — deliberately tries unexpected inputs, broken flows, edge cases, and security-relevant interactions.
- **Non-Native Reader** — checks whether instructions, labels, and error messages remain understandable for readers with varied English proficiency.

PhantomQA is a hackathon project scaffold. The runtime, browser-worker orchestration, and integrations will be added as the project is built.

## Architecture

The planned runtime uses direct calls to **Nebius Token Factory** with **NVIDIA Nemotron** (or other NVIDIA open-source models) to plan and reason through persona-driven tests. **Nebius AI Cloud** will host scalable **Playwright** browser workers that exercise target sites. **Tavily** will provide live lookups for WCAG guidance and security verification, while **Composio** will automate GitHub Issue creation for actionable findings.

```text
Persona swarm → Nebius Token Factory (NVIDIA models)
             → Nebius AI Cloud (Playwright workers)
             → Tavily (live WCAG/security verification)
             → Composio (GitHub Issues)
```

## Setup

The integration values below are placeholders. Add your own credentials to a local `.env` file and keep it out of version control.

```dotenv
NEBIUS_API_KEY=
TAVILY_API_KEY=
COMPOSIO_API_KEY=
GITHUB_TOKEN=
```

Copy `.env.example` to `.env`, then fill in the values for the services you configure. Do not commit `.env`.

## Quickstart

```bash
git clone https://github.com/ankitraj9903/phantomqa.git
cd phantomqa
python -m venv .venv
```

Activate the environment and create your local environment file:

```bash
# macOS / Linux
source .venv/bin/activate
cp .env.example .env
```

```powershell
# Windows PowerShell
.\.venv\Scripts\Activate.ps1
Copy-Item .env.example .env
```

Fill in the service keys you have. This repository currently contains the project scaffold; a runnable QA command will be documented when the runtime is added.

## Hackathon submission

PhantomQA is being developed for the **Nebius AI Builder Hackathon (March 2027)**.
