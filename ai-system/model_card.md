# Model Card: CASTA

## System overview

CASTA extracts candidate chronology entries from matter documents for a personal-injury law office, tags each with an evidentiary status, flags source conflicts, and requires human approval before anything enters the record. It supports paralegals; it does not make legal judgments.

- **Components:** rule-based extractor (default, used for every result reported here), optional LLM extractor (Anthropic API, not run live), rule-based status tagger, self-check, keyword conflict detector, human review gate, append-only audit log.
- **Data:** synthetic only (`data/synthetic/`). No real client or medical information.
- **Intended use:** a prototype for a course project and portfolio. **Not** for real client data or real matters in its current form.

## Limitations and biases

- **Rule-based extractor is brittle.** It finds explicit calendar dates only. It misses relative dates ("the next morning"), takes only the first date in a sentence, and treats every dated sentence as an event, so it can include non-events. It produced recall 0.86 on a five-document set that I wrote; that is not evidence of performance on real records.
- **Narrow, shared-author eval.** The eval documents and the extractor were written together and use similar phrasing, which inflates precision (1.00). Real records (scanned pages, abbreviations, tables, handwriting) are unrepresented. Scanned images are rejected outright because there is no OCR.
- **Date assumptions.** Numeric dates like `03/04/2024` are read as US month/day/year. A document using day/month/year would be silently misread as a valid but wrong date, and the self-check cannot catch it because the passage still matches.
- **Conflict detector is a keyword heuristic.** It only recognizes four once-only event types (incident, ER visit, MRI, surgery) and only different-date disagreements. It will miss conflicts about other facts (for example, a conflicting location or party) and could false-flag two genuinely separate MRIs. It does not use an LLM or retrieval.
- **Status tags are shallow.** "Client account" is triggered by phrases like "client reports"; a client statement phrased differently would be tagged `extracted_from_document`. A tag describes the *source* of the statement, not whether it is true.
- **LLM path unmeasured.** The model-backed extractor has never been run against the live API in this project; its accuracy, cost, and failure modes on real text are unknown. A model may also paraphrase while still quoting verbatim, which the self-check cannot distinguish from a faithful reading.
- **Possible biases.** English-only, US date formats and name patterns (`Dr.`, `Ms.`). Party extraction uses capitalized-word patterns, so names and organizations that do not fit them are missed, which may under-represent people from naming traditions the patterns do not anticipate.
- **Storage and access.** JSON files are not safe for concurrent writers. The `authorize` command has no administrator check (any caller can grant access), the audit log is append-only by convention in this code but is a plain file that anyone with file access could edit, and there is no authentication of user IDs.

## Misuse and prevention

- **Presenting AI output as fact.** The main risk. Prevented structurally: no `verified` status exists, entries start `pending_review`, only an authorized human approval changes that, unapproved entries cannot be exported, and exports carry an attorney-review banner. Conflicts must be acknowledged before approval.
- **Legal judgment by the back door.** The extractor prompt forbids inferring fault, causation, damages, or value, and the output has no fields for them. A reviewer could still treat a neat chronology as a case assessment; the banner and attorney-review step are the mitigation, and they depend on the office following process.
- **Rubber-stamping.** A fast reviewer can approve everything. The audit log records who approved what and when, and conflicts require an explicit acknowledgement, but nothing measures review quality. A real deployment should sample approvals.
- **Prompt injection through documents.** A document could contain text instructing the model. The LLM system prompt marks document text as untrusted, and every output must pass the verbatim-quote self-check, but this is not a proven defense; an injected instruction could still produce a real quote that was never an event.
- **Confidentiality.** Sending real client or medical text to a third-party API raises privacy and professional-responsibility questions that this prototype does not address. It should only be run on synthetic data until there is a vetted data-handling arrangement, access control, and encryption.
- **Unauthorized access.** Matter-level authorization is checked on ingest, review, and export and denials are logged, but see the limits above before relying on it.

## What surprised me while testing reliability

> **TODO (author):** Replace or confirm these with what you actually found surprising. These are drawn from the real results of this build.

- **A perfect precision score was the least informative number.** The eval reported 1.00 precision and the recall misses were exactly the two hard cases I had deliberately written in, which showed the eval measures the cases I thought of rather than the cases I did not.
- **The error messages needed a second audience.** A CLI test failed because the approval error told users to pass `acknowledge_conflict=True`, which is Python API wording, not something a CLI user can type. I changed it to name both the CLI flag and the API argument.
- **Precedence mattered more than matching.** An ER record that says "following a motor vehicle collision" matches the "incident" keywords, which would wrongly conflict with the police report. Ordering the event types so the ER visit wins fixed that, and a test now locks it in.

## Collaboration with AI during this project

> **TODO (author):** The rubric asks for *your* account of working with AI, including one suggestion you accepted and one you did not accept as written, and why. Edit the entries below so they reflect what actually happened; the candidates come from this build.

I used Claude (Anthropic) to review the project files against the rubric and to implement the pipeline from my architecture diagram and design report. I directed the scope (building the system from the design, rather than only fixing the repository layout) and I am responsible for checking the results.

**A suggestion I accepted:** ship a deterministic rule-based extractor as the default, with the LLM extractor behind the same interface, because no API key was available. This let every test and eval run reproducibly, and it kept the self-check and review gate identical for both extractors. *(Confirm or replace: say why you agreed.)*

**A suggestion I changed or did not accept as written:** *(Fill in with your own example.)* Candidates from this build that you could use if they match what you did:

- The AI's first draft of the approval-conflict error message used Python API wording; it was revised after a CLI test showed users could not act on it.
- The README's AI Feature section originally left open whether the project used RAG. The design analysis concluded the conflict detector is a keyword rule that does not feed an LLM, so the README states plainly that it is not RAG instead of claiming the feature.

**What I verified myself:** *(Fill in: for example, running the tests and eval, reading the sample outputs, checking that nothing is ever marked verified.)*
