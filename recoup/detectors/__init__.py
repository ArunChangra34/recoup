"""
Detector registry loading all 12 deterministic detectors.
"""
from recoup.detectors.refund_exceeds_payment import RefundExceedsPaymentDetector
from recoup.detectors.duplicate_refund import DuplicateRefundDetector
from recoup.detectors.captured_not_settled import CapturedNotSettledDetector
from recoup.detectors.settlement_shortfall import SettlementShortfallDetector
from recoup.detectors.fee_overcharge import FeeOverchargeDetector
from recoup.detectors.fulfilled_unpaid import FulfilledUnpaidDetector
from recoup.detectors.double_payment_same_order import DoublePaymentSameOrderDetector
from recoup.detectors.plan_price_drift import PlanPriceDriftDetector
from recoup.detectors.zombie_subscription import ZombieSubscriptionDetector
from recoup.detectors.billing_after_cancellation import BillingAfterCancellationDetector
from recoup.detectors.dispute_lost_by_default import DisputeLostByDefaultDetector
from recoup.detectors.halted_recoverable import HaltedRecoverableDetector

ALL_DETECTORS = [
    RefundExceedsPaymentDetector(),
    DuplicateRefundDetector(),
    CapturedNotSettledDetector(),
    SettlementShortfallDetector(),
    FeeOverchargeDetector(),
    FulfilledUnpaidDetector(),
    DoublePaymentSameOrderDetector(),
    PlanPriceDriftDetector(),
    ZombieSubscriptionDetector(),
    BillingAfterCancellationDetector(),
    DisputeLostByDefaultDetector(),
    HaltedRecoverableDetector()
]

def run_all_detectors(db):
    all_findings = []
    for detector in ALL_DETECTORS:
        findings = detector.detect(db)
        all_findings.extend(findings)
    return all_findings
