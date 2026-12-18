"""Make the report charts (C01-C04) from the SAVED results files.

Does not run any experiment, so the numbers always match the screenshots.
Usage:  python src/make_charts.py
Output: screenshots/C01_...png ... C04_...png
"""
import json
import os
import textwrap

import matplotlib
matplotlib.use("Agg")  # save to file, no window needed (WSL)
import matplotlib.pyplot as plt
import matplotlib.ticker

RESULTS = "results"
OUT = "screenshots"

BLUE, ORANGE, GREY = "#257de0", "#f47230", "#9c9c9c"
INK, INK2 = "#1f1f1f", "#5c5c5c"

plt.rcParams.update({
    "font.size": 10,
    "axes.edgecolor": "#c8c8c8",
    "axes.labelcolor": INK,
    "xtick.color": INK2,
    "ytick.color": INK2,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.grid": True,
    "axes.grid.axis": "y",
    "grid.color": "#e6e6e6",
    "axes.axisbelow": True,
})


def load(name):
    with open(os.path.join(RESULTS, name)) as f:
        return json.load(f)


def label(config):
    """'B2_rule_esr' -> 'B2\nrule esr' (short code on top, details below)."""
    code, _, rest = config.partition("_")
    rest = textwrap.fill(rest.replace("_", " "), 11)
    return code + ("\n" + rest if rest else "")


def bar_labels(ax, bars, fmt):
    for b in bars:
        ax.annotate(fmt(b.get_height()), (b.get_x() + b.get_width() / 2, b.get_height()),
                    xytext=(0, 3), textcoords="offset points",
                    ha="center", va="bottom", fontsize=8, color=INK)


def commas(ax):
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:,.0f}"))


def save(fig, name):
    for ax in fig.axes:
        commas(ax)
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, name)
    fig.savefig(path, dpi=200, bbox_inches="tight")
    plt.close(fig)
    print("saved", path)


# ---------- C01: E1 main comparison (50k) ----------
def c01():
    d = load("e1_main.json")
    cfgs = d["configs"]
    names = [label(c["config"]) for c in cfgs]
    docs = [c["summary"]["total_docs_examined"] for c in cfgs]
    ms = [c["summary"]["sum_mean_ms"] for c in cfgs]

    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 4))
    b = a1.bar(names, docs, color=BLUE, width=0.6)
    bar_labels(a1, b, lambda v: f"{v:,.0f}")
    a1.set_title("Documents examined (lower is better)", loc="left", fontsize=10)
    a1.set_ylabel("Documents examined (10 queries)")

    b = a2.bar(names, ms, color=BLUE, width=0.6)
    bar_labels(a2, b, lambda v: f"{v:.0f}")
    a2.set_title("Total mean query time (lower is better)", loc="left", fontsize=10)
    a2.set_ylabel("Sum of mean times (ms)")

    for a in (a1, a2):
        a.tick_params(axis="x", labelsize=7.5)
    fig.suptitle(f"E1: index sets compared on {d['documents']:,} documents "
                 f"(MongoDB {d['mongodb_version']}, {d['runs_per_query']} runs per query)",
                 x=0.01, ha="left", fontsize=11)
    fig.tight_layout()
    save(fig, "C01_E1_main_comparison.png")


# ---------- C02: E4b server-side time at 200k and 500k ----------
def c02():
    rows = load("e4b_scale_timed.json")
    sizes = sorted({r["documents"] for r in rows})
    configs = []
    for r in rows:  # keep file order
        if r["config"] not in configs:
            configs.append(r["config"])
    val = {(r["config"], r["documents"]): r["sum_median_ms"] for r in rows}

    fig, ax = plt.subplots(figsize=(9, 4.2))
    w = 0.38
    colors = [BLUE, ORANGE]
    for i, size in enumerate(sizes):
        xs = [k + (i - (len(sizes) - 1) / 2) * w for k in range(len(configs))]
        ys = [val.get((c, size), 0) for c in configs]
        b = ax.bar(xs, ys, width=w - 0.03, color=colors[i % 2], label=f"{size:,} docs")
        bar_labels(ax, b, lambda v: f"{v:,.0f}")
    ax.set_xticks(range(len(configs)))
    ax.set_xticklabels([label(c) for c in configs], fontsize=8)
    ax.set_ylabel("Total server-side median time (ms)")
    ax.set_title("E4b: read time at scale, before and after the time-based validator "
                 "(lower is better)", loc="left", fontsize=11)
    ax.legend(frameon=False)
    fig.tight_layout()
    save(fig, "C02_E4b_scale_timed.png")


# ---------- C03: E5 write throughput ----------
def c03():
    rows = load("e5_writes.json")
    names = [label(r["config"]) for r in rows]
    vals = [r["inserts_per_s"] for r in rows]
    # spread across the 3 repeats, in inserts/s (5,000 inserts per repeat)
    lo = [v - 5000 / max(r["times_s"]) for v, r in zip(vals, rows)]
    hi = [5000 / min(r["times_s"]) - v for v, r in zip(vals, rows)]
    labels_idx = [f"{r['num_indexes']} idx" for r in rows]

    fig, ax = plt.subplots(figsize=(9, 4.2))
    b = ax.bar(names, vals, color=BLUE, width=0.6,
               yerr=[lo, hi], error_kw={"ecolor": INK2, "capsize": 3, "lw": 1})
    for bar, v, n in zip(b, vals, labels_idx):
        ax.annotate(f"{v:,.0f}\n({n})", (bar.get_x() + bar.get_width() / 2, 0),
                    xytext=(0, 4), textcoords="offset points", ha="center",
                    va="bottom", fontsize=7.5, color="white")
    ax.set_ylabel("Inserts per second (higher is better)")
    ax.tick_params(axis="x", labelsize=8)
    ax.set_title("E5: write throughput, 5,000 inserts x 3 repeats "
                 "(bars = mean, whiskers = min-max of repeats)", loc="left", fontsize=11)
    fig.tight_layout()
    save(fig, "C03_E5_writes.png")


# ---------- C04: LLMIA reproduction runs ----------
# Values copied from the run logs in results/llmia_repro/ (see screenshots L01-L04).
REPRO = [
    # (workload, run, valid samples, cost reduction %, log folder)
    (0, "R2", "8/8", 47.81, "261213163447"),
    (0, "R3a", "7/8", 47.65, "261213165636"),
    (1, "R1", "5/8", 27.15, "261216233301"),
    (1, "R2", "5/8", 34.97, "261218050212"),
]


def c04():
    fig, ax = plt.subplots(figsize=(7, 4))
    colors = {0: BLUE, 1: ORANGE}
    seen = set()
    for i, (wl, run, samples, red, _) in enumerate(REPRO):
        lab = f"Workload {wl}" if wl not in seen else None
        seen.add(wl)
        b = ax.bar(i, red, color=colors[wl], width=0.6, label=lab)
        bar_labels(ax, b, lambda v: f"{v:.2f}%")
    ax.set_xticks(range(len(REPRO)))
    ax.set_xticklabels([f"WL{wl} {run}\n({s} samples)" for wl, run, s, _, _ in REPRO],
                       fontsize=8)
    ax.set_ylabel("Estimated cost reduction vs no index (%)")
    ax.set_ylim(0, 55)
    ax.set_title("LLMIA reproduction on PostgreSQL (TPC-H SF 0.1, 1 iteration, Gemini)",
                 loc="left", fontsize=11)
    ax.legend(frameon=False, loc="upper right")
    fig.tight_layout()
    save(fig, "C04_LLMIA_reproduction.png")


if __name__ == "__main__":
    c01()
    c02()
    c03()
    c04()