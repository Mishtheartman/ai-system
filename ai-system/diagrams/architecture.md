# CASTA architecture

Rendered by GitHub from the Mermaid block below. The editable source is [`architecture.mmd`](architecture.mmd); keep the two in sync.

```mermaid

flowchart TD
    subgraph INGEST["1. Ingestion (FR-1, FR-10)"]
        A["Paralegal uploads synthetic PDF or TXT to a matter"] --> B{"Supported format and user authorized on matter?"}
        B -- "No" --> B1["Reject with clear error and log attempt"]
        B -- "Yes" --> C["Document Registry: matter ID, timestamp, file type"]
        C --> D["Text and page extractor"]
    end

    subgraph AGENT["2. Agentic Extraction Pipeline (FR-2 to FR-6)"]
        D --> E["Extractor agent (LLM): candidate entries with date, description, parties, source file and page"]
        E --> F["Status tagger: client account / extracted from document / pending verification"]
        F --> G{"Self-check: source passage found, date valid, status set, never verified?"}
        G -- "Fail" --> R["Retry extraction with error feedback (max 2)"]
        R --> E
        R -- "Retries exhausted" --> H
        G -- "Pass" --> H["Conflict detector: compare new entries with existing chronology"]
    end

    subgraph HUMAN["3. Human Review Workbench (FR-7 to FR-9)"]
        H --> Q["Review queue with AI-generated and unverified banner, conflict flags show both sources"]
        Q --> P{"Paralegal decision"}
        P -- "Edit" --> Q
        P -- "Reject" --> X["Rejected, kept in history"]
        P -- "Approve" --> M["Official matter record"]
        M --> T["Attorney reviews finalized chronology before any work product"]
    end

    subgraph STORE["Storage and Logging (NFR-1, NFR-2)"]
        DB[("Entries store")]
        LOG[("Append-only audit log: user ID, action, timestamp")]
    end

    subgraph QA["4. Reliability and Evaluation"]
        UT["Automated tests: no auto-verified entries, unapproved entries blocked from export, unsupported files rejected"]
        EV["Eval set: synthetic documents with expected entries, scored for extraction accuracy and conflict detection"]
        HE["Human evaluation table recorded in README"]
    end

    E --> DB
    Q --> DB
    M --> DB
    B1 -.-> LOG
    E -.-> LOG
    P -.-> LOG
    UT -.-> G
    UT -.-> M
    EV -.-> E
    EV -.-> H
    Q -.-> HE
```
