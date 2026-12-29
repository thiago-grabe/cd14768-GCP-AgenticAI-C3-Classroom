# CLAUDE.md

ADK agent for a bird store (course final project). The submission is `project/starter/`; everything else supports it.

## Rules

- **GCP credentials are project-local.** Never read or write `~/.config/gcloud`. Use `source scripts/gcp/env.sh` (or a `just` recipe) and run `scripts/gcp/preflight.sh` before any command that touches Google Cloud. `.gcp/`, `project/.env` and `.claude/settings.local.json` are gitignored and must stay untracked.
- **Rubric literals** (checked by `tests/rubric/`): `InMemorySessionService` in `agent.py`, `os.environ.get("TOOLBOX_URL", "http://127.0.0.1:5000")`, `db_client.load_tool("get-product-price")`, `kind: mysql` / `kind: mysql-sql` in `tools.yaml`, `search()` plus the tool in `datastore.py`, `google_search` in a dedicated agent wrapped in `AgentTool`.
- **Gemini quota is tiny** in the lab project (about 100k input tokens per model per day). Run live tests and benchmarks deliberately; reuse dev-server sessions for screenshots (`scripts/screenshots/capture.py --session ID`).
- Keep tests, scripts and assets outside `project/`, because `adk web` lists subfolders there as apps.
- All artifacts in English. Commit messages never mention AI.

## Commands

`just` lists recipes. Common ones: `just test` (offline), `just test-live`, `just proxy` / `just toolbox` / `just web` (local stack), `just package` (submission zip), `just db-stop`.
