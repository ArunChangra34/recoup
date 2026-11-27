from recoup.schemas import Finding, EvidenceRow
from recoup.db import DBManager

class CapturedNotSettledDetector:
    leak_type = "CAPTURED_NOT_SETTLED"
    title = "Captured Payment Not Settled"

    def detect(self, db: DBManager):
        # Exclude payments captured within the normal settlement window (T+2 days)
        sql = """
        WITH max_time AS (
            SELECT MAX(CAST(created_at AS TIMESTAMP)) AS latest_time FROM payments
        )
        SELECT 
            p.payment_id,
            CAST(p.amount_paise AS BIGINT) AS amount_paise,
            CAST(p.created_at AS VARCHAR) AS created_at
        FROM payments p
        CROSS JOIN max_time m
        LEFT JOIN settlement_items si ON p.payment_id = si.entity_id AND si.entity_type = 'payment'
        WHERE p.status = 'captured' 
          AND si.settlement_id IS NULL
          AND CAST(p.created_at AS TIMESTAMP) < m.latest_time - INTERVAL 7 DAY
        """
        cols, rows = db.execute_read_only(sql)
        findings = []
        for row in rows:
            pay_id, amt, created = row[0], row[1], row[2]
            findings.append(Finding(
                finding_id=f"f_cap_not_set_{pay_id}",
                leak_type=self.leak_type,
                title=self.title,
                explanation=f"Captured payment {pay_id} for ₹{amt/100:.2f} (created {created}) is past the settlement window with no settlement record.",
                amount_paise=int(amt),
                confidence=0.95,
                evidence=[EvidenceRow(
                    table="payments",
                    primary_key="payment_id",
                    primary_key_value=pay_id,
                    columns={"amount_paise": amt, "created_at": created}
                )],
                sql=sql.strip(),
                recovery_action_type="SETTLEMENT_RECONCILIATION",
                source="detector"
            ))
        return findings
