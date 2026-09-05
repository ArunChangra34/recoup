from recoup.schemas import Finding, EvidenceRow
from recoup.db import DBManager

class DoublePaymentSameOrderDetector:
    leak_type = "DOUBLE_PAYMENT_SAME_ORDER"
    title = "Double Captured Payment For Single Order"

    def detect(self, db: DBManager):
        sql = """
        SELECT 
            p1.order_id,
            p1.payment_id AS p1_id,
            p2.payment_id AS p2_id,
            p1.amount_paise
        FROM payments p1
        JOIN payments p2 ON p1.order_id = p2.order_id AND p1.payment_id < p2.payment_id
        LEFT JOIN refunds r ON p1.payment_id = r.payment_id OR p2.payment_id = r.payment_id
        WHERE p1.status = 'captured' AND p2.status = 'captured'
          AND r.refund_id IS NULL
        """
        cols, rows = db.execute_read_only(sql)
        findings = []
        for row in rows:
            ord_id, p1_id, p2_id, amt = row[0], row[1], row[2], row[3]
            findings.append(Finding(
                finding_id=f"f_dbl_pay_{p2_id}",
                leak_type=self.leak_type,
                title=self.title,
                explanation=f"Order {ord_id} received double captured payments ({p1_id} and {p2_id}) of ₹{amt/100:.2f} without refund.",
                amount_paise=int(amt),
                confidence=0.95,
                evidence=[EvidenceRow(table="payments", primary_key="payment_id", primary_key_value=p2_id, columns={"order_id": ord_id, "amount_paise": amt})],
                sql=sql.strip(),
                recovery_action_type="REVERSAL_CLAIM",
                source="detector"
            ))
        return findings
