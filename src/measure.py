"""Measure how a MongoDB query performs: query plan, work done, and latency."""
import statistics
import time


def build_cursor(coll, q):
    """Turn a workload query (filter, sort, limit) into a MongoDB cursor."""
    cursor = coll.find(q["filter"])
    if q["sort"]:
        cursor = cursor.sort(list(q["sort"].items()))
    if q["limit"]:
        cursor = cursor.limit(q["limit"])
    return cursor


def _walk_plan(stage, stages, indexes):
    """Go through the plan tree, collecting stage names and the indexes used."""
    stages.append(stage["stage"])
    if "indexName" in stage:
        indexes.append(stage["indexName"])
    if "inputStage" in stage:
        _walk_plan(stage["inputStage"], stages, indexes)
    for child in stage.get("inputStages", []):
        _walk_plan(child, stages, indexes)


def explain_query(coll, q):
    """Ask MongoDB how it ran the query and how much work it did."""
    cmd = {"find": coll.name, "filter": q["filter"]}
    if q["sort"]:
        cmd["sort"] = q["sort"]
    if q["limit"]:
        cmd["limit"] = q["limit"]
    exp = coll.database.command("explain", cmd, verbosity="executionStats")
    plan = exp["queryPlanner"]["winningPlan"]
    plan = plan.get("queryPlan", plan)  # newer MongoDB versions nest the plan
    stages, indexes = [], []
    _walk_plan(plan, stages, indexes)
    s = exp["executionStats"]
    return {
        "plan_stages": stages,
        "indexes_used": indexes,
        "nReturned": s["nReturned"],
        "totalDocsExamined": s["totalDocsExamined"],
        "totalKeysExamined": s["totalKeysExamined"],
    }


def time_query(coll, q, runs=20, warmup=3):
    """Run the query many times and report mean, standard deviation and p95 (ms)."""
    for _ in range(warmup):  # warm-up runs load data into memory first
        list(build_cursor(coll, q))
    times = []
    for _ in range(runs):
        start = time.perf_counter()
        list(build_cursor(coll, q))
        times.append((time.perf_counter() - start) * 1000)
    return {
        "mean_ms": round(statistics.mean(times), 3),
        "std_ms": round(statistics.stdev(times), 3),
        "p95_ms": round(statistics.quantiles(times, n=20)[18], 3),
    }


def measure_query(coll, q, runs=20):
    """Plan and work (from explain) plus latency (from timed runs)."""
    return {"id": q["id"], **explain_query(coll, q), **time_query(coll, q, runs)}


if __name__ == "__main__":
    # Quick self-test on Q1
    from pymongo import MongoClient
    from workload import WORKLOAD

    orders = MongoClient().shop.orders
    print(measure_query(orders, WORKLOAD[0]))