from recoup.schemas import Finding, EvidenceRow
from recoup.db import DBManager

class FulfilledUnpaidDetector:
    leak_type = "FULFILLED_UNPAID"
    title = "Order Fulfilled Without Captured Payment"

    def detect(self, db: DBManager):
        sql = """
        SELECT 
            o.order_id,
            o.customer_id,
            CAST(o.amount_paise AS BIGINT),
            o.fulfilled_at,
            p.payment_id,
            p.status AS payment_status
        FROM orders o
        JOIN payments p ON o.order_id = p.order_id
        WHERE NULLIF(CAST(o.fulfilled_at AS VARCHAR), '') IS NOT NULL
          AND p.status != 'captured'
        """
        cols, rows = db.execute_read_only(sql)
        findings = []
        for row in rows:
            ord_id, cust_id, amt, fulfilled, pay_id, p_status = row[0], row[1], row[2], row[3], row[4], row[5]
            findings.append(Finding(
                finding_id=f"f_ful_unpaid_{ord_id}",
                leak_type=self.leak_type,
                title=self.title,
                explanation=f"Order {ord_id} for ₹{amt/100:.2f} was fulfilled at {fulfilled} despite payment {pay_id} having status '{p_status}'.",
                amount_paise=int(amt),
                confidence=1.0,
                evidence=[EvidenceRow(table="orders", primary_key="order_id", primary_key_value=ord_id, columns={"amount_paise": amt, "customer_id": cust_id, "payment_status": p_status})],
                sql=sql.strip(),
                recovery_action_type="PAYMENT_LINK",
                source="detector"
            ))
        return findings
