#!/usr/bin/env bash
# Managed by gcp-isolate. Fail-closed check that this project uses only its own
# Google Cloud credentials. Run before any command that talks to GCP.
#
# Optional settings in .gcp/project.env:
#   GCP_PYTHON           interpreter with google-auth (default: python3)
#   GCP_APP_ENV_FILES    app env files that must be gitignored (comma-separated)
#   GCP_PREFLIGHT_PORTS  "host:port host:port" that must be reachable (e.g. proxies)
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
# shellcheck disable=SC1091
. "$here/env.sh"
cd "$GCP_ISO_ROOT"

fail() { echo "PREFLIGHT FAIL: $*" >&2; exit 1; }
ok() { echo "ok  $*"; }

: "${GCP_PROJECT_ID:?GCP_PROJECT_ID missing in .gcp/project.env}"

# 1. Secrets folder exists and is private.
[ -d .gcp ] || fail ".gcp/ missing"
perm="$(stat -f %Lp .gcp 2>/dev/null || stat -c %a .gcp)"
[ "$perm" = "700" ] || fail ".gcp/ permissions are $perm, expected 700 (chmod 700 .gcp)"
ok ".gcp/ exists with mode 700"

# 2. Secrets are ignored and untracked.
if git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  paths=(.gcp/ .tools/ .claude/settings.local.json)
  IFS=',' read -r -a app_envs <<<"${GCP_APP_ENV_FILES:-}"
  for p in "${app_envs[@]}"; do
    p="$(echo "$p" | xargs)"
    [ -n "$p" ] && paths+=("$p")
  done
  for p in "${paths[@]}"; do
    git check-ignore -q "$p" || fail "$p is not gitignored"
    [ -z "$(git ls-files -- "$p")" ] || fail "$p is tracked by git (git rm --cached it)"
  done
  ok "secrets are gitignored and untracked"
fi

# 3. gcloud uses the project-local config directory, account and project.
command -v gcloud >/dev/null || fail "gcloud not found on PATH"
cfg="$(gcloud info --format='value(config.paths.global_config_dir)')"
[ "$cfg" = "$CLOUDSDK_CONFIG" ] || fail "gcloud config dir is $cfg, expected $CLOUDSDK_CONFIG"
ok "gcloud config dir is project-local"

active="$(gcloud auth list --filter=status:ACTIVE --format='value(account)' 2>/dev/null | head -n1)"
if [ "${GCP_CREDENTIALS_MODE:-user}" != "service_account" ]; then
  [ -n "${GCP_ACCOUNT:-}" ] || fail "GCP_ACCOUNT missing in .gcp/project.env"
  [ "$active" = "$GCP_ACCOUNT" ] || fail "active gcloud account is '${active:-none}', expected $GCP_ACCOUNT (run scripts/gcp/login.sh)"
fi
gcloud auth print-access-token >/dev/null 2>&1 || fail "no valid gcloud credential for '${active:-none}' (run scripts/gcp/login.sh)"
project="$(gcloud config get-value project 2>/dev/null)"
[ "$project" = "$GCP_PROJECT_ID" ] || fail "gcloud project is '$project', expected $GCP_PROJECT_ID"
ok "gcloud account ${active} on project $GCP_PROJECT_ID"

# 4. ADC used by Python and Go tools is the project's own.
"${GCP_PYTHON:-python3}" -I "$here/check_adc.py"

# 5. Every consumer has the same values as .gcp/project.env.
python3 -I "$here/render_env.py" --check || fail "env drift; run: python3 -I scripts/gcp/render_env.py"
ok "settings.local.json and app env files match .gcp/project.env"

# 6. Optional connectivity checks (corporate proxies may block DB ports).
for hp in ${GCP_PREFLIGHT_PORTS:-}; do
  host="${hp%:*}"; port="${hp##*:}"
  if (exec 3<>"/dev/tcp/$host/$port") 2>/dev/null; then ok "reachable $hp"; else fail "cannot reach $hp"; fi
done

echo "PREFLIGHT OK"
