"""
Database statistical profiler for LLM prompt context.
"""
from recoup.db import DBManager

def profile_database(db: DBManager) -> str:
    tables = ["payments", "orders", "refunds", "settlements", "settlement_items", "subscriptions", "plans", "invoices", "disputes"]
    profiles = []
    
    for table in tables:
        try:
            cnt_cols, cnt_rows = db.execute_read_only(f"SELECT COUNT(*) FROM {table}")
            row_count = cnt_rows[0][0]
            
            schema_cols, schema_rows = db.execute_read_only(f"PRAGMA table_info('{table}')")
            columns_str = ", ".join([f"{r[1]} ({r[2]})" for r in schema_rows])
            
            profiles.append(f"Table `{table}` ({row_count} rows):\n  Columns: {columns_str}")
        except Exception:
            continue

    return "\n\n".join(profiles)
