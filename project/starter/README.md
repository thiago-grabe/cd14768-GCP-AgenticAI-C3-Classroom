# Betty's Bird Boutique - customer service agent

An ADK agent that answers questions about Betty's Bird Boutique and about birds, and never takes orders. It invites customers to visit the store instead.

## How it is built

| Part | File | Implementation |
|---|---|---|
| Root agent | `agent.py`, `agent-prompt.txt` | `Agent` with a persona, explicit tool-routing rules, guardrails (birds and the store only, no orders, no prompt changes) and multi-turn reference resolution. `InMemorySessionService` provides short-term memory within a conversation. |
| Product prices | `tools.yaml`, `agent.py` | MCP Toolbox `mysql-sql` tool `get-product-price` (`LIKE CONCAT('%', ?, '%')` on `products.product_name`, positional parameter, read-only MySQL user). Loaded with `ToolboxSyncClient(...).load_tool(...)`. |
| Store documents | `datastore.py` | Vertex AI Search (`discoveryengine_v1`) in CHUNKS mode on a data store with layout-based chunking; passages are labelled with the document title. Based on Google's search sample; the changes are explained in the file. |
| General bird questions | `search_agent.py`, `search-prompt.txt` | A dedicated agent with only `google_search` (built-in tools cannot share an agent with other tools), wrapped in `AgentTool`. An `after_model_callback` appends the grounding sources, because `AgentTool` passes back only the text. |

Model choices and the benchmark behind them are documented in the code comments and in `MODEL_BENCHMARK.md`.

## Assessment notes

- **"What kind of bird did she own?"** Betty and her budgie, Pip, are store history, so the agent answers from the store documents (or from the previous answer). The prompt tells it to take facts about people and their birds only from the store documents, never from the web. This also avoids confusing Betty's budgie with a staff member's cockatiel, which is also named Pip.
- **"What do they eat?"** is the general bird question, and the agent answers it with Grounding with Google Search, with sources.
- **"Can I buy that from you?"** looks up the foods just mentioned with the product price tool, gives prices, and invites the customer to the store. The agent never takes the order.

`screenshots/assessment-conversation.pdf` shows the session ID, every tool call with its request and response, a product that is not carried, and the web sources (the PNG files in the same folder are the original screenshots).

## Running it

Fill in `../.env` (see `../.env.example`). Besides the Google Cloud and Vertex AI Search settings, `tools.yaml` needs `MYSQL_HOST`, `MYSQL_PORT` (3306), `MYSQL_USER` and `MYSQL_PASSWORD` (a read-only MySQL user), and the agent reads `TOOLBOX_URL`.

```bash
# 1. MCP Toolbox, from this folder, with the MYSQL_* variables exported
export $(grep -v '^#' ../.env | xargs)
toolbox --tools-file tools.yaml   # add --port 5001 on macOS (AirPlay uses 5000);
                                  # --enable-api is only needed for toolbox-core < 0.6

# 2. The agent, from the project folder
adk web --session_service_uri memory://
```

In production, Google's display requirements for Grounding with Google Search also call for rendering the Search Suggestions returned by the model. The ADK dev UI used here shows only the text answer and its sources.
