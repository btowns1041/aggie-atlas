"""Decide whether a grant is still open.

Grants.gov gives a closing day but no hour or time zone. Our rule: a grant stays
open through the end of its closing day in US Eastern time, which is the time in
Greensboro. The real cutoff can be earlier that day, so pages tell people to
check the official notice.

This is worked out each time a page is viewed. A grant that closed after the
last load is therefore hidden without loading again.
"""

from datetime import date, datetime
from zoneinfo import ZoneInfo

EASTERN = ZoneInfo("America/New_York")


def today_eastern(now: datetime | None = None) -> date:
    """Today's date in Greensboro. now is for tests and must have a time zone."""
    if now is None:
        now = datetime.now(EASTERN)
    if now.tzinfo is None:
        raise ValueError("now needs a time zone")
    return now.astimezone(EASTERN).date()


def is_open(closes_on: date | None, today: date) -> bool:
    """No closing day counts as open. Pages say "no deadline listed" for those."""
    return closes_on is None or closes_on >= today
