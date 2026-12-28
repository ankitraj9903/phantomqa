"""Direct async client for Nebius Token Factory (OpenAI-compatible chat/completions).

No third-party router is involved: requests go straight to
`{NEBIUS_BASE_URL}/chat/completions` with `Authorization: Bearer $NEBIUS_API_KEY`.
"""
from __future__ import annotations

import asyncio
import json
import random
import re
import time
from dataclasses import dataclass, field
from typing import Any, Optional

import httpx
from pydantic import ValidationError

from ..models import RawFinding


class NebiusError(RuntimeError):
    """User-friendly error (never contains the API key)."""

    def __init__(self, message: str, status: Optional[int] = None):
        super().__init__(message)
        self.status = status


class MalformedLLMOutput(NebiusError):
    pass


@dataclass
class ChatResult:
    content: str
    latency_ms: int
    prompt_tokens: int = 0
    completion_tokens: int = 0
    attempts: int = 1


@dataclass
class FindingsResult:
    findings: list[RawFinding]
    latency_ms: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    skipped: int = 0
    calls: int = 0
    model: str = ""
    raw: str = field(default="", repr=False)


# ------------------------------------------------------------------ JSON parsing

_THINK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)
_FENCE_RE = re.compile(r"```(?:json|JSON)?\s*(.*?)```", re.DOTALL)


def extract_json(text: str) -> Any:
    """Parse JSON out of an LLM reply: strips <think> blocks and code fences, then
    scans for the first decodable JSON object/array. Raises ValueError if none."""
    if not text or not text.strip():
        raise ValueError("empty response")
    cleaned = _THINK_RE.sub("", text)
    if "<think>" in cleaned.lower():  # unterminated reasoning block
        cleaned = re.split(r"(?i)<think>", cleaned)[0]
    candidates = [cleaned.strip()]
    candidates += [m.strip() for m in _FENCE_RE.findall(cleaned)]
    decoder = json.JSONDecoder()
    for cand in candidates:
        if not cand:
            continue
        try:
            return json.loads(cand)
        except json.JSONDecodeError:
            pass
        for i, ch in enumerate(cand):
            if ch in "[{":
                try:
                    obj, _ = decoder.raw_decode(cand[i:])
                    return obj
                except json.JSONDecodeError:
                    continue
    raise ValueError("no JSON found in response")


def parse_findings(text: str) -> tuple[list[RawFinding], int]:
    """Return (valid findings, number of skipped invalid items). Raises MalformedLLMOutput."""
    try:
        data = extract_json(text)
    except ValueError as exc:
        raise MalformedLLMOutput(f"The model returned malformed JSON ({exc}).") from exc
    if isinstance(data, dict):
        for key in ("findings", "issues", "results", "bugs"):
            if isinstance(data.get(key), list):
                data = data[key]
                break
        else:
            data = [data] if "title" in data else []
    if not isinstance(data, list):
        raise MalformedLLMOutput("The model returned JSON that is not a list of findings.")
    out: list[RawFinding] = []
    skipped = 0
    for item in data:
        if not isinstance(item, dict):
            skipped += 1
            continue
        try:
            out.append(RawFinding.model_validate(item))
        except ValidationError:
            skipped += 1
    if data and not out:
        raise MalformedLLMOutput("None of the model's findings matched the required schema.")
    return out, skipped


# -------------------------------------------------------------------- HTTP client


