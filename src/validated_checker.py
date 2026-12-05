"""Explain-validated, selectivity-aware ESR checker.

For each LLM index, propose reorderings (selectivity-aware ESR) for every query it could serve.
Build the indexes for real, measure the workload's total work with explain(), and accept a
change only if total work goes down. So the checker can never make the workload worse.
"""
import json

from checker import THRESHOLD, reorder
from esr import classify_fields
from index_tools import apply_indexes, reset_indexes
from measure import explain_query

MIN_GAIN = 0.01  # a change must cut total work by at least 1%

def work_units(e):
    """Work for one query: keys + docs examined, plus docs again if MongoDB had to sort in memory."""
    w = e["totalKeysExamined"] + e["totalDocsExamined"]
    if "SORT" in e["plan_stages"]:
        w += e["totalDocsExamined"]
    return w


def workload_cost(coll, indexes, workload):
    """Build these indexes for real, then add up the work of every query."""
    reset_indexes(coll)
    apply_indexes(coll, indexes)
    per_query = {q["id"]: work_units(explain_query(coll, q)) for q in workload}
    return sum(per_query.values()), per_query


def query_fields(q):
    e, s, r = classify_fields(q)
    return set(e) | {f for f, _ in s} | set(r)


def validate(coll, indexes, workload, sel_by_query, threshold=THRESHOLD):
    current = [[tuple(k) for k in keys] for keys in indexes]
    start_cost, start_per = workload_cost(coll, current, workload)
    best_cost = start_cost
    log = []
    for i in range(len(current)):
        # Possible reorderings of index i: one per query that shares a field with it
        fields = {f for f, _ in current[i]}
        candidates, seen = [], []
        for q in workload:
            if fields & query_fields(q):
                cand = reorder(current[i], q, sel_by_query[q["id"]], threshold)
                if cand != current[i] and cand not in seen:
                    seen.append(cand)
                    candidates.append((q["id"], cand))
        # Try each one for real; keep it only if the whole workload gets cheaper
        for qid, cand in candidates:
            trial = current[:i] + [cand] + current[i + 1:]
            cost, _ = workload_cost(coll, trial, workload)
            accepted = cost < best_cost * (1 - MIN_GAIN)
            log.append({"index": i, "for_query": qid, "before": current[i], "after": cand,
                        "cost_before": best_cost, "cost_after": cost, "accepted": accepted})
            if accepted:
                best_cost, current = cost, trial
    final_cost, final_per = workload_cost(coll, current, workload)
    reset_indexes(coll)
    return {"start_indexes": indexes, "final_indexes": current,
            "start_cost": start_cost, "final_cost": final_cost,
            "start_per_query": start_per, "final_per_query": final_per, "log": log}


if __name__ == "__main__":
    # Usage:  python src/validated_checker.py llm_no_esr_hint
    #         python src/validated_checker.py llm_esr_hint
    import sys
    from pymongo import MongoClient
    from stats import field_selectivity
    from workload import WORKLOAD

    orders = MongoClient().shop.orders
    total = orders.estimated_document_count()
    sel = {q["id"]: field_selectivity(orders, q, total) for q in WORKLOAD}

    name = sys.argv[1] if len(sys.argv) > 1 else "llm_no_esr_hint"
    with open(f"results/{name}.json") as f:
        llm = json.load(f)

    res = validate(orders, llm["indexes"], WORKLOAD, sel)
    for e in res["log"]:
        if e["accepted"]:
            print(f"KEEP index {e['index']} (for {e['for_query']}): "
                  f"{e['before']} -> {e['after']}  work {e['cost_before']} -> {e['cost_after']}")
    rejected = sum(1 for e in res["log"] if not e["accepted"])
    print(f"Rejected {rejected} of {len(res['log'])} changes")
    print(f"Workload work: {res['start_cost']} -> {res['final_cost']}")
    with open(f"results/validated_{name}.json", "w") as f:
        json.dump(res, f, indent=2)