# CASTA: Chronology Assembly & Source-Tagging Assistant

> **TODO (author):** Name your original Module 1-3 project here and add the 2-3 sentence summary of its goals and capabilities (required by the rubric). Format: *"This project extends **<Original Project Name>**, which <goal>. It could <capabilities>."* Only you know which module project this builds on, so it is left for you.

## Summary

CASTA is an AI-assisted document intelligence pipeline for a personal-injury law office (part of Project Prostasia). It registers matter documents, extracts candidate chronology entries, tags each entry's evidentiary status (client account, extracted from document, or pending verification), flags conflicts between sources, and routes every entry through a human review step before it becomes part of the matter record.

It matters because paralegals currently rebuild case chronologies by hand and often lose the link between a fact and its source. CASTA keeps provenance and status attached to every entry, surfaces conflicts instead of silently resolving them, and never makes legal judgments (fault, causation, damages, valuation).

All development and testing uses **synthetic data only**. No real client or medical information.

## AI Feature

**Agentic workflow with a reliability/testing system.**

- **Agentic loop** (`casta/pipeline.py`): an extractor proposes entries, a self-check validates every one (source passage exists verbatim on the cited page, date is a real calendar date, status is set and is never `verified`, source file and page are valid), and failures trigger up to 2 retries with the specific errors fed back to the extractor. Candidates still failing after the retries are dropped and logged; they never reach the review queue. This changes what the system outputs, since the loop's verdict decides which candidates exist at all.
- **Reliability system**: 69 automated tests plus a hand-labeled eval set (`eval/`) scored for extraction precision/recall, status-tag accuracy, and conflict detection.
- **Not RAG.** The conflict detector compares new entries against the existing chronology with a keyword rule; retrieved entries are not used to prompt a language model, so this project does not claim RAG.

Two extractors share one interface (`casta/extractor.py`):

| Extractor | When used | Status |
| --- | --- | --- |
| `RuleBasedExtractor` | Default; offline and deterministic | Used for all tests, evals, and sample outputs below |
| `LLMExtractor` (Anthropic API) | When `ANTHROPIC_API_KEY` is set and `anthropic` is installed | Tested only against a fake client; **not run against the live API** (see Testing Summary) |

## Architecture Overview

The diagram source is in [`diagrams/architecture.mmd`](diagrams/architecture.mmd). A rendered copy is in `assets/architecture.png`.

![CASTA architecture](assets/architecture.png)

1. **Ingestion** (`ingestion.py`): validates file type and matter authorization, registers the document, extracts text with page references. `.txt` (form feed = page break) and `.pdf` are supported.
2. **Agentic extraction pipeline** (`extractor.py`, `checks.py`, `pipeline.py`, `conflicts.py`): extractor, status tagger, self-check with bounded retries, and a conflict detector that compares new entries with the existing chronology.
3. **Human review workbench** (`review.py`, `cli.py`): a paralegal approves, edits, or rejects each entry; only approved entries enter the official record, and the export carries a banner that an attorney must review before any work product.
4. **Storage and logging** (`store.py`): JSON files for entries and documents, plus an append-only JSONL audit log (user ID, action, timestamp). Application logs go to `casta.log` in the data directory.
5. **Reliability and evaluation** (`tests/`, `eval/`): automated tests, a synthetic eval set, and the results tables below.

## Project Layout

```text
casta/         Python package: the pipeline, review gate, storage, CLI
tests/         Python tests (pytest)
eval/          Eval runner (Python) and hand-labeled eval_set.json
data/synthetic Synthetic documents only
diagrams/      Mermaid: architecture.mmd (source) and architecture.md (renders on GitHub)
assets/        Rendered architecture.png
docs/          Saved test, eval, and sample-run logs
.vscode/       VS Code settings: pytest, Mermaid file association, debug configs
.github/       GitHub Actions workflow that runs the tests and eval on every push
```

In VS Code, install the recommended extensions when prompted (Python, Markdown Mermaid, Mermaid Editor), then open `diagrams/architecture.mmd` or `architecture.md` and use the preview. Tests appear in the Testing panel.

