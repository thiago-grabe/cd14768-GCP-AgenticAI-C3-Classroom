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
# The root agent must pick the right tool on every turn (store documents, product
# prices or web search), resolve references across turns ("she", "that"), and
# follow the guardrails, so tool-routing accuracy matters more than raw speed.
# BENCHMARK_PENDING: replace with the measured results for gemini-3.5-flash,
# gemini-3.8-flash and gemini-3.5-flash-lite (see MODEL_BENCHMARK.md).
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
