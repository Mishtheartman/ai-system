import pytest

from casta.checks import check_candidate, tag_status
from casta.dates import find_dates, iso_precision
from casta.models import Document


@pytest.fixture
def doc():
    return Document("D-1", "M-001", "note.txt", "txt", "", "u", ["Seen on March 3, 2024 for neck pain.", "Page two text."])


def good(**over):
    c = {
        "date": "2024-03-03",
        "description": "Seen for neck pain",
        "parties": [],
        "source_file": "note.txt",
        "source_page": 1,
        "source_passage": "Seen on March 3, 2024 for neck pain.",
        "status": "extracted_from_document",
    }
    c.update(over)
    return c


def test_valid_candidate_passes(doc):
    assert check_candidate(good(), doc) == []


def test_passage_not_in_document_fails(doc):
    errs = check_candidate(good(source_passage="Patient was airlifted to a trauma center."), doc)
    assert any("not found verbatim" in e for e in errs)


def test_passage_on_wrong_page_fails(doc):
    errs = check_candidate(good(source_page=2), doc)
    assert any("not found verbatim" in e for e in errs)


def test_page_out_of_range_fails(doc):
    assert any("outside" in e for e in check_candidate(good(source_page=9), doc))


def test_whitespace_differences_in_passage_are_tolerated(doc):
    assert check_candidate(good(source_passage="Seen  on March 3,\n2024 for neck pain."), doc) == []


@pytest.mark.parametrize("bad_date", ["2024-02-30", "03/03/2024", "", None, "March 3, 2024", "2024-13-01"])
def test_invalid_dates_fail(doc, bad_date):
    assert any("date" in e for e in check_candidate(good(date=bad_date), doc))


def test_month_precision_date_is_valid(doc):
    assert check_candidate(good(date="2024-03"), doc) == []


@pytest.mark.parametrize("status", ["verified", "VERIFIED", "confirmed", "true"])
def test_verified_and_unknown_statuses_are_rejected(doc, status):
    errs = check_candidate(good(status=status), doc)
    assert any("not allowed" in e for e in errs)


def test_missing_status_fails(doc):
    assert any("status is not set" in e for e in check_candidate(good(status=None), doc))


def test_wrong_source_file_fails(doc):
    assert any("source_file" in e for e in check_candidate(good(source_file="other.txt"), doc))


def test_empty_description_fails(doc):
    assert any("description" in e for e in check_candidate(good(description="  "), doc))


def test_tagger_client_account():
    c = {"date": "2024-03-04", "source_passage": "The client reports that the collision occurred on March 4, 2024."}
    assert tag_status(c) == "client_account"


def test_tagger_document_vs_pending():
    assert tag_status({"date": "2024-03-04", "source_passage": "Officers responded on March 4, 2024."}) == "extracted_from_document"
    assert tag_status({"date": "2024-05", "source_passage": "In May 2024 therapy began."}) == "pending_verification"
    assert tag_status({"date": "garbage", "source_passage": "x"}) == "pending_verification"


def test_tagger_never_returns_verified():
    for passage in ["verified by the doctor", "The client states it is verified.", ""]:
        assert tag_status({"date": "2024-03-04", "source_passage": passage}) != "verified"


def test_date_finder_formats_and_impossible_dates():
    text = "On 2024-03-03, March 4, 2024, 5 March 2024, 3/6/2024 and in March 2024, also February 30, 2024."
    assert [h.iso for h in find_dates(text)] == ["2024-03-03", "2024-03-04", "2024-03-05", "2024-03-06", "2024-03"]
    assert iso_precision("2024-02-29") == "day"  # 2024 is a leap year
    assert iso_precision("2023-02-29") is None
