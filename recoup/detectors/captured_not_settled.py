from recoup.schemas import Finding, EvidenceRow
from recoup.db import DBManager

class CapturedNotSettledDetector:
    leak_type = "CAPTURED_NOT_SETTLED"
    title = "Captured Payment Not Settled"

    def detect(self, db: DBManager):
        sql = """
        SELECT 
            p.payment_id,
            p.amount_paise,
            p.created_at
        FROM payments p
        LEFT JOIN settlement_items si ON p.payment_id = si.entity_id AND si.entity_type = 'payment'
        WHERE p.status = 'captured' AND si.settlement_id IS NULL
        """
        cols, rows = db.execute_read_only(sql)
        findings = []
        for row in rows:
            pay_id, amt, created = row[0], row[1], row[2]
            findings.append(Finding(
                finding_id=f"f_cap_not_set_{pay_id}",
                leak_type=self.leak_type,
                title=self.title,
                explanation=f"Captured payment {pay_id} for ₹{amt/100:.2f} has no corresponding settlement item.",
                amount_paise=int(amt),
                confidence=0.95,
                evidence=[EvidenceRow(table="payments", primary_key="payment_id", primary_key_value=pay_id, columns={"amount_paise": amt, "created_at": created})],
                sql=sql.strip(),
                recovery_action_type="SETTLEMENT_RECONCILIATION",
                source="detector"
            ))
        return findings
