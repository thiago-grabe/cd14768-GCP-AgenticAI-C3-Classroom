"""Unit tests for the grounding-sources callback, using real ADK/genai types."""

from __future__ import annotations

from google.adk.models import LlmResponse
from google.genai import types


def grounded_response(*webs, text="Budgies eat seed mixes, pellets and fresh vegetables.", partial=False):
    return LlmResponse(
        content=types.Content(role="model", parts=[types.Part(text=text)]),
        grounding_metadata=types.GroundingMetadata(
            grounding_chunks=[types.GroundingChunk(web=types.GroundingChunkWeb(**w)) for w in webs]
        ),
        partial=partial,
    )


def test_sources_are_appended_as_a_text_part(starter):
    callback = starter.search_agent.append_grounding_sources
    response = grounded_response(
        {"uri": "https://example.org/a", "title": "audubon.org"},
        {"uri": "https://example.org/a", "title": "audubon.org"},  # duplicate
        {"uri": "https://example.org/b", "domain": "vet.example"},
    )
    result = callback(None, response)
    assert result is response
    assert result.content.parts[-1].text == (
        "\n\nSources:\n- audubon.org: https://example.org/a\n- vet.example: https://example.org/b"
    )


def test_partial_and_ungrounded_responses_are_left_unchanged(starter):
    callback = starter.search_agent.append_grounding_sources
    assert callback(None, grounded_response({"uri": "https://x"}, partial=True)) is None
    assert callback(None, LlmResponse(content=types.Content(role="model", parts=[types.Part(text="hi")]))) is None
    assert callback(None, grounded_response()) is None
    assert callback(None, LlmResponse()) is None


def test_search_agent_only_has_the_google_search_tool(starter):
    agent = starter.search_agent.search_agent
    assert [type(t).__name__ for t in agent.tools] == ["GoogleSearchTool"]
    assert agent.after_model_callback is starter.search_agent.append_grounding_sources
