"""
Generate nested e-commerce order documents and load them into MongoDB.

Every run with the same --seed produces exactly the same data (reproducible).

Usage:
  python generate_orders.py                 # 50,000 orders into shop.orders
  python generate_orders.py --n 150000      # bigger dataset
  python generate_orders.py --dry-run       # print 2 sample documents only
"""
import argparse
import random
from datetime import datetime, timedelta

CITIES = ["Kuala Lumpur", "Petaling Jaya", "Subang Jaya", "Shah Alam", "Penang",
          "Johor Bahru", "Ipoh", "Kota Kinabalu", "Kuching", "Melaka"]
CITY_WEIGHTS = [30, 15, 12, 10, 9, 8, 5, 4, 4, 3]          # skewed, like real life
STATUSES = ["pending", "paid", "shipped", "delivered", "cancelled"]
STATUS_WEIGHTS = [10, 15, 25, 45, 5]
TIERS = ["bronze", "silver", "gold", "platinum"]
TIER_WEIGHTS = [55, 25, 15, 5]
PAYMENTS = ["card", "ewallet", "fpx", "cod"]
CATEGORIES = ["electronics", "fashion", "beauty", "home", "books", "sports", "toys", "grocery"]
TAGS = ["promo", "first_order", "gift", "express", "bulk", "flash_sale"]
START = datetime(2024, 1, 1)
DAYS = 365 * 3


def make_order(i, rng):
    n_items = rng.randint(1, 5)
    items = []
    for _ in range(n_items):
        cat = rng.choice(CATEGORIES)
        price = round(rng.uniform(5, 800), 2)
        qty = rng.randint(1, 4)
        items.append({"sku": f"{cat[:3].upper()}-{rng.randint(1, 2000):04d}",
                      "category": cat, "qty": qty, "price": price})
    total = round(sum(it["price"] * it["qty"] for it in items), 2)
    return {
        "_id": i,
        "customer": {
            "id": rng.randint(1, 20000),
            "city": rng.choices(CITIES, CITY_WEIGHTS)[0],
            "tier": rng.choices(TIERS, TIER_WEIGHTS)[0],
        },
        "status": rng.choices(STATUSES, STATUS_WEIGHTS)[0],
        "payment": rng.choice(PAYMENTS),
        "items": items,
        "tags": rng.sample(TAGS, rng.randint(0, 2)),
        "total": total,
        "orderDate": START + timedelta(days=rng.randint(0, DAYS - 1),
                                       seconds=rng.randint(0, 86399)),
    }


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--n", type=int, default=50000)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--uri", default="mongodb://localhost:27017")
    p.add_argument("--db", default="shop")
    p.add_argument("--dry-run", action="store_true")
    a = p.parse_args()

    rng = random.Random(a.seed)
    if a.dry_run:
        from pprint import pprint
        for i in range(2):
            pprint(make_order(i + 1, rng))
        return

    from pymongo import MongoClient
    col = MongoClient(a.uri)[a.db]["orders"]
    col.drop()                                   # start clean each time
    batch, batch_size = [], 5000
    for i in range(1, a.n + 1):
        batch.append(make_order(i, rng))
        if len(batch) == batch_size:
            col.insert_many(batch); batch = []
            print(f"  inserted {i:,} / {a.n:,}")
    if batch:
        col.insert_many(batch)
    print(f"Done: {col.count_documents({}):,} documents in {a.db}.orders")


if __name__ == "__main__":
    main()
