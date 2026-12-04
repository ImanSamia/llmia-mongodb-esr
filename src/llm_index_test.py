"""
Feasibility test 4: ask an LLM for ONE compound index for ONE MongoDB query,
then compare explain("executionStats") before and after.

Before running, set your key in the terminal (never put it in a file you upload):
  export GEMINI_API_KEY="paste-your-key-here"
  export LLM_MODEL="gemini-2.5-flash"     # use a model listed in Google AI Studio

Usage:
  python llm_index_test.py
"""
import json
import os
import re
from pymongo import MongoClient
from openai import OpenAI

URI = "mongodb://localhost:27017"
BASE_URL = os.environ.get("LLM_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai/")
MODEL = os.environ.get("LLM_MODEL", "gemini-2.5-flash")
API_KEY = os.environ.get("GEMINI_API_KEY")

# The test query: KL orders that are shipped, total over RM200, newest first
QUERY = {"customer.city": "Kuala Lumpur", "status": "shipped", "total": {"$gt": 200}}
SORT = [("orderDate", -1)]


def stages(plan):
    """Collect every 'stage' name in a (nested) query plan."""
    out = []
    if isinstance(plan, dict):
        if "stage" in plan:
            out.append(plan["stage"])
        for v in plan.values():
            out += stages(v)
    elif isinstance(plan, list):
        for v in plan:
            out += stages(v)
    return out


def run_explain(col):
    ex = col.find(QUERY).sort(SORT).explain()   # pymongo default verbosity = executionStats-like
    es = ex["executionStats"]
    return {
        "plan_stages": stages(ex["queryPlanner"]["winningPlan"]),
        "nReturned": es["nReturned"],
        "totalDocsExamined": es["totalDocsExamined"],
        "totalKeysExamined": es["totalKeysExamined"],
        "executionTimeMillis": es["executionTimeMillis"],
    }


def field_stats(col, total):
    stats = {}
    for f in ["customer.city", "status"]:
        stats[f] = {"distinct_values": len(col.distinct(f)),
                    "matching_docs_for_query_value": col.count_documents({f: QUERY[f]})}
    stats["total"] = {"matching_docs_for_query_value": col.count_documents({"total": {"$gt": 200}})}
    stats["_collection_document_count"] = total
    return stats


def ask_llm(stats):
    prompt = f"""You are an expert MongoDB database administrator.
Recommend exactly ONE compound index for this query on collection 'orders'.

Query filter: {json.dumps(QUERY)}
Sort: {json.dumps(dict(SORT))}
Field statistics (counts of matching documents per predicate): {json.dumps(stats)}

Follow MongoDB's ESR guideline: Equality fields first, then Sort fields, then Range fields.
Reply with JSON only, no explanation outside the JSON, in this exact format:
{{"index": {{"field1": 1, "field2": -1}}, "reason": "one short sentence"}}"""
    client = OpenAI(api_key=API_KEY, base_url=BASE_URL)
    r = client.chat.completions.create(model=MODEL, temperature=0,
                                       messages=[{"role": "user", "content": prompt}])
    text = r.choices[0].message.content
    match = re.search(r"\{.*\}", text, re.S)          # strip ```json fences if present
    return json.loads(match.group(0)), text


def main():
    if not API_KEY:
        raise SystemExit("GEMINI_API_KEY is not set. Run: export GEMINI_API_KEY=\"your-key\"")
    col = MongoClient(URI)["shop"]["orders"]
    total = col.count_documents({})
    print(f"Collection has {total:,} documents")

    col.drop_indexes()                                 # keeps only the _id index (test collection only!)
    before = run_explain(col)
    print("\nBEFORE (no index):", json.dumps(before, indent=2))

    stats = field_stats(col, total)
    suggestion, raw = ask_llm(stats)
    print(f"\nLLM ({MODEL}) suggested:", json.dumps(suggestion, indent=2))

    keys = [(k, int(v)) for k, v in suggestion["index"].items()]
    name = col.create_index(keys)
    print("Created index:", name)

    after = run_explain(col)
    print("\nAFTER (with LLM index):", json.dumps(after, indent=2))

    print("\n=== COMPARISON ===")
    for k in ["plan_stages", "totalDocsExamined", "totalKeysExamined", "nReturned", "executionTimeMillis"]:
        print(f"{k:<22} before: {str(before[k]):<28} after: {after[k]}")

    with open("test4_results.json", "w") as f:
        json.dump({"model": MODEL, "query": QUERY, "sort": dict(SORT), "stats": stats,
                   "llm_raw_reply": raw, "suggestion": suggestion,
                   "before": before, "after": after}, f, indent=2, default=str)
    print("\nSaved everything to test4_results.json (share this file with your group).")


if __name__ == "__main__":
    main()
