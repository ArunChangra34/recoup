# Architecture & Implementation Notes

- **Money Format**: Strict integer paise across Python backend, Pydantic schemas, and DuckDB SQL queries. Converted to formatted INR strings at display layer only.
- **SQL Guards**: Read-only DuckDB executor enforcing single statement `SELECT`/`WITH` queries, regex blocking DDL/DML keywords, and enforcing row caps.
- **Import Boundary**: Strict separation between synthetic dataset generator (`synth/`) and leak detectors (`recoup/detectors/`).
- **Prompt Caching**: LLM hypotheses cached to `.cache/agent` by prompt hash for zero-latency demo reruns.
