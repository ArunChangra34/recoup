"""
Tests for synthetic data generator:
- Determinism per seed
- Clean dataset has 0 leaks
- Noisy ground truth equals un-noisy ground truth in leak identities
- Hard negatives exist in both clean and demo datasets
"""
import hashlib
import json
import shutil
import tempfile
from pathlib import Path
import pytest
from synth.generate import generate_dataset

def file_hash(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(8192):
            h.update(chunk)
    return h.hexdigest()

def test_determinism_per_seed():
    """Generating twice with the same seed produces byte-identical files."""
    with tempfile.TemporaryDirectory() as tmp1, tempfile.TemporaryDirectory() as tmp2:
        generate_dataset(seed=42, output_dir=tmp1)
        generate_dataset(seed=42, output_dir=tmp2)
        
        p1 = Path(tmp1)
        p2 = Path(tmp2)
        
        files1 = sorted([f.name for f in p1.glob("*.csv")])
        files2 = sorted([f.name for f in p2.glob("*.csv")])
        assert files1 == files2
        assert len(files1) > 0
        
        for name in files1:
            assert file_hash(p1 / name) == file_hash(p2 / name), f"File {name} differs between identical seeds!"
            
        assert file_hash(p1 / "ground_truth.json") == file_hash(p2 / "ground_truth.json")

def test_clean_dataset_has_zero_leaks_and_hard_negatives():
    """Clean dataset has total_leaks == 0, empty leaks list, but non-empty hard_negatives."""
    with tempfile.TemporaryDirectory() as tmp:
        generate_dataset(seed=42, clean=True, output_dir=tmp)
        gt_file = Path(tmp) / "ground_truth.json"
        assert gt_file.exists()
        
        with open(gt_file, "r") as f:
            gt = json.load(f)
            
        assert gt["total_leaks"] == 0
        assert len(gt["leaks"]) == 0
        assert gt["total_hard_negatives"] > 0
        assert len(gt["hard_negatives"]) > 0

def test_noisy_ground_truth_matches_unnoisy_ground_truth():
    """Noise injection perturbs row contents but does not alter leak identities in ground truth."""
    with tempfile.TemporaryDirectory() as tmp_clean, tempfile.TemporaryDirectory() as tmp_noisy:
        generate_dataset(seed=42, noise=0.0, output_dir=tmp_clean)
        generate_dataset(seed=42, noise=0.3, output_dir=tmp_noisy)
        
        with open(Path(tmp_clean) / "ground_truth.json", "r") as f:
            gt_clean = json.load(f)
        with open(Path(tmp_noisy) / "ground_truth.json", "r") as f:
            gt_noisy = json.load(f)
            
        assert gt_clean["total_leaks"] == gt_noisy["total_leaks"]
        assert len(gt_clean["leaks"]) == len(gt_noisy["leaks"])
        
        # Compare leak identities, types, amounts, and primary keys
        for l_c, l_n in zip(gt_clean["leaks"], gt_noisy["leaks"]):
            assert l_c["leak_type"] == l_n["leak_type"]
            assert l_c["amount_paise"] == l_n["amount_paise"]
            assert l_c["entity_ids"] == l_n["entity_ids"]

def test_hard_negatives_exist_in_both():
    """Both demo and clean datasets contain hard negatives for key leak types."""
    with tempfile.TemporaryDirectory() as tmp_demo, tempfile.TemporaryDirectory() as tmp_clean:
        generate_dataset(seed=42, output_dir=tmp_demo)
        generate_dataset(seed=42, clean=True, output_dir=tmp_clean)
        
        with open(Path(tmp_demo) / "ground_truth.json", "r") as f:
            gt_demo = json.load(f)
        with open(Path(tmp_clean) / "ground_truth.json", "r") as f:
            gt_clean = json.load(f)
            
        demo_types = {hn["leak_type"] for hn in gt_demo["hard_negatives"]}
        clean_types = {hn["leak_type"] for hn in gt_clean["hard_negatives"]}
        
        assert "FULFILLED_UNPAID" in demo_types and "FULFILLED_UNPAID" in clean_types
        assert "PLAN_PRICE_DRIFT" in demo_types and "PLAN_PRICE_DRIFT" in clean_types
        assert "REFUND_EXCEEDS_PAYMENT" in demo_types and "REFUND_EXCEEDS_PAYMENT" in clean_types
        assert "DUPLICATE_REFUND" in demo_types and "DUPLICATE_REFUND" in clean_types
        assert "CAPTURED_NOT_SETTLED" in demo_types and "CAPTURED_NOT_SETTLED" in clean_types
        assert "FEE_OVERCHARGE" in demo_types and "FEE_OVERCHARGE" in clean_types
        assert "BILLING_AFTER_CANCELLATION" in demo_types and "BILLING_AFTER_CANCELLATION" in clean_types
