"""Query workload for the MongoDB index advisor experiments.

Each query has a filter, a sort, an optional limit, and its ESR-ideal index.
The ESR-ideal index is used later to check whether the LLM's suggestion
follows the Equality -> Sort -> Range rule.
"""
from datetime import datetime

# Date ranges (data covers Jan 2024 to Dec 2026)
YEAR_2024 = {"$gte": datetime(2024, 1, 1), "$lt": datetime(2025, 1, 1)}   # about 1/3 of orders
MARCH_2024 = {"$gte": datetime(2024, 3, 1), "$lt": datetime(2024, 4, 1)}  # about 1/36 of orders

WORKLOAD = [
    {"id": "Q1", "pattern": "E E R + S",
     "filter": {"customer.city": "Kuala Lumpur", "status": "shipped", "total": {"$gt": 200}},
     "sort": {"orderDate": -1}, "limit": 0,
     "esr_index": [("customer.city", 1), ("status", 1), ("orderDate", -1), ("total", 1)]},

    {"id": "Q2", "pattern": "E + S",
     "filter": {"status": "shipped"},
     "sort": {"orderDate": -1}, "limit": 0,
     "esr_index": [("status", 1), ("orderDate", -1)]},

    {"id": "Q3", "pattern": "E + R",
     "filter": {"customer.tier": "gold", "orderDate": YEAR_2024},
     "sort": None, "limit": 0,
     "esr_index": [("customer.tier", 1), ("orderDate", 1)]},

    {"id": "Q4", "pattern": "E R + S (trap)",
     "filter": {"payment": "card", "total": {"$gt": 500}},
     "sort": {"orderDate": -1}, "limit": 0,
     "esr_index": [("payment", 1), ("orderDate", -1), ("total", 1)]},

    {"id": "Q5", "pattern": "E(array) + S",
     "filter": {"items.category": "electronics"},
     "sort": {"total": -1}, "limit": 0,
     "esr_index": [("items.category", 1), ("total", -1)]},

    {"id": "Q6", "pattern": "R + S (trap)",
     "filter": {"orderDate": MARCH_2024},
     "sort": {"total": -1}, "limit": 0,
     "esr_index": [("total", -1), ("orderDate", 1)]},

    {"id": "Q7", "pattern": "E E + S",
     "filter": {"customer.city": "Penang", "customer.tier": "gold"},
     "sort": {"orderDate": -1}, "limit": 0,
     "esr_index": [("customer.city", 1), ("customer.tier", 1), ("orderDate", -1)]},

    {"id": "Q8", "pattern": "E(array) E + R",
     "filter": {"tags": "express", "status": "delivered", "total": {"$lt": 100}},
     "sort": None, "limit": 0,
     "esr_index": [("tags", 1), ("status", 1), ("total", 1)]},

    {"id": "Q9", "pattern": "E E R + S (trap)",
     "filter": {"status": "shipped", "payment": "card", "orderDate": YEAR_2024},
     "sort": {"total": -1}, "limit": 0,
     "esr_index": [("status", 1), ("payment", 1), ("total", -1), ("orderDate", 1)]},

    {"id": "Q10", "pattern": "E + S + limit",
     "filter": {"customer.city": "Penang"},
     "sort": {"total": -1}, "limit": 10,
     "esr_index": [("customer.city", 1), ("total", -1)]},
]