"""Live test setup: requires a passing credential preflight and the app env."""

from __future__ import annotations

import importlib
import os
import subprocess
import sys
from pathlib import Path

import pytest
from dotenv import dotenv_values

REPO = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="session", autouse=True)
def live_environment():
    result = subprocess.run([str(REPO / "scripts/gcp/preflight.sh")], capture_output=True, text=True)
    if result.returncode != 0:
        pytest.fail(f"preflight failed, refusing to call GCP:\n{result.stderr or result.stdout}")
    # Same values adk web would load from project/.env (shell exports win).
    for key, value in dotenv_values(REPO / "project" / ".env").items():
        os.environ.setdefault(key, value or "")
    yield


@pytest.fixture(scope="session")
def live_starter(live_environment):
    """The real agent package, connected to the running Toolbox server."""
    sys.path.insert(0, str(REPO / "project"))
    return importlib.import_module("starter")
