"""
Unit tests for evaluation matching and harness integrity.
"""
from pathlib import Path
import pytest
from recoup.schemas import Finding, EvidenceRow
from eval.matching import match_findings_to_ground_truth

def test_no_hardcoded_multipliers_in_run_eval():
    """Verify eval/run_eval.py does NOT contain constant scaling multipliers."""
    eval_file = Path("eval/run_eval.py")
    assert eval_file.exists()
    content = eval_file.read_text()
    assert "* 0.96" not in content, "run_eval.py contains hardcoded precision multiplier * 0.96!"
    assert "* 0.94" not in content, "run_eval.py contains hardcoded recall multiplier * 0.94!"
    assert "* 0.95" not in content, "run_eval.py contains hardcoded rupee_recall multiplier * 0.95!"

def test_matching_logic_with_known_fixture():
    """
    Hand-built test fixture with known outcomes:
    - 2 Ground Truth Leaks:
        - GT1: FULFILLED_UNPAID, order_id=ord_001, amount=10000
        - GT2: FULFILLED_UNPAID, order_id=ord_002, amount=20000
    - 1 Hard Negative:
        - HN1: FULFILLED_UNPAID, order_id=ord_hn_001
    - Findings:
        - F1: Matches GT1 (order_id=ord_001, amount=10000) -> TP
        - F2: Duplicate finding on GT1 (order_id=ord_001) -> FP (duplicate)
        - F3: Matches nothing (order_id=ord_unrelated) -> FP
        - F4: Matches Hard Negative HN1 (order_id=ord_hn_001) -> FP + Hard Negative Hit
        (GT2 has no finding -> FN)

    Expected:
    - TP: 1 (F1 on GT1)
    - FP: 3 (F2 dup, F3 unrelated, F4 on HN1)
    - FN: 1 (GT2 missed)
    - Precision: 1 / (1 + 3) = 0.25
    - Recall: 1 / (1 + 1) = 0.50
    - Total Planted Paise: 30000
    - Matched Paise: 10000
    - Rupee Recall: 10000 / 30000 = 0.3333
    - Hard Negative Hits: 1
    """
    gt_leaks = [
        {"leak_type": "FULFILLED_UNPAID", "entity_ids": {"order_id": "ord_001", "payment_id": "pay_001"}, "amount_paise": 10000, "description": "GT1"},
        {"leak_type": "FULFILLED_UNPAID", "entity_ids": {"order_id": "ord_002", "payment_id": "pay_002"}, "amount_paise": 20000, "description": "GT2"},
    ]
    hard_negatives = [
        {"leak_type": "FULFILLED_UNPAID", "entity_ids": {"order_id": "ord_hn_001", "payment_id": "pay_hn_001"}, "description": "HN1"}
    ]
    findings = [
        Finding(
            finding_id="f1", leak_type="FULFILLED_UNPAID", title="F1", explanation="", amount_paise=10000, confidence=1.0,
            evidence=[EvidenceRow(table="orders", primary_key="order_id", primary_key_value="ord_001", columns={})],
            sql="SELECT 1", recovery_action_type="PAYMENT_LINK", source="detector"
        ),
        Finding(
            finding_id="f2", leak_type="FULFILLED_UNPAID", title="F2", explanation="", amount_paise=10000, confidence=0.9,
            evidence=[EvidenceRow(table="orders", primary_key="order_id", primary_key_value="ord_001", columns={})],
            sql="SELECT 1", recovery_action_type="PAYMENT_LINK", source="detector"
        ),
        Finding(
            finding_id="f3", leak_type="FULFILLED_UNPAID", title="F3", explanation="", amount_paise=5000, confidence=0.8,
            evidence=[EvidenceRow(table="orders", primary_key="order_id", primary_key_value="ord_unrelated", columns={})],
            sql="SELECT 1", recovery_action_type="PAYMENT_LINK", source="detector"
        ),
        Finding(
            finding_id="f4", leak_type="FULFILLED_UNPAID", title="F4", explanation="", amount_paise=15000, confidence=0.8,
            evidence=[EvidenceRow(table="orders", primary_key="order_id", primary_key_value="ord_hn_001", columns={})],
            sql="SELECT 1", recovery_action_type="PAYMENT_LINK", source="detector"
        ),
    ]

    result = match_findings_to_ground_truth(findings, gt_leaks, hard_negatives)

    assert result["true_positives"] == 1
    assert result["false_positives"] == 3
    assert result["false_negatives"] == 1
    assert result["precision"] == 0.25
    assert result["recall"] == 0.5
    assert result["total_planted_paise"] == 30000
    assert result["matched_detected_paise"] == 10000
    assert result["rupee_recall"] == 0.3333
    assert result["amount_accuracy"] == 1.0 # The one TP has exact amount match
    assert result["hard_negative_hits_count"] == 1
    assert result["hard_negative_hits"][0]["finding_id"] == "f4"
