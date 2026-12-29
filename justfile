# Task runner for the Betty's Bird Boutique agent. Every recipe that talks to Google
# Cloud sources the project-local credentials (scripts/gcp/env.sh) and runs the
# preflight first, so nothing ever uses ~/.config/gcloud.

set shell := ["bash", "-euo", "pipefail", "-c"]

env := "source scripts/gcp/env.sh"
app_env := "set -a; source project/.env; [ -f .gcp/resources.env ] && source .gcp/resources.env; set +a"
py := ".venv/bin/python"

default:
    @just --list

# Install Python dependencies and the pinned toolbox / cloud-sql-proxy binaries
setup:
    uv sync
    scripts/setup/install_tools.sh

# Interactive login (run it yourself: opens a browser)
gcp-login:
    scripts/gcp/login.sh

# Fail-closed credential isolation check
preflight:
    scripts/gcp/preflight.sh

# Read-only inventory of the lab project
inventory: preflight
    scripts/gcp/inventory.sh

# Create or reuse cloud resources: apis | sql | bucket | search | all
provision step="all": preflight
    scripts/gcp/provision.sh {{step}}

# Cloud SQL Auth Proxy on 127.0.0.1:3306 using the project-local credentials
proxy: preflight
    {{env}}; {{app_env}}; cloud-sql-proxy "$CLOUD_SQL_CONNECTION_NAME" --port "$MYSQL_PORT" --credentials-file "$GOOGLE_APPLICATION_CREDENTIALS" --quota-project "$GCP_PROJECT_ID"

# Load betty_db.sql and create the read-only reader user (needs `just proxy`)
db-load: preflight
    {{env}}; {{py}} scripts/db/load_schema.py

# MCP Toolbox server on 127.0.0.1:5001 (macOS AirPlay owns port 5000)
toolbox:
    {{env}}; {{app_env}}; toolbox --config project/starter/tools.yaml --enable-api --port 5001 --allowed-hosts 127.0.0.1:5001,localhost:5001 --allowed-origins http://127.0.0.1:5001,http://localhost:5001

# ADK dev UI with in-memory sessions (needs `just proxy` and `just toolbox`)
web: preflight
    {{env}}; cd project && ../.venv/bin/adk web --session_service_uri memory:// --port 8000

# Offline tests (rubric static checks + unit tests)
test:
    {{py}} -m pytest

# Live tests against GCP, Gemini and the Toolbox server
test-live: preflight
    {{env}}; {{py}} -m pytest -m live -v

# Offline tests against the ADK 1.x line as well
test-compat:
    uv run --with 'google-adk~=1.40' --with 'google-genai<3' python -m pytest -q

# Rubric checklist report
rubric:
    mkdir -p reports
    {{py}} -m pytest tests/rubric -v -m "not live" | tee reports/rubric-report.txt

# Model benchmark (spends Gemini quota)
bench: preflight
    {{env}}; {{py}} scripts/bench/benchmark_models.py

# Screenshots of the assessment conversation (needs `just web`)
screenshots:
    {{py}} scripts/screenshots/capture.py

# Build the submission zip of project/starter
package:
    {{py}} scripts/submission/package.py

# Pause Cloud SQL (storage and IP keep billing; delete when done)
db-stop: preflight
    {{env}}; {{app_env}}; gcloud sql instances patch "$CLOUD_SQL_INSTANCE" --activation-policy=NEVER --quiet

db-start: preflight
    {{env}}; {{app_env}}; gcloud sql instances patch "$CLOUD_SQL_INSTANCE" --activation-policy=ALWAYS --quiet

# Delete this project's cloud resources (asks for the project ID to confirm)
teardown: preflight
    scripts/gcp/teardown.sh
