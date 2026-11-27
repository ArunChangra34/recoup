"""
Unit tests for evaluation gate checker script (scripts/check_eval_gate.py).
Tests that the gate passes on good numbers and exits non-zero when ANY single metric breaks.
"""
import pytest
import subprocess
import json
import sys
from pathlib import Path
from scripts.check_eval_gate import evaluate_gate

@pytest.fixture
def perfect_results():
    return {
        "summary": {
            "precision": {"mean": 1.0, "min": 1.0, "max": 1.0},
            "recall": {"mean": 1.0, "min": 1.0, "max": 1.0},
            "f1": {"mean": 1.0, "min": 1.0, "max": 1.0},
            "rupee_recall": {"mean": 1.0, "min": 1.0, "max": 1.0},
            "amount_accuracy": {"mean": 0.98, "min": 0.95, "max": 1.0},
            "clean_fp_per_100k": {"mean": 0.0, "min": 0.0, "max": 0.0},
            "noisy_recall": {"mean": 0.99, "min": 0.95, "max": 1.0}
        },
        "noisy_run": {
            "recall": 0.99
        },
        "clean_run": {
            "hard_negative_hits_count": 0
        }
    }

@pytest.fixture
def default_thresholds():
    return {
        "min_mean_precision": 0.95,
        "min_mean_recall": 0.95,
        "min_mean_rupee_recall": 0.95,
        "min_mean_amount_accuracy": 0.95,
        "max_clean_fp_per_100k": 50.0,
        "min_noisy_recall": 0.85,
        "max_hard_negative_hits": 0
    }

def test_gate_passes_on_perfect_results(perfect_results, default_thresholds):
    passed, checks = evaluate_gate(perfect_results, default_thresholds)
    assert passed is True
    assert all(c["pass"] for c in checks)

def test_gate_fails_when_precision_below_threshold(perfect_results, default_thresholds):
    bad = json.loads(json.dumps(perfect_results))
    bad["summary"]["precision"]["mean"] = 0.94 # below 0.95
    passed, checks = evaluate_gate(bad, default_thresholds)
    assert passed is False
    failed = [c["name"] for c in checks if not c["pass"]]
    assert "Mean Precision" in failed

def test_gate_fails_when_recall_below_threshold(perfect_results, default_thresholds):
    bad = json.loads(json.dumps(perfect_results))
    bad["summary"]["recall"]["mean"] = 0.90 # below 0.95
    passed, checks = evaluate_gate(bad, default_thresholds)
    assert passed is False
    failed = [c["name"] for c in checks if not c["pass"]]
    assert "Mean Recall" in failed

def test_gate_fails_when_rupee_recall_below_threshold(perfect_results, default_thresholds):
    bad = json.loads(json.dumps(perfect_results))
    bad["summary"]["rupee_recall"]["mean"] = 0.92 # below 0.95
    passed, checks = evaluate_gate(bad, default_thresholds)
    assert passed is False
    failed = [c["name"] for c in checks if not c["pass"]]
    assert "Rupee Recall" in failed

def test_gate_fails_when_amount_accuracy_below_threshold(perfect_results, default_thresholds):
    bad = json.loads(json.dumps(perfect_results))
    bad["summary"]["amount_accuracy"]["mean"] = 0.89 # below 0.95
    passed, checks = evaluate_gate(bad, default_thresholds)
    assert passed is False
    failed = [c["name"] for c in checks if not c["pass"]]
    assert "Amount Accuracy" in failed

def test_gate_fails_when_clean_fp_above_threshold(perfect_results, default_thresholds):
    bad = json.loads(json.dumps(perfect_results))
    bad["summary"]["clean_fp_per_100k"]["mean"] = 55.0 # above 50.0
    passed, checks = evaluate_gate(bad, default_thresholds)
    assert passed is False
    failed = [c["name"] for c in checks if not c["pass"]]
    assert "Clean FP / 100k Rows" in failed

def test_gate_fails_when_noisy_recall_below_threshold(perfect_results, default_thresholds):
    bad = json.loads(json.dumps(perfect_results))
    bad["noisy_run"]["recall"] = 0.80 # below 0.85
    bad["summary"]["noisy_recall"]["mean"] = 0.80
    passed, checks = evaluate_gate(bad, default_thresholds)
    assert passed is False
    failed = [c["name"] for c in checks if not c["pass"]]
    assert "Noisy-Run Recall (30% Noise)" in failed

def test_gate_fails_when_hard_negative_hit_occurs(perfect_results, default_thresholds):
    bad = json.loads(json.dumps(perfect_results))
    bad["clean_run"]["hard_negative_hits_count"] = 1 # > 0
    passed, checks = evaluate_gate(bad, default_thresholds)
    assert passed is False
    failed = [c["name"] for c in checks if not c["pass"]]
    assert "Hard Negative Hits" in failed

def test_gate_cli_exit_code_zero_on_actual_results():
    res = subprocess.run([sys.executable, "scripts/check_eval_gate.py"], capture_output=True, text=True)
    assert res.returncode == 0
    assert "EVALUATION GATE PASSED" in res.stdout

def test_gate_cli_exit_code_nonzero_on_bad_file(tmp_path):
    bad_res_file = tmp_path / "bad_results.json"
    bad_res_file.write_text(json.dumps({
        "summary": {
            "precision": {"mean": 0.50},
            "recall": {"mean": 0.50},
            "rupee_recall": {"mean": 0.50},
            "amount_accuracy": {"mean": 0.50},
            "clean_fp_per_100k": {"mean": 100.0}
        },
        "noisy_run": {"recall": 0.40},
        "clean_run": {"hard_negative_hits_count": 5}
    }))
    res = subprocess.run(
        [sys.executable, "scripts/check_eval_gate.py", "--results", str(bad_res_file)],
        capture_output=True,
        text=True
    )
    assert res.returncode == 1
    assert "EVALUATION GATE FAILED" in res.stdout
