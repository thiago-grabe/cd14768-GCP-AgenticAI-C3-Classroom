#!/usr/bin/env python3
"""Managed by gcp-isolate. Render credential-isolation values into every consumer.

Single source of truth: <root>/.gcp/project.env. This script writes the same
values that scripts/gcp/env.sh exports into:

* <root>/.claude/settings.local.json  ("env" block used by Claude Code tools)
* every application env file listed in GCP_APP_ENV_FILES (comma-separated,
  relative to the root), e.g. "app/.env", so frameworks that load .env files
  (ADK, dotenv) use the isolated credentials even without direnv.

Usage:
    python3 -I scripts/gcp/render_env.py          # write
    python3 -I scripts/gcp/render_env.py --check  # exit 1 if anything drifted
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
GCP_DIR = ROOT / ".gcp"
PROJECT_ENV = GCP_DIR / "project.env"
SETTINGS_LOCAL = ROOT / ".claude" / "settings.local.json"

# Keys this script owns inside settings.local.json -> env.
MANAGED_SETTINGS_KEYS = (
    "GCP_ISO_ROOT",
    "CLOUDSDK_CONFIG",
    "GOOGLE_APPLICATION_CREDENTIALS",
    "CLOUDSDK_CORE_PROJECT",
    "CLOUDSDK_CORE_ACCOUNT",
    "GOOGLE_CLOUD_PROJECT",
    "GOOGLE_CLOUD_QUOTA_PROJECT",
    "SSL_CERT_FILE",
    "REQUESTS_CA_BUNDLE",
    "CURL_CA_BUNDLE",
    "GRPC_DEFAULT_SSL_ROOTS_FILE_PATH",
    "CLOUDSDK_CORE_CUSTOM_CA_CERTS_FILE",
)
# Keys this script owns inside application env files.
MANAGED_APP_KEYS = (
    "GOOGLE_CLOUD_PROJECT",
    "GOOGLE_CLOUD_QUOTA_PROJECT",
    "CLOUDSDK_CONFIG",
    "GOOGLE_APPLICATION_CREDENTIALS",
)
CA_KEYS = (
    "SSL_CERT_FILE",
    "REQUESTS_CA_BUNDLE",
    "CURL_CA_BUNDLE",
    "GRPC_DEFAULT_SSL_ROOTS_FILE_PATH",
    "CLOUDSDK_CORE_CUSTOM_CA_CERTS_FILE",
)


def parse_env_file(path: Path) -> dict[str, str]:
    """Parse a simple KEY=VALUE file (comments, blank lines, optional quotes)."""
    values: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[len("export "):]
        key, _, value = line.partition("=")
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
            value = value[1:-1]
        values[key.strip()] = value
    return values


def compute_values(project: dict[str, str]) -> dict[str, str]:
    """Mirror the logic of env.sh. Keep both in sync."""
    gcloud_dir = GCP_DIR / "gcloud"
    if project.get("GCP_CREDENTIALS_MODE", "user") == "service_account":
        credentials = GCP_DIR / "sa-key.json"
    else:
        credentials = gcloud_dir / "application_default_credentials.json"
    values = {
        "GCP_ISO_ROOT": str(ROOT),
        "CLOUDSDK_CONFIG": str(gcloud_dir),
        "GOOGLE_APPLICATION_CREDENTIALS": str(credentials),
    }
    project_id = project.get("GCP_PROJECT_ID", "")
    if not project_id:
        raise SystemExit(f"render_env: GCP_PROJECT_ID is missing in {PROJECT_ENV}")
    values.update(
        CLOUDSDK_CORE_PROJECT=project_id,
        GOOGLE_CLOUD_PROJECT=project_id,
        GOOGLE_CLOUD_QUOTA_PROJECT=project_id,
    )
    if project.get("GCP_ACCOUNT"):
        values["CLOUDSDK_CORE_ACCOUNT"] = project["GCP_ACCOUNT"]
    ca_bundle = project.get("GCP_CA_BUNDLE", "")
    if ca_bundle and Path(ca_bundle).expanduser().is_file():
        for key in CA_KEYS:
            values[key] = str(Path(ca_bundle).expanduser())
    return values


def claude_code_uses_vertex() -> bool:
    """True if Claude Code itself authenticates through Vertex/Agent Platform.

    Injecting GOOGLE_APPLICATION_CREDENTIALS into Claude Code settings would then
    switch Claude Code's own login to this project's credentials.
    """
    truthy = {"1", "true", "yes", "on"}
    if os.environ.get("CLAUDE_CODE_USE_VERTEX", "").lower() in truthy:
        return True
    candidates = [
        Path.home() / ".claude" / "settings.json",
        Path.home() / ".claude" / "settings.local.json",
        ROOT / ".claude" / "settings.json",
        SETTINGS_LOCAL,
    ]
    for path in candidates:
        try:
            env = json.loads(path.read_text(encoding="utf-8")).get("env", {})
        except (OSError, ValueError):
            continue
        if str(env.get("CLAUDE_CODE_USE_VERTEX", "")).lower() in truthy:
            return True
    return False


def render_settings(values: dict[str, str]) -> tuple[str, str]:
    """Return (current_text, desired_text) for settings.local.json."""
    current_text = SETTINGS_LOCAL.read_text(encoding="utf-8") if SETTINGS_LOCAL.exists() else ""
    data = json.loads(current_text) if current_text.strip() else {}
    env = dict(data.get("env", {}))
    for key in MANAGED_SETTINGS_KEYS:
        env.pop(key, None)
    env.update({k: v for k, v in values.items() if k in MANAGED_SETTINGS_KEYS})
    data["env"] = dict(sorted(env.items()))
    return current_text, json.dumps(data, indent=2) + "\n"


def render_app_env(path: Path, values: dict[str, str]) -> tuple[str, str]:
    """Return (current_text, desired_text) with managed keys upserted in place."""
    current_text = path.read_text(encoding="utf-8") if path.exists() else ""
    lines = current_text.splitlines()
    pending = {k: values[k] for k in MANAGED_APP_KEYS}
    out: list[str] = []
    for line in lines:
        stripped = line.strip()
        key = stripped.split("=", 1)[0].removeprefix("export ").strip() if "=" in stripped else ""
        if key in pending and not stripped.startswith("#"):
            out.append(f"{key}={pending.pop(key)}")
        else:
            out.append(line)
    if pending:
        if out and out[-1].strip():
            out.append("")
        out.append("# Managed by gcp-isolate (scripts/gcp/render_env.py): project-local credentials")
        out.extend(f"{k}={v}" for k, v in pending.items())
    return current_text, "\n".join(out) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="report drift, write nothing")
    args = parser.parse_args()

    if not PROJECT_ENV.is_file():
        print(f"render_env: missing {PROJECT_ENV}", file=sys.stderr)
        return 1
    project = parse_env_file(PROJECT_ENV)
    values = compute_values(project)

    targets: list[tuple[Path, str, str]] = []
    if claude_code_uses_vertex():
        print(
            "render_env: Claude Code runs on Vertex/Agent Platform (CLAUDE_CODE_USE_VERTEX);"
            " not writing GCP credentials into .claude/settings.local.json",
            file=sys.stderr,
        )
    else:
        targets.append((SETTINGS_LOCAL, *render_settings(values)))
    for rel in filter(None, (p.strip() for p in project.get("GCP_APP_ENV_FILES", "").split(","))):
        path = ROOT / rel
        targets.append((path, *render_app_env(path, values)))

    drift = [path for path, current, desired in targets if current != desired]
    if args.check:
        for path in drift:
            print(f"render_env: drift in {path.relative_to(ROOT)}", file=sys.stderr)
        return 1 if drift else 0

    for path, current, desired in targets:
        if current == desired:
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(desired, encoding="utf-8")
        path.chmod(0o600)
        print(f"render_env: wrote {path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
