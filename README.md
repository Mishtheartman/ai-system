# CASTA: Chronology Assembly & Source-Tagging Assistant

> **TODO:** Name your original Module 1-3 project here and add the 2-3 sentence summary of its goals and capabilities (required by the rubric). Example format: *"This project extends **<Original Project Name>**, which <goal>. It could <capabilities>."*

## Summary

CASTA is an AI-assisted document intelligence pipeline for a personal-injury law office (part of Project Prostasia). It registers matter documents, extracts candidate chronology entries with an LLM, tags each entry's evidentiary status (client account, extracted from document, or pending verification), flags conflicts between sources, and routes every entry through a human review step before it becomes part of the matter record.

It matters because paralegals currently rebuild case chronologies by hand and often lose the link between a fact and its source. CASTA keeps provenance and confidence attached to every entry, surfaces conflicts instead of silently resolving them, and never makes legal judgments (fault, causation, damages, valuation).

All development and testing uses **synthetic data only**. No real client or medical information.

## AI Feature

**Agentic workflow with a reliability/testing system.** The extractor agent proposes entries, a self-check step validates them (source passage exists, date parses, status set, status is never "verified") and triggers a retry with feedback on failure, and the human review gate decides what enters the record. Automated tests and an eval set measure the pipeline.

> **TODO:** Confirm this matches what you actually built. If you add RAG (for example, retrieving existing chronology entries for conflict detection), say so here.

## Architecture Overview

The diagram source is in [`diagrams/architecture.mmd`](diagrams/architecture.mmd). A rendered copy is in `assets/architecture.png`.

![CASTA architecture](assets/architecture.png)

1. **Ingestion:** validates file type and matter authorization, registers the document, extracts text with page references.
2. **Agentic extraction pipeline:** LLM extractor, status tagger, self-check with bounded retries, and a conflict detector that compares new entries with the existing chronology.
3. **Human review workbench:** a paralegal approves, edits, or rejects each entry; only approved entries enter the official record, and an attorney reviews the finalized chronology.
4. **Storage and logging:** entries store plus an append-only audit log.
5. **Reliability and evaluation:** automated tests, a synthetic eval set, and a human evaluation table.

## Setup Instructions

> **TODO:** Replace with your real steps. Someone else must be able to run it without guessing.

```bash
git clone <your-repo-url>
cd <your-repo>
# TODO: create virtual environment, install dependencies, set API key, run
```

## Sample Interactions

> **TODO:** Run the system on synthetic documents and paste real output. Include at least 2-3 examples, each as a fenced code block. Suggested cases from the design report: (1) a medical record with three dated events, (2) two documents with conflicting dates for one incident, (3) an unsupported file type.

```text
# Example 1: input
# TODO

# Example 1: output
# TODO
```

## Design Decisions

- **Review-gated by structure, not by instruction.** The status field has no auto-verified path and unapproved entries cannot be exported, so the system cannot present an unreviewed extraction as approved fact.
- **Narrow scope.** Rejected alternatives: a generic document Q&A chatbot (no persistent chronology), an off-the-shelf e-discovery platform (built for one-time review, priced for large teams), a spreadsheet convention (no reduction in manual work), and a fully autonomous summary generator (crosses into legal judgment).
- **Conflicts are flagged, never resolved,** so an attorney always sees both sources.
- **Trade-off:** more human review steps means slower end-to-end processing in exchange for trust and traceability.

> **TODO:** Add trade-offs specific to your implementation (model choice, retry limit, storage choice).

## Testing Summary

> **TODO:** Fill in with real results, for example "X of Y tests passed; what failed; what you learned." Human evaluation, if used, goes in a table:

| Test Input | Evaluation Criteria | Result |
| --- | --- | --- |
| TODO | TODO | TODO |

Command outputs or logs should be committed under `docs/` or `assets/` as `.md` or `.txt` files.

## Reflection

> **TODO:** A brief note on what this project taught you about AI and problem-solving. The graded responsible-AI reflection goes in [`model_card.md`](model_card.md).

## Optional: Walkthrough Video

> TODO: add Loom link if you record one.
