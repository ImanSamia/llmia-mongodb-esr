"""Selectivity-aware ESR checker: fixes the field order of suggested indexes.

Default rule is ESR (Equality -> Sort -> Range). Exception: if a query sorts on one
field and filters a different field by a range that keeps < THRESHOLD of documents,
the Range field goes before the Sort field (filter first, then sort the few results).
"""
from esr import classify_fields

THRESHOLD = 0.05  # 5%


def range_first(q, sel, threshold=THRESHOLD):
    """True if this query has a highly selective range on a field other than the sort field."""
    equality, sort, rng = classify_fields(q)
    if not sort or not rng:
        return False
    sort_fields = {f for f, _ in sort}
    return any(sel.get(f, 1) < threshold for f in rng if f not in sort_fields)


def reorder(index_keys, q, sel, threshold=THRESHOLD):
    """Reorder an index's fields for query q: E first, then S/R depending on selectivity."""
    equality, sort, rng = classify_fields(q)
    sort_dir = dict(sort)
    r_first = range_first(q, sel, threshold)

    def rank(field):
        if field in equality:
            return 0
        if field in sort_dir:
            return 2 if r_first else 1
        if field in rng:
            return 1 if r_first else 2
        return 3  # field not used by this query: keep it last

    ordered = sorted([f for f, _ in index_keys], key=rank)  # stable: keeps E order
    return [(f, sort_dir.get(f, 1)) for f in ordered]


def best_query(index_keys, workload):
    """Find the query this index most likely serves (most shared fields)."""
    fields = {f for f, _ in index_keys}

    def score(q):
        e, s, r = classify_fields(q)
        q_fields = set(e) | {f for f, _ in s} | set(r)
        return (len(fields & q_fields), -len(q_fields - fields))

    return max(workload, key=score)


def check_indexes(indexes, workload, sel_by_query, threshold=THRESHOLD):
    """Fix every index; return the fixed list and a record of what changed."""
    fixed, changes = [], []
    for keys in indexes:
        keys = [tuple(k) for k in keys]
        q = best_query(keys, workload)
        new_keys = reorder(keys, q, sel_by_query[q["id"]], threshold)
        if new_keys != keys:
            changes.append({"query": q["id"], "before": keys, "after": new_keys})
        if new_keys not in fixed:
            fixed.append(new_keys)
    return fixed, changes


if __name__ == "__main__":
    # Self-test with deliberately wrong and right indexes
    from pymongo import MongoClient
    from stats import field_selectivity
    from workload import WORKLOAD

    orders = MongoClient().shop.orders
    total = orders.estimated_document_count()
    sel = {q["id"]: field_selectivity(orders, q, total) for q in WORKLOAD}

    test = [
        [("customer.city", 1), ("status", 1), ("orderDate", -1), ("total", 1)],  # Q1: correct
        [("payment", 1), ("total", 1), ("orderDate", -1)],                       # Q4: R before S (wrong)
        [("total", -1), ("orderDate", 1)],                                       # Q6: plain ESR (should flip)
    ]
    fixed, changes = check_indexes(test, WORKLOAD, sel)
    for c in changes:
        print(f"{c['query']}: {c['before']}  ->  {c['after']}")
    print("Unchanged:", len(test) - len(changes))