"""The server answers only this computer's own pages, never another website."""
import asyncio

import httpx
import pytest

from app import main


def call(method="GET", path="/ablage-version", host="127.0.0.1:8000", **headers):
    async def run():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url=f"http://{host}") as c:
            return (await c.request(method, path, headers={k.replace("_", "-"): v for k, v in headers.items()})).status_code
    return asyncio.run(run())


@pytest.mark.parametrize("kwargs", [
    {"host": "evil.example:8000"}, {"origin": "https://evil.example"}, {"origin": "null"}, {"origin": "http://127.0.0.1:9999"},
    {"sec_fetch_site": "cross-site", "sec_fetch_mode": "no-cors"},
    {"method": "POST", "path": "/api/sync", "origin": "https://evil.example"},
    {"method": "POST", "path": "/api/sync", "sec_fetch_site": "cross-site", "sec_fetch_mode": "navigate"}])
def test_other_websites_are_refused(kwargs):
    assert call(**kwargs) == 403


@pytest.mark.parametrize("kwargs", [
    {}, {"host": "localhost:8000"}, {"origin": "http://127.0.0.1:8000"}, {"origin": "http://127.0.0.1:8787"},
    {"sec_fetch_site": "cross-site", "sec_fetch_mode": "navigate"}])
def test_own_pages_and_links_work(kwargs):
    assert call(**kwargs) == 200
