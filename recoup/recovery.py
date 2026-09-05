"""
Recovery Action Payload Generator.
Produces actionable memos, payment links, and correction patches for findings.
"""
from typing import Dict, Any
from recoup.schemas import Finding, RecoveryAction

def generate_recovery_action(finding: Finding) -> RecoveryAction:
    action_type = finding.recovery_action_type
    
    if action_type == "FEE_CLAIM":
        payload = {
            "memo": "Gateway Fee Claim Memo",
            "finding_id": finding.finding_id,
            "leak_type": finding.leak_type,
            "amount_recoverable_paise": finding.amount_paise,
            "amount_inr": f"₹{finding.amount_paise / 100:,.2f}",
            "evidence": [e.model_dump() for e in finding.evidence],
            "claim_statement": f"Reclaim overcharged MDR fee of ₹{finding.amount_paise / 100:,.2f} from payment gateway."
        }
        title = "Fee Claim Memo"
        desc = "Generate formal fee reclamation statement with exact evidence rows."

    elif action_type == "PAYMENT_LINK":
        order_id = finding.evidence[0].primary_key_value if finding.evidence else "N/A"
        cust_id = finding.evidence[0].columns.get("customer_id", "N/A") if finding.evidence else "N/A"
        payload = {
            "order_id": order_id,
            "customer_id": cust_id,
            "amount_paise": finding.amount_paise,
            "currency": "INR",
            "description": f"Payment re-collection link for fulfilled order {order_id}",
            "action": "create_razorpay_payment_link"
        }
        title = "Razorpay Payment Link Payload"
        desc = "Re-collect uncaptured payment for fulfilled order."

    elif action_type == "PRICE_DRIFT_CORRECTION":
        sub_id = finding.evidence[0].columns.get("subscription_id", "N/A") if finding.evidence else "N/A"
        payload = {
            "subscription_id": sub_id,
            "current_billed_paise": finding.evidence[0].columns.get("billed", 0) if finding.evidence else 0,
            "expected_plan_paise": finding.evidence[0].columns.get("expected", 0) if finding.evidence else 0,
            "monthly_recovery_paise": finding.amount_paise,
            "action": "patch_subscription_plan_rate"
        }
        title = "Plan Rate Patch"
        desc = "Correct plan price drift and adjust recurring billing amount."

    elif action_type == "MANDATE_REAUTHORISATION":
        sub_id = finding.evidence[0].primary_key_value if finding.evidence else "N/A"
        cust_id = finding.evidence[0].columns.get("customer_id", "N/A") if finding.evidence else "N/A"
        payload = {
            "subscription_id": sub_id,
            "customer_id": cust_id,
            "recoverable_mrr_paise": finding.amount_paise,
            "action": "send_mandate_reauth_link"
        }
        title = "Mandate Re-authorization Link"
        desc = "Send customer link to swap payment method and restore halted subscription."

    elif action_type == "DISPUTE_DEADLINE_ALERT":
        disp_id = finding.evidence[0].primary_key_value if finding.evidence else "N/A"
        payload = {
            "dispute_id": disp_id,
            "amount_paise": finding.amount_paise,
            "checklist": ["Proof of Delivery", "Customer Communication Log", "Signed Invoice"],
            "action": "urgent_dispute_evidence_submission"
        }
        title = "Dispute Deadline Evidence Checklist"
        desc = "High-priority alert for impending chargeback deadline."

    else: # REVERSAL_CLAIM
        payload = {
            "finding_id": finding.finding_id,
            "leak_type": finding.leak_type,
            "amount_paise": finding.amount_paise,
            "action": "initiate_reversal_request"
        }
        title = "Reversal Claim Payload"
        desc = "Reversal claim statement for invalid/duplicate transaction."

    return RecoveryAction(
        finding_id=finding.finding_id,
        action_type=action_type,
        title=title,
        description=desc,
        payload=payload,
        status="pending"
    )
