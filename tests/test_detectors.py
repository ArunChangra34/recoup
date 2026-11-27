"""
Unit tests for all 12 detectors against demo dataset, clean dataset,
and isolated in-memory unit fixtures (true leak fires, hard negative does NOT fire).
"""
import pytest
from recoup.db import DBManager
from recoup.ingest import load_dataset_into_db
from recoup.detectors import ALL_DETECTORS, run_all_detectors
from recoup.detectors.refund_exceeds_payment import RefundExceedsPaymentDetector
from recoup.detectors.duplicate_refund import DuplicateRefundDetector
from recoup.detectors.fee_overcharge import FeeOverchargeDetector
from recoup.detectors.fulfilled_unpaid import FulfilledUnpaidDetector
from recoup.detectors.double_payment_same_order import DoublePaymentSameOrderDetector
from recoup.detectors.captured_not_settled import CapturedNotSettledDetector
from recoup.detectors.plan_price_drift import PlanPriceDriftDetector
from recoup.detectors.billing_after_cancellation import BillingAfterCancellationDetector
from recoup.detectors.dispute_lost_by_default import DisputeLostByDefaultDetector
from recoup.detectors.settlement_shortfall import SettlementShortfallDetector
from recoup.detectors.halted_recoverable import HaltedRecoverableDetector
from recoup.detectors.zombie_subscription import ZombieSubscriptionDetector

@pytest.fixture
def demo_db():
    db = DBManager()
    load_dataset_into_db(db, "data/demo")
    return db

@pytest.fixture
def clean_db():
    db = DBManager()
    load_dataset_into_db(db, "data/clean")
    return db

def test_detectors_on_demo_data(demo_db):
    findings = run_all_detectors(demo_db)
    assert len(findings) == 99
    for f in findings:
        assert isinstance(f.amount_paise, int)
        assert f.amount_paise > 0
        assert f.sql.upper().startswith("SELECT") or f.sql.upper().startswith("WITH")

def test_detectors_on_clean_data_strict(clean_db):
    """Clean dataset must produce 0 false positives."""
    findings = run_all_detectors(clean_db)
    assert len(findings) == 0, f"Expected 0 findings on clean data, got {len(findings)}: {[f.leak_type for f in findings]}"

# --- Individual In-Memory Unit Tests (1 True Leak, 1 Hard Negative) ---

def test_unit_refund_exceeds_payment():
    db = DBManager()
    db.conn.execute("""
    CREATE TABLE payments (payment_id VARCHAR, amount_paise BIGINT);
    CREATE TABLE refunds (refund_id VARCHAR, payment_id VARCHAR, amount_paise BIGINT);
    -- True Leak: 10000 payment refunded 15000
    INSERT INTO payments VALUES ('p_leak', 10000);
    INSERT INTO refunds VALUES ('r_leak', 'p_leak', 15000);
    -- Hard Negative: 10000 payment with two partial refunds totaling 8000
    INSERT INTO payments VALUES ('p_hn', 10000);
    INSERT INTO refunds VALUES ('r_hn1', 'p_hn', 4000), ('r_hn2', 'p_hn', 4000);
    """)
    d = RefundExceedsPaymentDetector()
    findings = d.detect(db)
    assert len(findings) == 1
    assert findings[0].evidence[0].primary_key_value == "p_leak"
    assert findings[0].amount_paise == 5000

def test_unit_duplicate_refund():
    db = DBManager()
    db.conn.execute("""
    CREATE TABLE refunds (refund_id VARCHAR, payment_id VARCHAR, amount_paise BIGINT);
    -- True Leak: identical refund amounts on same payment
    INSERT INTO refunds VALUES ('r_leak1', 'p1', 5000), ('r_leak2', 'p1', 5000);
    -- Hard Negative: distinct partial refunds of different amounts on same payment
    INSERT INTO refunds VALUES ('r_hn1', 'p2', 3000), ('r_hn2', 'p2', 4000);
    """)
    d = DuplicateRefundDetector()
    findings = d.detect(db)
    assert len(findings) == 1
    assert findings[0].evidence[0].primary_key_value == "r_leak2"
    assert findings[0].amount_paise == 5000

def test_unit_fee_overcharge():
    db = DBManager()
    db.conn.execute("""
    CREATE TABLE payments (payment_id VARCHAR, method VARCHAR, international BOOLEAN, amount_paise BIGINT, fee_paise BIGINT, status VARCHAR);
    -- True Leak: UPI payment (0% fee) charged 25000 paise
    INSERT INTO payments VALUES ('p_leak', 'upi', false, 50000, 25000, 'captured');
    -- Hard Negative: Card payment charged within rounding tolerance (+2 paise)
    INSERT INTO payments VALUES ('p_hn', 'card', false, 100000, 2362, 'captured');
    """)
    d = FeeOverchargeDetector()
    findings = d.detect(db)
    assert len(findings) == 1
    assert findings[0].evidence[0].primary_key_value == "p_leak"

