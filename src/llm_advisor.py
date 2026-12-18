"""LLM index advisor (LLMIA-style): sends the whole workload + statistics to an LLM
and gets back a set of compound indexes."""
import json
import os
import re

from openai import OpenAI

BASE_URL = os.environ.get("LLM_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai/")
MODEL = os.environ.get("LLM_MODEL", "gemini-2.5-flash")
API_KEY = os.environ.get("GEMINI_API_KEY")

ESR_HINT = ("Follow MongoDB's ESR guideline when ordering fields in a compound index: "
            "Equality fields first, then Sort fields, then Range fields.")


def describe_workload(workload, sel_by_query):
    """One JSON line per query, including each filter's selectivity."""
    lines = []
    for q in workload:
        lines.append(json.dumps({
            "id": q["id"], "filter": q["filter"], "sort": q["sort"], "limit": q["limit"],
            "selectivity": sel_by_query[q["id"]],
        }, default=str))
    return "\n".join(lines)


def build_prompt(workload, sel_by_query, max_indexes, esr_hint):
    rules = ESR_HINT + "\n" if esr_hint else ""
    return f"""You are a MongoDB index advisor.
Collection: shop.orders (50,000 documents). Fields: customer.city, customer.tier, status, payment,
items (array of {{sku, category, qty, price}}), tags (array of strings), total (number), orderDate (date).

Workload (one query per line; selectivity = fraction of documents matched by that filter condition alone):
{describe_workload(workload, sel_by_query)}

Recommend at most {max_indexes} indexes (compound indexes allowed) that minimise the total execution time of this workload.
{rules}Reply with JSON only, in this format:
{{"indexes": [{{"keys": [["field", 1 or -1], ...], "serves": ["Q1", ...], "reason": "short reason"}}]}}"""


def ask_llm(prompt):
    if not API_KEY:
        raise SystemExit("Set your key first:  export GEMINI_API_KEY=...")
    client = OpenAI(api_key=API_KEY, base_url=BASE_URL)
    r = client.chat.completions.create(
        model=MODEL, temperature=0, messages=[{"role": "user", "content": prompt}])
    return r.choices[0].message.content


def parse_indexes(reply, allowed_fields):
    """Pull the JSON out of the reply and keep only valid index keys."""
    data = json.loads(re.search(r"\{.*\}", reply, re.DOTALL).group(0))
    indexes = []
    for item in data["indexes"]:
        keys = [(f, int(d)) for f, d in item["keys"] if f in allowed_fields and int(d) in (1, -1)]
        if keys and keys not in indexes:
            indexes.append(keys)
    return indexes, data


def recommend(workload, sel_by_query, max_indexes=6, esr_hint=False):
    allowed = set()
    for q in workload:
        allowed |= set(q["filter"]) | set(q["sort"] or {})
    prompt = build_prompt(workload, sel_by_query, max_indexes, esr_hint)
    reply = ask_llm(prompt)
    indexes, data = parse_indexes(reply, allowed)
    return {"model": MODEL, "esr_hint": esr_hint, "max_indexes": max_indexes,
            "prompt": prompt, "raw_reply": reply, "llm_json": data, "indexes": indexes}


if __name__ == "__main__":
    # Usage:  python src/llm_advisor.py              (no ESR hint)
    #         python src/llm_advisor.py --esr-hint   (with ESR hint)
    import sys
    from pymongo import MongoClient
    from checker import check_indexes
    from stats import field_selectivity
    from workload import WORKLOAD

    hint = "--esr-hint" in sys.argv
    name = "llm_esr_hint" if hint else "llm_no_esr_hint"
    if "--out" in sys.argv:
        name = sys.argv[sys.argv.index("--out") + 1]
    if os.path.exists(f"results/{name}.json") and "--overwrite" not in sys.argv:
        print(f"results/{name}.json already exists; use --out NEW_NAME (or --overwrite).")
        sys.exit(1)

    orders = MongoClient().shop.orders
    total = orders.estimated_document_count()
    sel = {q["id"]: field_selectivity(orders, q, total) for q in WORKLOAD}

    out = recommend(WORKLOAD, sel, max_indexes=6, esr_hint=hint)
    os.makedirs("results", exist_ok=True)
    with open(f"results/{name}.json", "w") as f:
        json.dump(out, f, indent=2, default=str)

    print(f"LLM suggested ({'with' if hint else 'without'} ESR hint):")
    for keys in out["indexes"]:
        print("  ", keys)
    print(f"\nSaved to results/{name}.json")