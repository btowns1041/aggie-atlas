"""The shared page frame: menu, footer, CSS and script tags.

A page is a small HTML file holding only what goes inside <main>. This module
wraps it, so every page gets the same menu.

    from web.layout import render_page

    @router.get("/grants", response_class=HTMLResponse)
    def grants_page():
        return render_page("Grants", "grants/page.html", script="grants/grants.js")

Both paths are inside web/static/. The HTML file is written by us and never
contains outside text. Data arrives later as JSON, and the script puts it on the
page as plain text with the helpers in web/static/shared.js.
"""

from html import escape
from pathlib import Path

STATIC = Path(__file__).resolve().parent / "static"

# (address, name in the menu)
HOME = ("/", "Find labs")
MENU = {"grants": ("/grants", "Find grants"), "internships": ("/internships", "Find companies")}

# Filled in by web/app.py with the parts that exist, so the menu has no dead links.
available_parts: list[str] = []


def render_page(title: str, fragment: str, script: str | None = None, active: str = "") -> str:
    """A whole HTML page. active is the address of the menu item to highlight."""
    body = (STATIC / fragment).read_text(encoding="utf-8")
    links = []
    for address, name in [HOME, *(MENU[part] for part in available_parts)]:
        current = ' aria-current="page"' if address == active else ""
        links.append(f'<li><a href="{address}"{current}>{name}</a></li>')
    script_tag = (
        f'<script type="module" src="/static/{escape(script)}"></script>' if script else ""
    )
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title)} | Aggie Atlas</title>
<link rel="icon" href="/static/icon.svg" type="image/svg+xml">
<link rel="stylesheet" href="/static/style.css">
{script_tag}
</head>
<body>
<a class="skip" href="#main">Skip to the main content</a>
<header class="top">
<a class="brand" href="/">Aggie Atlas</a>
<nav aria-label="Main"><ul>{"".join(links)}</ul></nav>
</header>
<main id="main" tabindex="-1">
{body}
</main>
<footer>
<p>A student project, not an official NC A&amp;T site. It uses public information only,
and every fact links to its source.</p>
</footer>
</body>
</html>"""
