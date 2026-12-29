#!/usr/bin/env bash
# Delete the cloud resources created for this project (irreversible):
#   Vertex AI Search app (engine) and data store, the documents bucket, and the
#   Cloud SQL instance. Enabled APIs and the local .gcp/ credentials are kept.
# Usage: scripts/gcp/teardown.sh [--yes]
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
# shellcheck disable=SC1091
. "$here/env.sh"
root="$GCP_ISO_ROOT"
"$here/preflight.sh" >/dev/null
# shellcheck disable=SC1091
[ -f "$root/.gcp/resources.env" ] && { set -a; . "$root/.gcp/resources.env"; set +a; }

INSTANCE="${CLOUD_SQL_INSTANCE:-betty-mysql}"
BUCKET="${GCS_BUCKET:-${GCP_PROJECT_ID}-betty-docs}"
DATA_STORE="${DATASTORE_ID:-betty-docs}"
ENGINE="betty-search-app"

echo "Project: $GCP_PROJECT_ID (account $(gcloud config get-value account 2>/dev/null))"
echo "Will delete: engine $ENGINE, data store $DATA_STORE, bucket gs://$BUCKET, import staging buckets, Cloud SQL $INSTANCE"
if [ "${1:-}" != "--yes" ]; then
  read -r -p "Type the project ID to confirm: " answer
  [ "$answer" = "$GCP_PROJECT_ID" ] || { echo "aborted"; exit 1; }
fi

"$GCP_PYTHON" - "$ENGINE" "$DATA_STORE" <<'EOF'
import os, sys
from google.api_core.client_options import ClientOptions
from google.api_core.exceptions import NotFound
from google.cloud import discoveryengine_v1 as de

project, (engine_id, data_store_id) = os.environ["GOOGLE_CLOUD_PROJECT"], sys.argv[1:3]
options = ClientOptions(quota_project_id=project)
engines = de.EngineServiceClient(client_options=options)
stores = de.DataStoreServiceClient(client_options=options)
import time
from google.api_core.exceptions import GoogleAPICallError

for label, delete, get, name in (
    ("engine", engines.delete_engine, engines.get_engine,
     engines.engine_path(project, "global", "default_collection", engine_id)),
    ("data store", stores.delete_data_store, stores.get_data_store,
     stores.data_store_path(project, "global", data_store_id)),
):
    short = name.split("/")[-1]
    try:
        delete(name=name).result(timeout=900)
    except NotFound:
        print(f"{label} {short} not found (already deleted)")
        continue
    except GoogleAPICallError as error:
        # Delete operations sometimes finish without a response payload; verify below.
        print(f"{label} {short}: operation returned {error!s:.80}; verifying")
    for _ in range(30):
        try:
            get(name=name)
            time.sleep(10)
        except NotFound:
            print(f"deleted {label} {short}")
            break
    else:
        sys.exit(f"{label} {short} still exists after deletion")
EOF

if gcloud storage buckets describe "gs://$BUCKET" >/dev/null 2>&1; then
  gcloud storage rm --recursive "gs://$BUCKET" --quiet
  echo "deleted bucket gs://$BUCKET"
else
  echo "bucket gs://$BUCKET not found (already deleted)"
fi

# Staging bucket that Vertex AI Search creates during document imports.
project_number="$(gcloud projects describe "$GCP_PROJECT_ID" --format='value(projectNumber)')"
for staging in $(gcloud storage buckets list --format='value(name)' | grep -E "^${project_number}_[0-9]+_[a-z0-9_]+_import_content$" || true); do
  gcloud storage rm --recursive "gs://$staging" --quiet
  echo "deleted import staging bucket gs://$staging"
done

if gcloud sql instances describe "$INSTANCE" >/dev/null 2>&1; then
  gcloud sql instances delete "$INSTANCE" --quiet
  echo "deleted Cloud SQL instance $INSTANCE"
else
  echo "Cloud SQL instance $INSTANCE not found (already deleted)"
fi
