"""
Tests for DuckDB SQL Guards.
"""
import pytest
from recoup.db import DBManager, GuardedSQLError
from recoup.ingest import load_dataset_into_db

def test_guarded_sql_rejects_dml_ddl():
    db = DBManager()
    with pytest.raises(GuardedSQLError):
        db.execute_read_only("DROP TABLE payments")
    with pytest.raises(GuardedSQLError):
        db.execute_read_only("INSERT INTO payments VALUES ('1')")
    with pytest.raises(GuardedSQLError):
        db.execute_read_only("SELECT * FROM payments; DELETE FROM payments;")

def test_guarded_sql_allows_select():
    db = DBManager()
    db.conn.execute("CREATE TABLE test_table (id INT)")
    db.conn.execute("INSERT INTO test_table VALUES (1)")
    cols, rows = db.execute_read_only("SELECT * FROM test_table")
    assert cols == ["id"]
    assert rows == [(1,)]
