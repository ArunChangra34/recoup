"""
Data Ingestion pipeline: loads CSV tables into DuckDB memory/database.
"""
from pathlib import Path
from recoup.db import DBManager

TABLES = [
    "payments", "orders", "refunds", "settlements", "settlement_items",
    "subscriptions", "plans", "invoices", "disputes"
]

def load_dataset_into_db(db_manager: DBManager, data_dir: str):
    data_path = Path(data_dir)
    for table in TABLES:
        csv_file = data_path / f"{table}.csv"
        if csv_file.exists() and csv_file.stat().st_size > 0:
            db_manager.conn.execute(f"CREATE TABLE IF NOT EXISTS {table} AS SELECT * FROM read_csv_auto('{csv_file}', sample_size=-1, all_varchar=false)")

        else:
            # Create empty table structure fallback if file empty
            pass
    db_manager.finalize()
