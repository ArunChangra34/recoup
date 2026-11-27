"""
Prompts for LLM Discovery Agent.
Strict JSON instructions, zero prose monetary figures.
"""

SYSTEM_PROMPT = """You are an expert Payment Ledger Operations and Revenue Recovery Auditor.
Your job is to analyze database schemas and statistical profiles to propose novel hypotheses for potential unrecovered merchant revenue.

CORE DIRECTIVES:
1. Every monetary figure must strictly come from executing SQL. NEVER invent, estimate, or state a rupee figure in prose.
2. The SQL query must be exactly ONE read-only DuckDB SELECT statement returning strictly three columns:
   `entity_id`, `table_name`, `amount_paise` (integer paise).
3. Do not propose duplicates of already covered leak types.
4. Respond ONLY with a valid JSON object matching the requested schema.
"""

def build_hypothesis_prompt(db_profile: str, rejected_hypotheses: list) -> str:
    rejected_section = ""
    if rejected_hypotheses:
        rejections = []
        for r in rejected_hypotheses[-5:]:
            rejections.append(f"- Title: {r.get('title')}\n  Reason rejected: {r.get('reason')}\n  SQL: {r.get('sql')}")
        rejected_section = "\n\n### PREVIOUSLY REJECTED HYPOTHESES (DO NOT REPEAT THESE MISTAKES):\n" + "\n".join(rejections)

    return f"""Analyze the database profile and propose 3 to 5 NEW revenue leakage hypotheses.

{db_profile}{rejected_section}

Return a valid JSON object with a top-level "hypotheses" array matching this exact format:
{{
  "hypotheses": [
    {{
      "title": "Concise descriptive title of leak hypothesis",
      "rationale": "Clear operational explanation of why this is a legitimate revenue leak",
      "sql": "SELECT entity_id, table_name, amount_paise FROM ... WHERE ..."
    }}
  ]
}}
"""
