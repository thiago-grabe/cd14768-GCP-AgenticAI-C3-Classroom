#!/usr/bin/env python3
"""Managed by gcp-isolate. Verify that Application Default Credentials are the
project's own: the file lives inside the project, has an allowed type, targets
the right quota project, and the token belongs to the expected identity.

Run with the project's Python (needs google-auth for the token checks):
    python -I scripts/gcp/check_adc.py
Never prints tokens or key material.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent


def fail(message: str) -> None:
    print(f"check_adc FAIL: {message}", file=sys.stderr)
    sys.exit(1)


def ok(message: str) -> None:
    print(f"ok  {message}")


def inside_root(path_str: str) -> bool:
    try:
        Path(path_str).resolve().relative_to(ROOT.resolve())
        return True
    except ValueError:
        return False


def main() -> None:
    project_id = os.environ.get("GCP_PROJECT_ID") or os.environ.get("GOOGLE_CLOUD_PROJECT", "")
    expected_account = os.environ.get("GCP_ACCOUNT", "")
    creds_path = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS", "")
    config_dir = os.environ.get("CLOUDSDK_CONFIG", "")

    if not project_id:
        fail("GCP_PROJECT_ID / GOOGLE_CLOUD_PROJECT not set (source scripts/gcp/env.sh)")
    if not config_dir or not inside_root(config_dir):
        fail(f"CLOUDSDK_CONFIG must point inside {ROOT}")
    if not creds_path:
        fail("GOOGLE_APPLICATION_CREDENTIALS is empty; Go tools would fall back to ~/.config/gcloud")
    if not inside_root(creds_path):
        fail(f"GOOGLE_APPLICATION_CREDENTIALS points outside {ROOT}")
    if not Path(creds_path).is_file():
        fail(f"credentials file not found: {creds_path} (run scripts/gcp/login.sh)")
    ok("credentials file is inside the project")

    info = json.loads(Path(creds_path).read_text(encoding="utf-8"))
    cred_type = info.get("type")
    if cred_type not in {"authorized_user", "service_account"}:
        fail(f"unexpected credential type: {cred_type!r}")
    if cred_type == "authorized_user":
        quota = info.get("quota_project_id")
        if quota and quota != project_id:
            fail(f"ADC quota_project_id is {quota!r}, expected {project_id!r}")
        ok(f"ADC type authorized_user, quota project {quota or '(unset; GOOGLE_CLOUD_QUOTA_PROJECT used)'}")
    else:
        if info.get("project_id") and info["project_id"] != project_id:
            fail(f"service account key belongs to project {info['project_id']!r}, expected {project_id!r}")
        expected_account = expected_account or info.get("client_email", "")
        ok(f"service account key for {info.get('client_email')}")

    try:
        import google.auth
        import google.auth.transport.requests
    except ImportError:
        print("warn: google-auth not importable with this interpreter; token identity not checked")
        return

    credentials, detected_project = google.auth.default(
        scopes=["https://www.googleapis.com/auth/cloud-platform"]
    )
    if detected_project and detected_project != project_id:
        fail(f"google.auth.default() resolved project {detected_project!r}, expected {project_id!r}")
    credentials.refresh(google.auth.transport.requests.Request())
    query = urllib.parse.urlencode({"access_token": credentials.token})
    with urllib.request.urlopen(f"https://oauth2.googleapis.com/tokeninfo?{query}", timeout=15) as resp:
        token_info = json.loads(resp.read().decode("utf-8"))
    email = token_info.get("email", "")
    if expected_account and email and email.lower() != expected_account.lower():
        fail(f"token belongs to {email!r}, expected {expected_account!r}")
    ok(f"token identity {email or '(email scope not granted)'} for project {project_id}")


if __name__ == "__main__":
    main()
