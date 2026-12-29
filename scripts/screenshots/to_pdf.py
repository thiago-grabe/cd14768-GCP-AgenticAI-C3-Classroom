"""Combine the evidence screenshots into one captioned PDF.

The classroom upload filter accepts PDF but not PNG, so the screenshots are also
delivered as starter/screenshots/assessment-conversation.pdf.

Usage: python scripts/screenshots/to_pdf.py [--dir DIR]
"""

from __future__ import annotations

import argparse
import json
import tempfile
from pathlib import Path

from fpdf import FPDF
from PIL import Image

REPO = Path(__file__).resolve().parents[2]
PANEL_WIDTH_PX = 480  # width of the dev UI side panel in the 1600 px wide screenshots


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dir", default=str(REPO / "project" / "starter" / "screenshots"))
    args = parser.parse_args()
    folder = Path(args.dir)
    manifest = json.loads((folder / "manifest.json").read_text())

    pdf = FPDF(orientation="L", unit="mm", format="A4")
    pdf.set_auto_page_break(auto=True, margin=12)  # the contents list may span pages
    pdf.add_page()
    pdf.set_font("Helvetica", style="B", size=20)
    pdf.cell(0, 20, "Betty's Bird Boutique agent - assessment conversation", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", size=12)
    pdf.multi_cell(
        0, 7,
        "Screenshots from the ADK dev UI (adk web) of one conversation in a single in-memory session. "
        "For each tool call, the side panel shows the request (function call arguments) and the response. "
        "The last page shows the session ID.",
        new_x="LMARGIN", new_y="NEXT",
    )
    intro = folder / "intro.txt"
    if intro.exists():
        pdf.ln(2)
        pdf.multi_cell(0, 6, intro.read_text().strip(), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(2)
    pdf.multi_cell(0, 7, "Contents:", new_x="LMARGIN", new_y="NEXT")
    for number, item in enumerate(manifest, start=1):
        pdf.multi_cell(0, 6, f"{number}. {item['caption']}", new_x="LMARGIN", new_y="NEXT")

    pdf.set_auto_page_break(auto=False)  # one screenshot per page from here on
    crops = Path(tempfile.mkdtemp())
    for number, item in enumerate(manifest, start=1):
        image_path = folder / item["file"]
        image = Image.open(image_path)
        width_px, height_px = image.size
        pdf.add_page()
        pdf.set_font("Helvetica", style="B", size=11)
        pdf.multi_cell(0, 6, f"{number}. {item['caption']}", new_x="LMARGIN", new_y="NEXT")
        top = pdf.get_y() + 2
        max_w, max_h = pdf.w - 20, pdf.h - top - 8
        x = 10
        if "(function call" in item["caption"] or "(function response" in item["caption"]:
            # Enlarged crop of the side panel, which holds the request/response details.
            panel = image.crop((0, 95, PANEL_WIDTH_PX, height_px))
            panel_path = crops / f"panel-{number}.png"
            panel.save(panel_path)
            panel_h = max_h
            panel_w = panel_h * panel.width / panel.height
            pdf.image(str(panel_path), x=x, y=top, w=panel_w, h=panel_h)
            x += panel_w + 4
            max_w -= panel_w + 4
        scale = min(max_w / width_px, max_h / height_px)
        pdf.image(str(image_path), x=x, y=top, w=width_px * scale, h=height_px * scale)

    target = folder / "assessment-conversation.pdf"
    pdf.output(str(target))
    print(f"wrote {target} ({len(manifest)} screenshots)")


if __name__ == "__main__":
    main()
