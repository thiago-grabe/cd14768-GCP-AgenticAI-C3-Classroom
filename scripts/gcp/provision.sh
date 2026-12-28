#!/usr/bin/env bash
# Idempotent provisioning for the project. Reuses whatever already exists.
#   scripts/gcp/provision.sh apis     enable required APIs
#   scripts/gcp/provision.sh sql      Cloud SQL for MySQL (cheapest tier) + root password
#   scripts/gcp/provision.sh bucket   bucket with public access prevention + PDFs
#   scripts/gcp/provision.sh search   Vertex AI Search data store + app (+ wait for indexing)
#   scripts/gcp/provision.sh all      all of the above, in order
# Billable resources: Cloud SQL (hourly), Vertex AI Search (per query), storage.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
# shellcheck disable=SC1091
. "$here/env.sh"
root="$GCP_ISO_ROOT"
"$here/preflight.sh" >/dev/null

INSTANCE="${CLOUD_SQL_INSTANCE:-betty-mysql}"
BUCKET="${GCS_BUCKET:-${GCP_PROJECT_ID}-betty-docs}"
RESOURCES="$root/.gcp/resources.env"
ADMIN_ENV="$root/.gcp/mysql-admin.env"
LABELS="app=betty-agent"

upsert() {  # upsert KEY VALUE FILE
  "$GCP_PYTHON" - "$1" "$2" "$3" <<'EOF'
import sys, pathlib
key, value, path = sys.argv[1], sys.argv[2], pathlib.Path(sys.argv[3])
lines = path.read_text().splitlines() if path.exists() else []
out, done = [], False
for line in lines:
    if line.split("=", 1)[0] == key:
        out.append(f"{key}={value}"); done = True
    else:
        out.append(line)
if not done:
    out.append(f"{key}={value}")
path.write_text("\n".join(out) + "\n"); path.chmod(0o600)
EOF
}

apis() {
  gcloud services enable aiplatform.googleapis.com discoveryengine.googleapis.com \
    sqladmin.googleapis.com storage.googleapis.com
  echo "ok  APIs enabled"
}

sql() {
  if gcloud sql instances describe "$INSTANCE" --format='value(name)' >/dev/null 2>&1; then
    echo "ok  Cloud SQL instance $INSTANCE exists"
  else
    echo "creating Cloud SQL instance $INSTANCE (takes several minutes)..."
    # MySQL 8.0 enters paid extended support on 2027-01-01, so prefer 8.4 and fall
    # back to 8.0 if the shared-core tier is not offered for 8.4.
    if ! gcloud sql instances create "$INSTANCE" --database-version=MYSQL_8_4 --edition=enterprise \
      --tier=db-f1-micro --region="$GCP_REGION" --storage-size=10 --availability-type=zonal \
      --no-backup; then
      echo "MYSQL_8_4 with db-f1-micro failed; trying MYSQL_8_0"
      gcloud sql instances create "$INSTANCE" --database-version=MYSQL_8_0 --edition=enterprise \
        --tier=db-f1-micro --region="$GCP_REGION" --storage-size=10 --availability-type=zonal \
        --no-backup
    fi
    gcloud sql instances patch "$INSTANCE" --update-labels="$LABELS" --quiet >/dev/null 2>&1 || true
  fi
  if [ ! -f "$ADMIN_ENV" ]; then
    root_password="$(openssl rand -base64 30 | tr -dc 'A-Za-z0-9' | cut -c1-24)"
    gcloud sql users set-password root --host=% --instance="$INSTANCE" --password="$root_password" >/dev/null
    upsert MYSQL_ROOT_PASSWORD "$root_password" "$ADMIN_ENV"
    echo "ok  root password set (stored in .gcp/mysql-admin.env)"
  fi
  upsert CLOUD_SQL_INSTANCE "$INSTANCE" "$RESOURCES"
  upsert CLOUD_SQL_CONNECTION_NAME "$(gcloud sql instances describe "$INSTANCE" --format='value(connectionName)')" "$RESOURCES"
  gcloud sql instances describe "$INSTANCE" --format='value(databaseVersion,settings.tier,state)'
}

bucket() {
  if ! gcloud storage buckets describe "gs://$BUCKET" >/dev/null 2>&1; then
    gcloud storage buckets create "gs://$BUCKET" --location="$GCP_REGION" \
      --uniform-bucket-level-access --public-access-prevention
  fi
  gcloud storage rsync "$root/project/starter/docs" "gs://$BUCKET/docs" --exclude='.*\.sql$' --delete-unmatched-destination-objects
  upsert GCS_BUCKET "$BUCKET" "$RESOURCES"
  gcloud storage ls "gs://$BUCKET/docs/"
}

search() {
  "$GCP_PYTHON" "$here/provision_search.py" --bucket "$BUCKET" "$@"
  upsert DATASTORE_ID "betty-docs" "$RESOURCES"
}

case "${1:-}" in
  apis) apis ;;
  sql) sql ;;
  bucket) bucket ;;
  search) shift; search "$@" ;;
  all) apis; sql; bucket; search ;;
  *) echo "usage: $0 apis|sql|bucket|search|all" >&2; exit 2 ;;
esac
