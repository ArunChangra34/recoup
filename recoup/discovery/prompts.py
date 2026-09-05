"""
Prompts for Discovery Agent.
"""
PROMPTS = {
    "hypothesize": """
You are a Payment Operations & Revenue Recovery Auditor analyzing a merchant ledger.

Database Schema & Stats:
{db_profile}

Already covered leak types:
{covered_leaks}

Your goal: Propose 1 novel hypothesis for potential uncaptured revenue or gateway discrepancy that is NOT in the list above.

Respond in JSON with exact format:
{{
  "hypothesis_title": "Short title",
  "claim": "Explanation of leak",
  "leak_type": "CUSTOM_LEAK_TYPE",
  "sql": "A single read-only DuckDB SELECT query returning columns: entity_id, table_name, amount_paise"
}}
""",
    "confirm": """
Review the evidence returned by executing this query:
SQL: {sql}
Returned Rows: {rows}

Is this evidence indicative of a genuine financial leak or just normal data lag/model artifact?
Respond in JSON format:
{{
  "confirmed": true or false,
  "reason": "Clear explanation of why accepted or rejected"
}}
"""
}
