# LLM-Based Index Advice for MongoDB with ESR-Aware Compound Indexing

SEG2102 Database Management Systems, Final Assessment, Group 46 (Sunway University, September 2026).

This repository extends **LLMIA**, an LLM-based index advisor for relational databases (ICDE 2026), to **MongoDB**. We:

1. **Reproduced** LLMIA on PostgreSQL (partial reproduction, approved by the lecturer).
2. **Adapted** the idea to MongoDB: an LLM designs compound indexes for a document workload, compared with rule-based **ESR** (Equality → Sort → Range) indexes.
3. **Added validators** that test each suggested change against the real database and keep it only if it helps: an explain-based checker (documents/keys examined) and a time-based validator (server-side execution time).

All numbers in the report come from the files in `results/` and are shown in the screenshots in `screenshots/`.

---

## 1. Repository layout

| Folder / file | Contents |
|---|---|
| `src/` | Our code: workload, measurement, baselines, LLM advisor, checkers/validators, experiments, charts |
| `data/` | Data generators: `generate_orders.py` (MongoDB orders), `load_tpch.py` (TPC-H for the reproduction) |
| `results/` | Saved outputs of every experiment (JSON) |
| `results/llmia_repro/` | Log files of the LLMIA reproduction runs |
| `screenshots/` | Screenshots of the actual runs (01–14, L01–L04) and charts (C01–C04) |
| `docs/llmia_multisample.patch` | Our only code change to LLMIA's algorithm file (`main.py`) |
| `requirements.txt` | Python packages for our code |

---

## 2. Environment used

| Item | Version |
|---|---|
| Laptop | Intel Core i7-1360P, 16 GB RAM |
| OS | Windows + WSL2 Ubuntu 22.04 |
| Python | 3.11.5 (conda environment `llmia`) |
| MongoDB | 8.0.38 (inside Ubuntu) |
| PostgreSQL / HypoPG | 14.24 / 1.3.1 (reproduction only) |
| Python packages | pymongo 4.20.2, openai 1.107.2, matplotlib 3.11.2, duckdb 2.0.1 |
| LLM | Google Gemini `gemini-4-hydrogen` via its OpenAI-compatible endpoint (free tier) |

**Why Gemini:** the lecturer allowed any LLM API if justified. Gemini offers a free tier and an OpenAI-compatible endpoint, so LLMIA's OpenAI client code works with only a base-URL change. Its limits are discussed in the report (Limitations).

---

## 3. Setup

```bash
# inside Ubuntu (WSL2)
git clone https://github.com/ImanSamia/llmia-mongodb-esr.git
cd llmia-mongodb-esr
conda create -n llmia python=3.11 -y
conda activate llmia
pip install -r requirements.txt
sudo systemctl start mongod          # MongoDB 8.0 must be installed
```

**API key** (only needed for the scripts that call the LLM). Never put the key in a file in this repo:
```bash
export GEMINI_API_KEY="your-key"
export LLM_MODEL="gemini-4-hydrogen"   # must be set: the script's default model is different
```
`src/llm_advisor.py` reads `GEMINI_API_KEY`, `LLM_MODEL` and (optionally) `LLM_BASE_URL`, which defaults to Gemini's OpenAI-compatible endpoint.

### Generate the MongoDB data (fixed seed 42, so the data is identical every time)
```bash
python data/generate_orders.py --n 50000  --db shop
python data/generate_orders.py --n 200000 --db shop200k
python data/generate_orders.py --n 500000 --db shop500k
```
Each database has one collection, `orders`, with nested customer fields, arrays (`tags`, `items`), dates and totals.

---

## 4. Running the MongoDB experiments

Run from the repository root. Each script prints a table and saves a JSON file in `results/`.

