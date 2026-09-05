from recoup.schemas import Finding, EvidenceRow
from recoup.db import DBManager

class DuplicateRefundDetector:
    leak_type = "DUPLICATE_REFUND"
    title = "Duplicate Refund Processed"

    def detect(self, db: DBManager):
        sql = """
        SELECT 
            r1.payment_id,
            r1.refund_id AS r1_id,
            r2.refund_id AS r2_id,
            r1.amount_paise
        FROM refunds r1
        JOIN refunds r2 ON r1.payment_id = r2.payment_id 
            AND r1.amount_paise = r2.amount_paise 
            AND r1.refund_id < r2.refund_id
        """
        cols, rows = db.execute_read_only(sql)
        findings = []
        for row in rows:
            pay_id, r1_id, r2_id, amt = row[0], row[1], row[2], row[3]
            findings.append(Finding(
                finding_id=f"f_dup_ref_{r2_id}",
                leak_type=self.leak_type,
                title=self.title,
                explanation=f"Duplicate refund of ₹{amt/100:.2f} processed on payment {pay_id} ({r1_id} and {r2_id}).",
                amount_paise=int(amt),
                confidence=1.0,
                evidence=[EvidenceRow(table="refunds", primary_key="refund_id", primary_key_value=r2_id, columns={"payment_id": pay_id, "amount_paise": amt})],
                sql=sql.strip(),
                recovery_action_type="REVERSAL_CLAIM",
                source="detector"
            ))
        return findings