## Setup Instructions

Requires Python 3.10+ (developed on 3.13).

```bash
git clone https://github.com/Mishtheartman/ai-system.git
cd ai-system
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

python -m pytest -q                # expect: 69 passed
python eval/run_eval.py            # prints the eval report
```

Run the pipeline on the synthetic documents (state is stored in `./casta_data`):

```bash
python -m casta authorize --matter M-001 --user paralegal1
python -m casta ingest data/synthetic/medical_record_rivera.txt --matter M-001 --user paralegal1
python -m casta queue   --matter M-001 --user paralegal1
python -m casta approve E-0001 --user paralegal1
python -m casta export  --matter M-001 --user paralegal1
python -m casta audit   --matter M-001
```

Other commands: `reject ENTRY --user U --reason "..."`, `edit ENTRY --user U --date/--description/--status`, `export --format json`. Add `--data-dir PATH` before the command to use a different data directory.

**Optional LLM extractor:** `pip install anthropic`, then `export ANTHROPIC_API_KEY=...` (and optionally `CASTA_MODEL`). The CLI switches to it automatically; the `ingest` output states which extractor ran. Without a key, the rule-based extractor is used.

## Sample Interactions

Real output from `docs/sample_runs.txt` (rule-based extractor, synthetic documents).

**Example 1: a medical record with three dated events**

```text
$ python -m casta ingest data/synthetic/medical_record_rivera.txt --matter M-001 --user paralegal1
Registered medical_record_rivera.txt as D-0001 using the rule-based extractor (1 attempt(s)).
3 entries proposed, all AI-generated and UNVERIFIED, awaiting review:
E-0001  2024-03-03  [extracted_from_document]  (pending_review)
    Patient presented to the emergency department at Lakeside Hospital on March 3, 2024 following a motor vehicle collision, reporting neck and left shoulder pain.
    source: medical_record_rivera.txt p.1
    parties: Lakeside Hospital
E-0002  2024-03-10  [extracted_from_document]  (pending_review)
    An MRI of the cervical spine was performed at Northgate Imaging on March 10, 2024.
    source: medical_record_rivera.txt p.2
    parties: Northgate Imaging
E-0003  2024-03-24  [extracted_from_document]  (pending_review)
    The patient returned for a follow-up visit with Dr. Maya Patel on 03/24/2024 and reported improving symptoms.
    source: medical_record_rivera.txt p.2
    parties: Dr. Maya Patel
```

The date-of-birth line and the "Report prepared on" line were correctly not turned into events.

**Example 2: two documents that disagree about the collision date**

```text
$ python -m casta ingest data/synthetic/client_intake_rivera.txt --matter M-001 --user paralegal1
Registered client_intake_rivera.txt as D-0003 using the rule-based extractor (1 attempt(s)).
2 entries proposed, all AI-generated and UNVERIFIED, awaiting review:
E-0006  2024-03-04  [client_account]  (pending_review)
    The client reports that the collision occurred on March 4, 2024 while driving home from work.
    source: client_intake_rivera.txt p.1
    ** CONFLICT: sources disagree; review both before approving **
       vs E-0004: 2024-03-03 per police_report_oak5th.txt p.1: On March 3, 2024 at approximately 6:15 PM, officers responded to a two-vehicle collision at Oak Street and 5th Avenue.
E-0007  2024-03-12  [client_account]  (pending_review)
    The client recalls first seeing a chiropractor on 3/12/2024.
    source: client_intake_rivera.txt p.1

$ python -m casta approve E-0006 --user paralegal1
error: E-0006 conflicts with E-0004. Review both sources, then approve again and explicitly acknowledge the conflict (CLI: --ack-conflict; API: acknowledge_conflict=True).
(exit code 2)
```

Both sources stay visible. Nothing is merged or resolved, and approval requires an explicit acknowledgement.

**Example 3: an unsupported file type**

```text
$ python -m casta ingest data/synthetic/witness_note.docx --matter M-001 --user paralegal1
error: Unsupported file type '.docx'. Supported types: .pdf, .txt.
(exit code 2)
```

