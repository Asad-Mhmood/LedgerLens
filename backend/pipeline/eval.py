"""
Step 6 of the build order: evaluation harness.

Runs the real extraction pipeline against a hand-verified ground-truth set
(eval/images/ + eval/ground_truth/) and reports field-level accuracy --
honestly, per the spec's quality bar: "state the real number, e.g. '94% on
50 invoices, 8% routed to review'."

Ground truth in this repo was built by independently reading each invoice
image and transcribing the correct values (see eval/README.md) -- comparing
against the model's own output would be circular and meaningless.

Usage:
    python pipeline/eval.py
    python pipeline/eval.py --images-dir eval/images --ground-truth-dir eval/ground_truth
"""
import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from google import genai

from extract import extract_invoice
from validate import MATH_TOLERANCE_PKR, validate_invoice

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_IMAGES_DIR = ROOT / "eval" / "images"
DEFAULT_GT_DIR = ROOT / "eval" / "ground_truth"
DEFAULT_RESULTS_DIR = ROOT / "eval" / "results"

STRING_FIELDS = ("invoice_number", "invoice_date", "vendor_name")
NUMERIC_FIELDS = ("subtotal", "tax", "total")


def normalize_str(s) -> str:
    return " ".join(str(s or "").strip().lower().split())


def numbers_match(a, b, tolerance: float = MATH_TOLERANCE_PKR) -> bool:
    try:
        return abs(float(a) - float(b)) <= tolerance
    except (TypeError, ValueError):
        return False


def line_items_match(predicted: list, expected: list, tolerance: float = MATH_TOLERANCE_PKR) -> bool:
    """Line-item comparison is count + total-amount based, not per-line exact
    match -- exact description/ordering match is brittle and not what
    actually matters for bookkeeping use."""
    if len(predicted) != len(expected):
        return False
    try:
        predicted_sum = sum(float(li.get("amount") or 0) for li in predicted)
        expected_sum = sum(float(li.get("amount") or 0) for li in expected)
    except (TypeError, ValueError):
        return False
    return abs(predicted_sum - expected_sum) <= tolerance


def compare_fields(predicted: dict, expected: dict) -> dict:
    results = {}
    for field in STRING_FIELDS:
        results[field] = normalize_str(predicted.get(field)) == normalize_str(expected.get(field))
    for field in NUMERIC_FIELDS:
        results[field] = numbers_match(predicted.get(field), expected.get(field))
    results["line_items"] = line_items_match(predicted.get("line_items") or [], expected.get("line_items") or [])
    return results


def load_ground_truth(gt_dir: Path) -> dict:
    return {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted(gt_dir.glob("*.json"))}


def find_image(stem: str, images_dir: Path) -> Path | None:
    matches = list(images_dir.glob(f"{stem}.*"))
    return matches[0] if matches else None


def evaluate_one(client, stem: str, image_path: Path, expected: dict) -> dict:
    try:
        predicted = extract_invoice(client, image_path)
    except Exception as e:
        return {"name": stem, "status": "extraction_error", "error": str(e)}

    field_results = compare_fields(predicted, expected)
    all_correct = all(field_results.values())

    validated = validate_invoice(dict(predicted), seen_keys=set())

    return {
        "name": stem,
        "status": "needs_review" if validated["needs_review"] else "approved",
        "field_results": field_results,
        "all_correct": all_correct,
        "review_reasons": validated.get("review_reasons", []),
        "predicted": predicted,
        "expected": expected,
    }


def run_evaluation(images_dir: Path, gt_dir: Path) -> list:
    ground_truth = load_ground_truth(gt_dir)
    if not ground_truth:
        raise FileNotFoundError(f"No ground truth files found in {gt_dir}")

    load_dotenv(ROOT / ".env")
    client = genai.Client()

    results = []
    for stem, expected in ground_truth.items():
        image_path = find_image(stem, images_dir)
        if image_path is None:
            results.append({"name": stem, "status": "missing_image"})
            continue
        print(f"Evaluating {stem} ...", file=sys.stderr)
        results.append(evaluate_one(client, stem, image_path, expected))
    return results


def summarize(results: list) -> dict:
    scored = [r for r in results if "field_results" in r]
    n = len(scored)

    field_accuracy = {}
    all_field_names = STRING_FIELDS + NUMERIC_FIELDS + ("line_items",)
    for field in all_field_names:
        correct = sum(1 for r in scored if r["field_results"].get(field))
        field_accuracy[field] = correct / n if n else 0.0

    fully_correct = sum(1 for r in scored if r["all_correct"])
    needs_review = sum(1 for r in scored if r["status"] == "needs_review")
    wrong = [r for r in scored if not r["all_correct"]]
    flagged_and_wrong = sum(1 for r in wrong if r["status"] == "needs_review")

    recall = flagged_and_wrong / len(wrong) if wrong else None
    flagged = [r for r in scored if r["status"] == "needs_review"]
    precision = flagged_and_wrong / len(flagged) if flagged else None

    errors = [r for r in results if r["status"] in ("extraction_error", "missing_image")]

    return {
        "n_evaluated": n,
        "n_errors": len(errors),
        "field_accuracy": field_accuracy,
        "record_level_accuracy": fully_correct / n if n else 0.0,
        "needs_review_rate": needs_review / n if n else 0.0,
        "review_flagging_recall": recall,
        "review_flagging_precision": precision,
    }


def main():
    parser = argparse.ArgumentParser(description="Evaluate extraction accuracy against hand-verified ground truth.")
    parser.add_argument("--images-dir", type=Path, default=DEFAULT_IMAGES_DIR)
    parser.add_argument("--ground-truth-dir", type=Path, default=DEFAULT_GT_DIR)
    args = parser.parse_args()

    results = run_evaluation(args.images_dir, args.ground_truth_dir)
    summary = summarize(results)

    DEFAULT_RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    out_path = DEFAULT_RESULTS_DIR / f"eval_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    out_path.write_text(json.dumps({"summary": summary, "results": results}, indent=2, ensure_ascii=False),
                         encoding="utf-8")

    print("\n=== Field-level accuracy ===")
    for field, acc in summary["field_accuracy"].items():
        print(f"  {field:15s} {acc * 100:5.1f}%")

    print(f"\n=== Record-level (all fields correct) ===")
    print(f"  {summary['record_level_accuracy'] * 100:.1f}% of {summary['n_evaluated']} invoices fully correct")

    print(f"\n=== Review-flagging quality ===")
    recall = summary["review_flagging_recall"]
    precision = summary["review_flagging_precision"]
    print(f"  Recall (wrong invoices that got flagged):    "
          f"{f'{recall * 100:.1f}%' if recall is not None else 'n/a (no wrong invoices)'}")
    print(f"  Precision (flagged invoices that were wrong): "
          f"{f'{precision * 100:.1f}%' if precision is not None else 'n/a (nothing flagged)'}")

    if summary["n_errors"]:
        print(f"\n  {summary['n_errors']} invoice(s) could not be evaluated (extraction error / missing image)")

    n = summary["n_evaluated"]
    overall_field_acc = sum(summary["field_accuracy"].values()) / len(summary["field_accuracy"]) if n else 0.0
    print(f"\nSummary: {overall_field_acc * 100:.0f}% average field accuracy on {n} invoices, "
          f"{summary['needs_review_rate'] * 100:.0f}% routed to review")
    print(f"Full results: {out_path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
