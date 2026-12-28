import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.services import scanner
from app.services.crawler import CrawlError


@pytest.fixture()
def client(tmp_path, monkeypatch):
    async def offline(*a, **k):
        raise CrawlError("offline test")

    monkeypatch.setattr(scanner, "crawl_target", offline)  # force the built-in sample snapshot
    settings = Settings(_env_file=None, DB_PATH=str(tmp_path / "t.db"), NEBIUS_API_KEY="", TAVILY_API_KEY="",
                        COMPOSIO_API_KEY="", GITHUB_TOKEN="")
    with TestClient(create_app(settings)) as c:
        yield c
