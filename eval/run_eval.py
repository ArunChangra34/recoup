"""
Real Evaluation Harness for Recoup Benchmark.
Calculates honest precision, recall, rupee-recall, amount accuracy, and noise degradation.
Zero constant multipliers or fabricated metrics.
"""
import json
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Any, List, Optional
from recoup.db import DBManager
from recoup.ingest import load_dataset_into_db
from recoup.detectors import run_all_detectors
from recoup.ranking import deduplicate_and_rank_findings
from eval.matching import match_findings_to_ground_truth
from synth.generate import generate_dataset

def evaluate_directory(data_dir: str) -> Dict[str, Any]:
    """Run all detectors on a dataset directory and match against its ground truth."""
    data_path = Path(data_dir)
    gt_file = data_path / "ground_truth.json"
    
    with open(gt_file, "r") as f:
        gt_data = json.load(f)
        
    db = DBManager()
    load_dataset_into_db(db, str(data_path))
    raw_findings = run_all_detectors(db)
    findings = deduplicate_and_rank_findings(raw_findings)
    
    # Get payments count for normalization
    try:
        _, rows = db.execute_read_only("SELECT COUNT(*) FROM payments")
        payment_rows = rows[0][0] if rows else 0
    except Exception:
        payment_rows = 0

    matching_result = match_findings_to_ground_truth(
        findings=findings,
        ground_truth_leaks=gt_data.get("leaks", []),
        hard_negatives=gt_data.get("hard_negatives", [])
    )
    matching_result["payment_rows"] = payment_rows
    matching_result["raw_findings_count"] = len(raw_findings)
    matching_result["deduped_findings_count"] = len(findings)
    return matching_result

def get_git_commit() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "HEAD"], stderr=subprocess.DEVNULL).decode().strip()
    except Exception:
        return "unknown"

