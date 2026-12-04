"""Rule-based ESR (Equality -> Sort -> Range) index builder for MongoDB queries."""

RANGE_OPS = {"$gt", "$gte", "$lt", "$lte", "$ne", "$nin", "$regex"}


def classify_fields(q):
    """Split a query's fields into Equality, Sort and Range groups."""
    equality, rng = [], []
    for field, cond in q["filter"].items():
        if isinstance(cond, dict) and any(op in RANGE_OPS for op in cond):
            rng.append(field)          # e.g. total: {"$gt": 200}
        else:
            equality.append(field)     # e.g. status: "shipped"
    sort = list(q["sort"].items()) if q["sort"] else []
    return equality, sort, rng


def esr_index(q):
    """Build the compound index in ESR order: Equality, then Sort, then Range."""
    equality, sort, rng = classify_fields(q)
    keys, used = [], set()
    for f in equality:
        keys.append((f, 1)); used.add(f)
    for f, direction in sort:
        if f not in used:
            keys.append((f, direction)); used.add(f)
    for f in rng:
        if f not in used:
            keys.append((f, 1)); used.add(f)
    return keys


if __name__ == "__main__":
    # Self-test: does the rule produce the same indexes we wrote by hand?
    from workload import WORKLOAD

    for q in WORKLOAD:
        auto = esr_index(q)
        ok = "OK " if auto == q["esr_index"] else "DIFF"
        print(ok, q["id"], auto)