| Step | Command | Output | Screenshot |
|---|---|---|---|
| Field selectivity | `python src/stats.py` | printed | 01 |
| ESR rule self-test | `python src/esr.py` | printed | 02 |
| Checker self-test | `python src/checker.py` | printed | 03 |
| Baselines B0/B1/B2 | `python src/baselines.py` | `baselines.json` | 04 |
| E1 main comparison (50k) | `python src/experiment_main.py` | `e1_main.json` | 05 |
| Explain-validated checker | `python src/validated_checker.py llm_no_esr_hint` | `validated_llm_no_esr_hint.json` | 06 |
| (same, ESR-hint answer) | `python src/validated_checker.py llm_esr_hint` | `validated_llm_esr_hint.json` | 07 |
| E3b selectivity rule on B2 | `python src/experiment_b2_selectivity.py` | `e3b_b2_selectivity.json` | 08 |
| E3 threshold sensitivity | `python src/experiment_threshold.py` | `e3_threshold.json` | 09 |
| E5 write overhead | `python src/experiment_writes.py` | `e5_writes.json` | 10 |
| E4 scalability (50k/200k/500k) | `python src/experiment_scale.py` | `e4_scale.json` | 11 |
| Time-based validator, LLM set | `python src/timed_validator.py shop200k llm` | `timed_llm_shop200k.json` | 12 |
| Time-based validator, B2 set | `python src/timed_validator.py shop200k b2` | `timed_b2_shop200k.json` | 13 |
| E4b re-test of validated sets | `python src/experiment_scale_timed.py` | `e4b_scale_timed.json` | 14 |
| Charts C01–C04 | `python src/make_charts.py` | `screenshots/C0*.png` | C01–C04 |

**Order matters for the last three:** E4b reads the files written by the two time-based validator runs. If you re-run either validator, re-run E4b too.

**LLM scripts (need the API key):** `src/llm_advisor.py` (`--esr-hint` for the hinted prompt) saves to `results/llm_no_esr_hint.json` or `results/llm_esr_hint.json`; it refuses to overwrite an existing file, so use `--out NEW_NAME` for a new run (example: `python src/llm_advisor.py --out llm_demo_A01`, screenshot A01). `src/experiment_stability.py` (E2, six LLM calls) always writes `results/e2_stability.json`, so **do not re-run it** if you want to keep our saved E2 results (shown in screenshot A02, committed on 5 Dec). The experiments read the **saved answers**, so they can be reproduced without an API key. LLM answers vary between calls.

**What is deterministic:** documents examined, keys examined, plans and integrity checks are identical on every run. **What varies:** timings (laptop load, caching) and the gains found by the time-based validator (its search depends on noisy timings). See the report's Limitations.

---

## 5. LLMIA reproduction (PostgreSQL)

Original work: LLMIA, ICDE 2026. Code: https://github.com/RUCKBReasoning/LLMIA, commit `a1dbe4886a5b92dfdcb2a018a59ffd34fad724f7`.

**Licence:** the LLMIA repository has no licence file, so its code is **not included** here. Clone it from the original repository and apply our patch.

```bash
git clone https://github.com/RUCKBReasoning/LLMIA.git ~/LLMIA
cd ~/LLMIA
git checkout a1dbe4886a5b92dfdcb2a018a59ffd34fad724f7
pip install -r requirements.txt
git apply ~/llmia-mongodb-esr/docs/llmia_multisample.patch
```

Needs PostgreSQL 14 with the HypoPG extension, a PostgreSQL user (we used `llmia`) and an empty database `tpch`. Load TPC-H at scale factor 0.1 (DuckDB generates the data in memory and copies each table into PostgreSQL):

```bash
python ~/llmia-mongodb-esr/data/load_tpch.py --password YOUR_PG_PASSWORD
# options: --sf (default 0.1) --user (default llmia) --db (default tpch) --host --port (default 5432)
```

**Our changes to LLMIA (nothing else was changed):**

