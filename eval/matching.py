"""
Evidence-based matching engine for Recoup evaluation.
Every metric is real; no constant scaling or synthetic multipliers.
"""
from typing import List, Dict, Any, Set, Tuple, Optional
from recoup.schemas import Finding

LEAK_TYPE_EVIDENCE_MAPPING = {
    # REFUND_EXCEEDS_PAYMENT: Evidence is in 'payments' table (PK: payment_id). Matched to GT payment_id.
    "REFUND_EXCEEDS_PAYMENT": {"evidence_table": "payments", "evidence_pk": "payment_id", "gt_key": "payment_id"},
    # DUPLICATE_REFUND: Evidence is in 'refunds' table (PK: refund_id). Matched to GT refund_id or refund_ids.
    "DUPLICATE_REFUND": {"evidence_table": "refunds", "evidence_pk": "refund_id", "gt_key": "refund_id"},
    # FEE_OVERCHARGE: Evidence is in 'payments' table (PK: payment_id). Matched to GT payment_id.
    "FEE_OVERCHARGE": {"evidence_table": "payments", "evidence_pk": "payment_id", "gt_key": "payment_id"},
    # FULFILLED_UNPAID: Evidence is in 'orders' table (PK: order_id). Matched to GT order_id.
    "FULFILLED_UNPAID": {"evidence_table": "orders", "evidence_pk": "order_id", "gt_key": "order_id"},
    # DOUBLE_PAYMENT_SAME_ORDER: Evidence is in 'payments' table (PK: payment_id). Matched to GT payment_id / payment_ids.
    "DOUBLE_PAYMENT_SAME_ORDER": {"evidence_table": "payments", "evidence_pk": "payment_id", "gt_key": "payment_id"},
    # CAPTURED_NOT_SETTLED: Evidence is in 'payments' table (PK: payment_id). Matched to GT payment_id.
    "CAPTURED_NOT_SETTLED": {"evidence_table": "payments", "evidence_pk": "payment_id", "gt_key": "payment_id"},
    # PLAN_PRICE_DRIFT: Evidence is in 'invoices' table (PK: invoice_id). Matched to GT invoice_id.
    "PLAN_PRICE_DRIFT": {"evidence_table": "invoices", "evidence_pk": "invoice_id", "gt_key": "invoice_id"},
    # BILLING_AFTER_CANCELLATION: Evidence is in 'invoices' table (PK: invoice_id). Matched to GT invoice_id.
    "BILLING_AFTER_CANCELLATION": {"evidence_table": "invoices", "evidence_pk": "invoice_id", "gt_key": "invoice_id"},
    # DISPUTE_LOST_BY_DEFAULT: Evidence is in 'disputes' table (PK: dispute_id). Matched to GT dispute_id.
    "DISPUTE_LOST_BY_DEFAULT": {"evidence_table": "disputes", "evidence_pk": "dispute_id", "gt_key": "dispute_id"},
}

def extract_gt_ids(entity_ids: Dict[str, Any]) -> Set[str]:
    """Flatten entity_ids dict into a set of string IDs."""
    ids = set()
    for v in entity_ids.values():
        if isinstance(v, list):
            for item in v:
                ids.add(str(item))
        elif v is not None:
            ids.add(str(v))
    return ids

def extract_finding_pks(finding: Finding) -> Set[str]:
    """Extract primary key values from finding evidence."""
    return {str(ev.primary_key_value) for ev in finding.evidence if ev.primary_key_value is not None}

