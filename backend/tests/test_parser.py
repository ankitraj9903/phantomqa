import httpx
import pytest

from app.services.nebius_client import MalformedLLMOutput, NebiusClient, NebiusError, extract_json, parse_findings

F = '{"persona":"hostile_tester","severity":"HIGH","title":"XSS in search","category":"xss","affected_element":"#q","description":"d","repro_steps":["a","b"],"suggested_fix":"encode","standards_query":"OWASP XSS","confidence":85}'


def test_plain_array():
    out, skipped = parse_findings(f"[{F}]")
    assert len(out) == 1 and out[0].severity.value == "high" and out[0].confidence == 0.85 and skipped == 0


def test_fenced_object_with_think_block():
    text = f"<think>let me think {{not json}}</think>\nHere you go:\n```json\n{{\"findings\": [{F}]}}\n```\nDone."
    out, _ = parse_findings(text)
    assert out[0].title == "XSS in search"


def test_prose_wrapped_and_invalid_items_skipped():
    out, skipped = parse_findings(f'Result: {{"findings": [{F}, {{"title": "x"}}, 5]}} thanks')
    assert len(out) == 1 and skipped == 2


def test_string_repro_steps_and_aliases():
    out, _ = parse_findings('[{"title":"Hard to read","severity":"major","persona":"Non-Native Reader","repro_steps":"one\\ntwo"}]')
    assert out[0].severity.value == "high" and out[0].persona.value == "non_native_reader" and out[0].repro_steps == ["one", "two"]


@pytest.mark.parametrize("bad", ["", "I cannot help", "{\"a\": ", '"just a string"', '[{"title":"x"}]'])
def test_malformed(bad):
    if bad == "":
        with pytest.raises(ValueError):
            extract_json(bad)
    else:
        with pytest.raises(MalformedLLMOutput):
            parse_findings(bad)


def test_empty_list_is_valid():
    assert parse_findings("[]") == ([], 0)


def _client(handler, **kw):
    return NebiusClient("sk-test-secret", backoff_base=0.001, transport=httpx.MockTransport(handler), **kw)


@pytest.mark.asyncio
async def test_direct_endpoint_auth_retry_and_usage():
    calls = []

    def handler(req: httpx.Request):
        calls.append(req)
        if len(calls) == 1:
            return httpx.Response(429, headers={"retry-after": "0"})
        if len(calls) == 2:
            return httpx.Response(503)
        return httpx.Response(200, json={"choices": [{"message": {"content": f"[{F}]"}}], "usage": {"prompt_tokens": 11, "completion_tokens": 7}})

    res = await _client(handler, model="nvidia/test-model").chat_findings("sys", "user")
    assert str(calls[0].url) == "https://api.tokenfactory.nebius.com/v1/chat/completions"
    assert calls[0].headers["authorization"] == "Bearer sk-test-secret"
    assert b"nvidia/test-model" in calls[0].content
    assert len(calls) == 3 and res.prompt_tokens == 11 and res.completion_tokens == 7 and res.latency_ms >= 0
    assert res.findings[0].title == "XSS in search"


@pytest.mark.asyncio
async def test_malformed_then_repair():
    seq = iter(["not json at all", f"[{F}]"])
    c = _client(lambda r: httpx.Response(200, json={"choices": [{"message": {"content": next(seq)}}]}))
    res = await c.chat_findings("s", "u")
    assert res.calls == 2 and len(res.findings) == 1


@pytest.mark.asyncio
async def test_auth_error_is_friendly_and_not_retried():
    n = []
    c = _client(lambda r: (n.append(1), httpx.Response(401, text="bad sk-test-secret"))[1])
    with pytest.raises(NebiusError) as e:
        await c.chat_findings("s", "u")
    assert "sk-test-secret" not in str(e.value) and len(n) == 1


@pytest.mark.asyncio
async def test_gives_up_after_retries():
    c = _client(lambda r: httpx.Response(500), max_retries=2)
    with pytest.raises(NebiusError):
        await c.chat([{"role": "user", "content": "x"}])
