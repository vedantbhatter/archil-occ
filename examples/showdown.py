"""The same seven LLM agents, merged two ways.

    uv run python examples/showdown.py [--model anthropic/claude-haiku-5.5]

Six agents each change one package of a small monorepo. A seventh writes
docs/INDEX.md listing every public function of every package.

Run 1 merges branches on write sets only, the way a file-copy merge would.
Run 2 validates read sets and rebases a conflicting agent onto the new head.

Needs ARCHIL_API_KEY and OPENROUTER_API_KEY. Costs a few cents with the default model.
"""
import argparse
import pathlib
import sys
import threading
import time
import uuid

import archil

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "evals"))
from run_eval import run_checks  # noqa: E402
from scenarios import SCENARIOS  # noqa: E402

from archil_occ import Store, agent_task, run_parallel  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--model", default="anthropic/claude-haiku-5.5")
ap.add_argument("--keep-disks", action="store_true")
args = ap.parse_args()
sc = SCENARIOS["mono"]
lock = threading.Lock()


def short(writes):
    files = [w.path for w in writes if w.kind != "directory" and "__pycache__" not in w.path]
    names = files[:1] + [f.rsplit("/", 1)[-1] for f in files[1:3]]
    return ", ".join(names) + (f" +{len(files) - 3}" if len(files) > 3 else "")


def run(title, check_reads):
    print(f"\n== {title} ==")
    store = Store.create(f"occ-showdown-{uuid.uuid4().hex[:8]}", ignore=sc["ignore"], check_reads=check_reads)
    try:
        store.init(seed_dir=sc["seed_dir"])
        t0 = time.time()

        def on_attempt(name, a):
            r = a.result
            with lock:
                stamp = f"  +{time.time() - t0:5.1f}s  {name:9s}"
                if r.committed:
                    how = "resumed on" if a.kind == "resume" else "base"
                    print(f"{stamp} COMMIT v{r.version}  ({how} v{a.base_version})  {short(r.writes)}", flush=True)
                else:
                    c = r.conflicts[0]
                    more = f" (+{len(r.conflicts) - 1} more)" if len(r.conflicts) > 1 else ""
                    print(f"{stamp} CONFLICT   {c.reason}: read {c.path}, changed by v{c.committed_version}{more}",
                          flush=True)
                    print(f"{'':21s}-> rebase onto the new head, show the agent the diff, resume", flush=True)

        store.on_attempt = on_attempt
        kw = {"test_cmd": sc["test_cmd"], "test_note": sc["test_note"]}
        tasks = {n: agent_task(p, model=args.model, **kw) for n, p in sc["tasks"].items()}
        print(f"  7 agents, 7 branches of {store.disk_id}, model {args.model}")
        outcomes = run_parallel(store, tasks)
        wall = time.time() - t0

        checks = run_checks(store, sc["checks"])
        idx = next(o for o in outcomes if o.name == "index")
        v = idx.attempts[-1].result.version
        checks["index"] = run_checks(store, sc["checks_at_commit"], version=v)["index"] if idx.committed else "never committed"
        bad = {k: m for k, m in checks.items() if m is not True}
        cost = sum(r.cost_usd for r in {id(a.info): a.info for o in outcomes for a in o.attempts}.values())
        print(f"\n  {sum(o.committed for o in outcomes)}/7 committed in {wall:.0f}s, "
              f"{store.stats.exec_calls} exec calls, LLM ${cost:.3f}")
        print(f"  acceptance checks: {len(checks) - len(bad)}/{len(checks)} pass")
        for k, m in bad.items():
            print(f"  FAIL {k}: docs/INDEX.md, as committed at v{v}, is {m.split(': ', 1)[-1]}" if k == "index"
                  else f"  FAIL {k}: {m}")
        print("  RESULT: " + ("CONSISTENT" if not bad else "INCONSISTENT (no serial order of these agents produces this tree)"))
        return not bad
    finally:
        if not args.keep_disks:
            archil.get_disk(store.disk_id).delete()


a = run("Run 1: file-copy merge (write sets only)", check_reads=False)
b = run("Run 2: optimistic transactions (read sets + write sets, rebase and resume)", check_reads=True)
print(f"\nfile-copy merge: {'consistent' if a else 'INCONSISTENT'}    optimistic transactions: {'consistent' if b else 'INCONSISTENT'}")