def test_unit_fulfilled_unpaid():
    db = DBManager()
    db.conn.execute("""
    CREATE TABLE orders (order_id VARCHAR, customer_id VARCHAR, amount_paise BIGINT, fulfilled_at VARCHAR);
    CREATE TABLE payments (order_id VARCHAR, status VARCHAR, amount_paise BIGINT);
    -- True Leak: Fulfilled order with only failed payment
    INSERT INTO orders VALUES ('o_leak', 'c1', 10000, '2025-01-01');
    INSERT INTO payments VALUES ('o_leak', 'failed', 10000);
    -- Hard Negative: Fulfilled order with failed attempt followed by captured retry
    INSERT INTO orders VALUES ('o_hn', 'c2', 10000, '2025-01-01');
    INSERT INTO payments VALUES ('o_hn', 'failed', 10000), ('o_hn', 'captured', 10000);
    """)
    d = FulfilledUnpaidDetector()
    findings = d.detect(db)
    assert len(findings) == 1
    assert findings[0].evidence[0].primary_key_value == "o_leak"

def test_unit_double_payment_same_order():
    db = DBManager()
    db.conn.execute("""
    CREATE TABLE payments (payment_id VARCHAR, order_id VARCHAR, amount_paise BIGINT, status VARCHAR);
    CREATE TABLE refunds (refund_id VARCHAR, payment_id VARCHAR);
    -- True Leak: Two captured payments on one order without refund
    INSERT INTO payments VALUES ('p1', 'o_leak', 5000, 'captured'), ('p2', 'o_leak', 5000, 'captured');
    -- Hard Negative: Two captured payments on one order, but one was refunded
    INSERT INTO payments VALUES ('p3', 'o_hn', 5000, 'captured'), ('p4', 'o_hn', 5000, 'captured');
    INSERT INTO refunds VALUES ('r1', 'p4');
    """)
    d = DoublePaymentSameOrderDetector()
    findings = d.detect(db)
    assert len(findings) == 1
    assert findings[0].evidence[0].primary_key_value == "p2"

def test_unit_captured_not_settled():
    db = DBManager()
    db.conn.execute("""
    CREATE TABLE payments (payment_id VARCHAR, status VARCHAR, amount_paise BIGINT, created_at VARCHAR);
    CREATE TABLE settlement_items (settlement_id VARCHAR, entity_id VARCHAR, entity_type VARCHAR);
    -- True Leak: Payment captured 30 days ago with no settlement item
    INSERT INTO payments VALUES ('p_leak', 'captured', 10000, '2025-01-01 00:00:00');
    -- Hard Negative: Payment captured 1 day ago within settlement window
    INSERT INTO payments VALUES ('p_hn', 'captured', 10000, '2025-01-30 00:00:00');
    -- Reference max payment
    INSERT INTO payments VALUES ('p_ref', 'captured', 10000, '2025-01-31 00:00:00');
    INSERT INTO settlement_items VALUES ('s1', 'p_ref', 'payment');
    """)
    d = CapturedNotSettledDetector()
    findings = d.detect(db)
    assert len(findings) == 1
    assert findings[0].evidence[0].primary_key_value == "p_leak"

def test_unit_plan_price_drift():
    db = DBManager()
    db.conn.execute("""
    CREATE TABLE subscriptions (subscription_id VARCHAR, plan_id VARCHAR, quantity BIGINT, created_at VARCHAR);
    CREATE TABLE plans (plan_id VARCHAR, item_amount_paise BIGINT);
    CREATE TABLE invoices (invoice_id VARCHAR, subscription_id VARCHAR, amount_paise BIGINT, issued_at VARCHAR);
    INSERT INTO plans VALUES ('p1', 10000);
    -- True Leak: Subsequent invoice underbilled
    INSERT INTO subscriptions VALUES ('s_leak', 'p1', 1, '2025-01-01 00:00:00');
    INSERT INTO invoices VALUES ('inv_leak', 's_leak', 6000, '2025-02-01 00:00:00');
    -- Hard Negative: First-cycle invoice with legitimate proration
    INSERT INTO subscriptions VALUES ('s_hn', 'p1', 1, '2025-01-01 00:00:00');
    INSERT INTO invoices VALUES ('inv_hn', 's_hn', 5000, '2025-01-01 00:00:00');
    """)
    d = PlanPriceDriftDetector()
    findings = d.detect(db)
    assert len(findings) == 1
    assert findings[0].evidence[0].primary_key_value == "inv_leak"

def test_unit_billing_after_cancellation():
    db = DBManager()
    db.conn.execute("""
    CREATE TABLE subscriptions (subscription_id VARCHAR, status VARCHAR, ended_at VARCHAR);
    CREATE TABLE invoices (invoice_id VARCHAR, subscription_id VARCHAR, amount_paise BIGINT, status VARCHAR, issued_at VARCHAR);
    -- True Leak: Invoice issued after ended_at and paid
    INSERT INTO subscriptions VALUES ('s_leak', 'cancelled', '2025-01-10');
    INSERT INTO invoices VALUES ('inv_leak', 's_leak', 5000, 'paid', '2025-01-15');
    -- Hard Negative: Invoice issued before ended_at
    INSERT INTO subscriptions VALUES ('s_hn', 'cancelled', '2025-01-10');
    INSERT INTO invoices VALUES ('inv_hn', 's_hn', 5000, 'paid', '2025-01-05');
    """)
    d = BillingAfterCancellationDetector()
    findings = d.detect(db)
    assert len(findings) == 1
    assert findings[0].evidence[0].primary_key_value == "inv_leak"

