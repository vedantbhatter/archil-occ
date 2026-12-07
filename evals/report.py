"""Summarise evals/results.jsonl as a Markdown table with 95% confidence intervals.

    uv run python evals/report.py [evals/results.jsonl]
"""
import json
import math
import statistics
import sys
from collections import defaultdict

T95 = {1: 12.71, 2: 4.30, 3: 3.18, 4: 2.78, 5: 2.57, 6: 2.45, 7: 2.36, 8: 2.31, 9: 2.26, 10: 2.23,
       12: 2.18, 15: 2.13, 20: 2.09, 30: 2.04}


def mean_ci(xs):
    """Mean with a 95% t-interval half-width."""
    if len(xs) < 2:
        return (xs[0] if xs else float("nan")), float("nan")
    df = len(xs) - 1
    t = T95.get(df) or T95[max(k for k in T95 if k <= df)]
    return statistics.mean(xs), t * statistics.stdev(xs) / math.sqrt(len(xs))


def wilson(k, n, z=1.96):
    """95% Wilson score interval for a proportion."""
    if n == 0:
        return float("nan"), float("nan")
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


def fmt(xs, digits=1):
    m, h = mean_ci(xs)
    return f"{m:.{digits}f}" if math.isnan(h) else f"{m:.{digits}f} ± {h:.{digits}f}"


def pct(k, n):
    lo, hi = wilson(k, n)
    return f"{100 * k / n:.0f}% [{100 * lo:.0f}, {100 * hi:.0f}]"


def main(path):
    groups, errors = defaultdict(list), defaultdict(int)
    for line in open(path):
        r = json.loads(line)
        key = (r["scenario"], r["model"], r["mode"])
        if "error" in r:
            errors[key] += 1
        else:
            groups[key].append(r)
    order = {"serial": 0, "write-only": 1, "strict": 2, "resume": 3}
    print("| Scenario | Model | Mode | Trials | Head correct | Tasks committed | First-try commits | Attempts per task "
          "| Wall s | Speedup vs serial | Exec calls | LLM cost $ |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for (sc, model, mode), rs in sorted(groups.items(), key=lambda kv: (kv[0][0], kv[0][1], order[kv[0][2]])):
        n = len(rs)
        tasks = sum(r["n_tasks"] for r in rs)
        serial = groups.get((sc, model, "serial"))
        speed = "-"
        if serial and mode != "serial":
            speed = f"{statistics.mean(r['wall_s'] for r in serial) / statistics.mean(r['wall_s'] for r in rs):.2f}x"
        print(f"| {sc} | {model} | {mode} | {n} | {pct(sum(r['correct'] for r in rs), n)} "
              f"| {pct(sum(r['committed'] for r in rs), tasks)} | {pct(sum(r['first_try'] for r in rs), tasks)} "
              f"| {fmt([r['attempts'] / r['n_tasks'] for r in rs], 2)} | {fmt([r['wall_s'] for r in rs])} | {speed} "
              f"| {fmt([r['exec_calls'] for r in rs], 0)} | {fmt([r['llm_cost_usd'] for r in rs], 3)} |")
    print("\nProportions show a 95% Wilson interval; means show a 95% t-interval half-width.")
    fails = defaultdict(lambda: defaultdict(int))
    for key, rs in groups.items():
        for r in rs:
            for name, v in r["checks"].items():
                if v is not True:
                    fails[key][name] += 1
    if fails:
        print("\nFailed acceptance checks (count of trials):")
        for key in sorted(fails, key=lambda k: (k[0], k[1], order[k[2]])):
            print(f"- {key[0]} / {key[1]} / {key[2]}: " + ", ".join(f"{n} x{c}" for n, c in sorted(fails[key].items())))
    if errors:
        print("\nTrials that errored (excluded): " + ", ".join(f"{k[1]}/{k[2]} x{v}" for k, v in errors.items()))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "evals/results.jsonl")
