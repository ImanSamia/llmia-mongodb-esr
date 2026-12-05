"""E3: sensitivity of the validated checker to the selectivity threshold.

Threshold 0 = plain ESR (never range-first): tests whether selectivity-awareness helps.
Re-uses saved LLM answers, so no new API calls.
"""
import json
import os

from pymongo import MongoClient

from stats import field_selectivity
from validated_checker import validate
from workload import WORKLOAD

THRESHOLDS = [0.0, 0.01, 0.05, 0.10, 0.35]


def load_answers():
    """The distinct no-hint LLM answers saved so far."""
    answers = []
    with open("results/llm_no_esr_hint.json") as f:
        answers.append(json.load(f)["indexes"])
    with open("results/e2_stability.json") as f:
        for row in json.load(f):
            if not row["esr_hint"]:
                answers.append(row["llm_indexes"])
    distinct = []
    for a in answers:
        a = [[tuple(k) for k in keys] for keys in a]
        if a not in distinct:
            distinct.append(a)
    return distinct


if __name__ == "__main__":
    orders = MongoClient().shop.orders
    total = orders.estimated_document_count()
    sel = {q["id"]: field_selectivity(orders, q, total) for q in WORKLOAD}
    answers = load_answers()
    print(f"Testing {len(answers)} distinct LLM answers x {len(THRESHOLDS)} thresholds\n")

    rows = []
    print(f"{'threshold':>10}{'answer':>8}{'LLM work':>10}{'validated':>11}{'change':>9}{'accepted':>10}")
    for t in THRESHOLDS:
        for i, llm in enumerate(answers, start=1):
            res = validate(orders, llm, WORKLOAD, sel, threshold=t)
            accepted = sum(1 for e in res["log"] if e["accepted"])
            change = (res["final_cost"] - res["start_cost"]) / res["start_cost"] * 100
            rows.append({"threshold": t, "answer": i, "start_cost": res["start_cost"],
                         "final_cost": res["final_cost"], "change_pct": round(change, 1),
                         "accepted": accepted, "final_indexes": res["final_indexes"]})
            print(f"{t:>10}{i:>8}{res['start_cost']:>10}{res['final_cost']:>11}"
                  f"{change:>8.1f}%{accepted:>10}")

    os.makedirs("results", exist_ok=True)
    with open("results/e3_threshold.json", "w") as f:
        json.dump(rows, f, indent=2)
    print("\nSaved to results/e3_threshold.json")