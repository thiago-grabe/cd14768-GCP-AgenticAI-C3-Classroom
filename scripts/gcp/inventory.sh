#!/usr/bin/env bash
# Read-only inventory of the lab project: identity, billing, APIs, IAM roles of
# the signed-in account, Cloud SQL, buckets, Vertex AI Search, and model access.
set -uo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
# shellcheck disable=SC1091
. "$here/env.sh"
root="$GCP_ISO_ROOT"

section() { printf '\n== %s\n' "$1"; }
token() { gcloud auth print-access-token 2>/dev/null; }
de_get() {
  curl -s -H "Authorization: Bearer $(token)" -H "X-Goog-User-Project: $GCP_PROJECT_ID" \
    "https://discoveryengine.googleapis.com/v1/projects/$GCP_PROJECT_ID/locations/global/collections/default_collection/$1"
}

section "Identity"
echo "account: $(gcloud config get-value account 2>/dev/null)   project: $(gcloud config get-value project 2>/dev/null)"
gcloud projects describe "$GCP_PROJECT_ID" --format='value(projectNumber,lifecycleState)' 2>&1 | sed 's/^/project number, state: /'

section "Billing"
gcloud billing projects describe "$GCP_PROJECT_ID" --format='value(billingEnabled)' 2>&1 | sed 's/^/billingEnabled: /'

section "Required APIs (enabled?)"
enabled="$(gcloud services list --enabled --format='value(config.name)' 2>/dev/null)"
for api in aiplatform.googleapis.com discoveryengine.googleapis.com sqladmin.googleapis.com storage.googleapis.com; do
  if grep -qx "$api" <<<"$enabled"; then echo "yes  $api"; else echo "no   $api"; fi
done

section "IAM roles of $GCP_ACCOUNT"
gcloud projects get-iam-policy "$GCP_PROJECT_ID" --flatten='bindings[].members' \
  --filter="bindings.members:$GCP_ACCOUNT" --format='value(bindings.role)' 2>&1 | sort -u

section "Cloud SQL instances"
gcloud sql instances list --format='table(name,databaseVersion,settings.tier,state,region,connectionName)' 2>&1

section "Cloud Storage buckets"
gcloud storage buckets list --format='value(name,location)' 2>&1

section "Vertex AI Search data stores"
de_get dataStores | "$GCP_PYTHON" -c 'import json,sys; d=json.load(sys.stdin); [print(s["name"].split("/")[-1], "|", s.get("displayName"), "| chunking:", "chunkingConfig" in s.get("documentProcessingConfig",{})) for s in d.get("dataStores",[])] or print(d.get("error",{}).get("message","none"))'

section "Vertex AI Search apps (engines)"
de_get engines | "$GCP_PYTHON" -c 'import json,sys; d=json.load(sys.stdin); [print(e["name"].split("/")[-1], "|", e.get("displayName"), "| tier:", e.get("searchEngineConfig",{}).get("searchTier"), "| stores:", e.get("dataStoreIds")) for e in d.get("engines",[])] or print(d.get("error",{}).get("message","none"))'

section "Gemini models on global"
"$GCP_PYTHON" "$root/scripts/gcp/check_models.py"
