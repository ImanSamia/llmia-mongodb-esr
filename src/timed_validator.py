"""Time-based validator: judges index changes by real server-side execution time.

Candidates for each index: (a) selectivity-aware ESR reorderings, (b) dropping the index.
A change is kept only if total workload time drops by at least MIN_GAIN.
Can run on any database size.
"""
import json
import os
import statistics
import sys

from pymongo import MongoClient

from baselines import b2_rule_esr
from checker import reorder
from experiment_main import load_indexes
from index_tools import apply_indexes, reset_indexes
from stats import field_selectivity
from validated_checker import query_fields
from workload import WORKLOAD

RUNS = 3          # timed runs per query (median is used)
MIN_GAIN = 0.03   # timings are noisy, so require at least 3% improvement
THRESHOLD = 0.05


def server_ms(coll, q):
    """Time MongoDB spends running the query (no network transfer)."""
    cmd = {"find": coll.name, "filter": q["filter"]}
    if q["sort"]:
        cmd["sort"] = q["sort"]
    if q["limit"]:
        cmd["limit"] = q["limit"]
    exp = coll.database.command("explain", cmd, verbosity="executionStats")
    return exp["executionStats"]["executionTimeMillis"]


def time_cost(coll, indexes, workload):
    """Build these indexes, then total the median server time of every query."""
    reset_indexes(coll)
    apply_indexes(coll, indexes)
    per_query = {}
    for q in workload:
        server_ms(coll, q)  # warm-up
        per_query[q["id"]] = statistics.median(server_ms(coll, q) for _ in range(RUNS))
    return sum(per_query.values()), per_query


def active(index_list):
    return [k for k in index_list if k is not None]


def validate_timed(coll, indexes, workload, sel):
    current = [[tuple(k) for k in keys] for keys in indexes]
    start_cost, start_per = time_cost(coll, current, workload)
    best = start_cost
    log = []
    for i in range(len(current)):
        keys = current[i]
        fields = {f for f, _ in keys}
        candidates, seen = [], []
        for q in workload:
            if fields & query_fields(q):
                cand = reorder(keys, q, sel[q["id"]], THRESHOLD)
                if cand != keys and cand not in seen:
                    seen.append(cand)
                    candidates.append((f"reorder for {q['id']}", cand))
        candidates.append(("drop", None))  # also try removing this index

        for label, cand in candidates:
            trial = current[:i] + [cand] + current[i + 1:]
            cost, _ = time_cost(coll, active(trial), workload)
            accepted = cost < best * (1 - MIN_GAIN)
            if accepted:  # confirm with a second, independent measurement
                cost2, _ = time_cost(coll, active(trial), workload)
                cost = max(cost, cost2)
                accepted = cost < best * (1 - MIN_GAIN)
            log.append({"index": i, "change": label, "before": keys, "after": cand,
                        "ms_before": best, "ms_after": cost, "accepted": accepted})
            if accepted:
                print(f"  KEEP index {i} ({label}): {best} ms -> {cost} ms")
                best, current = cost, trial
                if cand is None:
                    break  # index removed: nothing left to reorder

    final_cost, final_per = time_cost(coll, active(current), workload)
    reverted = final_cost >= start_cost
    if reverted:  # safety guard: never return something worse than the start
        print("  Final check worse than start -> keeping the original indexes")
        current = [[tuple(k) for k in keys] for keys in indexes]
        final_cost, final_per = start_cost, start_per
    reset_indexes(coll)
    return {"start_indexes": indexes, "final_indexes": active(current),
            "start_ms": start_cost, "final_ms": final_cost,
            "start_per_query": start_per, "final_per_query": final_per, "log": log}


if __name__ == "__main__":
    # Usage: python src/timed_validator.py <database> <llm|b2>
    db_name = sys.argv[1] if len(sys.argv) > 1 else "shop"
    which = sys.argv[2] if len(sys.argv) > 2 else "llm"

    orders = MongoClient()[db_name].orders
    total = orders.estimated_document_count()
    sel = {q["id"]: field_selectivity(orders, q, total) for q in WORKLOAD}
    start = (load_indexes("results/llm_no_esr_hint.json", "indexes") if which == "llm"
             else b2_rule_esr(WORKLOAD))

    print(f"Validating {which} indexes on {db_name} ({total:,} docs)...")
    res = validate_timed(orders, start, WORKLOAD, sel)
    rejected = sum(1 for e in res["log"] if not e["accepted"])
    print(f"Rejected {rejected} of {len(res['log'])} changes")
    print(f"Workload time: {res['start_ms']} ms -> {res['final_ms']} ms "
          f"({len(start)} -> {len(res['final_indexes'])} indexes)")
    os.makedirs("results", exist_ok=True)
    with open(f"results/timed_{which}_{db_name}.json", "w") as f:
        json.dump(res, f, indent=2)