| File | Change | Why |
|---|---|---|
| `config.py` | Database connection: local host, our own user/password, port 5432 | Connect to our local PostgreSQL |
| `main.py` (`GPT_whatif`) | One request for 8 answers replaced by 8 separate requests; retry up to 3 times with a 60 s wait; 60 s pause between requests; error text logged | Gemini does not accept several answers per request (`n > 1`); free-tier limits and "high demand" errors |
| `config/my_config.json` | Our run settings, Gemini's OpenAI-compatible `base_url`, model name and API key (**not** in this repo) | LLMIA reads the endpoint from this file, so no code change was needed to use Gemini |

**Run settings:** `num_of_samples` 8, `num_of_iterations` 1, `index_storage_proportion` 0.3, `what_if` true, `mode` index_infer, `temperature` 0.8, workloads `tpch_workload_0.sql` and `tpch_workload_1.sql`.

```bash
sudo service postgresql start
conda activate llmia
cd ~/LLMIA
python main.py --config ./config/my_config.json
```

**Results (estimated what-if cost reduction vs no index):**

| Workload | Run | Valid samples | Reduction | Log (`results/llmia_repro/`) | Screenshot |
|---|---|---|---|---|---|
| 0 | R2 | 8 of 8 | 47.81% | `261213163447_…_log.txt` | L01 |
| 0 | R3a | 7 of 8 | 47.65%* | `261213165636_…_log.txt` | L02, L02b |
| 1 | R1 | 5 of 8 | 27.15% | `261216233301_…_log.txt` | L03 (2 parts) |
| 1 | R2 | 5 of 8 | 34.97% | `261218050212_…_log.txt` | L04 |

\*R3a was the first iteration of a run stopped by the API quota, so LLMIA never printed its final summary; 47.65% is computed from the logged default cost (373,393.5) and best cost (195,487.56), both shown in L02b. A 2-sample test run (`261213162744_…`, 47.63%) is also included.

Samples that failed after 3 attempts (API errors) are skipped and reported as invalid. Runs where every request failed were discarded.

---

## 6. Key results (MongoDB)

From `results/` (charts C01–C04 in `screenshots/`):

| Finding | Evidence |
|---|---|
| At 50k, LLM index sets read half the documents of rule-based ESR with fewer indexes | 49,330 vs 97,940 docs; 6 vs 10 indexes (E1) |
| Fewer indexes give faster writes | LLM sets 25–53% more inserts/s than B2 (E5) |
| Raw LLM index sets do not scale | Slower than no index at 200k/500k: 1,997 vs 1,028 ms; 5,701 vs 2,770 ms (E4b) |
| The time-based validator improved every set it was run on, never made one worse | B2 −39% (200k) / −37% (500k); LLM −46% / −48% (E4b) |
| Best read performance at scale | Rule-based ESR + time-based validator: 456 ms (200k), 1,353 ms (500k) |
| Unchecked (naive) LLM fixes hurt | Docs examined doubled, 49,330 → 97,940 (E1) |

---

## 7. Screenshot index

| File | What it shows |
|---|---|
| 01–14 | MongoDB runs, see the table in section 4 |
| L01, L02, L02b | LLMIA workload 0 logs (13 Dec) |
| L03 (2 parts), L04 | LLMIA workload 1 runs (17 and 18 Dec) |
| A01 | One live LLM advisor call (`--out llm_demo_A01`, 18 Dec) |
| A02 | Saved E2 stability results + the commit that saved them (5 Dec) |
| C01 | E1: documents examined and query time per index set |
| C02 | E4b: server time at 200k/500k before and after the validator |
| C03 | E5: write throughput |
| C04 | LLMIA reproduction: cost reduction per run |

---

## 8. Credits

- LLMIA (base paper and code): see the report's references for the full citation; repository https://github.com/RUCKBReasoning/LLMIA.
- TPC-H benchmark (Transaction Processing Performance Council), generated with DuckDB's TPC-H extension.
- All other code in this repository was written by Group 46.