"""
Load a small TPC-H dataset into PostgreSQL for the LLMIA baseline test.

How it works:
  1. DuckDB generates TPC-H data in memory (scale factor 0.1 = about 100 MB).
  2. DuckDB copies each table into your PostgreSQL database "tpch".

Usage (inside the llmia conda environment, from the LLMIA folder):
  python load_tpch.py --password YOUR_PG_PASSWORD
"""
import argparse
import duckdb

TABLES = ["region", "nation", "part", "supplier", "partsupp", "customer", "orders", "lineitem"]

parser = argparse.ArgumentParser()
parser.add_argument("--sf", type=float, default=0.1, help="TPC-H scale factor (0.1 = ~100 MB)")
parser.add_argument("--user", default="llmia")
parser.add_argument("--password", required=True)
parser.add_argument("--db", default="tpch")
parser.add_argument("--host", default="localhost")
parser.add_argument("--port", default="5432")
args = parser.parse_args()

con = duckdb.connect()
print(f"Generating TPC-H data at scale factor {args.sf} ...")
con.execute("INSTALL tpch; LOAD tpch;")
con.execute(f"CALL dbgen(sf={args.sf});")

print("Connecting to PostgreSQL ...")
con.execute("INSTALL postgres; LOAD postgres;")
con.execute(
    f"ATTACH 'host={args.host} port={args.port} dbname={args.db} "
    f"user={args.user} password={args.password}' AS pg (TYPE postgres);"
)

for t in TABLES:
    con.execute(f"DROP TABLE IF EXISTS pg.public.{t};")
    con.execute(f"CREATE TABLE pg.public.{t} AS SELECT * FROM {t};")
    n = con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
    print(f"  loaded {t:<9} {n:>9,} rows")

print("Done. Now run ANALYZE in psql so PostgreSQL has fresh statistics.")
