"""
Unit tests for all 12 detectors against demo dataset.
"""
import pytest
from recoup.db import DBManager
from recoup.ingest import load_dataset_into_db
from recoup.detectors import ALL_DETECTORS, run_all_detectors

@pytest.fixture
def demo_db():
    db = DBManager()
    load_dataset_into_db(db, "data/demo")
    return db

@pytest.fixture
def clean_db():
    db = DBManager()
    load_dataset_into_db(db, "data/clean")
    return db

def test_detectors_on_demo_data(demo_db):
    findings = run_all_detectors(demo_db)
    assert len(findings) > 0
    for f in findings:
        assert isinstance(f.amount_paise, int)
        assert f.amount_paise > 0
        assert f.sql.upper().startswith("SELECT") or f.sql.upper().startswith("WITH")

def test_detectors_on_clean_data(clean_db):
    findings = run_all_detectors(clean_db)
    # Clean dataset has zero planted leaks for structural leak types
    for f in findings:
        # verify no severe planted leaks fire
        assert f.leak_type != "REFUND_EXCEEDS_PAYMENT"
