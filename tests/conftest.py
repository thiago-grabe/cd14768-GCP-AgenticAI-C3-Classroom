"""Shared fixtures. The agent package lives in project/starter and is imported as
`starter`, the same way `adk web` loads it from the project folder."""

from __future__ import annotations

import importlib
import sys
from pathlib import Path
from unittest import mock

import pytest

REPO = Path(__file__).resolve().parent.parent
PROJECT = REPO / "project"
STARTER = PROJECT / "starter"

if str(PROJECT) not in sys.path:
    sys.path.insert(0, str(PROJECT))


def _purge_starter_modules() -> None:
    for name in list(sys.modules):
        if name == "starter" or name.startswith("starter."):
            del sys.modules[name]


def fake_price_tool(product_name: str) -> str:
    """Look up the price of products sold at the store."""
    return "[]"


fake_price_tool.__name__ = "get-product-price"


@pytest.fixture
def toolbox_client():
    """A mocked ToolboxSyncClient instance whose load_tool returns a plain function."""
    client = mock.MagicMock(name="ToolboxSyncClient()")
    client.load_tool.return_value = fake_price_tool
    return client


@pytest.fixture
def starter(toolbox_client, monkeypatch):
    """Imports the agent package with the Toolbox client mocked (no server needed)."""
    monkeypatch.delenv("TOOLBOX_URL", raising=False)
    _purge_starter_modules()
    with mock.patch("toolbox_core.ToolboxSyncClient", return_value=toolbox_client) as client_cls:
        package = importlib.import_module("starter")
        package.toolbox_client_cls = client_cls
        yield package
    _purge_starter_modules()
