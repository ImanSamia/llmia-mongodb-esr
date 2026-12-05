"""E2: LLM stability. Ask the LLM 3 times per prompt version, then check every answer."""
import json
import os
import time

from pymongo import MongoClient

from checker import check_indexes
from index_tools import reset_indexes
from llm_advisor import recommend
from stats import field_selectivity
from validated_checker import validate, workload_cost
from workload import WORKLOAD

REPEATS = 3


def recommend_with_retry(*args, **kwargs):
    """Gemini sometimes returns 503 (busy): wait and try again, up to 5 times."""
    for attempt in range(5):
        try:
            return recommend(*args, **kwargs)
        except Exception as e:
            print(f"   LLM call failed ({type(e).__name__}), retrying in 30 s...")
            time.sleep(30)
    raise SystemExit("LLM unavailable after 5 attempts")


if __name__ == "__main__":
    orders = MongoClient().shop.orders
    total = orders.estimated_document_count()
    sel = {q["id"]: field_selectivity(orders, q, total) for q in WORKLOAD}

    rows = []
    print(f"{'run':<4}{'prompt':<10}{'#idx':>5}{'LLM work':>10}{'naive':>10}{'validated':>11}  same as run 1?")
    for hint in (False, True):
        first = None
        for run in range(1, REPEATS + 1):
            out = recommend_with_retry(WORKLOAD, sel, max_indexes=6, esr_hint=hint)
            llm = [[tuple(k) for k in keys] for keys in out["indexes"]]
            llm_cost, _ = workload_cost(orders, llm, WORKLOAD)
            naive, _ = check_indexes(llm, WORKLOAD, sel)
            naive_cost, _ = workload_cost(orders, naive, WORKLOAD)
            val = validate(orders, llm, WORKLOAD, sel)

            first = first or llm
            label = "hint" if hint else "no hint"
            rows.append({"run": run, "esr_hint": hint, "llm_indexes": llm,
                         "llm_work": llm_cost, "naive_work": naive_cost,
                         "validated_work": val["final_cost"],
                         "validated_indexes": val["final_indexes"],
                         "raw_reply": out["raw_reply"]})
            print(f"{run:<4}{label:<10}{len(llm):>5}{llm_cost:>10}{naive_cost:>10}"
                  f"{val['final_cost']:>11}  {'yes' if llm == first else 'NO'}")

    reset_indexes(orders)
    os.makedirs("results", exist_ok=True)
    with open("results/e2_stability.json", "w") as f:
        json.dump(rows, f, indent=2, default=str)
    print("\nSaved to results/e2_stability.json")