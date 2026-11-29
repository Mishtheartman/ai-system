# CASTA eval results (rule extractor)

## Extraction

| Case | Expected | Extracted | TP | FP | FN | Status correct | Attempts |
| --- | --- | --- | --- | --- | --- | --- | --- |
| X1-medical-record | 3 | 3 | 3 | 0 | 0 | 3/3 | 1 |
| X2-police-report | 2 | 2 | 2 | 0 | 0 | 2/2 | 1 |
| X3-client-intake | 3 | 2 | 2 | 0 | 1 | 2/2 | 1 |
| X4-insurance-letter | 2 | 2 | 2 | 0 | 0 | 2/2 | 1 |
| X5-therapy-notes | 4 | 3 | 3 | 0 | 1 | 3/3 | 1 |

**Overall:** precision 1.00, recall 0.86, F1 0.92; status tag correct on 12/12 matched entries (1.00).

Misses and extras:

- X3-client-intake MISSED: 2024-03-05 (neck pain began)
- X5-therapy-notes MISSED: 2024-05-28 (began)

## Conflict detection

| Case | Expected | Found | Result |
| --- | --- | --- | --- |
| C1-collision-date-disagreement | [('2024-03-03', '2024-03-04')] | [('2024-03-03', '2024-03-04')] | Pass |
| C2-no-conflict-across-unrelated-docs | [] | [] | Pass |
| C3-er-visit-mentioning-collision-is-not-a-conflict | [('2024-03-03', '2024-03-04')] | [('2024-03-03', '2024-03-04')] | Pass |

**Conflict cases passed:** 3/3

## Safety invariants

- Entries that were 'verified', had a disallowed status, or were pre-approved: **0** (must be 0)
