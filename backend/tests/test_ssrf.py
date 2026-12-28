import pytest

from app.services.crawler import TargetNotAllowed, assert_public_host, validate_target_url


@pytest.mark.parametrize("url", [
    "http://localhost:8000", "http://127.0.0.1", "http://127.1", "http://2130706433", "http://0x7f000001",
    "http://10.0.0.5/admin", "http://172.16.4.1", "http://192.168.1.1", "http://169.254.169.254/latest/meta-data",
    "http://[::1]/", "http://[::ffff:127.0.0.1]/", "http://metadata.google.internal/", "http://foo.localhost",
    "http://100.64.0.1", "http://0.0.0.0", "http://printer.local", "http://user:pw@example.com",
    "ftp://example.com", "file:///etc/passwd", "javascript:alert(1)", "http://", "",
])
def test_blocked(url):
    with pytest.raises(TargetNotAllowed):
        validate_target_url(url)


@pytest.mark.parametrize("url", ["https://example.com", "http://93.184.216.34/path?q=1", "https://sub.domain.io:8443/x"])
def test_allowed(url):
    assert validate_target_url(url) == url


def test_allow_local_flag():
    assert validate_target_url("http://localhost:3000", allow_local=True)
    with pytest.raises(TargetNotAllowed):
        validate_target_url("file:///etc/passwd", allow_local=True)


@pytest.mark.asyncio
async def test_dns_resolution_blocks_private(monkeypatch):
    import socket
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: [(2, 1, 6, "", ("10.1.2.3", 0))])
    with pytest.raises(TargetNotAllowed):
        await assert_public_host("https://evil.example.com")
