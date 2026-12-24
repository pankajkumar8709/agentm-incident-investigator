"""Render docs/design.md to docs/design.html (A4 print styles) for PDF export.

Usage:
    python scripts/design_pdf.py            # writes docs/design.html
    cd web; node e2e/print_pdf.mjs          # prints it to docs/design.pdf with headless Chrome

Needs the `markdown` package (pip install markdown); it is not a runtime dependency of AgentM.
"""
from pathlib import Path

import markdown

ROOT = Path(__file__).resolve().parent.parent
CSS = """
@page { size: A4; margin: 14mm 14mm 14mm 14mm; }
body { font-family: 'Segoe UI', Arial, sans-serif; font-size: 9.2pt; line-height: 1.32; color: #111; }
h1 { font-size: 15pt; margin: 0 0 6px; }
h2 { font-size: 11pt; margin: 10px 0 4px; border-bottom: 1px solid #ccc; }
h3 { font-size: 10pt; margin: 8px 0 3px; }
p, li { margin: 3px 0; }
ul, ol { padding-left: 18px; margin: 3px 0; }
table { border-collapse: collapse; width: 100%; font-size: 8pt; margin: 4px 0; }
th, td { border: 1px solid #bbb; padding: 2px 4px; text-align: left; vertical-align: top; }
code { font-family: Consolas, monospace; font-size: 8pt; background: #f2f2f2; padding: 0 2px; }
pre { background: #f6f6f6; padding: 4px; font-size: 7.5pt; white-space: pre-wrap; }
"""


def main() -> None:
    src = (ROOT / "docs" / "design.md").read_text(encoding="utf-8")
    body = markdown.markdown(src, extensions=["tables", "fenced_code"])
    html = f"<!doctype html><html><head><meta charset='utf-8'><title>AgentM design</title><style>{CSS}</style></head><body>{body}</body></html>"
    out = ROOT / "docs" / "design.html"
    out.write_text(html, encoding="utf-8")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
