from recoup.schemas import Finding, EvidenceRow
from recoup.db import DBManager

class HaltedRecoverableDetector:
    leak_type = "HALTED_RECOVERABLE"
    title = "Halted Subscription Recoverable Via Active Instrument"

    def detect(self, db: DBManager):
        # A halted subscription with an unclosed invoice where a payment was successfully captured
        sql = """
        SELECT 
            s.subscription_id,
            s.customer_id,
            (CAST(p.item_amount_paise AS BIGINT) * CAST(s.quantity AS BIGINT)) AS recoverable_mrr
        FROM subscriptions s
        JOIN plans p ON s.plan_id = p.plan_id
        JOIN invoices i ON s.subscription_id = i.subscription_id AND i.status != 'paid'
        JOIN payments pay ON i.invoice_id = pay.order_id AND pay.status = 'captured'
        WHERE s.status = 'halted'
        GROUP BY s.subscription_id, s.customer_id, p.item_amount_paise, s.quantity
        """
        cols, rows = db.execute_read_only(sql)
        findings = []
        for row in rows:
            sub_id, cust_id, mrr = row[0], row[1], row[2]
            findings.append(Finding(
                finding_id=f"f_halted_rec_{sub_id}",
                leak_type=self.leak_type,
                title=self.title,
                explanation=f"Halted subscription {sub_id} for customer {cust_id} (MRR: ₹{mrr/100:.2f}) has captured payment on unclosed invoice.",
                amount_paise=int(mrr),
                confidence=0.9,
                evidence=[EvidenceRow(
                    table="subscriptions",
                    primary_key="subscription_id",
                    primary_key_value=sub_id,
                    columns={"customer_id": cust_id, "recoverable_mrr": mrr}
                )],
                sql=sql.strip(),
                recovery_action_type="MANDATE_REAUTHORISATION",
                source="detector"
            ))
        return findings
