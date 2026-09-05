"""
Synthetic Merchant Ledger Generator with Planted Leaks.
Deterministic output based on seed.
"""
import argparse
import csv
import json
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path
from synth.ground_truth import GroundTruthRecorder

def generate_dataset(seed: int = 42, clean: bool = False, output_dir: str = "data/demo"):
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
    
    payments = []
    orders = []
    refunds = []
    settlements = []
    settlement_items = []
    subscriptions = []
    invoices = []
    disputes = []

    # Fee contract reference
    fee_contract = {"upi": 0.0, "card": 0.02, "netbanking_flat_paise": 1500, "international": 0.03, "gst": 0.18}

    print(f"Generating synthetic dataset (clean={clean}, seed={seed})...")

    # Generate Plans
    # Write plans.csv
    with open(output_path / "plans.csv", "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["plan_id", "item_amount_paise", "period", "interval"])
        writer.writeheader()
        for p in plans:
            writer.writerow(p)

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

    # Planted Leaks insertion setup if not clean
    if not clean:
        # Leak 1: REFUND_EXCEEDS_PAYMENT
        for idx in range(10, 20):
            p = payments[idx]
            if p["status"] == "captured":
                r_id = f"ref_{len(refunds)+1:07d}"
                ref_amt = p["amount_paise"] + 50000 # Exceeds captured amount by ₹500
                refunds.append({
                    "refund_id": r_id, "payment_id": p["payment_id"], "amount_paise": ref_amt,
                    "status": "processed", "speed": "normal", "created_at": p["created_at"]
                })
                p["status"] = "refunded"
                recorder.record_leak("REFUND_EXCEEDS_PAYMENT", {"payment_id": p["payment_id"], "refund_id": r_id}, 50000, "Refund exceeds original captured amount")

        # Leak 2: DUPLICATE_REFUND
        for idx in range(30, 40):
            p = payments[idx]
            if p["status"] == "captured":
                ref_amt = int(p["amount_paise"] * 0.5)
                r_id1 = f"ref_{len(refunds)+1:07d}"
                r_id2 = f"ref_{len(refunds)+2:07d}"
                refunds.append({"refund_id": r_id1, "payment_id": p["payment_id"], "amount_paise": ref_amt, "status": "processed", "speed": "normal", "created_at": p["created_at"]})
                refunds.append({"refund_id": r_id2, "payment_id": p["payment_id"], "amount_paise": ref_amt, "status": "processed", "speed": "normal", "created_at": p["created_at"]})
                p["status"] = "refunded"
                recorder.record_leak("DUPLICATE_REFUND", {"payment_id": p["payment_id"], "refund_ids": [r_id1, r_id2]}, ref_amt, "Duplicate refund processed on payment")

        # Leak 5: FEE_OVERCHARGE
        for idx in range(50, 65):
            p = payments[idx]
            if p["status"] == "captured":
                overcharge = 25000 # ₹250 overcharge
                p["fee_paise"] += overcharge
                recorder.record_leak("FEE_OVERCHARGE", {"payment_id": p["payment_id"]}, overcharge, "MDR charged above contracted rate")

        # Leak 6: FULFILLED_UNPAID
        for idx in range(70, 85):
            o = orders[idx]
            p = payments[idx]
            p["status"] = "failed"
            p["captured_at"] = ""
            o["status"] = "attempted"
            o["fulfilled_at"] = (datetime.fromisoformat(o["created_at"]) + timedelta(minutes=5)).isoformat()
            recorder.record_leak("FULFILLED_UNPAID", {"order_id": o["order_id"], "payment_id": p["payment_id"]}, o["amount_paise"], "Order fulfilled despite failed payment")

        # Leak 7: DOUBLE_PAYMENT_SAME_ORDER
        for idx in range(90, 100):
            o = orders[idx]
            p1 = payments[idx]
            p1["status"] = "captured"
            p2_id = f"pay_{len(payments)+1:07d}"
            p2 = dict(p1)
            p2["payment_id"] = p2_id
            payments.append(p2)
            recorder.record_leak("DOUBLE_PAYMENT_SAME_ORDER", {"order_id": o["order_id"], "payment_ids": [p1["payment_id"], p2_id]}, o["amount_paise"], "Two captured payments for single order without refund")

    # Write CSV files
    all_datasets = [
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
    print(f"Dataset generated successfully at {output_path}. Recorded {len(recorder.leaks)} leaks.")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Recoup Synthetic Generator")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--clean", action="store_true")
    parser.add_argument("--output", type=str, default="data/demo")
    args = parser.parse_args()
    generate_dataset(seed=args.seed, clean=args.clean, output_dir=args.output)
