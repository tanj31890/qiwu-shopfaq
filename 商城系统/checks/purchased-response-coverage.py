"""Audit what a signed-in shopper receives independently from answer correctness."""
import argparse
from collections import Counter
import json
from pathlib import Path


def delivery(result):
    if result.get("service_record") or result.get("service_help") or result.get("intent"):
        return "order_or_service"
    if result.get("service_plan") or result.get("order_plan") or result.get("intents"):
        return "service_choices"
    if any(result.get(key) for key in ("scope_confirmation_required", "condition_confirmation_required",
                                       "separate_action_required", "item_confirmation_required", "refund_estimate_requested")):
        return "specific_next_step"
    if result.get("product_model_preparing"):
        return "loading"
    answer = result.get("product_answer") or {}
    followup = result.get("consultation_followup") or {}
    if followup.get("subject") and followup.get("text"):
        return "scoped_options"
    if answer.get("text"):
        return "product_clarification" if answer.get("method") == "clarify" else "product_fact"
    return "no_answer"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipts", type=Path, nargs="+")
    args = parser.parse_args()
    counts, failures = Counter(), Counter()
    for receipt in args.receipts:
        run = json.loads(receipt.read_bytes())
        assert run["complete"], receipt
        for row in run["rows"]:
            kind = delivery(row["response"])
            counts[kind] += 1
            failures[row["verdict"]] += 1
    print(json.dumps({"total":sum(counts.values()), "delivery":counts,
                      "independent_grades":failures}, ensure_ascii=False))


if __name__ == "__main__":
    main()
