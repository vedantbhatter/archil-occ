"""Kill a commit at every step and check the head is never left half-written.

    uv run python evals/crash_test.py

For each fault point: T1 commits, then T2 (three files, forked before T1) starts to
commit and "crashes". A fresh Store.open() then plays the restarted process. The head
it sees must be exactly the tree after T1, or exactly the tree after T1 and T2, never
a mix; and a new transaction must still be able to commit.
"""
import json
import sys
import time
import uuid

import archil

from archil_occ import SimulatedCrash, Store

SEED = "echo 1 > a; echo 1 > b; echo 1 > c"
DUMP = "grep -H . * | sort | tr '\\n' ' '"
AFTER_T1 = "a:2 b:1 c:1"
AFTER_T2 = "a:2 b:2 c:2 d:new"


def sh(txn, cmd):
    r = txn.exec(cmd)
    assert r.exit_code == 0, r.stderr


def run_case(point, fast):
    store = Store.create(f"occ-crash-{uuid.uuid4().hex[:10]}")
    store.init(SEED)
    try:
        if fast:   # T2 forks from the head that T1 produced: the zero-copy path
            t1 = store.begin(); sh(t1, "echo 2 > a"); assert store.commit(t1).committed
            t2 = store.begin(); sh(t2, "echo 2 > b; echo 2 > c; echo new > d")
        else:      # T2 forked before T1 committed: its write set must be replayed
            t2 = store.begin(); sh(t2, "echo 2 > b; echo 2 > c; echo new > d")
            t1 = store.begin(); sh(t1, "echo 2 > a"); assert store.commit(t1).committed
        store.fault = point
        crashed = False
        try:
            store.commit(t2)
        except SimulatedCrash:
            crashed = True

        restarted = Store.open(store.disk_id, store.prefix)       # the "new process"
        seen = restarted.read_head(DUMP).stdout.strip()
        expect = AFTER_T2 if point == "after_cas" else AFTER_T1
        t3 = restarted.begin(); sh(t3, "echo 3 > e")
        live = restarted.commit(t3).committed
        final = restarted.read_head(DUMP).stdout.strip()
        ok = crashed and seen == expect and seen in (AFTER_T1, AFTER_T2) and live and final == seen + " e:3"
        return {"point": point, "path": "zero-copy" if fast else "merge", "crashed": crashed,
                "head_version_after_restart": restarted.version - 1, "head_after_restart": seen,
                "expected": expect, "atomic": seen in (AFTER_T1, AFTER_T2), "next_commit_ok": live, "pass": ok}
    finally:
        archil.get_disk(store.disk_id).delete()


if __name__ == "__main__":
    cases = [(p, False) for p in Store.FAULT_POINTS] + [("after_replay", True), ("after_cas", True)]
    results = []
    for point, fast in cases:
        t0 = time.time()
        r = run_case(point, fast)
        results.append(r)
        print(f"{r['path']:9s} crash at {point:14s} -> head v{r['head_version_after_restart']} "
              f"[{r['head_after_restart']}]  atomic={r['atomic']} next-commit={r['next_commit_ok']} "
              f"{'PASS' if r['pass'] else 'FAIL'}  ({time.time() - t0:.0f}s)", flush=True)
    json.dump(results, open("evals/results/crash_test.json", "w"), indent=1)
    print(f"\n{sum(r['pass'] for r in results)}/{len(results)} passed")
    sys.exit(0 if all(r["pass"] for r in results) else 1)
