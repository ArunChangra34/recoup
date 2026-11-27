"""
Updates the benchmark metrics section in README.md from eval/results.json.
Replaces content between <!-- METRICS:START --> and <!-- METRICS:END -->.
"""
import json
from pathlib import Path

def update_readme_metrics(
    results_path: str = "eval/results.json",
    readme_path: str = "README.md"
):
    results_file = Path(results_path)
    readme_file = Path(readme_path)
    
    if not results_file.exists():
        print(f"Error: {results_path} does not exist.")
        return
        
    with open(results_file, "r") as f:
        res = json.load(f)
        
    with open(readme_file, "r") as f:
        readme_content = f.read()

    summary = res.get("summary", {})
    precision = summary.get("precision", {}).get("mean", res.get("precision", 0.0)) * 100
    p_min = summary.get("precision", {}).get("min", precision / 100) * 100
    p_max = summary.get("precision", {}).get("max", precision / 100) * 100

    recall = summary.get("recall", {}).get("mean", res.get("recall", 0.0)) * 100
    r_min = summary.get("recall", {}).get("min", recall / 100) * 100
    r_max = summary.get("recall", {}).get("max", recall / 100) * 100

    rupee_recall = summary.get("rupee_recall", {}).get("mean", res.get("rupee_recall", 0.0)) * 100
    amount_acc = summary.get("amount_accuracy", {}).get("mean", res.get("amount_accuracy", 0.0)) * 100
    clean_fp = summary.get("clean_fp_per_100k", {}).get("mean", res.get("false_positives_per_100k_rows", 0.0))

    noisy = res.get("noisy_run", {})
    noisy_p = noisy.get("precision", 0.0) * 100
    noisy_r = noisy.get("recall", 0.0) * 100
    noisy_rr = noisy.get("rupee_recall", 0.0) * 100

    planted_inr = res.get("total_planted_amount_inr", 0.0)
    detected_inr = res.get("total_detected_amount_inr", 0.0)

    table_lines = [
        "<!-- METRICS:START -->",
        "| Metric | Mean (Seeds 42, 43, 44) | Range / Detail |",
        "| :--- | :--- | :--- |",
        f"| **Precision** | **{precision:.2f}%** | {p_min:.2f}% – {p_max:.2f}% |",
        f"| **Recall** | **{recall:.2f}%** | {r_min:.2f}% – {r_max:.2f}% |",
        f"| **Rupee Recall** | **{rupee_recall:.2f}%** | Recovered planted leak value |",
        f"| **Amount Accuracy** | **{amount_acc:.2f}%** | Exact matched paise accuracy |",
        f"| **Planted Recoverable Revenue** | **₹{planted_inr:,.2f}** | Primary benchmark seed |",
        f"| **Detected Recoverable Revenue** | **₹{detected_inr:,.2f}** | True positive matched value |",
        f"| **False Positives / 100k Rows** | **{clean_fp:.2f}** | Clean dataset rate |",
        "",
        "### Real Noise Degradation Benchmark (30% Row Perturbation)",
        f"- Degraded Precision: **{noisy_p:.2f}%**",
        f"- Degraded Recall: **{noisy_r:.2f}%**",
        f"- Degraded Rupee Recall: **{noisy_rr:.2f}%**",
        "<!-- METRICS:END -->"
    ]
    replacement = "\n".join(table_lines)

    start_marker = "<!-- METRICS:START -->"
    end_marker = "<!-- METRICS:END -->"

    if start_marker in readme_content and end_marker in readme_content:
        pre = readme_content.split(start_marker)[0]
        post = readme_content.split(end_marker)[1]
        new_content = pre + replacement + post
    else:
        # Replace the Benchmark Evaluation Results section
        header = "## Benchmark Evaluation Results"
        if header in readme_content:
            parts = readme_content.split(header)
            # Find next section starting with "---"
            after_header = parts[1]
            if "---" in after_header:
                subparts = after_header.split("---", 1)
                new_content = parts[0] + header + "\n\n" + replacement + "\n\n---" + subparts[1]
            else:
                new_content = parts[0] + header + "\n\n" + replacement
        else:
            new_content = readme_content + "\n\n" + replacement

    with open(readme_file, "w") as f:
        f.write(new_content)
        
    print(f"README.md successfully updated with latest metrics from {results_path}!")

if __name__ == "__main__":
    update_readme_metrics()
