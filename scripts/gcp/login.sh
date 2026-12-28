#!/usr/bin/env bash
# Managed by gcp-isolate. Interactive login into the project's isolated gcloud
# config. Run it yourself (it opens a browser); it never touches ~/.config/gcloud.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
# shellcheck disable=SC1091
. "$here/env.sh"

: "${GCP_PROJECT_ID:?GCP_PROJECT_ID missing in .gcp/project.env}"
mkdir -p "$CLOUDSDK_CONFIG"
chmod 700 "$GCP_ISO_ROOT/.gcp" "$CLOUDSDK_CONFIG"

if [ "${GCP_CREDENTIALS_MODE:-user}" = "service_account" ]; then
  [ -f "$GOOGLE_APPLICATION_CREDENTIALS" ] || {
    echo "Put the service account key at $GOOGLE_APPLICATION_CREDENTIALS (chmod 600) first." >&2
    exit 1
  }
  chmod 600 "$GOOGLE_APPLICATION_CREDENTIALS"
  gcloud auth activate-service-account --key-file="$GOOGLE_APPLICATION_CREDENTIALS"
else
  : "${GCP_ACCOUNT:?GCP_ACCOUNT missing in .gcp/project.env}"
  echo "Sign in as $GCP_ACCOUNT (use a private window or a separate browser profile)."
  # GOOGLE_APPLICATION_CREDENTIALS already points at the ADC file gcloud writes
  # (inside CLOUDSDK_CONFIG); unset it for these commands only, so gcloud does not
  # stop at an interactive "continue?" prompt about the variable.
  env -u GOOGLE_APPLICATION_CREDENTIALS gcloud auth login "$GCP_ACCOUNT" --update-adc
  if ! env -u GOOGLE_APPLICATION_CREDENTIALS gcloud auth application-default set-quota-project "$GCP_PROJECT_ID"; then
    echo "warning: could not set the ADC quota project (needs serviceusage.services.use);" \
      "GOOGLE_CLOUD_QUOTA_PROJECT is exported instead" >&2
  fi
fi

gcloud config set project "$GCP_PROJECT_ID"
if [ -n "${GCP_CA_BUNDLE:-}" ] && [ -f "$GCP_CA_BUNDLE" ]; then
  gcloud config set core/custom_ca_certs_file "$GCP_CA_BUNDLE"
fi

"$here/preflight.sh"
