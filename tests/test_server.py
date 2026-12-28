import logging

import pytest

from autosphere_mcp import server


def test_main_runs_stdio_server_and_quiets_httpx(monkeypatch):
    ran = []
    monkeypatch.setattr(server.server, "run", lambda: ran.append(True))
    server.main()
    assert ran == [True]
    assert logging.getLogger("httpx").level == logging.WARNING


@pytest.mark.parametrize(
    "query,model,version,match",
    [("ID.3", "ID.3", "Pro", True), ("id3", "ID.3", "", True), ("Megane E-Tech", "Megane", "E-Tech EV60", True),
     ("ID.4", "ID.3", "", False), ("", "ID.3", "", False), ("Spring", "Spring", None, True)],
)
def test_model_matches(query, model, version, match):
    assert server.model_matches(query, {"model": model, "version": version}) is match


def test_tools_are_read_only():
    import asyncio

    tools = asyncio.run(server.server.list_tools())
    assert {t.name for t in tools} == {"search_cars", "get_car", "list_dealers"}
    assert all(t.annotations.read_only_hint for t in tools)
