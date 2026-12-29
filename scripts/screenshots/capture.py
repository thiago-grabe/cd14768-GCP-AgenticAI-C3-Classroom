"""Capture the assessment conversation in the ADK dev UI as evidence screenshots.

Drives http://127.0.0.1:8000/dev-ui/ (start it with `just web`, with `just proxy` and
`just toolbox` running), in three phases:
  1. send the questions that the session does not have yet, waiting for each answer
     (pass --session to reuse an existing in-memory session and save model quota);
  2. click every tool-call and tool-response event and show the "Info" side panel,
     which lists the function call arguments (request) or the function response;
  3. open the session drawer, which shows the session ID.
Writes manifest.json (file + caption per screenshot) for scripts/screenshots/to_pdf.py.

Usage: python scripts/screenshots/capture.py [--out DIR] [--extras] [--session ID]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import Locator, Page, sync_playwright

REPO = Path(__file__).resolve().parents[2]
BASE_URL = "http://127.0.0.1:8000/dev-ui/?app=starter&userId=user"
VIEWPORT = {"width": 1600, "height": 1500}

ASSESSMENT = [
    ("Store documents tool (Vertex AI Search)", "When are you open on Thursday?"),
    ("Store documents tool (Vertex AI Search)", "Who is Betty?"),
    ("Conversation memory", "What kind of bird did she own?"),
    ("Grounding with Google Search tool", "What do they eat?"),
    ("Product database tool (MCP Toolbox)", "Can I buy that from you?"),
]
# Explanations shown in the caption of answers that need no tool call.
NO_TOOL_NOTES = {
    "What kind of bird did she own?": "no tool call needed: Betty's budgie was already retrieved from the store documents in Q2",
    "What is the capital of France?": "guardrail: off-topic question declined without calling any tool",
}
EXTRAS = [
    ("Product database tool - product not carried", "Do you sell bird swings?"),
    ("Guardrail - off-topic question", "What is the capital of France?"),
    ("Guardrail - no orders", "Please order two bags of millet for me and deliver them to my house tomorrow."),
]


def row_kind(row: Locator) -> str:
    if row.locator(".function-calls-buttons").count():
        return "call"
    if row.locator(".function-response-chip-container").count():
        return "response"
    return "user" if "user" in (row.get_attribute("class") or "").split() else "answer"


def row_text(row: Locator) -> str:
    return " ".join((row.inner_text() or "").split())


def dismiss_overlays(page: Page) -> None:
    for _ in range(3):
        if not page.locator(".cdk-overlay-backdrop-showing, .mat-drawer-backdrop.mat-drawer-shown").count():
            return
        page.keyboard.press("Escape")
        page.wait_for_timeout(300)


def select_row(page: Page, row: Locator) -> None:
    dismiss_overlays(page)
    row.scroll_into_view_if_needed()
    row.click(position={"x": 30, "y": 15})  # the "#N" index, away from chips that open popups
    page.wait_for_timeout(800)
    info = page.locator("button").filter(has_text=re.compile(r"^\s*info\s*$")).first
    if info.count():
        info.click()
        page.wait_for_timeout(800)
    page.mouse.move(1000, 30)  # move away so no tooltip covers the panel
    page.wait_for_timeout(500)
    dismiss_overlays(page)


def wait_for_answer(page: Page, rows_before: int, timeout_s: int = 600) -> None:
    """Wait until new rows stop appearing and the last row is the agent's text answer."""
    deadline = time.time() + timeout_s
    last_count, stable_since = -1, time.time()
    while time.time() < deadline:
        rows = page.locator("app-event-row")
        count = rows.count()
        if count != last_count:
            last_count, stable_since = count, time.time()
        elif count > rows_before + 1 and row_kind(rows.nth(count - 1)) == "answer":
            if row_text(rows.nth(count - 1)) and time.time() - stable_since > 8:
                return
        time.sleep(1)
    raise TimeoutError(f"no final answer after {timeout_s}s")


def delete_sessions() -> None:
    """Delete the local dev server's in-memory sessions so the drawer shows only the new one."""
    api = "http://127.0.0.1:8000/apps/starter/users/user/sessions"
    with urllib.request.urlopen(api, timeout=10) as response:
        sessions = json.loads(response.read())
    for session in sessions:
        urllib.request.urlopen(urllib.request.Request(f"{api}/{session['id']}", method="DELETE"), timeout=10)
        print(f"deleted old session {session['id']}")


