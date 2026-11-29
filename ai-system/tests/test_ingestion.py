import pytest

from casta.ingestion import IngestionError
from tests.conftest import MATTER, USER, make_pdf


def test_unsupported_file_type_is_rejected_and_logged(app, syn):
    with pytest.raises(IngestionError, match="Unsupported file type '.docx'"):
        app.ingest(syn / "witness_note.docx", MATTER, USER)
    assert app.store.documents == {}
    actions = [r["action"] for r in app.store.read_audit()]
    assert "ingest_rejected" in actions


def test_empty_document_is_rejected(app, syn):
    with pytest.raises(IngestionError, match="no extractable text"):
        app.ingest(syn / "empty.txt", MATTER, USER)


def test_missing_file_is_rejected(app, tmp_path):
    with pytest.raises(IngestionError, match="not found"):
        app.ingest(tmp_path / "nope.txt", MATTER, USER)


def test_unauthorized_user_cannot_ingest(app, syn):
    with pytest.raises(IngestionError, match="not authorized"):
        app.ingest(syn / "police_report_oak5th.txt", MATTER, "intruder")
    assert app.store.documents == {}
    assert any(r["action"] == "access_denied" and r["user_id"] == "intruder" for r in app.store.read_audit())


def test_user_authorized_on_other_matter_is_denied(app, syn):
    app.authorize("M-002", "other_user")
    with pytest.raises(IngestionError, match="not authorized"):
        app.ingest(syn / "police_report_oak5th.txt", MATTER, "other_user")


def test_form_feed_splits_pages_and_pages_are_recorded(app, syn):
    report = app.ingest(syn / "medical_record_rivera.txt", MATTER, USER)
    doc = app.store.documents[report.doc_id]
    assert len(doc.pages) == 2
    assert {e.source_page for e in report.entries} == {1, 2}


def test_pdf_is_supported_with_page_references(app, tmp_path):
    pdf = tmp_path / "visit.pdf"
    make_pdf(
        pdf,
        [
            "Patient seen at Lakeside Hospital on March 3, 2024 for neck pain.",
            "Follow-up visit with Dr. Patel on April 9, 2024 showed improvement.",
        ],
    )
    report = app.ingest(pdf, MATTER, USER)
    assert [(e.date, e.source_page) for e in report.entries] == [("2024-03-03", 1), ("2024-04-09", 2)]


def test_corrupt_pdf_is_rejected_cleanly(app, tmp_path):
    bad = tmp_path / "broken.pdf"
    bad.write_bytes(b"%PDF-1.4 this is not really a pdf")
    with pytest.raises(IngestionError):
        app.ingest(bad, MATTER, USER)
