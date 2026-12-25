"""Génère docs/rapport.pdf (A4), docs/poster.pdf (A1) et docs/slides.pdf depuis ce dossier.

uvx --with playwright playwright install --only-shell chromium   (une fois)
uv run --no-project --with playwright python docs/livrables/build.py
"""

from pathlib import Path

import architecture
from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
FOOTER = (
    '<div style="width:100%;font:8px Ubuntu,sans-serif;color:#5b7472;padding:0 18mm;'
    'display:flex;justify-content:space-between"><span>Scoring de crédit — Dorra Trabelsi</span>'
    '<span class="pageNumber"></span></div>'
)


def main() -> None:
    architecture.main()
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.goto((HERE / "rapport.html").as_uri(), wait_until="networkidle")
        page.pdf(
            path=HERE.parent / "rapport.pdf", format="A4", print_background=True,
            display_header_footer=True, header_template="<span></span>", footer_template=FOOTER,
            margin={"top": "16mm", "bottom": "17mm", "left": "18mm", "right": "18mm"},
        )  # fmt: skip
        page.goto((HERE / "poster.html").as_uri(), wait_until="networkidle")
        page.pdf(
            path=HERE.parent / "poster.pdf", width="594mm", height="841mm", print_background=True
        )
        page.goto((HERE / "slides.html").as_uri(), wait_until="networkidle")
        page.pdf(
            path=HERE.parent / "slides.pdf", width="320mm", height="180mm", print_background=True
        )
        browser.close()


if __name__ == "__main__":
    main()
