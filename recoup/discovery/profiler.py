"""
Database statistical profiler for LLM prompt context.
Analyzes tables, row counts, schema types, null rates, and numeric ranges.
"""
from typing import List, Dict, Any
from recoup.db import DBManager

TABLES = [
    "payments", "orders", "refunds", "settlements", "settlement_items",
    "subscriptions", "plans", "invoices", "disputes"
]

def profile_database(db: DBManager, covered_leak_types: List[str]) -> str:
    profiles = []
    
    profiles.append("### DATABASE STATISTICAL PROFILE")
    for table in TABLES:
        try:
            cnt_cols, cnt_rows = db.execute_read_only(f"SELECT COUNT(*) FROM {table}")
            row_count = cnt_rows[0][0] if cnt_rows else 0
            
            schema_cols, schema_rows = db.execute_read_only(f"PRAGMA table_info('{table}')")
            col_names = [r[1] for r in schema_rows]
            columns_str = ", ".join([f"{r[1]} ({r[2]})" for r in schema_rows])
            
            # Null rates & ranges for key numeric columns if rows exist
            extra_stats = []
            if row_count > 0:
                for col in ["amount_paise", "fee_paise", "tax_paise"]:
                    if col in col_names:
                        try:
                            _, stats_rows = db.execute_read_only(
                                f"SELECT MIN({col}), MAX({col}), AVG({col}), "
                                f"ROUND(COUNT(CASE WHEN {col} IS NULL THEN 1 END) * 100.0 / COUNT(*), 1) "
                                f"FROM {table}"
                            )
                            if stats_rows and stats_rows[0][0] is not None:
                                mn, mx, avg, null_pct = stats_rows[0]
                                extra_stats.append(f"{col}: min={mn}, max={mx}, avg={int(avg)}, null_rate={null_pct}%")
                        except Exception:
                            pass
                            
            extra_line = f"\n  Numeric distributions: {'; '.join(extra_stats)}" if extra_stats else ""
            profiles.append(f"Table `{table}` ({row_count} rows):\n  Columns: {columns_str}{extra_line}")
        except Exception:
            continue

    profiles.append("\n### ALREADY COVERED LEAK TYPES (DO NOT PROPOSE DUPLICATES):")
    for lt in sorted(covered_leak_types):
        profiles.append(f"- {lt}")

    return "\n\n".join(profiles)
