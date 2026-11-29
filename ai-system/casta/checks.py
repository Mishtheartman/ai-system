"""Status tagger and the self-check that guards the agent loop."""

from __future__ import annotations

import re
from typing import Any

from casta.dates import iso_precision
from casta.models import (
    ALLOWED_STATUSES,
    STATUS_CLIENT,
    STATUS_DOCUMENT,
    STATUS_PENDING,
    Document,
)

_CLIENT_CUES = re.compile(
    r"\b(client|plaintiff)\s+(states?|stated|reports?|reported|recalls?|recalled|says|said|"
    r"described|believes?)\b|\baccording to the client\b|\bper (the )?client\b",
    re.IGNORECASE,
)


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip().lower()


def tag_status(candidate: dict[str, Any]) -> str:
    """Rule-based evidentiary tag. Never returns 'verified' (it is not an allowed status)."""
    passage = candidate.get("source_passage") or ""
    if _CLIENT_CUES.search(passage):
        return STATUS_CLIENT
    if iso_precision(candidate.get("date", "")) != "day":
        return STATUS_PENDING  # month-only or unparseable dates need a human to pin down
    return STATUS_DOCUMENT


def check_candidate(candidate: dict[str, Any], doc: Document) -> list[str]:
    """Return a list of human-readable problems. Empty list means the candidate passes."""
    errors: list[str] = []

    if not str(candidate.get("description", "")).strip():
        errors.append("description is empty")

    if iso_precision(candidate.get("date", "")) is None:
        errors.append(f"date {candidate.get('date')!r} is not a valid ISO date (YYYY-MM-DD or YYYY-MM)")

    status = candidate.get("status")
    if not status:
        errors.append("status is not set")
    elif status not in ALLOWED_STATUSES:
        errors.append(
            f"status {status!r} is not allowed; use one of {sorted(ALLOWED_STATUSES)} "
            "(the system never assigns 'verified')"
        )

    if candidate.get("source_file") != doc.filename:
        errors.append(f"source_file {candidate.get('source_file')!r} does not match {doc.filename!r}")

    page = candidate.get("source_page")
    passage = _norm(candidate.get("source_passage", ""))
    if not isinstance(page, int) or isinstance(page, bool) or not 1 <= page <= len(doc.pages):
        errors.append(f"source_page {page!r} is outside 1..{len(doc.pages)}")
    elif not passage:
        errors.append("source_passage is empty")
    elif passage not in _norm(doc.pages[page - 1]):
        errors.append(f"source_passage was not found verbatim on page {page}")

    return errors
