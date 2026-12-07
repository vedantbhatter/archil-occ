"""Run the eval matrix and append one JSON line per trial.

    uv run python evals/run_eval.py --models anthropic/claude-haiku-5.5 --trials 3

Modes:
  serial      one task at a time on the head (always consistent; the wall-clock baseline)
  write-only  parallel, merge on write sets only (what a file-copy merge does)
  strict      parallel, read+write validation, abort and re-run on any conflict
  resume      parallel, read+write validation, rebase and resume on read conflicts

Re-running skips trials already present in the output file.
"""
import argparse
import base64
import json
import pathlib
import time
import traceback
import uuid

import archil

from archil_occ import Store, agent_task, run_parallel, run_task
from scenarios import SCENARIOS

MODES = ["serial", "write-only", "strict", "resume"]

CHECK_RUNNER = """
import json, sys, base64, os
sys.dont_write_bytecode = True
sys.path.insert(0, os.getcwd())
checks = json.loads(base64.b64decode(sys.argv[1]))
out = {}
for name, src in checks.items():
    try:
        exec(src, {"__name__": "check"})
        out[name] = True
    except BaseException as e:
        out[name] = "%s: %s" % (type(e).__name__, str(e)[:200])
print("CHECKS " + json.dumps(out))
"""


def run_checks(store, checks, version=None):
    b = base64.b64encode(json.dumps(checks).encode()).decode()
    runner = base64.b64encode(CHECK_RUNNER.encode()).decode()
    cmd = f"echo {runner} | base64 -d > /tmp/chk.py && python3 /tmp/chk.py {b}"
    r = store.read_head(cmd) if version is None else store.read_at(version, cmd)
    line = next((l for l in r.stdout.splitlines() if l.startswith("CHECKS ")), None)
    if line is None:
        return {k: f"check runner failed: {r.stdout[-200:]} {r.stderr[-200:]}" for k in checks}
    return json.loads(line[7:])


def run_trial(scenario_name, mode, model, trial, keep_disk=False):
    sc = SCENARIOS[scenario_name]
    rec = {"scenario": scenario_name, "mode": mode, "model": model, "trial": trial,
           "n_tasks": len(sc["tasks"]), "started": time.time()}
    store = None
    try:
        store = Store.create(f"occ-eval-{uuid.uuid4().hex[:12]}", ignore=sc["ignore"],
                             check_reads=mode != "write-only")
        store.init(seed_dir=sc["seed_dir"])
        kw = {k: sc[k] for k in ("test_cmd", "test_note") if k in sc}
        tasks = {n: agent_task(p, model=model, **kw) for n, p in sc["tasks"].items()}
        t0 = time.time()
        if mode == "serial":
            outcomes = [run_task(store, n, t) for n, t in tasks.items()]
        else:
            outcomes = run_parallel(store, tasks, on_conflict="rerun" if mode == "strict" else "resume")
        rec["wall_s"] = round(time.time() - t0, 2)

        runs, per_task, reasons = {}, {}, {}
        for o in outcomes:
            for a in o.attempts:
                runs[id(a.info)] = a.info
                for c in a.result.conflicts:
                    reasons[c.reason] = reasons.get(c.reason, 0) + 1
            per_task[o.name] = {
                "committed": o.committed, "attempts": len(o.attempts),
                "kinds": [a.kind for a in o.attempts],
                "first_try": o.attempts[0].result.committed,
                "finished": all(a.info.finished for a in o.attempts),
                "trace_ok": all(a.trace_ok for a in o.attempts),
            }
        rec.update(
            tasks=per_task,
            committed=sum(t["committed"] for t in per_task.values()),
            first_try=sum(t["first_try"] for t in per_task.values()),
            attempts=sum(t["attempts"] for t in per_task.values()),
            resumes=sum(k == "resume" for t in per_task.values() for k in t["kinds"]),
            reruns=sum(k == "run" for t in per_task.values() for k in t["kinds"][1:]),
            conflict_reasons=reasons,
            llm_steps=sum(r.steps for r in runs.values()),
            prompt_tokens=sum(r.prompt_tokens for r in runs.values()),
            completion_tokens=sum(r.completion_tokens for r in runs.values()),
            llm_cost_usd=round(sum(r.cost_usd for r in runs.values()), 5),
            exec_calls=store.stats.exec_calls, api_calls=store.stats.api_calls,
        )
        checks = run_checks(store, sc["checks"])
        for name, src in sc.get("checks_at_commit", {}).items():
            o = next(o for o in outcomes if o.name == name)
            if o.committed:
                v = o.attempts[-1].result.version
                per_task[name]["commit_version"] = v
                checks[name] = run_checks(store, {name: src}, version=v)[name]
            else:
                checks[name] = "never committed"
        rec["checks"] = checks
        rec["checks_passed"] = sum(v is True for v in checks.values())
        rec["correct"] = all(v is True for v in checks.values())
    except Exception as e:
        rec["error"] = f"{type(e).__name__}: {e}"[:500]
        rec["traceback"] = traceback.format_exc()[-1500:]
    finally:
        if store is not None:
            rec["disk_id"] = store.disk_id
            if not keep_disk:
                try:
                    archil.get_disk(store.disk_id).delete()
                    rec["disk_deleted"] = True
                except Exception as e:
                    rec["disk_deleted"] = f"{type(e).__name__}: {e}"[:200]
    return rec


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", nargs="+", required=True)
    ap.add_argument("--modes", nargs="+", default=MODES, choices=MODES)
    ap.add_argument("--scenario", default="shop", choices=list(SCENARIOS))
    ap.add_argument("--trials", type=int, default=5)
    ap.add_argument("--out", default="evals/results.jsonl")
    ap.add_argument("--keep-disks", action="store_true")
    ap.add_argument("--budget-usd", type=float, default=5.0, help="stop when this run's LLM spend passes this")
    args = ap.parse_args()

    out = pathlib.Path(args.out)
    done = set()
    if out.exists():
        for line in out.read_text().splitlines():
            r = json.loads(line)
            if "error" not in r:
                done.add((r["scenario"], r["mode"], r["model"], r["trial"]))
    spent = 0.0
    for trial in range(args.trials):          # interleave modes so drift over time hits all equally
        for model in args.models:
            for mode in args.modes:
                key = (args.scenario, mode, model, trial)
                if key in done:
                    continue
                if spent >= args.budget_usd:
                    raise SystemExit(f"budget ${args.budget_usd} reached (spent ${spent:.2f}); re-run to continue")
                rec = run_trial(args.scenario, mode, model, trial, args.keep_disks)
                spent += rec.get("llm_cost_usd", 0)
                with out.open("a") as f:
                    f.write(json.dumps(rec) + "\n")
                print(f"{model:32s} {mode:10s} #{trial} "
                      + (f"ERROR {rec['error'][:120]}" if "error" in rec else
                         f"committed {rec['committed']}/{rec['n_tasks']} first-try {rec['first_try']} "
                         f"attempts {rec['attempts']} checks {rec['checks_passed']}/{len(rec['checks'])} "
                         f"wall {rec['wall_s']}s execs {rec['exec_calls']} ${rec['llm_cost_usd']:.3f}")
                      + f"  [spent ${spent:.2f}]", flush=True)
