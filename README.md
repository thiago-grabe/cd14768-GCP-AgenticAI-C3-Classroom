# Betty's Bird Boutique - customer service agent

Final project of the Agentic AI on Google Cloud course: a customer service agent for a bird store, built with Google's Agent Development Kit (ADK) on Vertex AI. It answers questions about the store and about birds with three tools, and it never takes orders:

1. **Product prices** from Cloud SQL for MySQL, through MCP Toolbox (`get-product-price`).
2. **Store information** (hours, location, history, staff, policies) from PDF documents in a Vertex AI Search data store.
3. **General bird questions** through Grounding with Google Search, using a dedicated agent wrapped in `AgentTool`.

Extras: a current-date tool for "are you open today?", a product-name list for typo-tolerant lookups, and two additional store documents.

The submitted folder is [`project/starter`](project/starter). Its [README](project/starter/README.md) explains the design, the assessment notes and the evidence. The screenshots of the assessment conversation are in [`project/starter/screenshots/assessment-conversation.pdf`](project/starter/screenshots/assessment-conversation.pdf), and the model choices are in [`project/starter/MODEL_BENCHMARK.md`](project/starter/MODEL_BENCHMARK.md).

## Repository layout

| Path | Contents |
|---|---|
| `project/starter/` | The agent package (submission): `agent.py`, `datastore.py`, `search_agent.py`, `date_tool.py`, prompts, `tools.yaml`, documents, screenshots |
| `project/.env.example` | Configuration template (copy to `project/.env`, which is gitignored) |
| `scripts/gcp/` | Project-local credential isolation (`env.sh`, `login.sh`, `preflight.sh`), inventory and idempotent provisioning |
| `scripts/db/`, `scripts/docs/` | Schema loading with a read-only MySQL user; building the extra store documents |
| `scripts/bench/`, `scripts/screenshots/`, `scripts/submission/` | Model benchmark, evidence capture and PDF, submission zip with the classroom upload filter |
| `tests/` | Rubric checks and unit tests (offline), and live tests against GCP |
| `justfile` | Task recipes; run `just` to list them |

## Running locally

Google Cloud credentials for this project live only in the gitignored `.gcp/` folder, so they never mix with other projects' credentials in `~/.config/gcloud`. Every recipe that talks to Google Cloud loads them and runs a fail-closed preflight first.

```bash
just setup          # Python dependencies (uv) and pinned toolbox / cloud-sql-proxy binaries
just gcp-login      # one-time interactive login into the project-local gcloud config
just preflight      # verify the isolated credentials
just provision      # Cloud SQL, bucket and Vertex AI Search (idempotent; reuses what exists)
just proxy          # terminal 1: Cloud SQL Auth Proxy
just db-load        # once: schema, data and the read-only MySQL user
just toolbox        # terminal 2: MCP Toolbox on port 5001 (macOS AirPlay uses 5000)
just web            # terminal 3: adk web with in-memory sessions, then open http://127.0.0.1:8000
```

When you are done, `just teardown` deletes the Cloud SQL instance, the Vertex AI Search app and data store, and the buckets (it asks for the project ID to confirm).

Tests: `just test` runs the offline rubric and unit tests, `just test-live` runs the live tests, and `just test-compat` repeats the offline tests on the ADK 1.x line. The lab project's Gemini quota is small (about 100,000 input tokens per model per day), so run live suites sparingly.

## License

[License](LICENSE.md)
