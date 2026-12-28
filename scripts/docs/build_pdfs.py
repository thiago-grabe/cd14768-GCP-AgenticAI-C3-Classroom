"""Build the extra store documents (PDF) from the markdown sources in assets/docs-src.

Supports the small markdown subset used there: "# " and "## " headings, "- " bullets
and paragraphs. Output goes to project/starter/docs/, next to the original PDFs.
"""

from __future__ import annotations

from pathlib import Path

from fpdf import FPDF

REPO = Path(__file__).resolve().parents[2]
SOURCES = REPO / "assets" / "docs-src"
OUTPUT = REPO / "project" / "starter" / "docs"


def build(source: Path) -> Path:
    pdf = FPDF(format="Letter")
    pdf.set_margins(25, 25, 25)
    pdf.set_auto_page_break(auto=True, margin=25)
    pdf.add_page()
    paragraph: list[str] = []

    def flush() -> None:
        if paragraph:
            pdf.set_font("Helvetica", size=11)
            pdf.multi_cell(0, 6, " ".join(paragraph), new_x="LMARGIN", new_y="NEXT")
            pdf.ln(3)
            paragraph.clear()

    for raw in source.read_text(encoding="utf-8").splitlines():
        line = raw.rstrip()
        if line.startswith("# "):
            flush()
            pdf.set_font("Helvetica", style="B", size=18)
            pdf.multi_cell(0, 9, line[2:], new_x="LMARGIN", new_y="NEXT")
            pdf.ln(3)
        elif line.startswith("## "):
            flush()
            pdf.set_font("Helvetica", style="B", size=13)
            pdf.multi_cell(0, 7, line[3:], new_x="LMARGIN", new_y="NEXT")
            pdf.ln(1)
        elif line.startswith("- "):
            flush()
            pdf.set_font("Helvetica", size=11)
            pdf.multi_cell(0, 6, "- " + line[2:], new_x="LMARGIN", new_y="NEXT")
        elif not line.strip():
            flush()
        else:
            paragraph.append(line.strip())
    flush()

    target = OUTPUT / f"{source.stem}.pdf"
    pdf.output(str(target))
    return target


def main() -> None:
    for source in sorted(SOURCES.glob("*.md")):
        print(f"wrote {build(source).relative_to(REPO)}")


if __name__ == "__main__":
    main()
