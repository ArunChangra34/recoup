from recoup.schemas import Finding, EvidenceRow
from recoup.db import DBManager

class RefundExceedsPaymentDetector:
    leak_type = "REFUND_EXCEEDS_PAYMENT"
    title = "Refund Exceeds Original Payment Amount"

    def detect(self, db: DBManager):
        sql = """
        SELECT 
            p.payment_id,
            CAST(p.amount_paise AS BIGINT) AS original_amount,
            SUM(CAST(r.amount_paise AS BIGINT)) AS total_refunded_paise,
            (SUM(CAST(r.amount_paise AS BIGINT)) - CAST(p.amount_paise AS BIGINT)) AS excess_paise
        FROM payments p
        JOIN refunds r ON p.payment_id = r.payment_id
        GROUP BY p.payment_id, p.amount_paise
        HAVING SUM(CAST(r.amount_paise AS BIGINT)) > CAST(p.amount_paise AS BIGINT)
        """
        cols, rows = db.execute_read_only(sql)
        findings = []
        for row in rows:
            pay_id, orig_amt, ref_amt, excess = row[0], row[1], row[2], row[3]
            findings.append(Finding(
                finding_id=f"f_ref_exc_{pay_id}",
                leak_type=self.leak_type,
                title=self.title,
                explanation=f"Payment {pay_id} of ₹{orig_amt/100:.2f} was refunded a total of ₹{ref_amt/100:.2f}, exceeding payment by ₹{excess/100:.2f}.",
                amount_paise=int(excess),
                confidence=1.0,
                evidence=[EvidenceRow(table="payments", primary_key="payment_id", primary_key_value=pay_id, columns={"amount_paise": orig_amt, "refunded_paise": ref_amt})],
                sql=sql.strip(),
                recovery_action_type="REVERSAL_CLAIM",
                source="detector"
            ))
        return findings
