"""Helpers to reset, create and measure indexes so every test starts from a clean state."""


def reset_indexes(coll):
    """Remove every index except _id (which MongoDB always keeps)."""
    coll.drop_indexes()


def apply_indexes(coll, index_list):
    """Create a list of indexes, e.g. [[("status", 1), ("orderDate", -1)], ...]."""
    names = []
    for keys in index_list:
        names.append(coll.create_index(keys))
    return names


def index_sizes(coll):
    """Size of each index in bytes (to measure storage overhead)."""
    stats = next(coll.aggregate([{"$collStats": {"storageStats": {}}}]))
    return stats["storageStats"]["indexSizes"]


if __name__ == "__main__":
    # Quick self-test: reset, then show what is left
    from pymongo import MongoClient

    orders = MongoClient().shop.orders
    reset_indexes(orders)
    print("Indexes now:", list(orders.index_information().keys()))
    print("Sizes (bytes):", index_sizes(orders))