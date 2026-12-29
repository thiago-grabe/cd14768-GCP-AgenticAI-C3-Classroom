import os
from typing import Optional

from google.adk.agents import Agent
from google.adk.agents.callback_context import CallbackContext
from google.adk.models import LlmResponse
from google.adk.tools import google_search
from google.adk.tools.agent_tool import AgentTool
from google.genai import types

# Definition of an agent tool that accesses Grounding with Google Search

# Read the instructions from a file in the same
# directory as this file.
script_dir = os.path.dirname(os.path.abspath(__file__))
instruction_file_path = os.path.join(script_dir, "search-prompt.txt")
with open(instruction_file_path, "r") as f:
    instruction = f.read()

# Model choice: gemini-3.5-flash-lite.
# This agent runs one grounded Google Search and summarizes the results: a narrow
# task where latency matters most, because the customer waits for it inside a
# root-agent turn. Benchmark (MODEL_BENCHMARK.md, 3 general bird questions): all
# three models returned grounded answers with sources (3/3) of similar length;
# median latency was 3.0 s for gemini-3.5-flash-lite, 7.3 s for gemini-3.5-flash
# and 13.0 s for gemini-3.8-flash. Flash-Lite is also the cheapest, and it uses a
# separate quota from the root agent's model.
model = "gemini-3.5-flash-lite"

# Lab projects have low per-minute Gemini quotas. Retry rate-limit (429) and
# transient server errors with exponential backoff instead of failing the turn.
generate_content_config = types.GenerateContentConfig(
    http_options=types.HttpOptions(
        retry_options=types.HttpRetryOptions(
            attempts=8,
            initial_delay=2.0,
            max_delay=60.0,
            exp_base=2.0,
            http_status_codes=[429, 500, 503],
        )
    )
)


# Number of web sources listed after an answer; enough for attribution while keeping
# the text passed back to the root agent (and its token cost) small.
MAX_SOURCES = 5


def append_grounding_sources(
    callback_context: CallbackContext, llm_response: LlmResponse
) -> Optional[LlmResponse]:
    """Appends the web pages used for grounding to the search agent's answer.

    AgentTool only passes the sub-agent's final text back to the root agent, and
    drops the grounding metadata. Adding the sources to the text is what lets the
    root agent show the customer where the answer came from.

    Args:
        callback_context: The ADK callback context (unused).
        llm_response: The model response, including grounding metadata from Google Search.

    Returns:
        The response with a "Sources:" list appended, or None to keep the response
        unchanged when there is nothing to add.
    """
    if llm_response.partial or not llm_response.content or not llm_response.content.parts:
        return None
    metadata = llm_response.grounding_metadata
    if not metadata or not metadata.grounding_chunks:
        return None

    lines = []
    seen_uris = set()
    for chunk in metadata.grounding_chunks[:MAX_SOURCES]:
        web = chunk.web
        if web and web.uri and web.uri not in seen_uris:
            seen_uris.add(web.uri)
            lines.append(f"- {web.title or web.domain or 'Web source'}: {web.uri}")
    if not lines:
        return None

    llm_response.content.parts.append(types.Part(text="\n\nSources:\n" + "\n".join(lines)))
    return llm_response


# The google_search tool must be the only tool of its agent, so it lives in this
# dedicated agent, which the root agent uses as a tool through AgentTool.
search_agent = Agent(
    name="bird_web_search_agent",
    description=(
        "Answers general questions about birds (species, diet, care, behavior, health "
        "and current trends) using Grounding with Google Search, and lists its web sources."
    ),
    model=model,
    instruction=instruction,
    tools=[google_search],
    after_model_callback=append_grounding_sources,
    generate_content_config=generate_content_config,
)

search_agent_tool = AgentTool(agent=search_agent)
