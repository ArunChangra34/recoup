"""
Comprehensive unit tests for hardened DuckDB SQL guards.
"""
import pytest
import duckdb
from recoup.db import DBManager, GuardedSQLError

def test_valid_select_passes():
    db = DBManager()
    cols, rows = db.execute_read_only("SELECT 42 AS answer, 'hello' AS greeting")
    assert cols == ["answer", "greeting"]
    assert rows == [(42, "hello")]

def test_with_statement_passes():
    db = DBManager()
    cols, rows = db.execute_read_only("WITH cte AS (SELECT 100 AS val) SELECT val * 2 AS doubled FROM cte")
    assert cols == ["doubled"]
    assert rows == [(200,)]

def test_two_statements_rejected():
    db = DBManager()
    with pytest.raises(GuardedSQLError, match="Exactly one statement is required"):
        db.execute_read_only("SELECT 1; SELECT 2")

def test_dml_ddl_statements_rejected():
    db = DBManager()
    forbidden_statements = [
        "INSERT INTO payments VALUES ('1')",
        "UPDATE payments SET status = 'failed'",
        "DELETE FROM payments WHERE 1=1",
        "DROP TABLE payments",
        "CREATE TABLE hack (id INT)",
        "COPY payments TO '/tmp/out.csv'",
        "ATTACH ':memory:' AS extra",
        "PRAGMA show_tables"
    ]
    for sql in forbidden_statements:
        with pytest.raises(GuardedSQLError):
            db.execute_read_only(sql)

def test_semicolon_inside_string_literal_allowed():
    db = DBManager()
    cols, rows = db.execute_read_only("SELECT 'call; drop; update' AS text_col")
    assert cols == ["text_col"]
    assert rows == [("call; drop; update",)]

def test_read_csv_rejected():
    db = DBManager()
    with pytest.raises(GuardedSQLError, match="Forbidden table function"):
        db.execute_read_only("SELECT * FROM read_csv('/etc/passwd')")

def test_cross_join_times_out():
    db = DBManager()
    with pytest.raises(GuardedSQLError, match="timed out"):
        db.execute_read_only(
            "SELECT count(*) FROM generate_series(1, 10000000) t1, generate_series(1, 10000000) t2",
            timeout_sec=0.2
        )

def test_row_cap_enforced():
    db = DBManager()
    cols, rows = db.execute_read_only("SELECT unnest(range(100)) AS num", max_rows=15)
    assert len(rows) == 15

def test_set_rejected_after_lock():
    db = DBManager()
    db.finalize()
    with pytest.raises(Exception):
        db.conn.execute("SET threads=2;")
    with pytest.raises(GuardedSQLError):
        db.execute_read_only("SET threads=2;")