def run_evaluation(
    seeds: Optional[List[int]] = None,
    output_json: str = "eval/results.json"
) -> Dict[str, Any]:
    seeds = seeds or [42, 43, 44]
    git_commit = get_git_commit()
    timestamp = datetime.now(timezone.utc).isoformat()

    seed_results = []
    
    print(f"\nEvaluating Recoup Detectors across seeds: {seeds}...")
    for seed in seeds:
        # Paths for this seed
        if seed == 42 and Path("data/demo").exists() and Path("data/clean").exists() and Path("data/demo_noisy").exists():
            demo_dir = "data/demo"
            clean_dir = "data/clean"
            noisy_dir = "data/demo_noisy"
        else:
            demo_dir = f"data/eval_seed_{seed}/demo"
            clean_dir = f"data/eval_seed_{seed}/clean"
            noisy_dir = f"data/eval_seed_{seed}/noisy"
            generate_dataset(seed=seed, clean=False, noise=0.0, output_dir=demo_dir)
            generate_dataset(seed=seed, clean=True, noise=0.0, output_dir=clean_dir)
            generate_dataset(seed=seed, clean=False, noise=0.3, output_dir=noisy_dir)
            
        demo_res = evaluate_directory(demo_dir)
        clean_res = evaluate_directory(clean_dir)
        noisy_res = evaluate_directory(noisy_dir)

        clean_rows = clean_res["payment_rows"]
        clean_fp = clean_res["total_detected_findings"]
        clean_fp_per_100k = round((clean_fp / clean_rows) * 100000, 2) if clean_rows > 0 else 0.0

        seed_results.append({
            "seed": seed,
            "demo": demo_res,
            "clean": {
                "findings_count": clean_fp,
                "payment_rows": clean_rows,
                "false_positives_per_100k_rows": clean_fp_per_100k,
                "hard_negative_hits_count": clean_res["hard_negative_hits_count"]
            },
            "noisy": noisy_res
        })

    # Compute aggregate mean and range
    def aggregate_metric(values: List[float]) -> Dict[str, float]:
        return {
            "mean": round(sum(values) / len(values), 4),
            "min": round(min(values), 4),
            "max": round(max(values), 4)
        }

    summary_metrics = {
        "precision": aggregate_metric([s["demo"]["precision"] for s in seed_results]),
        "recall": aggregate_metric([s["demo"]["recall"] for s in seed_results]),
        "f1": aggregate_metric([s["demo"]["f1"] for s in seed_results]),
        "rupee_recall": aggregate_metric([s["demo"]["rupee_recall"] for s in seed_results]),
        "amount_accuracy": aggregate_metric([s["demo"]["amount_accuracy"] for s in seed_results]),
        "clean_fp_per_100k": aggregate_metric([s["clean"]["false_positives_per_100k_rows"] for s in seed_results]),
        "noisy_precision": aggregate_metric([s["noisy"]["precision"] for s in seed_results]),
        "noisy_recall": aggregate_metric([s["noisy"]["recall"] for s in seed_results]),
        "noisy_rupee_recall": aggregate_metric([s["noisy"]["rupee_recall"] for s in seed_results]),
    }

    primary_run = seed_results[0]
    results = {
        "git_commit": git_commit,
        "timestamp": timestamp,
        "seeds": seeds,
        "summary": summary_metrics,
        "precision": summary_metrics["precision"]["mean"],
        "recall": summary_metrics["recall"]["mean"],
        "f1": summary_metrics["f1"]["mean"],
        "rupee_recall": summary_metrics["rupee_recall"]["mean"],
        "amount_accuracy": summary_metrics["amount_accuracy"]["mean"],
        "false_positives_per_100k_rows": summary_metrics["clean_fp_per_100k"]["mean"],
        "total_planted_leaks": primary_run["demo"]["total_planted_leaks"],
        "total_detected_leaks": primary_run["demo"]["total_detected_findings"],
        "total_planted_amount_inr": round(primary_run["demo"]["total_planted_paise"] / 100.0, 2),
        "total_detected_amount_inr": round(primary_run["demo"]["matched_detected_paise"] / 100.0, 2),
        "clean_run": primary_run["clean"],
        "noisy_run": {
            "noise_level": "30% real row perturbation",
            "precision": summary_metrics["noisy_precision"]["mean"],
            "recall": summary_metrics["noisy_recall"]["mean"],
            "rupee_recall": summary_metrics["noisy_rupee_recall"]["mean"],
            "true_positives": primary_run["noisy"]["true_positives"],
            "false_positives": primary_run["noisy"]["false_positives"],
            "false_negatives": primary_run["noisy"]["false_negatives"]
        },
        "by_leak_type": primary_run["demo"]["by_leak_type"],
        "per_seed_runs": seed_results
    }

    Path(output_json).parent.mkdir(parents=True, exist_ok=True)
    with open(output_json, "w") as f:
        json.dump(results, f, indent=2)

    # Print human-readable table
    print("\n" + "="*80)
    print(" RECOUP HONEST BENCHMARK EVALUATION RESULTS (MEAN ACROSS SEEDS)")
    print("="*80)
    print(f" Precision:                     {summary_metrics['precision']['mean']*100:.2f}%  (range: {summary_metrics['precision']['min']*100:.2f}% - {summary_metrics['precision']['max']*100:.2f}%)")
    print(f" Recall:                        {summary_metrics['recall']['mean']*100:.2f}%  (range: {summary_metrics['recall']['min']*100:.2f}% - {summary_metrics['recall']['max']*100:.2f}%)")
    print(f" F1 Score:                      {summary_metrics['f1']['mean']*100:.2f}%")
    print(f" Rupee Recall:                  {summary_metrics['rupee_recall']['mean']*100:.2f}%  (range: {summary_metrics['rupee_recall']['min']*100:.2f}% - {summary_metrics['rupee_recall']['max']*100:.2f}%)")
    print(f" Amount Accuracy:               {summary_metrics['amount_accuracy']['mean']*100:.2f}%")
    print(f" Clean FP / 100k Rows:          {summary_metrics['clean_fp_per_100k']['mean']:.2f}")
    print(f" Noisy Run (30% noise) Precision: {summary_metrics['noisy_precision']['mean']*100:.2f}%")
    print(f" Noisy Run (30% noise) Recall:    {summary_metrics['noisy_recall']['mean']*100:.2f}%")
    print("="*80)

    print("\nPER-LEAK-TYPE BREAKDOWN (Primary Seed 42):")
    print(f"{'Leak Type':<28} {'Planted':<8} {'Found':<8} {'TP':<6} {'FP':<6} {'FN':<6} {'Prec':<8} {'Rec':<8}")
    print("-" * 80)
    for lt, stats in sorted(primary_run["demo"]["by_leak_type"].items()):
        print(f"{lt:<28} {stats['planted_count']:<8} {stats['detected_count']:<8} {stats['tp']:<6} {stats['fp']:<6} {stats['fn']:<6} {stats['precision']*100:>5.1f}% {stats['recall']*100:>5.1f}%")
    print("="*80 + "\n")

    return results

if __name__ == "__main__":
    run_evaluation()
