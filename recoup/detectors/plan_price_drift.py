from recoup.schemas import Finding, EvidenceRow
from recoup.db import DBManager

class PlanPriceDriftDetector:
    leak_type = "PLAN_PRICE_DRIFT"
    title = "Subscription Billed Below Plan Amount"

    def detect(self, db: DBManager):
        # Flag recurring under-billing on subsequent cycle invoices (excluding valid first-cycle proration)
        sql = """
        SELECT 
            i.invoice_id,
            s.subscription_id,
            p.plan_id,
            (CAST(p.item_amount_paise AS BIGINT) * CAST(s.quantity AS BIGINT)) AS expected_amount,
            CAST(i.amount_paise AS BIGINT) AS billed_amount,
            ((CAST(p.item_amount_paise AS BIGINT) * CAST(s.quantity AS BIGINT)) - CAST(i.amount_paise AS BIGINT)) AS drift_paise
        FROM invoices i
        JOIN subscriptions s ON i.subscription_id = s.subscription_id
        JOIN plans p ON s.plan_id = p.plan_id
        WHERE CAST(i.amount_paise AS BIGINT) < (CAST(p.item_amount_paise AS BIGINT) * CAST(s.quantity AS BIGINT))
          AND CAST(i.issued_at AS TIMESTAMP) > CAST(s.created_at AS TIMESTAMP) + INTERVAL 1 DAY
        """
        cols, rows = db.execute_read_only(sql)
        findings = []
        for row in rows:
            inv_id, sub_id, plan_id, expected, billed, drift = row[0], row[1], row[2], row[3], row[4], row[5]
            findings.append(Finding(
                finding_id=f"f_drift_{inv_id}",
                leak_type=self.leak_type,
                title=self.title,
                explanation=f"Invoice {inv_id} for sub {sub_id} billed ₹{billed/100:.2f} instead of plan rate ₹{expected/100:.2f} (underbilled by ₹{drift/100:.2f}).",
                amount_paise=int(drift),
                confidence=1.0,
                evidence=[EvidenceRow(
                    table="invoices",
                    primary_key="invoice_id",
                    primary_key_value=inv_id,
                    columns={"subscription_id": sub_id, "billed": billed, "expected": expected}
                )],
                sql=sql.strip(),
                recovery_action_type="PRICE_DRIFT_CORRECTION",
                source="detector"
            ))
        return findings