def test_unit_dispute_lost_by_default():
    db = DBManager()
    db.conn.execute("""
    CREATE TABLE disputes (dispute_id VARCHAR, payment_id VARCHAR, amount_paise BIGINT, status VARCHAR, respond_by VARCHAR);
    -- True Leak: Passed deadline
    INSERT INTO disputes VALUES ('d_leak', 'p1', 10000, 'under_review', '2025-01-01T00:00:00');
    -- Hard Negative: Future deadline
    INSERT INTO disputes VALUES ('d_hn', 'p2', 10000, 'under_review', '2027-01-01T00:00:00');
    """)
    d = DisputeLostByDefaultDetector()
    findings = d.detect(db)
    assert len(findings) == 1
    assert findings[0].evidence[0].primary_key_value == "d_leak"

def test_unit_settlement_shortfall():
    db = DBManager()
    db.conn.execute("""
    CREATE TABLE settlements (settlement_id VARCHAR, amount_paise BIGINT, fees_paise BIGINT, tax_paise BIGINT);
    CREATE TABLE settlement_items (settlement_id VARCHAR, amount_paise BIGINT);
    -- True Leak: Gross (10000) != net (8000) + fees (1000) + tax (180) [diff = 820]
    INSERT INTO settlements VALUES ('set_leak', 8000, 1000, 180);
    INSERT INTO settlement_items VALUES ('set_leak', 10000);
    -- Hard Negative: Gross (10000) == net (8820) + fees (1000) + tax (180)
    INSERT INTO settlements VALUES ('set_hn', 8820, 1000, 180);
    INSERT INTO settlement_items VALUES ('set_hn', 10000);
    """)
    d = SettlementShortfallDetector()
    findings = d.detect(db)
    assert len(findings) == 1
    assert findings[0].evidence[0].primary_key_value == "set_leak"

def test_unit_halted_recoverable():
    db = DBManager()
    db.conn.execute("""
    CREATE TABLE subscriptions (subscription_id VARCHAR, customer_id VARCHAR, plan_id VARCHAR, quantity BIGINT, status VARCHAR);
    CREATE TABLE plans (plan_id VARCHAR, item_amount_paise BIGINT);
    CREATE TABLE invoices (invoice_id VARCHAR, subscription_id VARCHAR, status VARCHAR);
    CREATE TABLE payments (order_id VARCHAR, status VARCHAR);
    INSERT INTO plans VALUES ('p1', 5000);
    -- True Leak: Halted sub with unclosed invoice whose payment was captured
    INSERT INTO subscriptions VALUES ('s_leak', 'c1', 'p1', 1, 'halted');
    INSERT INTO invoices VALUES ('inv_leak', 's_leak', 'issued');
    INSERT INTO payments VALUES ('inv_leak', 'captured');
    -- Hard Negative: Halted sub with unpaid invoice where payment failed
    INSERT INTO subscriptions VALUES ('s_hn', 'c2', 'p1', 1, 'halted');
    INSERT INTO invoices VALUES ('inv_hn', 's_hn', 'issued');
    INSERT INTO payments VALUES ('inv_hn', 'failed');
    """)
    d = HaltedRecoverableDetector()
    findings = d.detect(db)
    assert len(findings) == 1
    assert findings[0].evidence[0].primary_key_value == "s_leak"

def test_unit_zombie_subscription():
    db = DBManager()
    db.conn.execute("""
    CREATE TABLE subscriptions (subscription_id VARCHAR, customer_id VARCHAR, plan_id VARCHAR, quantity BIGINT, status VARCHAR);
    CREATE TABLE plans (plan_id VARCHAR, item_amount_paise BIGINT);
    CREATE TABLE invoices (invoice_id VARCHAR, subscription_id VARCHAR, status VARCHAR);
    INSERT INTO plans VALUES ('p1', 5000);
    -- True Leak: Active sub with zero paid invoices
    INSERT INTO subscriptions VALUES ('s_leak', 'c1', 'p1', 1, 'active');
    INSERT INTO invoices VALUES ('inv_unpaid', 's_leak', 'issued');
    -- Hard Negative: Active sub with at least one paid invoice
    INSERT INTO subscriptions VALUES ('s_hn', 'c2', 'p1', 1, 'active');
    INSERT INTO invoices VALUES ('inv_paid', 's_hn', 'paid');
    """)
    d = ZombieSubscriptionDetector()
    findings = d.detect(db)
    assert len(findings) == 1
    assert findings[0].evidence[0].primary_key_value == "s_leak"
