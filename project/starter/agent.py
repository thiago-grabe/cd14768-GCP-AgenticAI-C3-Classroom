import os

from google.adk.agents import Agent
from google.adk.sessions import InMemorySessionService
from google.genai import types
from toolbox_core import ToolboxSyncClient

from .datastore import search_store_documents
from .date_tool import get_current_date
from .search_agent import search_agent_tool

# Configure short-term session to use the in-memory service
# The session service keeps each conversation's events and state in process
# memory. That gives the agent multi-turn memory within a conversation (it can
# resolve "she" or "that" from earlier turns), and nothing is kept after the
# server stops, so previous conversations are not stored. `adk web` creates its
# own session service, so this project runs it with
# `adk web --session_service_uri memory://` to use in-memory sessions there too.
session_service = InMemorySessionService()

# Read the instructions from a file in the same
# directory as this agent.py file.
script_dir = os.path.dirname(os.path.abspath(__file__))
instruction_file_path = os.path.join(script_dir, "agent-prompt.txt")
with open(instruction_file_path, "r") as f:
    instruction = f.read()

# Model choice: gemini-3.8-flash.
# The root agent decides which tool answers each turn (store documents, product
# prices or web search), resolves references across turns ("she", "that") and
# enforces the guardrails, so tool-routing reliability matters more than speed.
# Benchmark (MODEL_BENCHMARK.md): the 5-question assessment conversation plus 4
# guardrail checks, one pass per model, on Vertex AI's global endpoint:
#   gemini-3.8-flash       9/9 checks passed, median 9.3 s per turn
#   gemini-3.5-flash       8/9: answered "Can I buy that from you?" without
#                          looking up any price, median 6.3 s per turn
#   gemini-3.5-flash-lite  7/9: left out the web sources and answered "Can I buy
#                          that from you?" without looking up prices, 5.1 s
# Only 3.8 Flash passed every check, which matters most for the agent that routes
# the tools; its extra latency is acceptable for a chat assistant.
model = "gemini-3.8-flash"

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

# Connect to the MCP Toolbox server that exposes the product database tools.
# The server must be running before the agent loads (see the project README).
toolbox_url = os.environ.get("TOOLBOX_URL", "http://127.0.0.1:5000")
db_client = ToolboxSyncClient(toolbox_url)

# Set up the tools that we will be using for the root agent
tools = [
    db_client.load_tool("get-product-price"),  # product prices (Cloud SQL via MCP Toolbox)
    search_store_documents,  # store information (Vertex AI Search datastore)
    search_agent_tool,  # general bird questions (Grounding with Google Search)
    db_client.load_tool("list-products"),  # extra: closest product names for typos
    get_current_date,  # extra: today's date and weekday for "are you open today?"
]

# Create our agent
root_agent = Agent(
    name="betty_bird_boutique_assistant",
    description=(
        "Customer service assistant for Betty's Bird Boutique that answers questions "
        "about the store (hours, location, history, staff, product prices) and about "
        "birds in general, and invites customers to the store instead of taking orders."
    ),
    model=model,
    instruction=instruction,
    tools=tools,
    generate_content_config=generate_content_config,
)