class NebiusClient:
    def __init__(
        self,
        api_key: str,
        base_url: str = "https://api.tokenfactory.nebius.com/v1",
        model: str = "nvidia/Llama-3_1-Nemotron-Ultra-253B-v1",
        *,
        timeout: float = 120.0,
        max_retries: int = 3,
        backoff_base: float = 1.0,
        transport: Optional[httpx.AsyncBaseTransport] = None,
    ):
        self._key = api_key.strip()
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout
        self.max_retries = max_retries
        self.backoff_base = backoff_base
        self._transport = transport

    @property
    def url(self) -> str:
        return f"{self.base_url}/chat/completions"

    def _scrub(self, text: str) -> str:
        return text.replace(self._key, "***") if self._key else text

    async def chat(
        self,
        messages: list[dict[str, str]],
        *,
        model: Optional[str] = None,
        temperature: float = 0.2,
        max_tokens: int = 4096,
        json_mode: bool = True,
    ) -> ChatResult:
        payload: dict[str, Any] = {
            "model": model or self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        headers = {"Authorization": f"Bearer {self._key}", "Content-Type": "application/json"}
        started = time.perf_counter()
        last_err: Optional[NebiusError] = None
        async with httpx.AsyncClient(timeout=self.timeout, transport=self._transport) as client:
            for attempt in range(self.max_retries + 1):
                try:
                    resp = await client.post(self.url, json=payload, headers=headers)
                except (httpx.TimeoutException, httpx.TransportError) as exc:
                    last_err = NebiusError(f"Could not reach Nebius Token Factory ({type(exc).__name__}).")
                    await self._sleep(attempt, None)
                    continue
                status = resp.status_code
                if status == 200:
                    try:
                        body = resp.json()
                        content = body["choices"][0]["message"]["content"] or ""
                    except (ValueError, KeyError, IndexError, TypeError):
                        raise NebiusError("Nebius Token Factory returned an unexpected response shape.")
                    usage = body.get("usage") or {}
                    return ChatResult(
                        content=content,
                        latency_ms=int((time.perf_counter() - started) * 1000),
                        prompt_tokens=int(usage.get("prompt_tokens") or 0),
                        completion_tokens=int(usage.get("completion_tokens") or 0),
                        attempts=attempt + 1,
                    )
                if status in (401, 403):
                    raise NebiusError("Nebius rejected the API key (check NEBIUS_API_KEY).", status)
                if status == 404:
                    raise NebiusError(f"Model '{payload['model']}' was not found on Nebius Token Factory.", status)
                if status == 400 and json_mode and "response_format" in resp.text.lower():
                    payload.pop("response_format", None)  # model without JSON mode: retry plain
                    json_mode = False
                    continue
                if status == 429 or status >= 500:
                    last_err = NebiusError(
                        "Nebius Token Factory is rate limiting requests." if status == 429
                        else f"Nebius Token Factory returned a server error ({status}).",
                        status,
                    )
                    await self._sleep(attempt, resp.headers.get("retry-after"))
                    continue
                detail = self._scrub(resp.text[:200])
                raise NebiusError(f"Nebius request failed ({status}): {detail}", status)
        raise last_err or NebiusError("Nebius request failed.")

    async def _sleep(self, attempt: int, retry_after: Optional[str]) -> None:
        if attempt >= self.max_retries:
            return
        delay = self.backoff_base * (2**attempt) + random.uniform(0, self.backoff_base * 0.25)
        if retry_after:
            try:
                delay = max(delay, min(float(retry_after), 30.0))
            except ValueError:
                pass
        await asyncio.sleep(delay)

    async def chat_findings(
        self, system: str, user: str, *, model: Optional[str] = None, max_tokens: int = 4096
    ) -> FindingsResult:
        """Ask for findings JSON; validates with Pydantic; one repair retry on malformed output."""
        messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        total = FindingsResult(findings=[], model=model or self.model)
        for attempt in range(2):
            res = await self.chat(messages, model=model, max_tokens=max_tokens)
            total.latency_ms += res.latency_ms
            total.prompt_tokens += res.prompt_tokens
            total.completion_tokens += res.completion_tokens
            total.calls += 1
            try:
                total.findings, total.skipped = parse_findings(res.content)
                total.raw = res.content
                return total
            except MalformedLLMOutput:
                if attempt == 1:
                    raise
                messages = messages + [
                    {"role": "assistant", "content": res.content[:4000]},
                    {
                        "role": "user",
                        "content": 'Your reply was not valid JSON. Reply again with ONLY a JSON object of the form {"findings": [...]} and nothing else.',
                    },
                ]
        raise MalformedLLMOutput("The model returned malformed JSON.")  # pragma: no cover