def match_findings_to_ground_truth(
    findings: List[Finding],
    ground_truth_leaks: List[Dict[str, Any]],
    hard_negatives: Optional[List[Dict[str, Any]]] = None
) -> Dict[str, Any]:
    """
    Match findings against ground truth leaks using strict leak_type & evidence PK overlap.
    
    Rules:
    - Finding is TP if leak_type matches AND at least one evidence PK is in GT entity_ids.
    - Each GT leak can be matched by at most one finding (highest PK overlap).
    - Extra findings on the same GT leak count as False Positives (duplicate findings).
    - Unmatched findings count as False Positives.
    - Unmatched GT leaks count as False Negatives.
    - Hard negative hits are reported separately.
    """
    hard_negatives = hard_negatives or []
    
    # Group findings by leak_type
    findings_by_type: Dict[str, List[Finding]] = {}
    for f in findings:
        findings_by_type.setdefault(f.leak_type, []).append(f)
        
    # Group GT leaks by leak_type
    gt_by_type: Dict[str, List[Dict[str, Any]]] = {}
    for gt in ground_truth_leaks:
        gt_by_type.setdefault(gt["leak_type"], []).append(gt)

    all_leak_types = sorted(list(set(list(findings_by_type.keys()) + list(gt_by_type.keys()))))
    
    total_tp = 0
    total_fp = 0
    total_fn = 0
    total_planted_paise = sum(gt["amount_paise"] for gt in ground_truth_leaks)
    matched_gt_paise = 0
    exact_amount_matches = 0
    
    matched_finding_ids: Set[str] = set()
    matched_gt_indices: Set[Tuple[str, int]] = set()
    per_leak_type_stats = {}

    for lt in all_leak_types:
        lt_findings = findings_by_type.get(lt, [])
        lt_gts = gt_by_type.get(lt, [])
        
        lt_tp = 0
        lt_fp = 0
        lt_planted_paise = sum(gt["amount_paise"] for gt in lt_gts)
        lt_matched_paise = 0
        lt_exact_amounts = 0
        
        # Build candidate matches: (overlap_count, exact_amount_match, finding_idx, gt_idx)
        candidates = []
        for f_idx, f in enumerate(lt_findings):
            f_pks = extract_finding_pks(f)
            for g_idx, gt in enumerate(lt_gts):
                gt_ids = extract_gt_ids(gt["entity_ids"])
                overlap = len(f_pks.intersection(gt_ids))
                if overlap > 0:
                    # Allow up to 1 paisa rounding tolerance on fee/tax calculations
                    exact_amt = 1 if abs(f.amount_paise - gt["amount_paise"]) <= 1 else 0
                    candidates.append((overlap, exact_amt, f_idx, g_idx))
                    
        # Sort candidates: highest overlap first, then exact amount match
        candidates.sort(key=lambda c: (c[0], c[1]), reverse=True)
        
        assigned_f = set()
        assigned_g = set()
        for overlap, exact_amt, f_idx, g_idx in candidates:
            if f_idx not in assigned_f and g_idx not in assigned_g:
                assigned_f.add(f_idx)
                assigned_g.add(g_idx)
                matched_finding_ids.add(lt_findings[f_idx].finding_id)
                matched_gt_indices.add((lt, g_idx))
                
                lt_tp += 1
                matched_gt_paise += lt_gts[g_idx]["amount_paise"]
                lt_matched_paise += lt_gts[g_idx]["amount_paise"]
                if exact_amt == 1:
                    exact_amount_matches += 1
                    lt_exact_amounts += 1

        lt_fp = len(lt_findings) - lt_tp
        lt_fn = len(lt_gts) - lt_tp
        total_tp += lt_tp
        total_fp += lt_fp
        total_fn += lt_fn
        
        prec = round(lt_tp / (lt_tp + lt_fp), 4) if (lt_tp + lt_fp) > 0 else 0.0
        rec = round(lt_tp / (lt_tp + lt_fn), 4) if (lt_tp + lt_fn) > 0 else (1.0 if len(lt_gts) == 0 else 0.0)
        
        per_leak_type_stats[lt] = {
            "planted_count": len(lt_gts),
            "detected_count": len(lt_findings),
            "tp": lt_tp,
            "fp": lt_fp,
            "fn": lt_fn,
            "precision": prec,
            "recall": rec,
            "planted_paise": lt_planted_paise,
            "correctly_detected_paise": lt_matched_paise,
            "exact_amount_matches": lt_exact_amounts
        }

    # Hard negative evaluation
    hard_negative_hits = []
    for f in findings:
        f_pks = extract_finding_pks(f)
        for hn in hard_negatives:
            if f.leak_type == hn["leak_type"]:
                hn_ids = extract_gt_ids(hn["entity_ids"])
                if len(f_pks.intersection(hn_ids)) > 0:
                    hard_negative_hits.append({
                        "finding_id": f.finding_id,
                        "leak_type": f.leak_type,
                        "matched_hard_negative": hn
                    })
                    break

    precision = round(total_tp / (total_tp + total_fp), 4) if (total_tp + total_fp) > 0 else 0.0
    recall = round(total_tp / (total_tp + total_fn), 4) if (total_tp + total_fn) > 0 else (1.0 if len(ground_truth_leaks) == 0 else 0.0)
    f1 = round((2 * precision * recall) / (precision + recall), 4) if (precision + recall) > 0 else 0.0
    rupee_recall = round(matched_gt_paise / total_planted_paise, 4) if total_planted_paise > 0 else 1.0
    amount_accuracy = round(exact_amount_matches / total_tp, 4) if total_tp > 0 else 0.0

    return {
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "rupee_recall": rupee_recall,
        "amount_accuracy": amount_accuracy,
        "true_positives": total_tp,
        "false_positives": total_fp,
        "false_negatives": total_fn,
        "total_planted_leaks": len(ground_truth_leaks),
        "total_detected_findings": len(findings),
        "total_planted_paise": total_planted_paise,
        "matched_detected_paise": matched_gt_paise,
        "hard_negative_hits_count": len(hard_negative_hits),
        "hard_negative_hits": hard_negative_hits,
        "by_leak_type": per_leak_type_stats
    }
