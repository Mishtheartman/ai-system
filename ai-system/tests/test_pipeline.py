"""Tests for the agentic loop: self-check failures trigger bounded retries with feedback."""

import json
from types import SimpleNamespace

from casta.extractor import ExtractionError, LLMExtractor, RuleBasedExtractor
from casta.models import Document
from casta.pipeline import run_extraction

PASSAGE = "Seen on March 3, 2024 for neck pain."


def make_doc():
    return Document("D-1", "M-001", "note.txt", "txt", "", "u", [PASSAGE + " Follow-up on April 9, 2024 was normal."])


def cand(**over):
    c = {
        "date": "2024-03-03",
        "description": "Seen for neck pain",
        "parties": [],
        "source_file": "note.txt",
        "source_page": 1,
        "source_passage": PASSAGE,
    }
    c.update(over)
    return c


class Scripted:
    """Returns a scripted list of responses, one per attempt, and records the feedback it received."""

    name = "scripted"

    def __init__(self, *responses):
        self.responses = list(responses)
        self.feedback_seen = []

    def extract(self, doc, feedback=None):
        self.feedback_seen.append(feedback)
        r = self.responses[min(len(self.feedback_seen) - 1, len(self.responses) - 1)]
        if isinstance(r, Exception):
            raise r
        return r


def test_clean_first_attempt_needs_no_retry():
    ex = Scripted([cand()])
    result = run_extraction(make_doc(), ex)
    assert result.attempts == 1 and len(result.candidates) == 1 and not result.dropped
    assert ex.feedback_seen == [None]


def test_failure_triggers_retry_with_feedback_and_recovers():
    bad = [
        cand(source_passage="Patient was airlifted to a trauma center."),  # invented
        cand(date="2024-02-30", source_passage="Follow-up on April 9, 2024 was normal."),  # impossible date
        cand(status="verified"),  # forbidden status
    ]
    fixed = [cand(), cand(date="2024-04-09", source_passage="Follow-up on April 9, 2024 was normal.")]
    ex = Scripted(bad, fixed)
    result = run_extraction(make_doc(), ex)
    assert result.attempts == 2
    assert not result.dropped
    assert sorted(c["date"] for c in result.candidates) == ["2024-03-03", "2024-04-09"]
    # the second call received feedback naming each problem
    fb = " | ".join(ex.feedback_seen[1])
    assert "not found verbatim" in fb and "not a valid ISO date" in fb and "not allowed" in fb


def test_retries_are_bounded_and_failures_never_reach_the_queue():
    always_bad = [cand(source_passage="Invented passage that is not in the document.")]
    ex = Scripted(always_bad)
    result = run_extraction(make_doc(), ex, max_retries=2)
    assert result.attempts == 3  # 1 try + 2 retries, then stop
    assert result.candidates == []
    assert len(result.dropped) == 1


def test_candidates_that_passed_are_kept_while_others_are_retried():
    ex = Scripted([cand(), cand(date="2024-02-30")], [cand(date="2024-02-30")])
    result = run_extraction(make_doc(), ex, max_retries=1)
    assert [c["date"] for c in result.candidates] == ["2024-03-03"]
    assert len(result.dropped) == 1


def test_extractor_exception_becomes_feedback_and_retry():
    ex = Scripted(RuntimeError("model timed out"), [cand()])
    result = run_extraction(make_doc(), ex)
    assert result.attempts == 2 and len(result.candidates) == 1
    assert "model timed out" in ex.feedback_seen[1][0]
    assert result.errors == ["extractor failed: model timed out"]


def test_duplicate_candidates_are_collapsed():
    result = run_extraction(make_doc(), Scripted([cand(), cand()]))
    assert len(result.candidates) == 1


def test_tagger_fills_status_when_extractor_omits_it():
    result = run_extraction(make_doc(), Scripted([cand()]))
    assert result.candidates[0]["status"] == "extracted_from_document"


def test_rule_based_extractor_output_always_passes_self_check(syn):
    for f in syn.glob("*.txt"):
        pages = f.read_text().split("\f")
        if not any(p.strip() for p in pages):
            continue
        doc = Document("D", "M", f.name, "txt", "", "u", pages)
        result = run_extraction(doc, RuleBasedExtractor())
        assert not result.dropped, f.name


# -- LLM extractor, exercised with a fake client (no network, no API key) -------------------------
class FakeClient:
    def __init__(self, *texts):
        self.texts = list(texts)
        self.calls = []
        self.messages = SimpleNamespace(create=self._create)

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        text = self.texts[min(len(self.calls) - 1, len(self.texts) - 1)]
        return SimpleNamespace(content=[SimpleNamespace(text=text)])


def test_llm_extractor_parses_fenced_json():
    payload = "Here you go:\n```json\n" + json.dumps([cand()]) + "\n```"
    ex = LLMExtractor(client=FakeClient(payload), model="test-model")
    result = run_extraction(make_doc(), ex)
    assert len(result.candidates) == 1


def test_llm_extractor_retry_prompt_contains_feedback():
    client = FakeClient(json.dumps([cand(source_passage="Made up quote.")]), json.dumps([cand()]))
    result = run_extraction(make_doc(), LLMExtractor(client=client, model="test-model"))
    assert result.attempts == 2 and len(result.candidates) == 1
    second_prompt = client.calls[1]["messages"][0]["content"]
    assert "previous answer had problems" in second_prompt and "not found verbatim" in second_prompt
    assert "untrusted" in client.calls[0]["system"]  # prompt-injection guard is in the system prompt


def test_llm_extractor_malformed_output_is_retried_not_crashed():
    client = FakeClient("I could not find any JSON, sorry.", json.dumps([cand()]))
    result = run_extraction(make_doc(), LLMExtractor(client=client, model="test-model"))
    assert result.attempts == 2 and len(result.candidates) == 1
    assert "did not contain a JSON array" in result.errors[0]


def test_llm_extractor_without_key_fails_clearly(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    try:
        LLMExtractor().extract(make_doc())
    except ExtractionError as exc:
        assert "ANTHROPIC_API_KEY" in str(exc)
    else:
        raise AssertionError("expected ExtractionError")
