"""
Synthetic Merchant Ledger Generator with Planted Leaks and Hard Negatives.
Deterministic output based on seed and noise injection.
"""
import argparse
import csv
import json
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import List, Dict, Any, Optional
from synth.ground_truth import GroundTruthRecorder

def generate_dataset(seed: int = 42, clean: bool = False, noise: float = 0.0, output_dir: str = "data/demo"):
    random.seed(seed)
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    recorder = GroundTruthRecorder()

    start_date = datetime(2025, 1, 1, 0, 0, 0, tzinfo=timezone.utc)
    
    num_customers = 2000 if not clean else 1000
    num_payments = 20000 if not clean else 10000
    num_subscriptions = 500 if not clean else 250
    
    customers = [f"cust_{i:06d}" for i in range(1, num_customers + 1)]
    plans = [
        {"plan_id": "plan_basic", "item_amount_paise": 49900, "period": "monthly", "interval": 1},
        {"plan_id": "plan_pro", "item_amount_paise": 199900, "period": "monthly", "interval": 1},
        {"plan_id": "plan_enterprise", "item_amount_paise": 999900, "period": "monthly", "interval": 1},
    ]
    
    payments: List[Dict[str, Any]] = []
    orders: List[Dict[str, Any]] = []
    refunds: List[Dict[str, Any]] = []
    settlements: List[Dict[str, Any]] = []
    settlement_items: List[Dict[str, Any]] = []
    subscriptions: List[Dict[str, Any]] = []
    invoices: List[Dict[str, Any]] = []
    disputes: List[Dict[str, Any]] = []

    # Fee contract reference
    fee_contract = {"upi": 0.0, "card": 0.02, "netbanking_flat_paise": 1500, "international": 0.03, "gst": 0.18}

    print(f"Generating synthetic dataset (clean={clean}, seed={seed}, noise={noise})...")

    # 1. Base Payments & Orders
    for i in range(1, num_payments + 1):
        pay_id = f"pay_{i:07d}"
        ord_id = f"ord_{i:07d}"
        cust_id = random.choice(customers)
        amount = random.choice([29900, 49900, 99900, 149900, 299900, 499900, 999900])
        created_dt = start_date + timedelta(seconds=random.randint(0, 500 * 86400))
        created_at = created_dt.isoformat()
        
        status = random.choices(["captured", "failed", "authorized"], weights=[0.85, 0.12, 0.03])[0]
        method = random.choices(["upi", "card", "netbanking", "wallet"], weights=[0.5, 0.35, 0.1, 0.05])[0]
        is_intl = (method == "card" and random.random() < 0.08)
        
        if method == "upi":
            fee = 0
        elif method == "card":
            rate = fee_contract["international"] if is_intl else fee_contract["card"]
            fee = int(amount * rate * (1 + fee_contract["gst"]))
        elif method == "netbanking":
            fee = int(fee_contract["netbanking_flat_paise"] * (1 + fee_contract["gst"]))
        else:
            fee = int(amount * 0.015 * (1 + fee_contract["gst"]))
            
        tax = int(fee * fee_contract["gst"] / (1 + fee_contract["gst"]))
        error_code = "BAD_REQUEST_ERROR" if status == "failed" else ""
        captured_at = (created_dt + timedelta(seconds=random.randint(1, 10))).isoformat() if status == "captured" else ""

        payments.append({
            "payment_id": pay_id, "order_id": ord_id, "customer_id": cust_id,
            "amount_paise": amount, "currency": "INR", "status": status,
            "method": method, "international": is_intl, "fee_paise": fee,
            "tax_paise": tax, "error_code": error_code, "created_at": created_at,
            "captured_at": captured_at
        })

        ord_status = "paid" if status == "captured" else ("attempted" if status == "failed" else "created")
        fulfilled_at = (created_dt + timedelta(minutes=5)).isoformat() if status == "captured" else ""

        orders.append({
            "order_id": ord_id, "customer_id": cust_id, "amount_paise": amount,
            "status": ord_status, "receipt": f"rcpt_{i:07d}", "created_at": created_at,
            "fulfilled_at": fulfilled_at
        })

    # 2. Subscriptions & Invoices
    plan_map = {p["plan_id"]: p for p in plans}
    for s_idx in range(1, num_subscriptions + 1):
        sub_id = f"sub_{s_idx:06d}"
        cust_id = random.choice(customers)
        plan = random.choice(plans)
        sub_created = start_date + timedelta(seconds=random.randint(0, 400 * 86400))
        sub_status = random.choices(["active", "halted", "cancelled", "completed"], weights=[0.6, 0.1, 0.2, 0.1])[0]
        ended_at = (sub_created + timedelta(days=random.randint(30, 180))).isoformat() if sub_status in ["cancelled", "completed"] else ""
        
        subscriptions.append({
            "subscription_id": sub_id,
            "plan_id": plan["plan_id"],
            "customer_id": cust_id,
            "status": sub_status,
            "quantity": 1,
            "current_start": sub_created.isoformat(),
            "current_end": (sub_created + timedelta(days=30)).isoformat(),
            "charge_at": (sub_created + timedelta(days=30)).isoformat(),
            "created_at": sub_created.isoformat(),
            "ended_at": ended_at
        })

        # Regular invoice
        inv_id = f"inv_{len(invoices)+1:06d}"
        inv_issued = sub_created
        invoices.append({
            "invoice_id": inv_id,
            "subscription_id": sub_id,
            "customer_id": cust_id,
            "amount_paise": plan["item_amount_paise"],
            "amount_paid_paise": plan["item_amount_paise"],
            "status": "paid",
            "issued_at": inv_issued.isoformat(),
            "paid_at": (inv_issued + timedelta(minutes=2)).isoformat()
        })

    # 3. HARD NEGATIVES (in BOTH clean and demo datasets)
    # HN 1: Order with failed first attempt + successful retry (must NOT be FULFILLED_UNPAID)
    for hn_i in range(1, 11):
        hn_ord_id = f"ord_hn_retry_{hn_i:04d}"
        hn_cust_id = random.choice(customers)
        hn_amt = 49900
        hn_dt = start_date + timedelta(days=10 + hn_i)
        
        # Failed attempt
        pay_failed_id = f"pay_hn_failed_{hn_i:04d}"
        payments.append({
            "payment_id": pay_failed_id, "order_id": hn_ord_id, "customer_id": hn_cust_id,
            "amount_paise": hn_amt, "currency": "INR", "status": "failed",
            "method": "card", "international": False, "fee_paise": 0, "tax_paise": 0,
            "error_code": "CARD_DECLINED", "created_at": hn_dt.isoformat(), "captured_at": ""
        })
        # Successful retry
        pay_retry_id = f"pay_hn_retry_{hn_i:04d}"
        payments.append({
            "payment_id": pay_retry_id, "order_id": hn_ord_id, "customer_id": hn_cust_id,
            "amount_paise": hn_amt, "currency": "INR", "status": "captured",
            "method": "upi", "international": False, "fee_paise": 0, "tax_paise": 0,
            "error_code": "", "created_at": (hn_dt + timedelta(minutes=3)).isoformat(),
            "captured_at": (hn_dt + timedelta(minutes=4)).isoformat()
        })
        # Order fulfilled
        orders.append({
            "order_id": hn_ord_id, "customer_id": hn_cust_id, "amount_paise": hn_amt,
            "status": "paid", "receipt": f"rcpt_hn_{hn_i:04d}",
            "created_at": hn_dt.isoformat(),
            "fulfilled_at": (hn_dt + timedelta(minutes=5)).isoformat()
        })
        recorder.record_hard_negative("FULFILLED_UNPAID", {
            "order_id": hn_ord_id,
            "payment_id": pay_retry_id
        }, "Order fulfilled with captured retry payment after initial failure")

    # HN 2: Subscription invoice lower than plan rate due to legitimate first-cycle proration/discount (must NOT be PLAN_PRICE_DRIFT)
    for hn_i in range(1, 11):
        hn_sub_id = f"sub_hn_prorate_{hn_i:04d}"
        hn_cust_id = random.choice(customers)
        plan = plan_map["plan_pro"] # 199900 paise
        hn_dt = start_date + timedelta(days=20 + hn_i)
        subscriptions.append({
            "subscription_id": hn_sub_id, "plan_id": plan["plan_id"], "customer_id": hn_cust_id,
            "status": "active", "quantity": 1, "current_start": hn_dt.isoformat(),
            "current_end": (hn_dt + timedelta(days=30)).isoformat(),
            "charge_at": (hn_dt + timedelta(days=30)).isoformat(),
            "created_at": hn_dt.isoformat(), "ended_at": ""
        })
        hn_inv_id = f"inv_hn_prorate_{hn_i:04d}"
        prorated_amt = int(plan["item_amount_paise"] * 0.5) # 50% legitimate mid-cycle proration
        invoices.append({
            "invoice_id": hn_inv_id, "subscription_id": hn_sub_id, "customer_id": hn_cust_id,
            "amount_paise": prorated_amt, "amount_paid_paise": prorated_amt,
            "status": "paid", "issued_at": hn_dt.isoformat(),
            "paid_at": (hn_dt + timedelta(minutes=2)).isoformat()
        })
        recorder.record_hard_negative("PLAN_PRICE_DRIFT", {
            "invoice_id": hn_inv_id,
            "subscription_id": hn_sub_id
        }, "Legitimate first-cycle proration / promotional discount invoice")

    # HN 3: Partial refunds summing strictly <= original payment (must NOT be DUPLICATE_REFUND or REFUND_EXCEEDS_PAYMENT)
    for hn_i in range(1, 11):
        hn_pay_id = f"pay_hn_refund_{hn_i:04d}"
        hn_cust_id = random.choice(customers)
        hn_amt = 99900
        hn_dt = start_date + timedelta(days=30 + hn_i)
        payments.append({
            "payment_id": hn_pay_id, "order_id": f"ord_hn_ref_{hn_i:04d}", "customer_id": hn_cust_id,
            "amount_paise": hn_amt, "currency": "INR", "status": "captured",
            "method": "upi", "international": False, "fee_paise": 0, "tax_paise": 0,
            "error_code": "", "created_at": hn_dt.isoformat(), "captured_at": hn_dt.isoformat()
        })
        # Two partial refunds of different amounts, summing to less than payment
        r1_id = f"ref_hn_p1_{hn_i:04d}"
        r2_id = f"ref_hn_p2_{hn_i:04d}"
        refunds.append({
            "refund_id": r1_id, "payment_id": hn_pay_id, "amount_paise": 20000,
            "status": "processed", "speed": "normal", "created_at": (hn_dt + timedelta(hours=1)).isoformat()
        })
        refunds.append({
            "refund_id": r2_id, "payment_id": hn_pay_id, "amount_paise": 30000,
            "status": "processed", "speed": "normal", "created_at": (hn_dt + timedelta(hours=2)).isoformat()
        })
        recorder.record_hard_negative("REFUND_EXCEEDS_PAYMENT", {
            "payment_id": hn_pay_id,
            "refund_id": r1_id
        }, "Legitimate partial refunds totaling 50000 <= 99900 payment")
        recorder.record_hard_negative("DUPLICATE_REFUND", {
            "payment_id": hn_pay_id,
            "refund_id": r2_id,
            "refund_ids": [r1_id, r2_id]
        }, "Distinct legitimate partial refunds of unequal amounts")

    # HN 4: Recent payment captured within normal settlement window (must NOT be CAPTURED_NOT_SETTLED)
    reference_max_date = start_date + timedelta(days=505)
    for hn_i in range(1, 11):
        hn_pay_id = f"pay_hn_recent_{hn_i:04d}"
        hn_cust_id = random.choice(customers)
        hn_amt = 49900
        recent_dt = reference_max_date - timedelta(hours=12 * hn_i)
        payments.append({
            "payment_id": hn_pay_id, "order_id": f"ord_hn_rec_{hn_i:04d}", "customer_id": hn_cust_id,
            "amount_paise": hn_amt, "currency": "INR", "status": "captured",
            "method": "upi", "international": False, "fee_paise": 0, "tax_paise": 0,
            "error_code": "", "created_at": recent_dt.isoformat(), "captured_at": recent_dt.isoformat()
        })
        recorder.record_hard_negative("CAPTURED_NOT_SETTLED", {
            "payment_id": hn_pay_id
        }, "Recently captured payment within normal settlement window")

    # HN 5: Fee within contract rounding tolerance (+/- 5 paise) (must NOT be FEE_OVERCHARGE)
    for hn_i in range(1, 11):
        hn_pay_id = f"pay_hn_fee_{hn_i:04d}"
        hn_cust_id = random.choice(customers)
        hn_amt = 100000
        hn_dt = start_date + timedelta(days=40 + hn_i)
        # 2% card fee = 2000, 18% GST = 360, total 2360. Add 3 paise rounding tolerance -> 2363
        payments.append({
            "payment_id": hn_pay_id, "order_id": f"ord_hn_fee_{hn_i:04d}", "customer_id": hn_cust_id,
            "amount_paise": hn_amt, "currency": "INR", "status": "captured",
            "method": "card", "international": False, "fee_paise": 2363, "tax_paise": 360,
            "error_code": "", "created_at": hn_dt.isoformat(), "captured_at": hn_dt.isoformat()
        })
        recorder.record_hard_negative("FEE_OVERCHARGE", {
            "payment_id": hn_pay_id
        }, "MDR charged within 3 paise rounding tolerance of contract")

    # HN 6: Cancelled subscription with invoice legitimately issued BEFORE cancellation date (must NOT be BILLING_AFTER_CANCELLATION)
    for hn_i in range(1, 11):
        hn_sub_id = f"sub_hn_canc_{hn_i:04d}"
        hn_cust_id = random.choice(customers)
        plan = plan_map["plan_basic"]
        sub_start = start_date + timedelta(days=50 + hn_i)
        sub_end = sub_start + timedelta(days=60)
        subscriptions.append({
            "subscription_id": hn_sub_id, "plan_id": plan["plan_id"], "customer_id": hn_cust_id,
            "status": "cancelled", "quantity": 1, "current_start": sub_start.isoformat(),
            "current_end": sub_end.isoformat(), "charge_at": sub_end.isoformat(),
            "created_at": sub_start.isoformat(), "ended_at": sub_end.isoformat()
        })
        hn_inv_id = f"inv_hn_canc_{hn_i:04d}"
        inv_issued = sub_start + timedelta(days=10) # 50 days BEFORE ended_at!
        invoices.append({
            "invoice_id": hn_inv_id, "subscription_id": hn_sub_id, "customer_id": hn_cust_id,
            "amount_paise": plan["item_amount_paise"], "amount_paid_paise": plan["item_amount_paise"],
            "status": "paid", "issued_at": inv_issued.isoformat(),
            "paid_at": (inv_issued + timedelta(minutes=2)).isoformat()
        })
        recorder.record_hard_negative("BILLING_AFTER_CANCELLATION", {
            "subscription_id": hn_sub_id,
            "invoice_id": hn_inv_id
        }, "Invoice legitimately issued before subscription cancellation")

    # 4. Planted Leaks (ONLY if not clean)
    planted_payment_pks = set()
    if not clean:
        # Leak 1: REFUND_EXCEEDS_PAYMENT (10 leaks)
        for idx in range(10, 20):
            p = payments[idx]
            p["status"] = "captured"
            p["captured_at"] = p["created_at"]
            r_id = f"ref_{len(refunds)+1:07d}"
            excess = 50000
            ref_amt = p["amount_paise"] + excess
            refunds.append({
                "refund_id": r_id, "payment_id": p["payment_id"], "amount_paise": ref_amt,
                "status": "processed", "speed": "normal", "created_at": p["created_at"]
            })
            p["status"] = "refunded"
            planted_payment_pks.add(p["payment_id"])
            recorder.record_leak("REFUND_EXCEEDS_PAYMENT", {
                "payment_id": p["payment_id"],
                "refund_id": r_id
            }, excess, "Refund exceeds original captured amount")

        # Leak 2: DUPLICATE_REFUND (10 leaks)
        for idx in range(30, 40):
            p = payments[idx]
            p["status"] = "captured"
            p["captured_at"] = p["created_at"]
            ref_amt = int(p["amount_paise"] * 0.5)
            r_id1 = f"ref_{len(refunds)+1:07d}"
            r_id2 = f"ref_{len(refunds)+2:07d}"
            refunds.append({"refund_id": r_id1, "payment_id": p["payment_id"], "amount_paise": ref_amt, "status": "processed", "speed": "normal", "created_at": p["created_at"]})
            refunds.append({"refund_id": r_id2, "payment_id": p["payment_id"], "amount_paise": ref_amt, "status": "processed", "speed": "normal", "created_at": p["created_at"]})
            p["status"] = "refunded"
            planted_payment_pks.add(p["payment_id"])
            recorder.record_leak("DUPLICATE_REFUND", {
                "payment_id": p["payment_id"],
                "refund_id": r_id2,
                "refund_ids": [r1_id, r2_id]
            }, ref_amt, "Duplicate refund processed on payment")

        # Leak 3: FEE_OVERCHARGE (13 leaks)
        for idx in range(50, 63):
            p = payments[idx]
            p["status"] = "captured"
            p["captured_at"] = p["created_at"]
            overcharge = 25000 # ₹250 overcharge
            p["fee_paise"] += overcharge
            planted_payment_pks.add(p["payment_id"])
            recorder.record_leak("FEE_OVERCHARGE", {
                "payment_id": p["payment_id"]
            }, overcharge, "MDR charged above contracted rate")

        # Leak 4: FULFILLED_UNPAID (15 leaks)
        for idx in range(70, 85):
            o = orders[idx]
            p = payments[idx]
            p["status"] = "failed"
            p["captured_at"] = ""
            o["status"] = "attempted"
            o["fulfilled_at"] = (datetime.fromisoformat(o["created_at"]) + timedelta(minutes=5)).isoformat()
            recorder.record_leak("FULFILLED_UNPAID", {
                "order_id": o["order_id"],
                "payment_id": p["payment_id"]
            }, o["amount_paise"], "Order fulfilled despite failed payment")

        # Leak 5: DOUBLE_PAYMENT_SAME_ORDER (10 leaks)
        for idx in range(90, 100):
            o = orders[idx]
            p1 = payments[idx]
            p1["status"] = "captured"
            p1["captured_at"] = p1["created_at"]
            p2_id = f"pay_{len(payments)+1:07d}"
            p2 = dict(p1)
            p2["payment_id"] = p2_id
            payments.append(p2)
            planted_payment_pks.add(p1["payment_id"])
            planted_payment_pks.add(p2_id)
            recorder.record_leak("DOUBLE_PAYMENT_SAME_ORDER", {
                "order_id": o["order_id"],
                "payment_id": p2_id,
                "payment_ids": [p1["payment_id"], p2_id]
            }, o["amount_paise"], "Two captured payments for single order without refund")

        # Leak 6: CAPTURED_NOT_SETTLED (12 leaks)
        for idx in range(110, 122):
            p = payments[idx]
            p["status"] = "captured"
            # Set created date well in the past (outside normal settlement window)
            old_dt = start_date + timedelta(days=20 + (idx - 110))
            p["created_at"] = old_dt.isoformat()
            p["captured_at"] = old_dt.isoformat()
            planted_payment_pks.add(p["payment_id"])
            recorder.record_leak("CAPTURED_NOT_SETTLED", {
                "payment_id": p["payment_id"]
            }, p["amount_paise"], "Captured payment older than window with no settlement item")

        # Leak 7: PLAN_PRICE_DRIFT (10 leaks)
        for idx in range(5, 15):
            s = subscriptions[idx]
            plan = plan_map[s["plan_id"]]
            expected_amt = plan["item_amount_paise"] * s["quantity"]
            drift = 100000 # Underbilled by ₹1,000
            inv_id = f"inv_{len(invoices)+1:06d}"
            inv_issued = datetime.fromisoformat(s["created_at"]) + timedelta(days=15)
            billed_amt = max(10000, expected_amt - drift)
            actual_drift = expected_amt - billed_amt
            invoices.append({
                "invoice_id": inv_id,
                "subscription_id": s["subscription_id"],
                "customer_id": s["customer_id"],
                "amount_paise": billed_amt,
                "amount_paid_paise": billed_amt,
                "status": "paid",
                "issued_at": inv_issued.isoformat(),
                "paid_at": (inv_issued + timedelta(minutes=2)).isoformat()
            })
            recorder.record_leak("PLAN_PRICE_DRIFT", {
                "invoice_id": inv_id,
                "subscription_id": s["subscription_id"]
            }, actual_drift, "Subscription billed less than plan rate")

        # Leak 8: BILLING_AFTER_CANCELLATION (10 leaks)
        for idx in range(20, 30):
            s = subscriptions[idx]
            s["status"] = "cancelled"
            cancel_dt = datetime.fromisoformat(s["created_at"]) + timedelta(days=30)
            s["ended_at"] = cancel_dt.isoformat()
            plan = plan_map[s["plan_id"]]
            
            # Post-cancellation invoice
            inv_id = f"inv_{len(invoices)+1:06d}"
            inv_issued = cancel_dt + timedelta(days=10)
            invoices.append({
                "invoice_id": inv_id,
                "subscription_id": s["subscription_id"],
                "customer_id": s["customer_id"],
                "amount_paise": plan["item_amount_paise"],
                "amount_paid_paise": plan["item_amount_paise"],
                "status": "paid",
                "issued_at": inv_issued.isoformat(),
                "paid_at": (inv_issued + timedelta(minutes=2)).isoformat()
            })
            recorder.record_leak("BILLING_AFTER_CANCELLATION", {
                "subscription_id": s["subscription_id"],
                "invoice_id": inv_id
            }, plan["item_amount_paise"], "Invoice paid after subscription cancellation date")

        # Leak 9: DISPUTE_LOST_BY_DEFAULT (9 leaks)
        for idx in range(5, 14):
            p = payments[idx]
            p["status"] = "captured"
            disp_id = f"disp_{len(disputes)+1:05d}"
            past_deadline = (start_date + timedelta(days=random.randint(10, 30))).isoformat()
            disputes.append({
                "dispute_id": disp_id,
                "payment_id": p["payment_id"],
                "amount_paise": p["amount_paise"],
                "status": "under_review",
                "phase": "chargeback",
                "respond_by": past_deadline,
                "created_at": (datetime.fromisoformat(past_deadline) - timedelta(days=10)).isoformat()
            })
            recorder.record_leak("DISPUTE_LOST_BY_DEFAULT", {
                "dispute_id": disp_id,
                "payment_id": p["payment_id"]
            }, p["amount_paise"], "Dispute response deadline passed without action")

    # 5. Settlement Generation
    # Settle captured payments that are NOT captured_not_settled leaks and NOT recent hard negatives
    unsettled_ids = set()
    if not clean:
        for idx in range(110, 122):
            unsettled_ids.add(payments[idx]["payment_id"])
    for hn_i in range(1, 11):
        unsettled_ids.add(f"pay_hn_recent_{hn_i:04d}")

    set_id = "set_0000001"
    settled_gross = 0
    settled_fees = 0
    settled_tax = 0
    for p in payments:
        if p["status"] == "captured" and p["payment_id"] not in unsettled_ids:
            settlement_items.append({
                "settlement_id": set_id,
                "entity_id": p["payment_id"],
                "entity_type": "payment",
                "amount_paise": p["amount_paise"],
                "fee_paise": p["fee_paise"],
                "tax_paise": p["tax_paise"]
            })
            settled_gross += p["amount_paise"]
            settled_fees += p["fee_paise"]
            settled_tax += p["tax_paise"]

    if settlement_items:
        net_settled = settled_gross - (settled_fees + settled_tax)
        settlements.append({
            "settlement_id": set_id,
            "amount_paise": net_settled,
            "fees_paise": settled_fees,
            "tax_paise": settled_tax,
            "utr": "UTR9988776655",
            "status": "processed",
            "created_at": (start_date + timedelta(days=502)).isoformat()
        })

    # 6. NOISE INJECTION (if noise > 0.0)
    # Perturbs timestamps by hours, drifts fee amounts by small paise, blanks non-essential values, ID formatting
    # Invariant: NEVER alters ground truth leak identities, leak types, amounts, or evidence PKs.
    if noise > 0.0:
        leak_payment_ids = set()
        for l in recorder.leaks:
            if "payment_id" in l["entity_ids"]:
                leak_payment_ids.add(l["entity_ids"]["payment_id"])
            if "payment_ids" in l["entity_ids"]:
                for pid in l["entity_ids"]["payment_ids"]:
                    leak_payment_ids.add(pid)

        for p in payments:
            if random.random() < noise:
                # Jitter timestamp by hours
                try:
                    dt = datetime.fromisoformat(p["created_at"])
                    jitter_hours = random.randint(-12, 12)
                    p["created_at"] = (dt + timedelta(hours=jitter_hours)).isoformat()
                    if p["captured_at"]:
                        cap_dt = datetime.fromisoformat(p["captured_at"])
                        p["captured_at"] = (cap_dt + timedelta(hours=jitter_hours)).isoformat()
                except Exception:
                    pass

                # Small fee drift on non-leak payments (1-2 paise)
                if p["payment_id"] not in leak_payment_ids and p["status"] == "captured":
                    p["fee_paise"] += random.choice([-1, 1, 2])

                # Blank optional error_code
                if p["status"] != "failed" and random.random() < 0.2:
                    p["error_code"] = ""

        for o in orders:
            if random.random() < noise:
                # Blank receipt
                if random.random() < 0.2:
                    o["receipt"] = ""

    # 7. Write CSV files
    all_datasets = [
        ("plans.csv", plans, ["plan_id", "item_amount_paise", "period", "interval"]),
        ("payments.csv", payments, ["payment_id", "order_id", "customer_id", "amount_paise", "currency", "status", "method", "international", "fee_paise", "tax_paise", "error_code", "created_at", "captured_at"]),
        ("orders.csv", orders, ["order_id", "customer_id", "amount_paise", "status", "receipt", "created_at", "fulfilled_at"]),
        ("refunds.csv", refunds, ["refund_id", "payment_id", "amount_paise", "status", "speed", "created_at"]),
        ("settlements.csv", settlements, ["settlement_id", "amount_paise", "fees_paise", "tax_paise", "utr", "status", "created_at"]),
        ("settlement_items.csv", settlement_items, ["settlement_id", "entity_id", "entity_type", "amount_paise", "fee_paise", "tax_paise"]),
        ("subscriptions.csv", subscriptions, ["subscription_id", "plan_id", "customer_id", "status", "quantity", "current_start", "current_end", "charge_at", "created_at", "ended_at"]),
        ("invoices.csv", invoices, ["invoice_id", "subscription_id", "customer_id", "amount_paise", "amount_paid_paise", "status", "issued_at", "paid_at"]),
        ("disputes.csv", disputes, ["dispute_id", "payment_id", "amount_paise", "status", "phase", "respond_by", "created_at"])
    ]

    for name, data, headers in all_datasets:
        with open(output_path / name, "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=headers)
            writer.writeheader()
            if data:
                writer.writerows(data)

    recorder.save(output_path / "ground_truth.json")
    print(f"Dataset generated at {output_path}: {len(recorder.leaks)} leaks, {len(recorder.hard_negatives)} hard negatives.")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Recoup Synthetic Generator")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--clean", action="store_true")
    parser.add_argument("--noise", type=float, default=0.0)
    parser.add_argument("--output", type=str, default="data/demo")
    args = parser.parse_args()
    generate_dataset(seed=args.seed, clean=args.clean, noise=args.noise, output_dir=args.output)
