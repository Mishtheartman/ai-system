"""Wires the stages together: ingest -> extract/check -> conflicts -> review queue."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path

from casta.conflicts import find_conflicts
from casta.extractor import Extractor, default_extractor
from casta.ingestion import register_document
from casta.models import REVIEW_PENDING, Entry
from casta.pipeline import DEFAULT_MAX_RETRIES, run_extraction
from casta.review import ReviewService, export_chronology, export_entry
from casta.store import Store

log = logging.getLogger("casta.app")


@dataclass
class IngestReport:
    doc_id: str
    filename: str
    attempts: int
    entries: list[Entry] = field(default_factory=list)
    dropped: list[dict] = field(default_factory=list)
    conflicts: list[tuple[str, str]] = field(default_factory=list)


class Casta:
    def __init__(self, data_dir: str | Path, extractor: Extractor | None = None, max_retries: int = DEFAULT_MAX_RETRIES):
        self.store = Store(data_dir)
        self.extractor = extractor or default_extractor()
        self.max_retries = max_retries
        self.review = ReviewService(self.store)

    def authorize(self, matter_id: str, user_id: str) -> None:
        self.store.authorize(matter_id, user_id)

    def ingest(self, path: str | Path, matter_id: str, user_id: str) -> IngestReport:
        doc = register_document(path, matter_id, user_id, self.store)
        result = run_extraction(doc, self.extractor, self.max_retries)

        existing = self.store.matter_entries(matter_id)
        new_entries: list[Entry] = []
        for cand in result.candidates:
            entry = Entry(
                entry_id=self.store.next_entry_id(),
                matter_id=matter_id,
                date=cand["date"],
                description=cand["description"].strip(),
                parties=list(cand.get("parties", [])),
                source_file=doc.filename,
                source_page=cand["source_page"],
                source_passage=cand["source_passage"],
                status=cand["status"],
                review_state=REVIEW_PENDING,  # nothing is approved at creation
            )
            self.store.entries[entry.entry_id] = entry
            new_entries.append(entry)
            self.store.audit(user_id, "entry_proposed", matter_id, entry_id=entry.entry_id, status=entry.status, source=f"{doc.filename} p.{entry.source_page}")

        for item in result.dropped:
            self.store.audit(user_id, "selfcheck_dropped", matter_id, errors=item["errors"], passage=str(item["candidate"].get("source_passage"))[:80])

        conflicts = find_conflicts(new_entries, existing)
        for new_id, old_id in conflicts:
            for a, b in ((new_id, old_id), (old_id, new_id)):
                if b not in self.store.entries[a].conflict_with:
                    self.store.entries[a].conflict_with.append(b)
            self.store.audit(user_id, "conflict_flagged", matter_id, entries=[new_id, old_id])

        self.store.save()
        self.store.audit(user_id, "extraction_finished", matter_id, doc_id=doc.doc_id, attempts=result.attempts, proposed=len(new_entries), dropped=len(result.dropped), extractor=getattr(self.extractor, "name", "unknown"))
        return IngestReport(doc.doc_id, doc.filename, result.attempts, new_entries, result.dropped, conflicts)

    def queue(self, matter_id: str, user_id: str) -> list[Entry]:
        if not self.store.is_authorized(matter_id, user_id):
            self.store.audit(user_id, "access_denied", matter_id, op="queue")
            raise PermissionError(f"User '{user_id}' is not authorized on matter '{matter_id}'.")
        return sorted(
            (e for e in self.store.matter_entries(matter_id) if e.review_state == REVIEW_PENDING),
            key=lambda e: (e.date, e.entry_id),
        )

    def export(self, matter_id: str, user_id: str, fmt: str = "md") -> str:
        return export_chronology(self.store, matter_id, user_id, fmt)

    def export_one(self, entry_id: str, user_id: str) -> dict:
        return export_entry(self.store, entry_id, user_id)
