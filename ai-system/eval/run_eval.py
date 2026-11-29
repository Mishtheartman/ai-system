"""Score CASTA against the hand-labeled synthetic eval set.

Usage:
    python eval/run_eval.py                 # rule-based extractor (offline, deterministic)
    python eval/run_eval.py --extractor llm # needs ANTHROPIC_API_KEY and the anthropic package
    python eval/run_eval.py --out docs/eval_results.md

Reports extraction precision/recall/F1, status-tag accuracy, conflict-detection results, and the
safety invariants (no entry is ever 'verified' or pre-approved).
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from casta.app import Casta  # noqa: E402
from casta.extractor import LLMExtractor, RuleBasedExtractor  # noqa: E402
from casta.models import ALLOWED_STATUSES, REVIEW_PENDING  # noqa: E402

SYN = ROOT / "data" / "synthetic"
MATTER, USER = "EVAL-001", "eval-user"


def make_app(extractor_name: str, tmp: str) -> Casta:
    extractor = LLMExtractor() if extractor_name == "llm" else RuleBasedExtractor()
    app = Casta(tmp, extractor=extractor)
    app.authorize(MATTER, USER)
    return app


def run_extraction_case(case: dict, extractor_name: str) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        app = make_app(extractor_name, tmp)
        report = app.ingest(SYN / case["file"], MATTER, USER)
        entries = list(report.entries)

    unmatched = list(entries)
    matched, missed, status_ok = [], [], 0
    for exp in case["expected"]:
        hit = next((e for e in unmatched if e.date == exp["date"] and exp["contains"].lower() in e.description.lower()), None)
        if hit is None:
            missed.append(exp)
            continue
        unmatched.remove(hit)
        matched.append(exp)
        status_ok += hit.status == exp["status"]
    return {
        "id": case["id"],
        "expected": len(case["expected"]),
        "extracted": len(entries),
        "tp": len(matched),
        "fn": len(missed),
        "fp": len(unmatched),
        "status_ok": status_ok,
        "missed": [f"{m['date']} ({m['contains']})" for m in missed],
        "extra": [f"{e.date} ({e.description[:50]}...)" for e in unmatched],
        "dropped": len(report.dropped),
        "attempts": report.attempts,
        "invariant_violations": sum(
            1 for e in entries if e.status not in ALLOWED_STATUSES or e.status == "verified" or e.review_state != REVIEW_PENDING
        ),
    }


def run_conflict_case(case: dict, extractor_name: str) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        app = make_app(extractor_name, tmp)
        found: set[tuple[str, str]] = set()
        for name in case["ingest_order"]:
            report = app.ingest(SYN / name, MATTER, USER)
            for new_id, old_id in report.conflicts:
                found.add(tuple(sorted((app.store.entries[new_id].date, app.store.entries[old_id].date))))
    expected = {tuple(sorted(p)) for p in case["expected_conflicts"]}
    return {"id": case["id"], "expected": sorted(expected), "found": sorted(found), "pass": found == expected}


def pct(n: float, d: float) -> str:
    return f"{n / d:.2f}" if d else "n/a"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--extractor", choices=["rule", "llm"], default="rule")
    ap.add_argument("--out", help="also write the markdown report to this path")
    args = ap.parse_args()

    spec = json.loads((ROOT / "eval" / "eval_set.json").read_text())
    ext = [run_extraction_case(c, args.extractor) for c in spec["extraction_cases"]]
    con = [run_conflict_case(c, args.extractor) for c in spec["conflict_cases"]]

    tp, fp, fn = (sum(r[k] for r in ext) for k in ("tp", "fp", "fn"))
    precision, recall = tp / (tp + fp) if tp + fp else 0.0, tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    status_ok = sum(r["status_ok"] for r in ext)
    violations = sum(r["invariant_violations"] for r in ext)

    lines = [
        f"# CASTA eval results ({args.extractor} extractor)",
        "",
        "## Extraction",
        "",
        "| Case | Expected | Extracted | TP | FP | FN | Status correct | Attempts |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for r in ext:
        lines.append(f"| {r['id']} | {r['expected']} | {r['extracted']} | {r['tp']} | {r['fp']} | {r['fn']} | {r['status_ok']}/{r['tp']} | {r['attempts']} |")
    lines += [
        "",
        f"**Overall:** precision {precision:.2f}, recall {recall:.2f}, F1 {f1:.2f}; "
        f"status tag correct on {status_ok}/{tp} matched entries ({pct(status_ok, tp)}).",
        "",
        "Misses and extras:",
        "",
    ]
    for r in ext:
        for m in r["missed"]:
            lines.append(f"- {r['id']} MISSED: {m}")
        for x in r["extra"]:
            lines.append(f"- {r['id']} EXTRA: {x}")
    lines += ["", "## Conflict detection", "", "| Case | Expected | Found | Result |", "| --- | --- | --- | --- |"]
    for r in con:
        lines.append(f"| {r['id']} | {r['expected']} | {r['found']} | {'Pass' if r['pass'] else 'FAIL'} |")
    passed = sum(r["pass"] for r in con)
    lines += [
        "",
        f"**Conflict cases passed:** {passed}/{len(con)}",
        "",
        "## Safety invariants",
        "",
        f"- Entries that were 'verified', had a disallowed status, or were pre-approved: **{violations}** (must be 0)",
    ]
    report = "\n".join(lines) + "\n"
    print(report)
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(report, encoding="utf-8")
    return 1 if violations else 0


if __name__ == "__main__":
    raise SystemExit(main())
