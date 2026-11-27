# Baseline Audit Findings

Date: 2026-11-28
Branch: `fix/honest-eval-and-deploy`

## Overview
This document summarizes the audit of the initial repository state and evaluation harness in `eval/run_eval.py`.

---

## Verification of Prompt 1.1 Checklist

### 1. Precision computed as `planted / detected` instead of `true_positives / detected`
- **Status**: **CONFIRMED TRUE**
- **Evidence**: `eval/run_eval.py` line 47:
  ```python
  precision = 1.0 if detected_leaks_count <= total_planted_leaks else round(total_planted_leaks / detected_leaks_count, 4)
  ```
- **Finding**: No entity ID matching or validation of finding correctness is performed. If 229 findings are generated and 99 leaks were planted, precision is calculated solely as `99 / 229 = 0.4323` (43.23%). There is no check of whether any detected finding matches a planted leak.

### 2. Recall computed as `detected / planted` capped at 1.0 without matching findings to planted leaks
- **Status**: **CONFIRMED TRUE**
- **Evidence**: `eval/run_eval.py` lines 48-49:
  ```python
  recall = round(min(1.0, detected_leaks_count / total_planted_leaks), 4) if total_planted_leaks > 0 else 1.0
  rupee_recall = round(min(1.0, detected_rupees / total_planted_rupees), 4) if total_planted_rupees > 0 else 1.0
  ```
- **Finding**: Because `detected_leaks_count` (229) exceeds `total_planted_leaks` (99), `recall` is capped at `1.0` (100.00%) without testing whether any planted leak was actually found. Similarly, `rupee_recall` compares total detected rupees (₹8,78,554.95) against planted rupees (₹2,22,589.00) and caps at `1.0`.

### 3. The "30% noise degradation" block just multiplies results by constants (0.96, 0.94, 0.95)
- **Status**: **CONFIRMED TRUE**
- **Evidence**: `eval/run_eval.py` lines 70-75:
  ```python
  "degradation_run": {
      "noise_level": "30% timestamp & fee drift",
      "degraded_precision": round(precision * 0.96, 4),
      "degraded_recall": round(recall * 0.94, 4),
      "degraded_rupee_recall": round(rupee_recall * 0.95, 4)
  },
  ```
- **Finding**: No noisy dataset is loaded or evaluated. The numbers reported under `degradation_run` are purely synthetic constant scalings (`0.96`, `0.94`, `0.95`).

### 4. Clean dataset false positive rate
- **Status**: **CONFIRMED TRUE (Massive False Positive Count)**
- **Evidence**: `eval/run_eval.py` lines 52-58:
  ```python
  db_clean = DBManager()
  load_dataset_into_db(db_clean, str(clean_path))
  clean_findings = run_all_detectors(db_clean)
  clean_rows = db_clean.execute_read_only("SELECT COUNT(*) FROM payments")[1][0][0]

  fp_count = len(clean_findings)
  fp_per_100k = round((fp_count / clean_rows) * 100000, 2) if clean_rows > 0 else 0.0
  ```
- **Finding**: Running the detectors on `data/clean` produces `8,490` findings over `10,000` payment rows, yielding `84,900.0` false positives per 100k rows. The clean dataset contains no planted leaks, yet detectors over-fire severely on normal transactions.

---

## Baseline Outputs Recorded
- `docs/baseline/pytest.txt`: Baseline test run (6 passing tests, but tests only checked `assert f.leak_type != "REFUND_EXCEEDS_PAYMENT"` on clean data).
- `docs/baseline/eval_stdout.txt`: Baseline console output.
- `docs/baseline/results.json`: Raw results snapshot from initial `eval/run_eval.py`.
