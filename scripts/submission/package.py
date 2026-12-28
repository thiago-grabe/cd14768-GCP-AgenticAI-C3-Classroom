"""Build the submission zip of project/starter, applying the classroom upload filter.

The classroom only accepts files matching its upload regex (code, text, markdown,
YAML, SQL, PDF, ...). Anything else, such as PNG screenshots, would be silently
dropped, so this script reports it. Secrets (.env) and caches are never included.

Output: reports/submission/starter.zip
"""

from __future__ import annotations

import re
import sys
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
STARTER = REPO / "project" / "starter"
OUTPUT = REPO / "reports" / "submission" / "starter.zip"

# Copied from the classroom project workspace settings.
UPLOAD_FILTER = re.compile(
    r"\A(?!(((.*/)?(__MACOSX|\.git|node_modules|bower_components|jspm_packages|\.idea|build|"
    r".ipynb_checkpoints|\.Trash-0|logs)(\Z|/))))((.*\.(js|css|py|html|htm|txt|md|markdown|sql|"
    r"swift|java|ts|gradle|xml|rst|yml|yaml|rmd|pdf|docx|h|H|hh|hxx|h\+\+|c|C|cc|cpp|cxx|c\+\+|kt)\Z)|"
    r"((.*/)?(README|Readme|readme|Makefile)\Z))"
)
NEVER = re.compile(r"(^|/)(\.env(\..*)?|__pycache__|\.adk|\.DS_Store)(/|$)")
REQUIRED = [
    "starter/agent.py", "starter/__init__.py", "starter/agent-prompt.txt", "starter/datastore.py",
    "starter/search_agent.py", "starter/search-prompt.txt", "starter/tools.yaml", "starter/requirements.txt",
]


def main() -> int:
    included, dropped = [], []
    for path in sorted(p for p in STARTER.rglob("*") if p.is_file()):
        rel = "starter/" + path.relative_to(STARTER).as_posix()
        if NEVER.search(rel):
            continue
        (included if UPLOAD_FILTER.match(rel) else dropped).append((rel, path))

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(OUTPUT, "w", zipfile.ZIP_DEFLATED) as archive:
        for rel, path in included:
            archive.write(path, rel)

    print(f"wrote {OUTPUT.relative_to(REPO)} with {len(included)} files:")
    for rel, _ in included:
        print(f"  + {rel}")
    for rel, _ in dropped:
        print(f"  - {rel}   (rejected by the classroom upload filter)")
    names = {rel for rel, _ in included}
    missing = [r for r in REQUIRED if r not in names]
    has_evidence = any(r.startswith("starter/screenshots/") and r.endswith(".pdf") for r in names)
    if missing:
        print(f"ERROR missing required files: {missing}")
    if not has_evidence:
        print("ERROR no screenshots PDF in starter/screenshots/")
    return 1 if missing or not has_evidence else 0


if __name__ == "__main__":
    sys.exit(main())
