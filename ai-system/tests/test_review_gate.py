"""The review gate: structural guarantees that nothing unreviewed is presented as approved fact."""

import pytest

from casta.models import ALLOWED_STATUSES, REVIEW_APPROVED, REVIEW_PENDING, REVIEW_REJECTED
from casta.review import ExportBlocked, ReviewError
from tests.conftest import MATTER, USER

TXT_FILES = [
    "medical_record_rivera.txt",
    "police_report_oak5th.txt",
    "client_intake_rivera.txt",
    "insurance_letter_rivera.txt",
    "therapy_notes_rivera.txt",
]


def ingest_all(app, syn):
    for name in TXT_FILES:
        app.ingest(syn / name, MATTER, USER)


def test_no_entry_is_auto_verified_or_auto_approved(app, syn):
    ingest_all(app, syn)
    entries = list(app.store.entries.values())
    assert len(entries) >= 10
    for e in entries:
        assert e.status in ALLOWED_STATUSES and e.status != "verified"
        assert e.review_state == REVIEW_PENDING
        assert e.reviewed_by is None


def test_unapproved_entries_cannot_be_exported(app, syn):
    ingest_all(app, syn)
    first = next(iter(app.store.entries))
    with pytest.raises(ExportBlocked, match="only approved entries"):
        app.export_one(first, USER)
    assert "no approved entries" in app.export(MATTER, USER)
    assert any(r["action"] == "export_blocked" for r in app.store.read_audit())


def test_only_approved_entries_appear_in_export(app, syn):
    app.ingest(syn / "medical_record_rivera.txt", MATTER, USER)
    ids = sorted(app.store.entries)
    app.review.approve(ids[0], USER)
    app.review.reject(ids[1], USER, "wrong patient")
    out = app.export(MATTER, USER)
    assert app.store.entries[ids[0]].description in out
    assert app.store.entries[ids[1]].description not in out
    assert app.store.entries[ids[2]].description not in out  # still pending
    assert "nothing here is marked verified" in out
    assert app.export_one(ids[0], USER)["review_state"] == REVIEW_APPROVED


def test_json_export_contains_only_approved(app, syn):
    app.ingest(syn / "medical_record_rivera.txt", MATTER, USER)
    eid = sorted(app.store.entries)[0]
    app.review.approve(eid, USER)
    import json

    rows = json.loads(app.export(MATTER, USER, "json"))
    assert [r["entry_id"] for r in rows] == [eid]


def test_unauthorized_user_cannot_review_or_export(app, syn):
    app.ingest(syn / "medical_record_rivera.txt", MATTER, USER)
    eid = sorted(app.store.entries)[0]
    with pytest.raises(ReviewError, match="not authorized"):
        app.review.approve(eid, "intruder")
    with pytest.raises(ExportBlocked, match="not authorized"):
        app.export(MATTER, "intruder")
    with pytest.raises(PermissionError):
        app.queue(MATTER, "intruder")
    assert app.store.entries[eid].review_state == REVIEW_PENDING


def test_conflicted_entry_needs_explicit_acknowledgement(app, syn):
    app.ingest(syn / "police_report_oak5th.txt", MATTER, USER)
    report = app.ingest(syn / "client_intake_rivera.txt", MATTER, USER)
    new_id = report.conflicts[0][0]
    with pytest.raises(ReviewError, match="conflicts with"):
        app.review.approve(new_id, USER)
    app.review.approve(new_id, USER, acknowledge_conflict=True)
    assert app.store.entries[new_id].review_state == REVIEW_APPROVED
    approved_audit = [r for r in app.store.read_audit() if r["action"] == "entry_approved"]
    assert approved_audit[-1]["details"]["acknowledged_conflict"] is True


def test_edit_cannot_introduce_verified_or_bad_dates(app, syn):
    app.ingest(syn / "medical_record_rivera.txt", MATTER, USER)
    eid = sorted(app.store.entries)[0]
    with pytest.raises(ReviewError, match="Invalid status"):
        app.review.edit(eid, USER, status="verified")
    with pytest.raises(ReviewError, match="Invalid date"):
        app.review.edit(eid, USER, date="2024-02-30")
    with pytest.raises(ReviewError, match="Cannot edit"):
        app.review.edit(eid, USER, review_state="approved")
    assert app.store.entries[eid].review_state == REVIEW_PENDING


def test_edit_keeps_entry_pending_and_is_audited(app, syn):
    app.ingest(syn / "medical_record_rivera.txt", MATTER, USER)
    eid = sorted(app.store.entries)[0]
    app.review.edit(eid, USER, description="Corrected description")
    e = app.store.entries[eid]
    assert e.edited and e.review_state == REVIEW_PENDING and e.description == "Corrected description"
    assert any(r["action"] == "entry_edited" for r in app.store.read_audit())


def test_rejected_entries_are_kept_in_history(app, syn):
    app.ingest(syn / "medical_record_rivera.txt", MATTER, USER)
    eid = sorted(app.store.entries)[0]
    with pytest.raises(ReviewError, match="reason is required"):
        app.review.reject(eid, USER, "  ")
    app.review.reject(eid, USER, "not relevant")
    e = app.store.entries[eid]
    assert e.review_state == REVIEW_REJECTED and e.reject_reason == "not relevant"
    assert eid not in [x.entry_id for x in app.queue(MATTER, USER)]


def test_decided_entries_cannot_be_changed_again(app, syn):
    app.ingest(syn / "medical_record_rivera.txt", MATTER, USER)
    eid = sorted(app.store.entries)[0]
    app.review.approve(eid, USER)
    for action in (lambda: app.review.approve(eid, USER), lambda: app.review.reject(eid, USER, "x"), lambda: app.review.edit(eid, USER, description="y")):
        with pytest.raises(ReviewError, match="already approved"):
            action()


def test_audit_log_records_user_action_timestamp_and_is_append_only(app, syn):
    app.ingest(syn / "medical_record_rivera.txt", MATTER, USER)
    before = app.store.read_audit()
    assert before and all({"user_id", "action", "ts"} <= set(r) for r in before)
    eid = sorted(app.store.entries)[0]
    app.review.approve(eid, USER)
    after = app.store.read_audit()
    assert len(after) == len(before) + 1
    assert after[: len(before)] == before  # earlier records are untouched
    assert after[-1]["action"] == "entry_approved" and after[-1]["user_id"] == USER


def test_state_survives_restart(app, syn, tmp_path):
    from casta.app import Casta
    from casta.extractor import RuleBasedExtractor

    app.ingest(syn / "medical_record_rivera.txt", MATTER, USER)
    eid = sorted(app.store.entries)[0]
    app.review.approve(eid, USER)
    again = Casta(app.store.dir, extractor=RuleBasedExtractor())
    assert again.store.entries[eid].review_state == REVIEW_APPROVED
    assert again.store.is_authorized(MATTER, USER)


def test_selfcheck_dropped_candidates_never_enter_the_store(app, syn):
    class Liar:
        name = "liar"

        def extract(self, doc, feedback=None):
            return [
                {"date": "2024-03-03", "description": "Invented", "parties": [], "source_file": doc.filename,
                 "source_page": 1, "source_passage": "This sentence is not in the document.", "status": "verified"}
            ]

    from casta.app import Casta

    liar_app = Casta(app.store.dir, extractor=Liar())
    report = liar_app.ingest(syn / "police_report_oak5th.txt", MATTER, USER)
    assert report.entries == [] and len(report.dropped) == 1 and report.attempts == 3
    assert liar_app.store.entries == {}
    assert any(r["action"] == "selfcheck_dropped" for r in liar_app.store.read_audit())