The attempt is written to the audit log and nothing is registered.

## Design Decisions

- **Review-gated by structure, not by instruction.** There is no `verified` status in the code at all; the self-check rejects it if an extractor emits it. Entries are created `pending_review`, only `ReviewService.approve` sets `approved`, and both export paths read approved entries only (tests: `tests/test_review_gate.py`).
- **Narrow scope.** Rejected alternatives: a generic document Q&A chatbot (no persistent chronology), an off-the-shelf e-discovery platform (built for one-time review, priced for large teams), a spreadsheet convention (no reduction in manual work), and a fully autonomous summary generator (crosses into legal judgment).
- **Conflicts are flagged, never resolved,** so an attorney always sees both sources. Approving a conflicted entry needs an explicit acknowledgement that is recorded in the audit log.
- **Trade-off: more human review steps** means slower end-to-end processing in exchange for trust and traceability.
- **Rule-based extractor as the default.** It makes every test and eval reproducible with no API key, cost, or network. The price is lower recall on anything not phrased like the synthetic documents; the LLM extractor exists for that, behind the same self-check.
- **Retry limit of 2.** Enough to let a model fix a bad quote or date once or twice, small enough to bound cost and latency. Candidates that pass are kept across attempts, so a retry never discards good work.
- **Conflict rule kept narrow** (same once-only event type, different source files, different dates). Repeatable events such as therapy sessions are excluded because different dates are normal there. Trade-off: it will miss conflicts on event types not in its keyword list.
- **JSON-file storage.** Dependency-free and easy to inspect for a prototype; not safe for concurrent users or large matters (see `model_card.md`).

## Testing Summary

**69 of 69 automated tests pass** (`docs/test_results.txt`), and the eval set gives **precision 1.00, recall 0.86, F1 0.92** with the rule-based extractor (`docs/eval_results.md`).

| Area | What is checked | Result |
| --- | --- | --- |
| Ingestion | unsupported type, empty file, missing file, corrupt PDF, unauthorized user, PDF page references | Pass |
| Self-check | invented passage, wrong page, impossible date, `verified`/unknown status, missing status | Pass |
| Agentic loop | retry with feedback recovers; retries bounded at 3 attempts; failures never enter the store; extractor exceptions and malformed model output are retried | Pass |
| Conflicts | collision-date disagreement flagged on both entries; same date, same file, rejected, and ER-visit-mentions-collision are not flagged | Pass |
| Review gate | nothing auto-verified or auto-approved; unapproved entries cannot be exported; conflicts need acknowledgement; edits cannot set `verified`; audit log is append-only | Pass |
| Eval: status tags | 12 of 12 matched entries tagged correctly | Pass |
| Eval: conflicts | 3 of 3 scenarios (including one with no expected conflict) | Pass |
| Eval: safety invariants | 0 entries `verified`, mis-statused, or pre-approved | Pass |

**What the eval shows did not work** (both are the rule-based extractor's known limits):

- *Relative dates:* "neck pain began the next morning" is not resolved to a date, so that entry is missed.
- *Two dates in one sentence:* only the first date is extracted, so "pain that began on May 28, 2024" is missed.

**What I'd be careful about:** the five eval documents were written alongside the extractor, so precision of 1.00 is a sanity check on a tiny set, not evidence it will hold on real records. The live `LLMExtractor` has **not been run against the API**: no key or `anthropic` package was available when this was built. Its prompt construction, JSON parsing, retry feedback, and failure handling are tested with a fake client, but its real extraction quality is unmeasured. Run `python eval/run_eval.py --extractor llm` once a key is available.

**What I learned:** the self-check is where reliability comes from. It makes the model's claims checkable (the quote must exist on the cited page), which is cheaper and more trustworthy than asking the model to be careful.

No human evaluation has been done yet. If you add one, record it in a table in this section.

## Reflection

> **TODO (author):** Write a brief note in your own words on what this project taught you about AI and problem-solving. The graded responsible-AI reflection goes in [`model_card.md`](model_card.md).

## Optional: Walkthrough Video

> TODO: add Loom link if you record one.
