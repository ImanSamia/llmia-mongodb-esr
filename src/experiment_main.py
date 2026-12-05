"""E1: main comparison of all index configurations on the same data and workload."""
import json
import os
from datetime import datetime

from pymongo import MongoClient

from baselines import b1_single_field, b2_rule_esr
from checker import check_indexes
from index_tools import apply_indexes, index_sizes, reset_indexes
from measure import measure_query
from stats import field_selectivity
from workload import WORKLOAD

RUNS = 20


def load_indexes(path, key):
    with open(path) as f:
        return [[tuple(k) for k in keys] for keys in json.load(f)[key]]


def build_configs(sel):
    llm = load_indexes("results/llm_no_esr_hint.json", "indexes")
    llm_hint = load_indexes("results/llm_esr_hint.json", "indexes")
    naive, _ = check_indexes(llm, WORKLOAD, sel)
    validated = load_indexes("results/validated_no_esr_hint.json", "final_indexes")
    return {
        "B0_no_index": [],
        "B1_single_field": b1_single_field(WORKLOAD),
        "B2_rule_esr": b2_rule_esr(WORKLOAD),
        "L1_llm": llm,
        "L2_llm_esr_hint": llm_hint,
        "L3_llm_naive_checker": naive,
        "L4_llm_validated": validated,
    }


if __name__ == "__main__":
    client = MongoClient()
    orders = client.shop.orders
    total = orders.estimated_document_count()
    sel = {q["id"]: field_selectivity(orders, q, total) for q in WORKLOAD}

    output = {"run_at": datetime.now().isoformat(timespec="seconds"),
              "mongodb_version": client.server_info()["version"],
              "documents": total, "runs_per_query": RUNS, "configs": []}
    reference = None  # nReturned from B0, to check every config returns the same results

    print(f"{'Config':<22}{'#idx':>5}{'MB':>7}{'docs':>9}{'sum mean ms':>13}{'sum p95 ms':>12}  integrity")
    for name, index_list in build_configs(sel).items():
        reset_indexes(orders)
        apply_indexes(orders, index_list)
        sizes = index_sizes(orders)
        results = [measure_query(orders, q, RUNS) for q in WORKLOAD]

        returned = {r["id"]: r["nReturned"] for r in results}
        reference = reference or returned
        integrity_ok = returned == reference

        summary = {
            "num_indexes": len(index_list),
            "index_mb": round(sum(v for k, v in sizes.items() if k != "_id_") / 1e6, 2),
            "total_docs_examined": sum(r["totalDocsExamined"] for r in results),
            "sum_mean_ms": round(sum(r["mean_ms"] for r in results), 2),
            "sum_p95_ms": round(sum(r["p95_ms"] for r in results), 2),
            "integrity_ok": integrity_ok,
        }
        output["configs"].append({"config": name, "indexes": index_list,
                                  "summary": summary, "queries": results})
        print(f"{name:<22}{summary['num_indexes']:>5}{summary['index_mb']:>7}"
              f"{summary['total_docs_examined']:>9}{summary['sum_mean_ms']:>13}"
              f"{summary['sum_p95_ms']:>12}  {'OK' if integrity_ok else 'MISMATCH'}")

    reset_indexes(orders)
    os.makedirs("results", exist_ok=True)
    with open("results/e1_main.json", "w") as f:
        json.dump(output, f, indent=2)
    print("\nSaved to results/e1_main.json")