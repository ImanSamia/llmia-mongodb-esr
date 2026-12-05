"""Does the selectivity rule help when the advisor ignores selectivity?

Takes the rule-based ESR indexes (B2), runs the validated checker with
threshold 0 (plain ESR) and 0.05 (selectivity-aware), and compares.
No LLM calls.
"""
import json
import os

from pymongo import MongoClient

from baselines import b2_rule_esr
from stats import field_selectivity
from validated_checker import validate
from workload import WORKLOAD

if __name__ == "__main__":
    orders = MongoClient().shop.orders
    total = orders.estimated_document_count()
    sel = {q["id"]: field_selectivity(orders, q, total) for q in WORKLOAD}
    b2 = b2_rule_esr(WORKLOAD)

    rows = []
    for t in (0.0, 0.05):
        res = validate(orders, b2, WORKLOAD, sel, threshold=t)
        accepted = [e for e in res["log"] if e["accepted"]]
        change = (res["final_cost"] - res["start_cost"]) / res["start_cost"] * 100
        print(f"\nThreshold {t}: work {res['start_cost']} -> {res['final_cost']} ({change:.1f}%)")
        print(f"  Q6 work: {res['start_per_query']['Q6']} -> {res['final_per_query']['Q6']}")
        for e in accepted:
            print(f"  KEEP (for {e['for_query']}): {e['before']} -> {e['after']}")
        rows.append({"threshold": t, "start_cost": res["start_cost"],
                     "final_cost": res["final_cost"], "change_pct": round(change, 1),
                     "start_per_query": res["start_per_query"],
                     "final_per_query": res["final_per_query"],
                     "final_indexes": res["final_indexes"]})

    os.makedirs("results", exist_ok=True)
    with open("results/e3b_b2_selectivity.json", "w") as f:
        json.dump(rows, f, indent=2)
    print("\nSaved to results/e3b_b2_selectivity.json")