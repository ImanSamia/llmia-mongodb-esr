"""E5: write overhead. How much does each index set slow down inserts?

Uses a temporary copy of the orders collection, so the real data is never changed.
"""
import json
import os
import statistics
import time

from pymongo import MongoClient

from baselines import b1_single_field, b2_rule_esr
from index_tools import apply_indexes
from workload import WORKLOAD

N_INSERT = 5000
BATCH = 100
REPEATS = 3


def load(path, key):
    with open(path) as f:
        return [[tuple(k) for k in keys] for keys in json.load(f)[key]]


def configs():
    with open("results/e3b_b2_selectivity.json") as f:
        b2_validated = [[tuple(k) for k in keys] for keys in json.load(f)[0]["final_indexes"]]
    return {
        "B0_no_index": [],
        "B1_single_field": b1_single_field(WORKLOAD),
        "B2_rule_esr": b2_rule_esr(WORKLOAD),
        "B2_validated": b2_validated,
        "L1_llm": load("results/llm_no_esr_hint.json", "indexes"),
        "L4_llm_validated": load("results/validated_no_esr_hint.json", "final_indexes"),
    }


def insert_test(db, index_list, new_docs):
    """Fresh copy of the 50k orders + these indexes, then time inserting new docs."""
    db.orders_write_test.drop()                          # drop first, so no old indexes remain
    db.orders.aggregate([{"$out": "orders_write_test"}])
    test = db.orders_write_test
    apply_indexes(test, index_list)
    start = time.perf_counter()
    for i in range(0, len(new_docs), BATCH):
        test.insert_many([dict(d) for d in new_docs[i:i + BATCH]])
    return time.perf_counter() - start


if __name__ == "__main__":
    db = MongoClient().shop
    new_docs = list(db.orders.find().limit(N_INSERT))
    for i, d in enumerate(new_docs):
        d["_id"] = 100000 + i                            # new ids, so no duplicates

    rows, base = [], None
    print(f"{'Config':<20}{'#idx':>5}{'mean s':>9}{'std s':>8}{'inserts/s':>11}{'vs B0':>9}")
    for name, index_list in configs().items():
        times = [insert_test(db, index_list, new_docs) for _ in range(REPEATS)]
        mean = statistics.mean(times)
        base = base or mean
        row = {"config": name, "num_indexes": len(index_list), "times_s": times,
               "mean_s": round(mean, 3), "std_s": round(statistics.stdev(times), 3),
               "inserts_per_s": round(N_INSERT / mean), "slowdown_vs_b0_pct": round((mean / base - 1) * 100, 1)}
        rows.append(row)
        print(f"{name:<20}{row['num_indexes']:>5}{row['mean_s']:>9}{row['std_s']:>8}"
              f"{row['inserts_per_s']:>11}{row['slowdown_vs_b0_pct']:>8}%")

    db.orders_write_test.drop()
    os.makedirs("results", exist_ok=True)
    with open("results/e5_writes.json", "w") as f:
        json.dump(rows, f, indent=2)
    print("\nSaved to results/e5_writes.json")