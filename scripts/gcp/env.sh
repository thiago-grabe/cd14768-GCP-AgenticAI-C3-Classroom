# shellcheck shell=bash
# Managed by gcp-isolate. Per-project Google Cloud credential isolation.
#
# Source this file (direnv does it through .envrc); never execute it.
# Single source of truth: <project root>/.gcp/project.env
#
# Effect: gcloud, Python google-auth and Go tools (cloud-sql-proxy, MCP Toolbox)
# all use the credentials stored in <project root>/.gcp/ and nothing from
# ~/.config/gcloud. Go tools ignore CLOUDSDK_CONFIG, which is why
# GOOGLE_APPLICATION_CREDENTIALS is always exported as well.

if [ -n "${BASH_SOURCE[0]:-}" ]; then
  _gcp_src="${BASH_SOURCE[0]}"
elif [ -n "${ZSH_VERSION:-}" ]; then
  eval '_gcp_src="${(%):-%x}"'
else
  _gcp_src="$0"
fi
GCP_ISO_ROOT="$(cd "$(dirname "$_gcp_src")/../.." && pwd -P)"
export GCP_ISO_ROOT
_gcp_dir="$GCP_ISO_ROOT/.gcp"

if [ -f "$_gcp_dir/project.env" ]; then
  set -a
  # shellcheck disable=SC1091
  . "$_gcp_dir/project.env"
  set +a
else
  echo "gcp-isolate: $_gcp_dir/project.env not found; run the gcp-isolate installer first" >&2
fi

export CLOUDSDK_CONFIG="$_gcp_dir/gcloud"
if [ "${GCP_CREDENTIALS_MODE:-user}" = "service_account" ]; then
  export GOOGLE_APPLICATION_CREDENTIALS="$_gcp_dir/sa-key.json"
else
  export GOOGLE_APPLICATION_CREDENTIALS="$CLOUDSDK_CONFIG/application_default_credentials.json"
fi

if [ -n "${GCP_PROJECT_ID:-}" ]; then
  export CLOUDSDK_CORE_PROJECT="$GCP_PROJECT_ID"
  export GOOGLE_CLOUD_PROJECT="$GCP_PROJECT_ID"
  export GOOGLE_CLOUD_QUOTA_PROJECT="$GCP_PROJECT_ID"
fi
if [ -n "${GCP_ACCOUNT:-}" ]; then
  export CLOUDSDK_CORE_ACCOUNT="$GCP_ACCOUNT"
fi

# Variables that could silently switch to another identity, project or API key.
unset CLOUDSDK_ACTIVE_CONFIG_NAME CLOUDSDK_AUTH_IMPERSONATE_SERVICE_ACCOUNT \
  CLOUDSDK_AUTH_ACCESS_TOKEN_FILE GOOGLE_API_KEY GEMINI_API_KEY GOOGLE_GENAI_API_KEY

# TLS-intercepting corporate proxies: a fresh CLOUDSDK_CONFIG does not inherit
# core/custom_ca_certs_file, and Python/gRPC need their own variables.
if [ -n "${GCP_CA_BUNDLE:-}" ] && [ -f "${GCP_CA_BUNDLE}" ]; then
  export SSL_CERT_FILE="$GCP_CA_BUNDLE"
  export REQUESTS_CA_BUNDLE="$GCP_CA_BUNDLE"
  export CURL_CA_BUNDLE="$GCP_CA_BUNDLE"
  export GRPC_DEFAULT_SSL_ROOTS_FILE_PATH="$GCP_CA_BUNDLE"
  export CLOUDSDK_CORE_CUSTOM_CA_CERTS_FILE="$GCP_CA_BUNDLE"
fi

# Project-local binaries (pinned tool versions) take precedence.
case ":$PATH:" in
  *":$GCP_ISO_ROOT/.tools/bin:"*) ;;
  *) export PATH="$GCP_ISO_ROOT/.tools/bin:$PATH" ;;
esac

unset _gcp_src _gcp_dir
