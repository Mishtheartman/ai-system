"""Stage 2b: flag conflicts between a new entry and the existing chronology.

Conflicts are flagged, never resolved. The rule is intentionally narrow: two entries from
DIFFERENT source files describe the same once-only event type but give different dates.
Repeatable events (therapy sessions, follow-ups) are excluded because different dates for them
are normal. This is a keyword heuristic, not a language model.
"""

from __future__ import annotations

import re

from casta.models import REVIEW_REJECTED, Entry

# Order matters: the first matching type wins, so an ER visit that mentions a "collision" is an
# ER visit, not the incident itself.
_EVENT_TYPES: list[tuple[str, re.Pattern[str]]] = [
    ("surgery", re.compile(r"\b(surgery|surgical|operation was performed)\b", re.I)),
    ("mri", re.compile(r"\bMRI\b|magnetic resonance", re.I)),
    ("er_visit", re.compile(r"\b(emergency (department|room|visit)|\bER\b)", re.I)),
    ("incident", re.compile(r"\b(collision|accident|crash)\b", re.I)),
]


def event_type(description: str) -> str | None:
    for name, pattern in _EVENT_TYPES:
        if pattern.search(description):
            return name
    return None


def find_conflicts(new_entries: list[Entry], existing: list[Entry]) -> list[tuple[str, str]]:
    """Return (new_entry_id, existing_entry_id) pairs that conflict."""
    pairs: list[tuple[str, str]] = []
    pool = [e for e in existing if e.review_state != REVIEW_REJECTED]
    for new in new_entries:
        new_type = event_type(new.description)
        if new_type is None:
            continue
        for old in pool:
            if old.entry_id == new.entry_id or old.source_file == new.source_file:
                continue
            if event_type(old.description) == new_type and old.date != new.date:
                pairs.append((new.entry_id, old.entry_id))
    return pairs
