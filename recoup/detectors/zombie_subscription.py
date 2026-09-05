from recoup.schemas import Finding, EvidenceRow
from recoup.db import DBManager

class ZombieSubscriptionDetector:
    leak_type = "ZOMBIE_SUBSCRIPTION"
    title = "Zombie Subscription Active Without Paid Invoices"

    def detect(self, db: DBManager):
        sql = """
        SELECT 
            s.subscription_id,
            s.customer_id,
            (CAST(p.item_amount_paise AS BIGINT) * CAST(s.quantity AS BIGINT)) AS monthly_mrr
        FROM subscriptions s
        JOIN plans p ON s.plan_id = p.plan_id
        LEFT JOIN invoices i ON s.subscription_id = i.subscription_id AND i.status = 'paid'
        WHERE s.status IN ('active', 'halted')
        GROUP BY s.subscription_id, s.customer_id, p.item_amount_paise, s.quantity
        HAVING COUNT(i.invoice_id) = 0
        """
        cols, rows = db.execute_read_only(sql)
        findings = []
        for row in rows:
            sub_id, cust_id, mrr = row[0], row[1], row[2]
            findings.append(Finding(
                finding_id=f"f_zombie_{sub_id}",
                leak_type=self.leak_type,
                title=self.title,
                explanation=f"Subscription {sub_id} remains active/halted with ₹{mrr/100:.2f} MRR but has no successful paid invoices.",
                amount_paise=int(mrr),
                confidence=0.85,
                evidence=[EvidenceRow(table="subscriptions", primary_key="subscription_id", primary_key_value=sub_id, columns={"customer_id": cust_id, "monthly_mrr": mrr})],
                sql=sql.strip(),
                recovery_action_type="SUBSCRIPTION_AUDIT",
                source="detector"
            ))
        return findings
