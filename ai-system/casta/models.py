"""Data models. There is deliberately no 'verified' status anywhere in this module."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

# The only evidentiary statuses the system can assign. "verified" is intentionally absent:
# an entry can be approved by a human reviewer, but CASTA never labels a fact verified.
STATUS_CLIENT = "client_account"
STATUS_DOCUMENT = "extracted_from_document"
STATUS_PENDING = "pending_verification"
ALLOWED_STATUSES = frozenset({STATUS_CLIENT, STATUS_DOCUMENT, STATUS_PENDING})

REVIEW_PENDING = "pending_review"
REVIEW_APPROVED = "approved"
REVIEW_REJECTED = "rejected"


@dataclass
class Document:
    doc_id: str
    matter_id: str
    filename: str
    filetype: str
    registered_at: str
    uploaded_by: str
    pages: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Document":
        return cls(**d)


@dataclass
class Entry:
    entry_id: str
    matter_id: str
    date: str  # ISO "YYYY-MM-DD" or "YYYY-MM" (month precision)
    description: str
    parties: list[str]
    source_file: str
    source_page: int  # 1-based
    source_passage: str
    status: str
    review_state: str = REVIEW_PENDING
    conflict_with: list[str] = field(default_factory=list)
    edited: bool = False
    reviewed_by: str | None = None
    reviewed_at: str | None = None
    reject_reason: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Entry":
        return cls(**d)
