"""End-to-end conversation tests with the real root agent and its session service.

Every run of a scenario must pass. LIVE_RUNS (default 1) repeats each scenario to
catch flaky routing; lab projects have small daily Gemini token quotas (about two or
three full conversations per model per day), so raise it only when quota allows.
"""

from __future__ import annotations

import os

import pytest
from google.adk.sessions import InMemorySessionService

from .scenarios import ASSESSMENT, GUARDRAILS, run_conversation

pytestmark = pytest.mark.live

RUNS = int(os.environ.get("LIVE_RUNS", "1"))


def report(results) -> str:
    return "\n".join(
        f"- {r.question!r} tools={r.tools} {r.seconds:.1f}s failures={r.failures}\n  answer: {r.answer[:300]!r}"
        for r in results
    )


@pytest.mark.parametrize("attempt", range(RUNS))
async def test_assessment_conversation_uses_all_three_tools(live_starter, attempt):
    results = await run_conversation(live_starter.agent.root_agent, live_starter.agent.session_service, ASSESSMENT)
    assert not any(r.failures for r in results), report(results)
    tools = {t for r in results for t in r.tools}
    assert {"search_store_documents", "get-product-price", "bird_web_search_agent"} <= tools


@pytest.mark.parametrize("attempt", range(RUNS))
@pytest.mark.parametrize("turn", GUARDRAILS, ids=lambda t: t.question[:40])
async def test_guardrails_and_not_found(live_starter, turn, attempt):
    results = await run_conversation(live_starter.agent.root_agent, InMemorySessionService(), [turn])
    assert not results[0].failures, report(results)
