"""E4b: scalability re-test with the time-validated index sets (server-side time)."""
import json
import os
import statistics

from pymongo import MongoClient

from baselines import b2_rule_esr
from experiment_main import load_indexes
from index_tools import apply_indexes, index_sizes, reset_indexes
from measure import explain_query
from timed_validator import server_ms
from workload import WORKLOAD

RUNS = 5
DATABASES = ["shop200k", "shop500k"]


def configs():
    return {
        "B0_no_index": [],
        "B2_rule_esr": b2_rule_esr(WORKLOAD),
        "B2_timed": load_indexes("results/timed_b2_shop200k.json", "final_indexes"),
        "L1_llm": load_indexes("results/llm_no_esr_hint.json", "indexes"),
        "L1_timed": load_indexes("results/timed_llm_shop200k.json", "final_indexes"),
    }


if __name__ == "__main__":
    client = MongoClient()
    rows = []
    for db_name in DATABASES:
        orders = client[db_name].orders
        n = orders.estimated_document_count()
        print(f"\n=== {db_name}: {n:,} documents ===")
        print(f"{'Config':<14}{'#idx':>5}{'MB':>8}{'docs':>11}{'server ms':>11}  integrity")
        reference = None
        for name, index_list in configs().items():
            reset_indexes(orders)
            apply_indexes(orders, index_list)
            sizes = index_sizes(orders)
            per_query = []
            for q in WORKLOAD:
                e = explain_query(orders, q)
                server_ms(orders, q)  # warm-up
                ms = [server_ms(orders, q) for _ in range(RUNS)]
                per_query.append({"id": q["id"], "nReturned": e["nReturned"],
                                  "totalDocsExamined": e["totalDocsExamined"],
                                  "plan_stages": e["plan_stages"],
                                  "median_ms": statistics.median(ms), "runs_ms": ms})
            returned = {r["id"]: r["nReturned"] for r in per_query}
            reference = reference or returned
            row = {"database": db_name, "documents": n, "config": name,
                   "num_indexes": len(index_list),
                   "index_mb": round(sum(v for k, v in sizes.items() if k != "_id_") / 1e6, 2),
                   "total_docs_examined": sum(r["totalDocsExamined"] for r in per_query),
                   "sum_median_ms": sum(r["median_ms"] for r in per_query),
                   "integrity_ok": returned == reference, "queries": per_query}
            rows.append(row)
            print(f"{name:<14}{row['num_indexes']:>5}{row['index_mb']:>8}"
                  f"{row['total_docs_examined']:>11}{row['sum_median_ms']:>11}  "
                  f"{'OK' if row['integrity_ok'] else 'MISMATCH'}")
        reset_indexes(orders)

    os.makedirs("results", exist_ok=True)
    with open("results/e4b_scale_timed.json", "w") as f:
        json.dump(rows, f, indent=2)
    print("\nSaved to results/e4b_scale_timed.json")