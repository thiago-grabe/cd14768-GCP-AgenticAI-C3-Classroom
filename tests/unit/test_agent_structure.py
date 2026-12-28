"""Unit tests for the root agent wiring (Toolbox client mocked)."""

from __future__ import annotations

import importlib
from pathlib import Path
from unittest import mock

STARTER = Path(__file__).resolve().parents[2] / "project" / "starter"


def test_root_agent_uses_prompt_file_model_and_its_tools(starter):
    agent = starter.agent.root_agent
    assert agent.instruction == (STARTER / "agent-prompt.txt").read_text()
    assert agent.model.startswith("gemini-")
    names = [getattr(t, "name", getattr(t, "__name__", "")) for t in agent.tools]
    assert names == ["get-product-price", "search_store_documents", "bird_web_search_agent", "list-products", "get_current_date"]


def test_toolbox_url_can_be_overridden_by_env(toolbox_client, monkeypatch):
    monkeypatch.setenv("TOOLBOX_URL", "http://127.0.0.1:5001")
    for name in [m for m in list(importlib.sys.modules) if m == "starter" or m.startswith("starter.")]:
        del importlib.sys.modules[name]
    with mock.patch("toolbox_core.ToolboxSyncClient", return_value=toolbox_client) as client_cls:
        importlib.import_module("starter")
    client_cls.assert_called_once_with("http://127.0.0.1:5001")


def test_session_service_is_in_memory(starter):
    from google.adk.sessions import InMemorySessionService

    assert isinstance(starter.agent.session_service, InMemorySessionService)


def test_requirements_list_the_three_libraries():
    requirements = (STARTER / "requirements.txt").read_text()
    for package in ("google-adk", "google-cloud-discoveryengine", "toolbox-core"):
        assert package in requirements
