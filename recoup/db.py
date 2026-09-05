"""
DuckDB connection & guarded SQL execution engine.
"""
import duckdb
from typing import List, Dict, Any, Tuple
import re

class GuardedSQLError(Exception):
    pass

class DBManager:
    def __init__(self, db_path: str = ":memory:"):
        self.conn = duckdb.connect(db_path)

    def execute_read_only(self, sql_query: str, max_rows: int = 1000, timeout_sec: int = 5) -> Tuple[List[str], List[Tuple]]:
        """
        Executes a read-only query under strict safety guards:
        1. Query must start with SELECT or WITH
        2. DDL/DML keywords strictly blocked
        3. Only single statement allowed
        4. Max rows cap applied
        """
        cleaned_sql = sql_query.strip().rstrip(";")
        
        # Check single statement
        if ";" in cleaned_sql:
            raise GuardedSQLError("Multiple statements are strictly forbidden.")

        # Check read-only starts
        upper_sql = cleaned_sql.upper()
        if not (upper_sql.startswith("SELECT") or upper_sql.startswith("WITH")):
            raise GuardedSQLError("Only read-only SELECT or WITH queries are allowed.")

        # Forbidden modification keywords
        forbidden = [
            r"\bINSERT\b", r"\bUPDATE\b", r"\bDELETE\b", r"\bDROP\b", r"\bALTER\b",
            r"\bCREATE\b", r"\bTRUNCATE\b", r"\bCOPY\b", r"\bATTACH\b", r"\bDETACH\b",
            r"\bEXECUTE\b", r"\bPRAGMA\b", r"\bCALL\b", r"\bEXPORT\b", r"\bIMPORT\b"
        ]
        for pattern in forbidden:
            if re.search(pattern, upper_sql):
                raise GuardedSQLError(f"Forbidden keyword pattern found in query: {pattern}")

        # Limit cap enforcement
        if "LIMIT" not in upper_sql:
            cleaned_sql += f" LIMIT {max_rows}"

        try:
            res = self.conn.execute(cleaned_sql)
            columns = [desc[0] for desc in res.description]
            rows = res.fetchall()
            return columns, rows
        except Exception as e:
            raise GuardedSQLError(f"DuckDB execution error: {str(e)}")

    def close(self):
        self.conn.close()
