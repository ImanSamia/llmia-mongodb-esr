"""Run the three baselines on the workload and save the results.

B0: no index | B1: one single-field index per field | B2: rule-based ESR compound indexes
"""
import json
import os
from datetime import datetime

from pymongo import MongoClient

from esr import classify_fields, esr_index
from index_tools import apply_indexes, index_sizes, reset_indexes
from measure import measure_query
from workload import WORKLOAD

RUNS = 20


def b1_single_field(workload):
    """One index per field that appears in any filter or sort."""
    fields = []
    for q in workload:
        e, s, r = classify_fields(q)
        for f in e + [f for f, _ in s] + r:
            if f not in fields:
                fields.append(f)
    return [[(f, 1)] for f in fields]


def b2_rule_esr(workload):
    """One ESR compound index per query (duplicates removed)."""
    indexes = []
    for q in workload:
        keys = esr_index(q)
        if keys not in indexes:
            indexes.append(keys)
    return indexes


CONFIGS = {
    "B0_no_index": lambda w: [],
    "B1_single_field": b1_single_field,
    "B2_rule_esr": b2_rule_esr,
}


def run_config(coll, name, index_list):
    reset_indexes(coll)                 # clean start for every config
    apply_indexes(coll, index_list)
    sizes = index_sizes(coll)
    results = [measure_query(coll, q, RUNS) for q in WORKLOAD]
    return {
        "config": name,
        "indexes": index_list,
        "num_indexes": len(index_list),
        "extra_index_bytes": sum(v for k, v in sizes.items() if k != "_id_"),
        "queries": results,
    }


if __name__ == "__main__":
    client = MongoClient()
    orders = client.shop.orders
    output = {
        "run_at": datetime.now().isoformat(timespec="seconds"),
        "mongodb_version": client.server_info()["version"],
        "runs_per_query": RUNS,
        "configs": [],
    }
    for name, builder in CONFIGS.items():
        res = run_config(orders, name, builder(WORKLOAD))
        output["configs"].append(res)
        print(f"\n{name}: {res['num_indexes']} indexes, {res['extra_index_bytes'] / 1e6:.2f} MB")
        for r in res["queries"]:
            print(f"  {r['id']:<4} docs={r['totalDocsExamined']:>6}  "
                  f"mean={r['mean_ms']:>7.2f} ms  p95={r['p95_ms']:>7.2f} ms  {'>'.join(r['plan_stages'])}")
    reset_indexes(orders)               # leave the collection clean
    os.makedirs("results", exist_ok=True)
    with open("results/baselines.json", "w") as f:
        json.dump(output, f, indent=2)
    print("\nSaved to results/baselines.json")