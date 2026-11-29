"""Small, dependency-free date finder/validator.

Numeric dates like 03/04/2024 are read as US month/day/year. That is an assumption, and it is
listed as a limitation in model_card.md.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

_MONTH_NUM = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}
_MONTH = (
    r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|"
    r"Aug(?:ust)?|Sept?(?:ember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"
)

_PATTERN = re.compile(
    r"\b(?:"
    r"(?P<iso>(?P<iy>\d{4})-(?P<im>\d{2})-(?P<id>\d{2}))"
    r"|(?P<us>(?P<um>\d{1,2})/(?P<ud>\d{1,2})/(?P<uy>\d{4}))"
    rf"|(?P<mdy>(?P<mdm>{_MONTH})\.?\s+(?P<mdd>\d{{1,2}})(?:st|nd|rd|th)?,?\s+(?P<mdyy>\d{{4}}))"
    rf"|(?P<dmy>(?P<dd>\d{{1,2}})(?:st|nd|rd|th)?\s+(?P<dm>{_MONTH})\.?,?\s+(?P<dy>\d{{4}}))"
    rf"|(?P<my>(?P<mm>{_MONTH})\.?,?\s+(?P<myy>\d{{4}}))"
    r")\b"
)

_ISO_RE = re.compile(r"^(\d{4})-(\d{2})(?:-(\d{2}))?$")


@dataclass(frozen=True)
class DateHit:
    start: int
    end: int
    iso: str
    precision: str  # "day" or "month"
    raw: str


def _month(name: str) -> int:
    return _MONTH_NUM[name[:3].lower()]


def find_dates(text: str) -> list[DateHit]:
    """Return every valid date in text, in order. Impossible dates (Feb 30) are skipped."""
    hits: list[DateHit] = []
    for m in _PATTERN.finditer(text):
        try:
            if m.group("iso"):
                y, mo, d = int(m["iy"]), int(m["im"]), int(m["id"])
            elif m.group("us"):
                y, mo, d = int(m["uy"]), int(m["um"]), int(m["ud"])
            elif m.group("mdy"):
                y, mo, d = int(m["mdyy"]), _month(m["mdm"]), int(m["mdd"])
            elif m.group("dmy"):
                y, mo, d = int(m["dy"]), _month(m["dm"]), int(m["dd"])
            else:
                y, mo = int(m["myy"]), _month(m["mm"])
                date(y, mo, 1)
                hits.append(DateHit(m.start(), m.end(), f"{y:04d}-{mo:02d}", "month", m.group(0)))
                continue
            date(y, mo, d)
        except ValueError:
            continue
        hits.append(DateHit(m.start(), m.end(), f"{y:04d}-{mo:02d}-{d:02d}", "day", m.group(0)))
    return hits


def iso_precision(value: str) -> str | None:
    """Return 'day' or 'month' if value is a valid ISO date string, else None."""
    if not isinstance(value, str):
        return None
    m = _ISO_RE.match(value.strip())
    if not m:
        return None
    y, mo = int(m.group(1)), int(m.group(2))
    try:
        if m.group(3):
            date(y, mo, int(m.group(3)))
            return "day"
        date(y, mo, 1)
        return "month"
    except ValueError:
        return None
