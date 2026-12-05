"""E4: scalability. Same workload and index sets on 50k, 200k and 500k orders."""
import json
import os

from pymongo import MongoClient

from baselines import b1_single_field, b2_rule_esr
from experiment_main import load_indexes
from index_tools import apply_indexes, index_sizes, reset_indexes
from measure import measure_query
from workload import WORKLOAD

RUNS = 10  # fewer than E1, because big result sets take longer to transfer
DATABASES = ["shop", "shop200k", "shop500k"]


def configs():
    with open("results/e3b_b2_selectivity.json") as f:
        b2_validated = [[tuple(k) for k in keys] for keys in json.load(f)[0]["final_indexes"]]
    return {
        "B0_no_index": [],
        "B1_single_field": b1_single_field(WORKLOAD),
        "B2_rule_esr": b2_rule_esr(WORKLOAD),
        "B2_validated": b2_validated,
        "L1_llm": load_indexes("results/llm_no_esr_hint.json", "indexes"),
        "L4_llm_validated": load_indexes("results/validated_no_esr_hint.json", "final_indexes"),
    }


if __name__ == "__main__":
    client = MongoClient()
    rows = []
    for db_name in DATABASES:
        orders = client[db_name].orders
        n = orders.estimated_document_count()
        print(f"\n=== {db_name}: {n:,} documents ===")
        print(f"{'Config':<20}{'MB':>7}{'docs':>10}{'sum mean ms':>13}{'sum p95 ms':>12}  integrity")
        reference = None
        for name, index_list in configs().items():
            reset_indexes(orders)
            apply_indexes(orders, index_list)
            sizes = index_sizes(orders)
            results = [measure_query(orders, q, RUNS) for q in WORKLOAD]
            returned = {r["id"]: r["nReturned"] for r in results}
            reference = reference or returned
            row = {
                "database": db_name, "documents": n, "config": name,
                "index_mb": round(sum(v for k, v in sizes.items() if k != "_id_") / 1e6, 2),
                "total_docs_examined": sum(r["totalDocsExamined"] for r in results),
                "sum_mean_ms": round(sum(r["mean_ms"] for r in results), 2),
                "sum_p95_ms": round(sum(r["p95_ms"] for r in results), 2),
                "integrity_ok": returned == reference,
                "queries": results,
            }
            rows.append(row)
            print(f"{name:<20}{row['index_mb']:>7}{row['total_docs_examined']:>10}"
                  f"{row['sum_mean_ms']:>13}{row['sum_p95_ms']:>12}  "
                  f"{'OK' if row['integrity_ok'] else 'MISMATCH'}")
        reset_indexes(orders)

    os.makedirs("results", exist_ok=True)
    with open("results/e4_scale.json", "w") as f:
        json.dump(rows, f, indent=2)
    print("\nSaved to results/e4_scale.json")