from casta.conflicts import event_type, find_conflicts
from casta.models import REVIEW_REJECTED, Entry
from tests.conftest import MATTER, USER


def entry(eid, date, desc, src):
    return Entry(eid, MATTER, date, desc, [], src, 1, desc, "extracted_from_document")


def test_collision_date_disagreement_is_flagged_on_both_entries(app, syn):
    app.ingest(syn / "police_report_oak5th.txt", MATTER, USER)
    report = app.ingest(syn / "client_intake_rivera.txt", MATTER, USER)
    assert len(report.conflicts) == 1
    new_id, old_id = report.conflicts[0]
    new, old = app.store.entries[new_id], app.store.entries[old_id]
    assert (new.date, old.date) == ("2024-03-04", "2024-03-03")
    assert old_id in new.conflict_with and new_id in old.conflict_with
    # both sources stay visible: nothing was overwritten or merged
    assert new.source_file != old.source_file


def test_conflicts_are_flagged_never_resolved(app, syn):
    app.ingest(syn / "police_report_oak5th.txt", MATTER, USER)
    app.ingest(syn / "client_intake_rivera.txt", MATTER, USER)
    dates = sorted(e.date for e in app.store.entries.values() if "collision" in e.description)
    assert dates == ["2024-03-03", "2024-03-04"]


def test_er_visit_mentioning_collision_is_not_a_collision_conflict(app, syn):
    app.ingest(syn / "police_report_oak5th.txt", MATTER, USER)
    report = app.ingest(syn / "medical_record_rivera.txt", MATTER, USER)
    assert report.conflicts == []


def test_same_date_is_not_a_conflict():
    old = entry("E-1", "2024-03-03", "A collision occurred.", "a.txt")
    new = entry("E-2", "2024-03-03", "The accident happened.", "b.txt")
    assert find_conflicts([new], [old]) == []


def test_same_source_file_is_not_a_conflict():
    old = entry("E-1", "2024-03-03", "A collision occurred.", "a.txt")
    new = entry("E-2", "2024-03-04", "A second collision occurred.", "a.txt")
    assert find_conflicts([new], [old]) == []


def test_rejected_entries_do_not_conflict():
    old = entry("E-1", "2024-03-03", "A collision occurred.", "a.txt")
    old.review_state = REVIEW_REJECTED
    new = entry("E-2", "2024-03-04", "A collision occurred.", "b.txt")
    assert find_conflicts([new], [old]) == []


def test_repeatable_events_are_not_flagged(app, syn):
    app.ingest(syn / "medical_record_rivera.txt", MATTER, USER)
    report = app.ingest(syn / "therapy_notes_rivera.txt", MATTER, USER)
    assert report.conflicts == []


def test_event_type_priority():
    assert event_type("Patient presented to the emergency department after a collision") == "er_visit"
    assert event_type("A two-vehicle collision at Oak Street") == "incident"
    assert event_type("Insurance claim received") is None
