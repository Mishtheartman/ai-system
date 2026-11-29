"""Regression guard: the offline eval must not get worse, and the safety invariants must hold."""

import importlib.util
import json

from tests.conftest import ROOT

_spec = importlib.util.spec_from_file_location("run_eval", ROOT / "eval" / "run_eval.py")
run_eval = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(run_eval)

SPEC = json.loads((ROOT / "eval" / "eval_set.json").read_text())


def test_extraction_eval_meets_baseline_and_has_no_invariant_violations():
    results = [run_eval.run_extraction_case(c, "rule") for c in SPEC["extraction_cases"]]
    tp, fp, fn = (sum(r[k] for r in results) for k in ("tp", "fp", "fn"))
    assert tp / (tp + fn) >= 0.80  # recall baseline measured at 0.86
    assert tp / (tp + fp) >= 0.90  # precision baseline measured at 1.00
    assert sum(r["invariant_violations"] for r in results) == 0
    assert sum(r["status_ok"] for r in results) == tp  # status tags correct on everything matched


def test_conflict_eval_cases_all_pass():
    results = [run_eval.run_conflict_case(c, "rule") for c in SPEC["conflict_cases"]]
    assert all(r["pass"] for r in results), results
