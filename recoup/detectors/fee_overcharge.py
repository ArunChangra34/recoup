from recoup.schemas import Finding, EvidenceRow
from recoup.db import DBManager

class FeeOverchargeDetector:
    leak_type = "FEE_OVERCHARGE"
    title = "Gateway Fee Overcharge (MDR Violation)"

    def detect(self, db: DBManager):
        # contracted rates: UPI=0%, card=2% + GST(18%), netbanking=1500 paise flat + GST, intl=3% + GST
        sql = """
        SELECT 
            payment_id,
            method,
            international,
            amount_paise,
            fee_paise,
            CASE 
                WHEN method = 'upi' THEN 0
                WHEN method = 'card' AND international THEN CAST(amount_paise * 0.03 * 1.18 AS BIGINT)
                WHEN method = 'card' AND NOT international THEN CAST(amount_paise * 0.02 * 1.18 AS BIGINT)
                WHEN method = 'netbanking' THEN CAST(1500 * 1.18 AS BIGINT)
                ELSE CAST(amount_paise * 0.015 * 1.18 AS BIGINT)
            END AS expected_fee_paise
        FROM payments
        WHERE status = 'captured'
        """
        cols, rows = db.execute_read_only(sql)
        findings = []
        for row in rows:
            pay_id, method, intl, amt, fee, expected = row[0], row[1], row[2], row[3], row[4], row[5]
            if fee > expected + 10: # tolerance of 10 paise
                overcharge = fee - expected
                findings.append(Finding(
                    finding_id=f"f_fee_over_{pay_id}",
                    leak_type=self.leak_type,
                    title=self.title,
                    explanation=f"Payment {pay_id} ({method}) charged fee ₹{fee/100:.2f} exceeding contracted expected fee ₹{expected/100:.2f} by ₹{overcharge/100:.2f}.",
                    amount_paise=int(overcharge),
                    confidence=0.98,
                    evidence=[EvidenceRow(table="payments", primary_key="payment_id", primary_key_value=pay_id, columns={"method": method, "charged_fee": fee, "expected_fee": expected})],
                    sql=sql.strip(),
                    recovery_action_type="FEE_CLAIM",
                    source="detector"
                ))
        return findings
