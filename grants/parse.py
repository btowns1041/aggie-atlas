"""Turn Grants.gov's text into clean values. Nothing here uses the network or
the database, so every rule can be tested on its own."""

import re
from datetime import date, datetime
from html import unescape
from html.parser import HTMLParser

# Eligibility codes that can include N.C. A&T, a public university.
PUBLIC_COLLEGES = "06"
OTHERS = "25"  # "see the additional information": NSF uses this a lot
UNRESTRICTED = "99"


def parse_date(text: str | None) -> date | None:
    """The calendar day in a Grants.gov date, or None if there is no date.

    The list call writes "01/07/2028". The details call writes
    "Apr 30, 2027 12:00:00 AM EDT". Only the day is kept: the midnight is a
    filler, not the hour applications are due.
    """
    text = (text or "").strip()
    if not text:
        return None
    if re.fullmatch(r"\d{1,2}/\d{1,2}/\d{4}", text):
        return datetime.strptime(text, "%m/%d/%Y").date()
    match = re.match(r"[A-Z][a-z]{2} \d{1,2}, \d{4}\b", text)
    if match:
        return datetime.strptime(match.group(), "%b %d, %Y").date()
    # Guessing could show a closed grant as open, so stop instead.
    raise ValueError(f"Unknown Grants.gov date format: {text!r}")


def parse_amount(value) -> int | None:
    """Whole dollars, or None when no amount was given.

    Grants.gov writes "none", "" or 0 when the agency left the amount out, so 0
    is not shown as "zero dollars".
    """
    text = str(value if value is not None else "").replace(",", "").replace("$", "").strip()
    if text.lower() in ("", "none"):
        return None
    if not re.fullmatch(r"\d+(\.\d+)?", text):
        raise ValueError(f"Unknown Grants.gov amount: {value!r}")
    return int(float(text)) or None


class _TextOnly(HTMLParser):
    BLOCKS = {"p", "br", "div", "li", "ul", "ol", "tr", "table", "h1", "h2", "h3", "h4", "h5", "h6"}
    SKIP = {"script", "style"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.skipping = 0

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.skipping += 1
        elif tag in self.BLOCKS:
            self.parts.append("\n- " if tag == "li" else "\n")
        elif tag == "td":
            self.parts.append(" ")

    def handle_endtag(self, tag):
        if tag in self.SKIP:
            self.skipping = max(0, self.skipping - 1)
        elif tag in self.BLOCKS:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.skipping:
            self.parts.append(data)


def html_to_text(html: str | None) -> str:
    """Plain text from an HTML description. Tags and scripts are dropped.

    The result is still outside text: it can contain a "<" that was written as
    "&lt;". Pages must show it as text, never as HTML.
    """
    parser = _TextOnly()
    parser.feed(html or "")
    parser.close()
    # Postgres cannot store a zero byte in text.
    text = "".join(parser.parts).replace("\x00", "").replace("\xa0", " ").replace("\r", "\n")
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.split("\n")]
    text = "\n".join(line for line in lines if line != "-")
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def clean_line(text: str | None) -> str:
    """One line of text with codes such as "&ndash;" turned into characters."""
    return " ".join(unescape(text or "").replace("\x00", "").split())


# How Grants.gov spells the two labels that clearly include a public university.
_PUBLIC_LABEL = "Public and State controlled institutions of higher education"
_UNRESTRICTED_LABEL = "Unrestricted"


def eligibility_text(synopsis: dict) -> str | None:
    """Who can apply: one "- " line per group, then the agency's own note."""
    groups = [clean_line(t.get("description")) for t in synopsis.get("applicantTypes") or []]
    parts = ["\n".join(f"- {group}" for group in groups if group)]
    parts.append(html_to_text(synopsis.get("applicantEligibilityDesc")))
    return "\n\n".join(part for part in parts if part) or None


def eligibility_summary(eligibility: str | None) -> str:
    """"listed", "unrestricted" or "check" for a public university like A&T.

    "check" is not a no. NSF often picks "Others" and explains it in the note.
    """
    lines = (eligibility or "").split("\n")
    if f"- {_PUBLIC_LABEL}" in lines:
        return "listed"
    if any(line.startswith(f"- {_UNRESTRICTED_LABEL}") for line in lines):
        return "unrestricted"
    return "check"
