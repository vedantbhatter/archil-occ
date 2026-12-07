"""Five LLM agents on one repo, as parallel optimistic transactions.

    uv run python examples/agents.py [--model anthropic/claude-haiku-5.5] [--serial]

Needs ARCHIL_API_KEY and OPENROUTER_API_KEY. Prints exec-call and token spend.
"""
import argparse
import pathlib
import time

from archil_occ import Store, agent_task, run_parallel, run_task

TASKS = {
    "discount": "Add a function `discount(cents, pct)` to shop/pricing.py that returns the price after "
                "taking `pct` percent off, rounded to the nearest cent, and raises ValueError unless "
                "0 <= pct <= 100. Add tests for it to tests/test_pricing.py.",
    "restock":  "Add a method `restock(item, qty)` to Inventory in shop/inventory.py that increases the "
                "stock of an item (creating it if missing) and raises ValueError if qty <= 0. Add tests "
                "to tests/test_inventory.py.",
    "cart-bug": "Cart.subtotal() in shop/cart.py ignores quantity. Fix it and add a regression test to "
                "tests/test_cart.py.",
    "tax":      "Sales tax is changing from 8% to 10%. Update config.json and the mention in README.md.",
    "api-docs": "Write docs/API.md documenting every public function, class and method in the shop/ "
                "package (one line each, with its signature), plus the current sales tax rate.",
}

ap = argparse.ArgumentParser()
ap.add_argument("--model", default="anthropic/claude-sonnet-5.5")
ap.add_argument("--serial", action="store_true", help="baseline: one task at a time on the head")
ap.add_argument("--mode", default="resume", choices=["resume", "rerun", "write-only"],
                help="resume: rebase and resume on read conflicts; rerun: strict abort and re-run; "
                     "write-only: ignore read sets (file-copy merge baseline)")
ap.add_argument("--only", nargs="*", help="run a subset of task names")
args = ap.parse_args()

tasks = {n: agent_task(p, model=args.model) for n, p in TASKS.items() if not args.only or n in args.only}
seed = pathlib.Path(__file__).parent / "shop_seed"

t0 = time.time()
store = Store.create(f"occ-agents-{int(t0)}", ignore=["__pycache__", "*.pyc"],
                     check_reads=args.mode != "write-only")
store.init(seed_dir=str(seed))
print(f"disk {store.disk_id}  mode {args.mode}  model {args.model}  setup {time.time() - t0:.1f}s")

t1 = time.time()
if args.serial:
    outcomes = [run_task(store, n, t) for n, t in tasks.items()]
else:
    outcomes = run_parallel(store, tasks, on_conflict="rerun" if args.mode == "rerun" else "resume")
wall = time.time() - t1

cost = tokens = 0
for o in outcomes:
    g = o.attempts[-1].info  # a resumed AgentRun accumulates across attempts
    seen = set()
    for a in o.attempts:
        if id(a.info) not in seen:
            seen.add(id(a.info))
            cost += a.info.cost_usd
            tokens += a.info.prompt_tokens + a.info.completion_tokens
    for i, a in enumerate(o.attempts):
        r, g = a.result, a.info
        status = f"COMMIT v{r.version}" if r.committed else "ABORT"
        writes = [f"{w.change[0].upper()} {w.path}" for w in r.writes if "__pycache__" not in w.path]
        print(f"{o.name:9s} try {i + 1} {a.kind:6s} base v{a.base_version} {status:10s} {a.seconds:5.1f}s "
              f"steps={g.steps} cmds={g.tool_calls} reads={r.n_reads} trace_ok={a.trace_ok} done={g.finished}\n"
              f"{'':12s}writes={writes}")
        for c in r.conflicts[:6]:
            print(f"{'':12s}-> {c}")
        if len(r.conflicts) > 6:
            print(f"{'':12s}-> ... {len(r.conflicts) - 6} more")

print(f"\nwall {wall:.1f}s  attempts {sum(len(o.attempts) for o in outcomes)}  "
      f"exec calls {store.stats.exec_calls}  llm tokens {tokens}  llm cost ${cost:.4f}")
check = store.read_head("PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -q 2>&1 | tail -4; "
                        "echo ---; cat config.json; echo ---; cat docs/API.md 2>/dev/null")
print(check.stdout)
