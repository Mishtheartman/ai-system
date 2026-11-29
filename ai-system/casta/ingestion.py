"""Stage 1: validate the upload, check matter authorization, register it, extract text by page."""

from __future__ import annotations

import logging
from pathlib import Path

from casta.models import Document
from casta.store import Store, utcnow

log = logging.getLogger("casta.ingestion")

SUPPORTED_EXTENSIONS = {".txt", ".pdf"}
MAX_BYTES = 5 * 1024 * 1024


class IngestionError(Exception):
    """Raised with a clear, user-facing message when a document cannot be registered."""


def _read_pages(path: Path, ext: str) -> list[str]:
    if ext == ".txt":
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError as exc:
            raise IngestionError(f"{path.name} is not valid UTF-8 text.") from exc
        # A form feed (\f) marks a page break in plain-text exports.
        return text.split("\f")
    from pypdf import PdfReader  # imported lazily so .txt-only use needs no PDF library

    try:
        reader = PdfReader(str(path))
        return [(page.extract_text() or "") for page in reader.pages]
    except Exception as exc:  # pypdf raises several unrelated error types on bad input
        raise IngestionError(f"{path.name} could not be read as a PDF ({type(exc).__name__}).") from exc


def register_document(path: str | Path, matter_id: str, user_id: str, store: Store) -> Document:
    path = Path(path)
    if not store.is_authorized(matter_id, user_id):
        store.audit(user_id, "access_denied", matter_id, file=path.name, op="ingest")
        raise IngestionError(f"User '{user_id}' is not authorized on matter '{matter_id}'.")

    ext = path.suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        store.audit(user_id, "ingest_rejected", matter_id, file=path.name, reason="unsupported_type")
        raise IngestionError(
            f"Unsupported file type '{ext or '(none)'}'. Supported types: "
            + ", ".join(sorted(SUPPORTED_EXTENSIONS))
            + "."
        )
    if not path.is_file():
        store.audit(user_id, "ingest_rejected", matter_id, file=path.name, reason="not_found")
        raise IngestionError(f"File not found: {path}")
    if path.stat().st_size > MAX_BYTES:
        store.audit(user_id, "ingest_rejected", matter_id, file=path.name, reason="too_large")
        raise IngestionError(f"{path.name} exceeds the {MAX_BYTES // (1024 * 1024)} MB limit.")

    try:
        pages = _read_pages(path, ext)
    except IngestionError as exc:
        store.audit(user_id, "ingest_rejected", matter_id, file=path.name, reason="unreadable")
        raise exc
    if not any(p.strip() for p in pages):
        store.audit(user_id, "ingest_rejected", matter_id, file=path.name, reason="no_text")
        raise IngestionError(f"{path.name} contains no extractable text (scanned images are not supported).")

    doc = Document(
        doc_id=store.next_doc_id(),
        matter_id=matter_id,
        filename=path.name,
        filetype=ext.lstrip("."),
        registered_at=utcnow(),
        uploaded_by=user_id,
        pages=pages,
    )
    store.documents[doc.doc_id] = doc
    store.save()
    store.audit(user_id, "document_registered", matter_id, doc_id=doc.doc_id, file=doc.filename, pages=len(pages))
    log.info("registered %s as %s (%d pages)", doc.filename, doc.doc_id, len(pages))
    return doc
