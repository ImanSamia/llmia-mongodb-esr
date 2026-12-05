"""Selectivity statistics: what fraction of documents each filter condition matches on its own."""


def field_selectivity(coll, q, total=None):
    """For each field in the query's filter, the fraction of documents it matches (0 to 1)."""
    total = total or coll.estimated_document_count()
    result = {}
    for field, cond in q["filter"].items():
        matches = coll.count_documents({field: cond})
        result[field] = round(matches / total, 4)
    return result


if __name__ == "__main__":
    from pymongo import MongoClient
    from workload import WORKLOAD

    orders = MongoClient().shop.orders
    total = orders.estimated_document_count()
    for q in WORKLOAD:
        print(q["id"], field_selectivity(orders, q, total))