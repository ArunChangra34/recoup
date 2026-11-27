"""
DuckDB connection & hardened guarded SQL execution engine.
"""
import re
import threading
from typing import List, Tuple, Any, Optional
import duckdb

class GuardedSQLError(Exception):
    pass

class DBManager:
    # Defence-in-depth: dangerous table functions to reject
    DANGEROUS_FUNCTIONS = [
        r"\bread_csv\b", r"\bread_csv_auto\b",
        r"\bread_parquet\b", r"\bparquet_scan\b",
        r"\bread_json\b", r"\bread_json_auto\b",
        r"\bglob\b", r"\bscan_csv\b", r"\bscan_parquet\b"
    ]

    def __init__(self, db_path: str = ":memory:"):
        self.conn = duckdb.connect(db_path)
        self.is_finalized = False

    def finalize(self):
        """
        Lock down the DuckDB instance after data ingestion.
        Disables external file access and locks configuration options.
        """
        try:
            self.conn.execute("SET enable_external_access=false;")
            self.conn.execute("SET lock_configuration=true;")
            self.is_finalized = True
        except Exception as e:
            # If already locked, ignore
            pass

    def execute_read_only(
        self,
        sql_query: str,
        max_rows: int = 1000,
        timeout_sec: float = 5.0
    ) -> Tuple[List[str], List[Tuple]]:
        """
        Executes a read-only query under strict safety guards:
        1. Statement validation via DuckDB extract_statements (exactly one SELECT)
        2. Dangerous file/table functions blocked
        3. Real timeout via threading.Timer & cursor.interrupt()
        4. Fresh cursor per call for concurrency safety
        5. Real row cap via subquery wrapper
        """
        cleaned_sql = sql_query.strip().rstrip(";")
        if not cleaned_sql:
            raise GuardedSQLError("Empty SQL query.")

        # 1. Statement validation using DuckDB parser
        try:
            statements = self.conn.extract_statements(cleaned_sql)
        except Exception as e:
            raise GuardedSQLError(f"SQL parse error: {str(e)}")

        if len(statements) != 1:
            raise GuardedSQLError(f"Exactly one statement is required, got {len(statements)}.")

        stmt = statements[0]
        if str(stmt.type) != "StatementType.SELECT":
            raise GuardedSQLError(f"Only SELECT statements are permitted, got {stmt.type}.")

        # 2. Block dangerous table functions as defence-in-depth
        lower_sql = cleaned_sql.lower()
        for pattern in self.DANGEROUS_FUNCTIONS:
            if re.search(pattern, lower_sql):
                raise GuardedSQLError(f"Forbidden table function in query: {pattern}")

        # 3. Real row cap via subquery wrapper
        wrapped_sql = f"SELECT * FROM ({cleaned_sql}) LIMIT {max_rows}"

        # 4. Fresh cursor per call and interrupt timer
        cursor = self.conn.cursor()
        timer = threading.Timer(timeout_sec, lambda: cursor.interrupt())
        timer.start()

        try:
            res = cursor.execute(wrapped_sql)
            columns = [desc[0] for desc in res.description]
            rows = res.fetchall()
            return columns, rows
        except duckdb.InterruptException:
            raise GuardedSQLError(f"Query timed out after {timeout_sec} seconds.")
        except duckdb.PermissionException as e:
            raise GuardedSQLError(f"Permission denied: {str(e)}")
        except Exception as e:
            err_msg = str(e)
            if "interrupted" in err_msg.lower():
                raise GuardedSQLError(f"Query timed out after {timeout_sec} seconds.")
            raise GuardedSQLError(f"DuckDB execution error: {err_msg}")
        finally:
            timer.cancel()
            cursor.close()

    def close(self):
        self.conn.close()
