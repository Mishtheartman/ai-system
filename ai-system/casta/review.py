"""Stage 3: the human review gate and the export gate.

The gate is structural. Entries are created as ``pending_review``; the only code path that sets
``approved`` is ``ReviewService.approve`` with an authorized human user id, and the only export
functions read approved entries.
"""

from __future__ import annotations

import json

from casta.dates import iso_precision
from casta.models import (
    ALLOWED_STATUSES,
    REVIEW_APPROVED,
    REVIEW_PENDING,
    REVIEW_REJECTED,
    Entry,
)
from casta.store import Store, utcnow


class ReviewError(Exception):
    pass


class ExportBlocked(Exception):
    pass


class ReviewService:
    def __init__(self, store: Store):
        self.store = store

    def _get(self, entry_id: str, user_id: str, op: str) -> Entry:
        entry = self.store.entries.get(entry_id)
        if entry is None:
            raise ReviewError(f"No such entry: {entry_id}")
        if not self.store.is_authorized(entry.matter_id, user_id):
            self.store.audit(user_id, "access_denied", entry.matter_id, entry_id=entry_id, op=op)
            raise ReviewError(f"User '{user_id}' is not authorized on matter '{entry.matter_id}'.")
        if entry.review_state != REVIEW_PENDING:
            raise ReviewError(f"{entry_id} is already {entry.review_state}; only pending entries can be changed.")
        return entry

    def approve(self, entry_id: str, user_id: str, acknowledge_conflict: bool = False) -> Entry:
        entry = self._get(entry_id, user_id, "approve")
        if entry.conflict_with and not acknowledge_conflict:
            raise ReviewError(
                f"{entry_id} conflicts with {', '.join(entry.conflict_with)}. "
                "Review both sources, then approve again and explicitly acknowledge the conflict "
                "(CLI: --ack-conflict; API: acknowledge_conflict=True)."
            )
        entry.review_state = REVIEW_APPROVED
        entry.reviewed_by = user_id
        entry.reviewed_at = utcnow()
        self.store.save()
        self.store.audit(user_id, "entry_approved", entry.matter_id, entry_id=entry_id, acknowledged_conflict=bool(entry.conflict_with))
        return entry

    def reject(self, entry_id: str, user_id: str, reason: str) -> Entry:
        if not reason.strip():
            raise ReviewError("A rejection reason is required.")
        entry = self._get(entry_id, user_id, "reject")
        entry.review_state = REVIEW_REJECTED
        entry.reviewed_by = user_id
        entry.reviewed_at = utcnow()
        entry.reject_reason = reason.strip()
        self.store.save()  # rejected entries are kept in history, never deleted
        self.store.audit(user_id, "entry_rejected", entry.matter_id, entry_id=entry_id, reason=entry.reject_reason)
        return entry

    def edit(self, entry_id: str, user_id: str, **fields: object) -> Entry:
        entry = self._get(entry_id, user_id, "edit")
        unknown = set(fields) - {"date", "description", "status", "parties"}
        if unknown:
            raise ReviewError(f"Cannot edit field(s): {', '.join(sorted(unknown))}")
        if "date" in fields and iso_precision(str(fields["date"])) is None:
            raise ReviewError(f"Invalid date {fields['date']!r}; use YYYY-MM-DD or YYYY-MM.")
        if "status" in fields and fields["status"] not in ALLOWED_STATUSES:
            raise ReviewError(f"Invalid status {fields['status']!r}; allowed: {sorted(ALLOWED_STATUSES)}.")
        if "description" in fields and not str(fields["description"]).strip():
            raise ReviewError("Description cannot be empty.")
        before = {k: getattr(entry, k) for k in fields}
        for k, v in fields.items():
            setattr(entry, k, v)
        entry.edited = True  # stays pending_review: an edit is not an approval
        self.store.save()
        self.store.audit(user_id, "entry_edited", entry.matter_id, entry_id=entry_id, before=before, after=dict(fields))
        return entry


def _approved(store: Store, matter_id: str) -> list[Entry]:
    return sorted(
        (e for e in store.matter_entries(matter_id) if e.review_state == REVIEW_APPROVED),
        key=lambda e: (e.date, e.entry_id),
    )


def export_entry(store: Store, entry_id: str, user_id: str) -> dict:
    entry = store.entries.get(entry_id)
    if entry is None:
        raise ExportBlocked(f"No such entry: {entry_id}")
    if not store.is_authorized(entry.matter_id, user_id):
        store.audit(user_id, "access_denied", entry.matter_id, entry_id=entry_id, op="export")
        raise ExportBlocked(f"User '{user_id}' is not authorized on matter '{entry.matter_id}'.")
    if entry.review_state != REVIEW_APPROVED:
        store.audit(user_id, "export_blocked", entry.matter_id, entry_id=entry_id, state=entry.review_state)
        raise ExportBlocked(f"{entry_id} is {entry.review_state}; only approved entries can be exported.")
    return entry.to_dict()


def export_chronology(store: Store, matter_id: str, user_id: str, fmt: str = "md") -> str:
    if not store.is_authorized(matter_id, user_id):
        store.audit(user_id, "access_denied", matter_id, op="export")
        raise ExportBlocked(f"User '{user_id}' is not authorized on matter '{matter_id}'.")
    entries = _approved(store, matter_id)
    store.audit(user_id, "export", matter_id, count=len(entries), fmt=fmt)
    if fmt == "json":
        return json.dumps([e.to_dict() for e in entries], indent=2)
    lines = [
        f"# Chronology for matter {matter_id}",
        "",
        "> Approved entries only. Status shows evidentiary basis; nothing here is marked verified.",
        "> Attorney review is required before any work product relies on this chronology.",
        "",
        "| Date | Event | Status | Source | Conflicts | Reviewed by |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for e in entries:
        desc = e.description.replace("|", "\\|")
        conflict = ", ".join(e.conflict_with) or "-"
        lines.append(
            f"| {e.date} | {desc} | {e.status} | {e.source_file} p.{e.source_page} | {conflict} | {e.reviewed_by} |"
        )
    if not entries:
        lines.append("| _no approved entries_ | | | | | |")
    return "\n".join(lines) + "\n"