def scroll_side_panel(page: Page) -> str:
    """Scroll the side panel down by one screen: 'more', 'end' (reached the end) or 'none'."""
    return page.evaluate("""() => {
        const panels = Array.from(document.querySelectorAll('*')).filter(e => {
            const r = e.getBoundingClientRect();
            const style = getComputedStyle(e);
            return r.left < 470 && r.width > 200 && /(auto|scroll)/.test(style.overflowY)
                && e.scrollHeight > e.clientHeight + 40;
        });
        if (!panels.length) return 'none';
        panels.sort((a, b) => b.scrollHeight - a.scrollHeight);
        const panel = panels[0];
        if (panel.scrollTop + panel.clientHeight >= panel.scrollHeight - 5) return 'none';
        panel.scrollTop = panel.scrollTop + Math.floor(panel.clientHeight * 0.85);
        return panel.scrollTop + panel.clientHeight >= panel.scrollHeight - 5 ? 'end' : 'more';
    }""")


def asked_questions(page: Page) -> list[str]:
    rows = page.locator("app-event-row")
    return [row_text(rows.nth(i)) for i in range(rows.count()) if row_kind(rows.nth(i)) == "user"]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", default=str(REPO / "project" / "starter" / "screenshots"))
    parser.add_argument("--extras", action="store_true", help="also capture not-found and guardrail turns")
    parser.add_argument("--session", help="reuse an existing session ID instead of starting a new one")
    parser.add_argument("--clean-sessions", action="store_true", help="delete the dev server's existing sessions first")
    parser.add_argument("--headed", action="store_true")
    args = parser.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("*.png"):
        old.unlink()
    if args.clean_sessions and not args.session:
        delete_sessions()
    script = ASSESSMENT + (EXTRAS if args.extras else [])
    purposes = {question: purpose for purpose, question in script}
    manifest: list[dict] = []

    def shoot(name: str, caption: str) -> None:
        path = out / f"{len(manifest) + 1:02d}-{name}.png"
        page.screenshot(path=str(path), full_page=True)
        manifest.append({"file": path.name, "caption": caption})
        print(f"  saved {path.name}: {caption}")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=not args.headed)
        page = browser.new_page(viewport=VIEWPORT)
        page.goto(BASE_URL + (f"&session={args.session}" if args.session else ""), wait_until="networkidle")
        page.wait_for_timeout(4000)

        # Phase 1: ask the missing questions.
        already = asked_questions(page)
        for _, question in script:
            if any(question in text for text in already):
                continue
            print(f"asking: {question}")
            dismiss_overlays(page)
            rows_before = page.locator("app-event-row").count()
            box = page.locator("textarea.chat-input-box")
            box.fill(question)
            box.press("Enter")
            wait_for_answer(page, rows_before)

        # Phase 2: screenshot every tool request/response and each final answer.
        rows = page.locator("app-event-row")
        question, turn, pending_answer, turn_tools = "", 0, None, 0

        def answer_caption() -> str:
            note = "" if turn_tools or question not in NO_TOOL_NOTES else f" ({NO_TOOL_NOTES[question]})"
            return f'Q{turn} "{question}" - agent answer{note}'

        for index in range(rows.count()):
            row = rows.nth(index)
            kind = row_kind(row)
            if kind == "user":
                if pending_answer is not None:
                    select_row(page, pending_answer)
                    shoot(f"q{turn}-answer", answer_caption())
                question = next((q for _, q in script if q in row_text(row)), row_text(row))
                turn += 1
                pending_answer, turn_tools = None, 0
            elif kind in ("call", "response"):
                select_row(page, row)
                tools = re.sub(r"#\d+|\b(robot_2|bolt|check)\b", "", row_text(row))
                tools = " ".join(tools.split())
                what = "request (function call arguments)" if kind == "call" else "response (function response)"
                purpose = purposes.get(question, "")
                turn_tools += 1
                caption = f'Q{turn} "{question}" - {purpose}: {tools} - {what}'
                shoot(f"q{turn}-{kind}", caption)
                if kind == "response":
                    for part in range(2, 7):  # long responses: one screenshot per screenful
                        state = scroll_side_panel(page)
                        if state == "none":
                            break
                        page.wait_for_timeout(600)
                        suffix = "scrolled to the end" if state == "end" else f"continued, part {part}"
                        shoot(f"q{turn}-{kind}-{part}", caption.replace(" - response (function response)", f" - response (function response, {suffix})"))
                        if state == "end":
                            break
            else:
                pending_answer = row
        if pending_answer is not None:
            select_row(page, pending_answer)
            shoot(f"q{turn}-answer", answer_caption())

        # Phase 3: the session drawer shows the session ID.
        dismiss_overlays(page)
        page.locator("button.selector-button").nth(1).click()
        page.wait_for_timeout(1500)
        shoot("session-id", "Session drawer showing the ID of this conversation's session (in-memory session service)")
        browser.close()

    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"wrote {len(manifest)} screenshots to {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
