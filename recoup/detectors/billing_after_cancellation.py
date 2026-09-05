from recoup.schemas import Finding, EvidenceRow
from recoup.db import DBManager

class BillingAfterCancellationDetector:
    leak_type = "BILLING_AFTER_CANCELLATION"
    title = "Invoice Billed/Paid After Subscription Ended"

    def detect(self, db: DBManager):
        sql = """
        SELECT 
            i.invoice_id,
            s.subscription_id,
            CAST(s.ended_at AS VARCHAR) AS ended_at,
            CAST(i.issued_at AS VARCHAR) AS issued_at,
            CAST(i.amount_paise AS BIGINT)
        FROM invoices i
        JOIN subscriptions s ON i.subscription_id = s.subscription_id
        WHERE s.status IN ('cancelled', 'completed') 
          AND NULLIF(CAST(s.ended_at AS VARCHAR), '') IS NOT NULL
          AND CAST(i.issued_at AS VARCHAR) > CAST(s.ended_at AS VARCHAR)
          AND i.status = 'paid'
        """
        cols, rows = db.execute_read_only(sql)
        findings = []
        for row in rows:
            inv_id, sub_id, ended, issued, amt = row[0], row[1], row[2], row[3], row[4]
            findings.append(Finding(
                finding_id=f"f_post_cancel_{inv_id}",
                leak_type=self.leak_type,
                title=self.title,
                explanation=f"Invoice {inv_id} for ₹{amt/100:.2f} was issued at {issued} after subscription {sub_id} ended at {ended}.",
                amount_paise=int(amt),
                confidence=1.0,
                evidence=[EvidenceRow(table="invoices", primary_key="invoice_id", primary_key_value=inv_id, columns={"subscription_id": sub_id, "amount_paise": amt, "ended_at": ended})],
                sql=sql.strip(),
                recovery_action_type="REVERSAL_CLAIM",
                source="detector"
            ))
        return findings
