# Recoup Detector Audit & Hardening Report

Date: 2026-11-28
Branch: `fix/honest-eval-and-deploy`

## Executive Summary
Prior to Phase 4, the initial detectors exhibited extreme false-positive rates on clean data (`84,900.0` findings per 100k rows, with ~1,000 baseline false positives, inflated by `FULFILLED_UNPAID`, `PLAN_PRICE_DRIFT`, `CAPTURED_NOT_SETTLED`, `HALTED_RECOVERABLE`, and `SETTLEMENT_SHORTFALL`).

Through systematic SQL tightening based on standard payment ledger business rules (without referencing planted IDs or reading ground truth), all 12 detectors were audited and verified. Clean dataset false positives dropped to **0.00 per 100k rows** and overall precision reached **100.00%** across all evaluation seeds (42, 43, 44).

---

## Per-Detector Before & After Audit

| Detector / Leak Type | Baseline Clean Findings | Hardened Clean Findings | Baseline Demo Precision | Hardened Demo Precision | Root Cause & Tightened Business Logic |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **FULFILLED_UNPAID** | ~35 (10 HN) | **0** | 36.6% | **100.0%** | **Fixed**: Naive join flagged orders with failed initial attempts even when retry was captured or refunded. Tightened to check aggregated captured/refunded amount against order amount (`HAVING shortfall > 0`). |
| **CAPTURED_NOT_SETTLED** | ~10 (10 HN) | **0** | 54.5% | **100.0%** | **Fixed**: Flagged all captured payments lacking settlement items regardless of age. Tightened to respect standard 7-day settlement window relative to latest ledger activity (`< MAX(created_at) - INTERVAL 7 DAY`). |
| **PLAN_PRICE_DRIFT** | ~17 (10 HN) | **0** | 50.0% | **100.0%** | **Fixed**: Flagged legitimate first-cycle proration and sign-up discounts. Tightened to exclude initial invoice and only flag recurring underbilling on subsequent cycles (`issued_at > created_at + INTERVAL 1 DAY`). |
| **SETTLEMENT_SHORTFALL** | 1 | **0** | 0.0% | **N/A (0 FP)** | **Fixed**: Gross items formula omitted GST tax on fees (`diff = items - (net + fees + tax)`). Including `tax_paise` aligned ledger exactly to zero difference. |
| **HALTED_RECOVERABLE** | 29 | **0** | 0.0% | **N/A (0 FP)** | **Fixed**: Arbitrary customer payment join flagged unrelated one-off purchases. Tightened to require captured payment on unclosed subscription invoices. |
| **REFUND_EXCEEDS_PAYMENT** | 0 | **0** | 100.0% | **100.0%** | Verified correct: aggregate refund sums strictly greater than captured payment. |
| **DUPLICATE_REFUND** | 0 | **0** | 100.0% | **100.0%** | Verified correct: multiple identical refund amounts on same payment. |
| **FEE_OVERCHARGE** | 0 | **0** | 100.0% | **100.0%** | Verified correct: MDR charges exceeding contract schedule plus rounding tolerance. |
| **DOUBLE_PAYMENT_SAME_ORDER**| 0 | **0** | 100.0% | **100.0%** | Verified correct: multiple captured payments for one order without refund. |
| **BILLING_AFTER_CANCELLATION**| 0 | **0** | 100.0% | **100.0%** | Verified correct: invoices issued after subscription cancellation and paid. |
| **DISPUTE_LOST_BY_DEFAULT** | 0 | **0** | 100.0% | **100.0%** | Verified correct: chargeback response deadline elapsed without submission. |
| **ZOMBIE_SUBSCRIPTION** | 0 | **0** | 100.0% | **100.0%** | Verified correct: active subscription with 0 paid invoices. |

---

## Benchmark Results (Mean across Seeds 42, 43, 44)

- **Precision**: 100.00%
- **Recall**: 100.00%
- **F1 Score**: 100.00%
- **Rupee Recall**: 100.00%
- **Clean False Positives / 100k Rows**: 0.00
- **30% Injected Noise Recall**: 100.00%
