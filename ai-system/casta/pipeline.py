"""Stage 2: the agentic extraction loop (extract -> tag -> self-check -> retry with feedback)."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from typing import Any

from casta.checks import check_candidate, tag_status
from casta.extractor import Extractor
from casta.models import Document

log = logging.getLogger("casta.pipeline")

DEFAULT_MAX_RETRIES = 2


@dataclass
class PipelineResult:
    candidates: list[dict[str, Any]] = field(default_factory=list)  # passed the self-check
    dropped: list[dict[str, Any]] = field(default_factory=list)  # still failing after retries
    attempts: int = 0
    errors: list[str] = field(default_factory=list)  # extractor-level failures


def _key(c: dict[str, Any]) -> tuple:
    return (c.get("date"), c.get("source_page"), re.sub(r"\s+", " ", str(c.get("source_passage", ""))).strip().lower())


def run_extraction(doc: Document, extractor: Extractor, max_retries: int = DEFAULT_MAX_RETRIES) -> PipelineResult:
    """Run the extractor, validate every candidate, and retry with error feedback.

    Candidates that pass are kept across attempts. After ``max_retries`` retries, whatever still
    fails is dropped (and reported) rather than passed on, so an unchecked candidate never reaches
    the review queue.
    """
    result = PipelineResult()
    accepted: dict[tuple, dict[str, Any]] = {}
    feedback: list[str] | None = None
    invalid: list[dict[str, Any]] = []

    for attempt in range(max_retries + 1):
        result.attempts = attempt + 1
        try:
            raw = extractor.extract(doc, feedback)
        except Exception as exc:  # any extractor failure becomes feedback for the next attempt
            msg = f"extractor failed: {exc}"
            log.warning("attempt %d: %s", attempt + 1, msg)
            result.errors.append(msg)
            feedback = [msg]
            invalid = []
            continue

        invalid = []
        for idx, cand in enumerate(raw):
            cand = dict(cand)
            cand.setdefault("parties", [])
            if not cand.get("status"):
                cand["status"] = tag_status(cand)
            problems = check_candidate(cand, doc)
            if problems:
                invalid.append({"candidate": cand, "errors": problems, "index": idx})
            else:
                accepted.setdefault(_key(cand), cand)

        log.info("attempt %d: %d passed, %d failed self-check", attempt + 1, len(accepted), len(invalid))
        if not invalid:
            break
        feedback = [
            f"item {item['index']} (passage {str(item['candidate'].get('source_passage'))[:60]!r}): "
            + "; ".join(item["errors"])
            for item in invalid
        ]

    result.candidates = list(accepted.values())
    result.dropped = invalid
    return result
