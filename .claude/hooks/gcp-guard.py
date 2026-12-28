#!/usr/bin/env python3
"""Managed by gcp-isolate. Claude Code PreToolUse hook (matcher: Bash).

Blocks shell commands that would escape the project's credential isolation.
Only high-signal patterns are blocked, to avoid false positives:

* any reference to a global gcloud config directory (~/.config/gcloud*)
* re-pointing CLOUDSDK_CONFIG or GOOGLE_APPLICATION_CREDENTIALS inline
* switching gcloud configurations or impersonating service accounts
* cloud-sql-proxy without --credentials-file (Go tools ignore CLOUDSDK_CONFIG)
* gcloud/bq/gsutil with --project pointing at a different project

Exit code 2 blocks the tool call and shows the reason to Claude.
"""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path(__file__).resolve().parent.parent.parent)
GCLOUD_LIKE = re.compile(r"(^|[\s;&|(`$])(gcloud|bq|gsutil|cloud-sql-proxy)(\s|$)")

# Checked on every command.
ALWAYS_RULES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\.config/gcloud"), "references a global gcloud config directory (~/.config/gcloud*)"),
    (
        # Assignment in command position: start, after ; & | ( or after env/export.
        re.compile(
            r"(^|[;&|(]\s*|\benv\s+(?:\S+=\S*\s+)*|\bexport\s+)"
            r"(CLOUDSDK_CONFIG|GOOGLE_APPLICATION_CREDENTIALS)=\S"
        ),
        "re-points CLOUDSDK_CONFIG or GOOGLE_APPLICATION_CREDENTIALS",
    ),
]
# Checked only on gcloud / bq / gsutil / cloud-sql-proxy commands.
GCLOUD_RULES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"gcloud\s+config\s+configurations\s+(activate|create)"), "switches gcloud configurations"),
    (re.compile(r"--configuration[=\s]"), "selects another gcloud configuration"),
    (re.compile(r"--impersonate-service-account"), "impersonates a service account"),
]


def project_id() -> str:
    env_file = ROOT / ".gcp" / "project.env"
    try:
        for line in env_file.read_text(encoding="utf-8").splitlines():
            if line.strip().startswith("GCP_PROJECT_ID="):
                return line.split("=", 1)[1].strip().strip("'\"")
    except OSError:
        pass
    return os.environ.get("GCP_PROJECT_ID", "")


def violations(command: str) -> list[str]:
    found = [reason for pattern, reason in ALWAYS_RULES if pattern.search(command)]
    if not GCLOUD_LIKE.search(command):
        return found
    found += [reason for pattern, reason in GCLOUD_RULES if pattern.search(command)]
    if re.search(r"(^|[\s;&|(])cloud-sql-proxy(\s|$)", command) and "--credentials-file" not in command:
        found.append("runs cloud-sql-proxy without --credentials-file (it would read ~/.config/gcloud ADC)")
    expected = project_id()
    if expected:
        for match in re.finditer(r"--project(?:=|\s+)([A-Za-z0-9._:-]+)", command):
            if match.group(1) != expected:
                found.append(f"targets project {match.group(1)!r} instead of {expected!r}")
    return found


def main() -> int:
    raw = sys.stdin.read()
    try:
        payload = json.loads(raw)
        command = payload.get("tool_input", {}).get("command", "")
    except ValueError:
        # Fail closed only when the raw payload looks like a GCP command.
        if GCLOUD_LIKE.search(raw):
            print("gcp-guard: could not parse hook input for a GCP command; blocked", file=sys.stderr)
            return 2
        return 0
    if not isinstance(command, str) or not command:
        return 0
    problems = violations(command)
    if problems:
        print(
            "gcp-guard blocked this command because it "
            + "; ".join(problems)
            + ". This project uses repo-local credentials in .gcp/ (see scripts/gcp/env.sh).",
            file=sys.stderr,
        )
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
