#!/usr/bin/env python3
"""
Evaluation Gate Checker for Recoup CI.
Reads eval/results.json and compares actual benchmark results against eval/thresholds.json.
Exits with 0 if all metrics pass, non-zero if ANY threshold is breached.
"""
import sys
import json
import argparse
from pathlib import Path
from typing import Dict, Any, List, Tuple

DEFAULT_RESULTS_PATH = Path("eval/results.json")
DEFAULT_THRESHOLDS_PATH = Path("eval/thresholds.json")

def load_json(path: Path) -> Dict[str, Any]:
    if not path.exists():
        raise FileNotFoundError(f"Required file not found: {path}")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

def evaluate_gate(results: Dict[str, Any], thresholds: Dict[str, Any]) -> Tuple[bool, List[Dict[str, Any]]]:
    summary = results.get("summary", {})
    noisy_run = results.get("noisy_run", {})
    clean_run = results.get("clean_run", {})
    
    # Extract actuals with clean fallbacks
    actual_precision = summary.get("precision", {}).get("mean", results.get("precision", 0.0))
    actual_recall = summary.get("recall", {}).get("mean", results.get("recall", 0.0))
    actual_rupee_recall = summary.get("rupee_recall", {}).get("mean", results.get("rupee_recall", 0.0))
    actual_amount_accuracy = summary.get("amount_accuracy", {}).get("mean", results.get("amount_accuracy", 0.0))
    actual_clean_fp = summary.get("clean_fp_per_100k", {}).get("mean", results.get("false_positives_per_100k_rows", 0.0))
    
    # Noisy recall
    actual_noisy_recall = noisy_run.get("recall", summary.get("noisy_recall", {}).get("mean", 0.0))
    
    # Hard negative hits: check clean run or aggregate across runs
    actual_hn_hits = clean_run.get("hard_negative_hits_count", 0)
    if "per_seed_runs" in results:
        actual_hn_hits = max([actual_hn_hits] + [s.get("clean", {}).get("hard_negative_hits_count", 0) for s in results.get("per_seed_runs", [])])

    checks = [
        {
            "name": "Mean Precision",
            "actual": actual_precision,
            "threshold": thresholds.get("min_mean_precision", 0.95),
            "op": ">=",
            "pass": actual_precision >= thresholds.get("min_mean_precision", 0.95),
            "format": "{:.2%}"
        },
        {
            "name": "Mean Recall",
            "actual": actual_recall,
            "threshold": thresholds.get("min_mean_recall", 0.95),
            "op": ">=",
            "pass": actual_recall >= thresholds.get("min_mean_recall", 0.95),
            "format": "{:.2%}"
        },
        {
            "name": "Rupee Recall",
            "actual": actual_rupee_recall,
            "threshold": thresholds.get("min_mean_rupee_recall", 0.95),
            "op": ">=",
            "pass": actual_rupee_recall >= thresholds.get("min_mean_rupee_recall", 0.95),
            "format": "{:.2%}"
        },
        {
            "name": "Amount Accuracy",
            "actual": actual_amount_accuracy,
            "threshold": thresholds.get("min_mean_amount_accuracy", 0.95),
            "op": ">=",
            "pass": actual_amount_accuracy >= thresholds.get("min_mean_amount_accuracy", 0.95),
            "format": "{:.2%}"
        },
        {
            "name": "Clean FP / 100k Rows",
            "actual": actual_clean_fp,
            "threshold": thresholds.get("max_clean_fp_per_100k", 50.0),
            "op": "<=",
            "pass": actual_clean_fp <= thresholds.get("max_clean_fp_per_100k", 50.0),
            "format": "{:.2f}"
        },
        {
            "name": "Noisy-Run Recall (30% Noise)",
            "actual": actual_noisy_recall,
            "threshold": thresholds.get("min_noisy_recall", 0.85),
            "op": ">=",
            "pass": actual_noisy_recall >= thresholds.get("min_noisy_recall", 0.85),
            "format": "{:.2%}"
        },
        {
            "name": "Hard Negative Hits",
            "actual": actual_hn_hits,
            "threshold": thresholds.get("max_hard_negative_hits", 0),
            "op": "<=",
            "pass": actual_hn_hits <= thresholds.get("max_hard_negative_hits", 0),
            "format": "{:d}"
        }
    ]

    all_passed = all(c["pass"] for c in checks)
    return all_passed, checks

def print_gate_table(checks: List[Dict[str, Any]], all_passed: bool) -> str:
    lines = []
    lines.append("=" * 76)
    lines.append(f"{'EVALUATION QUALITY GATE':^76}")
    lines.append("=" * 76)
    lines.append(f"{'Metric':<32} {'Actual':<14} {'Threshold':<16} {'Status':<10}")
    lines.append("-" * 76)
    for c in checks:
        fmt = c["format"]
        actual_str = fmt.format(c["actual"])
        thresh_str = f"{c['op']} {fmt.format(c['threshold'])}"
        status_str = "PASS" if c["pass"] else "FAIL"
        lines.append(f"{c['name']:<32} {actual_str:<14} {thresh_str:<16} {status_str:<10}")
    lines.append("=" * 76)
    if all_passed:
        lines.append(">>> EVALUATION GATE PASSED: All benchmark quality thresholds satisfied.")
    else:
        lines.append(">>> EVALUATION GATE FAILED: One or more quality thresholds breached.")
    lines.append("=" * 76)
    table_str = "\n".join(lines)
    print(table_str)
    return table_str

def main():
    parser = argparse.ArgumentParser(description="Check evaluation benchmark quality gate against thresholds.")
    parser.add_argument("--results", type=Path, default=DEFAULT_RESULTS_PATH, help="Path to results.json")
    parser.add_argument("--thresholds", type=Path, default=DEFAULT_THRESHOLDS_PATH, help="Path to thresholds.json")
    args = parser.parse_args()

    try:
        results = load_json(args.results)
        thresholds = load_json(args.thresholds)
    except Exception as e:
        print(f"Error loading evaluation gate files: {e}", file=sys.stderr)
        sys.exit(2)

    passed, checks = evaluate_gate(results, thresholds)
    print_gate_table(checks, passed)
    
    if not passed:
        sys.exit(1)
    sys.exit(0)

if __name__ == "__main__":
    main()
