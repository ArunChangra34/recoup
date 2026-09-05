from recoup.schemas import Finding, EvidenceRow
from recoup.db import DBManager

class DisputeLostByDefaultDetector:
    leak_type = "DISPUTE_LOST_BY_DEFAULT"
    title = "Dispute Deadline Passed Without Response"

    def detect(self, db: DBManager):
        sql = """
        SELECT 
            d.dispute_id,
            d.payment_id,
            d.amount_paise,
            d.respond_by
        FROM disputes d
        WHERE d.status = 'under_review'
          AND d.respond_by < '2026-09-01T00:00:00'
        """
        cols, rows = db.execute_read_only(sql)
        findings = []
        for row in rows:
            disp_id, pay_id, amt, deadline = row[0], row[1], row[2], row[3]
            findings.append(Finding(
                finding_id=f"f_disp_lost_{disp_id}",
                leak_type=self.leak_type,
                title=self.title,
                explanation=f"Dispute {disp_id} for payment {pay_id} (₹{amt/100:.2f}) missed response deadline {deadline}.",
                amount_paise=int(amt),
                confidence=1.0,
                evidence=[EvidenceRow(table="disputes", primary_key="dispute_id", primary_key_value=disp_id, columns={"payment_id": pay_id, "amount_paise": amt, "respond_by": deadline})],
                sql=sql.strip(),
                recovery_action_type="DISPUTE_DEADLINE_ALERT",
                source="detector"
            ))
        return findings
