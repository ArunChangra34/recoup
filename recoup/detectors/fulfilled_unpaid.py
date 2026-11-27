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
            CAST(o.amount_paise AS BIGINT) AS order_amount,
            CAST(o.fulfilled_at AS VARCHAR) AS fulfilled_at,
            (CAST(o.amount_paise AS BIGINT) - COALESCE(SUM(CASE WHEN p.status IN ('captured', 'refunded') THEN CAST(p.amount_paise AS BIGINT) ELSE 0 END), 0)) AS shortfall_paise
        FROM orders o
        LEFT JOIN payments p ON o.order_id = p.order_id
        WHERE NULLIF(CAST(o.fulfilled_at AS VARCHAR), '') IS NOT NULL
        GROUP BY o.order_id, o.customer_id, o.amount_paise, o.fulfilled_at
        HAVING (CAST(o.amount_paise AS BIGINT) - COALESCE(SUM(CASE WHEN p.status IN ('captured', 'refunded') THEN CAST(p.amount_paise AS BIGINT) ELSE 0 END), 0)) > 0
        """
        cols, rows = db.execute_read_only(sql)
        findings = []
        for row in rows:
            ord_id, cust_id, amt, fulfilled, shortfall = row[0], row[1], row[2], row[3], row[4]
            findings.append(Finding(
                finding_id=f"f_ful_unpaid_{ord_id}",
                leak_type=self.leak_type,
                title=self.title,
                explanation=f"Order {ord_id} for ₹{amt/100:.2f} was fulfilled at {fulfilled} with uncaptured shortfall of ₹{shortfall/100:.2f}.",
                amount_paise=int(shortfall),
                confidence=1.0,
                evidence=[EvidenceRow(
                    table="orders",
                    primary_key="order_id",
                    primary_key_value=ord_id,
                    columns={"order_amount": amt, "customer_id": cust_id, "shortfall_paise": shortfall, "fulfilled_at": fulfilled}
                )],
                sql=sql.strip(),
                recovery_action_type="PAYMENT_LINK",
                source="detector"
            ))
        return findings
