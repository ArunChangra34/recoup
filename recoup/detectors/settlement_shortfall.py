from recoup.schemas import Finding, EvidenceRow
from recoup.db import DBManager

class SettlementShortfallDetector:
    leak_type = "SETTLEMENT_SHORTFALL"
    title = "Settlement Amount Mismatch/Shortfall"

    def detect(self, db: DBManager):
        # Gross items amount must match net settled + fees + tax
        sql = """
        SELECT 
            s.settlement_id,
            CAST(s.amount_paise AS BIGINT) AS settled_net,
            CAST(s.fees_paise AS BIGINT) AS fees_paise,
            CAST(s.tax_paise AS BIGINT) AS tax_paise,
            SUM(CAST(si.amount_paise AS BIGINT)) AS items_total_gross,
            (SUM(CAST(si.amount_paise AS BIGINT)) - (CAST(s.amount_paise AS BIGINT) + CAST(s.fees_paise AS BIGINT) + CAST(s.tax_paise AS BIGINT))) AS shortfall_paise
        FROM settlements s
        JOIN settlement_items si ON s.settlement_id = si.settlement_id
        GROUP BY s.settlement_id, s.amount_paise, s.fees_paise, s.tax_paise
        HAVING ABS(SUM(CAST(si.amount_paise AS BIGINT)) - (CAST(s.amount_paise AS BIGINT) + CAST(s.fees_paise AS BIGINT) + CAST(s.tax_paise AS BIGINT))) > 1
        """
        cols, rows = db.execute_read_only(sql)
        findings = []
        for row in rows:
            set_id, net, fees, tax, items_tot, diff = row[0], row[1], row[2], row[3], row[4], row[5]
            findings.append(Finding(
                finding_id=f"f_set_short_{set_id}",
                leak_type=self.leak_type,
                title=self.title,
                explanation=f"Settlement {set_id} items sum to ₹{items_tot/100:.2f} but net+fees+tax equals ₹{(net+fees+tax)/100:.2f} (diff: ₹{diff/100:.2f}).",
                amount_paise=int(abs(diff)),
                confidence=0.9,
                evidence=[EvidenceRow(
                    table="settlements",
                    primary_key="settlement_id",
                    primary_key_value=set_id,
                    columns={"settled_amount": net, "fees": fees, "tax": tax}
                )],
                sql=sql.strip(),
                recovery_action_type="SETTLEMENT_RECONCILIATION",
                source="detector"
            ))
        return findings
