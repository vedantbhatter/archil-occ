"""Check the isolation level with randomized, deterministic transactions (no LLM).

    uv run python evals/isolation_test.py [--rounds 12] [--seed 1]

Each round runs eight small transactions concurrently, split across TWO independent
Store objects attached to the same disk (separate locks and logs, as two orchestrator
processes would be), so every commit goes through the branch-name compare-and-swap.

Every transaction is a deterministic function of the files it reads, so there is an
exact oracle: replay the committed transactions one at a time, in commit order, on an
in-memory model. If the real head equals the model, the concurrent run was equivalent
to that serial order. Any path that differs is an isolation anomaly.

Modes:
  write-only  first-committer-wins on write sets only. This is what a file-copy merge
              gives, and it is snapshot isolation: write skew and phantoms are allowed.
  occ         read + write validation (this project). Claims serializability.

This checks final-state equivalence to the commit order for these workloads. It is not
a general history checker in the sense of Jepsen's Elle.
"""
import argparse
import json
import random
import threading
import time
import uuid

import archil

from archil_occ import Store, run_parallel

N_ACCT = 4          # accounts used by transfers: total must stay constant
PY = "python3 -I -c"  # -I: do not put the working directory on sys.path


# ---- operations: (shell command, model function) --------------------------------------------

def transfer(i, j, amt):
    cmd = (f"""{PY} "x=int(open('acct/{i}').read()); y=int(open('acct/{j}').read())\nif x>={amt}:\n"""
           f""" open('acct/{i}','w').write(str(x-{amt})); open('acct/{j}','w').write(str(y+{amt}))" """)
    def model(s):
        x, y = int(s[f"acct/{i}"]), int(s[f"acct/{j}"])
        if x >= amt:
            s[f"acct/{i}"], s[f"acct/{j}"] = str(x - amt), str(y + amt)
    return cmd, model


def guarded_withdraw(pair, side, amt):
    """Withdraw from one half of a pair only if the pair's combined balance covers it.
    Reads both halves, writes one: the textbook write-skew shape."""
    me, other = f"pair/{pair}{side}", f"pair/{pair}{'b' if side == 'a' else 'a'}"
    cmd = (f"""{PY} "x=int(open('{me}').read()); y=int(open('{other}').read())\nif x+y>={amt}:\n"""
           f""" open('{me}','w').write(str(x-{amt}))" """)
    def model(s):
        x, y = int(s[me]), int(s[other])
        if x + y >= amt:
            s[me] = str(x - amt)
    return cmd, model


def total(name):
    """Derived data: write the sum of all accounts to a new file."""
    cmd = (f"""{PY} "open('derived/{name}','w').write(str(sum(int(open('acct/%d'%i).read()) """
           f"""for i in range({N_ACCT}))))" """)
    def model(s):
        s[f"derived/{name}"] = str(sum(int(s[f"acct/{i}"]) for i in range(N_ACCT)))
    return cmd, model


def weighted(name):
    """Derived data that is NOT constant under transfers, so a stale read is visible."""
    cmd = (f"""{PY} "open('derived/{name}','w').write(str(sum((i+1)*int(open('acct/%d'%i).read()) """
           f"""for i in range({N_ACCT}))))" """)
    def model(s):
        s[f"derived/{name}"] = str(sum((i + 1) * int(s[f"acct/{i}"]) for i in range(N_ACCT)))
    return cmd, model


def flag(name):
    cmd = f"echo 1 > flags/{name}"
    def model(s):
        s[f"flags/{name}"] = "1"
    return cmd, model


def count_flags(name):
    """Depends on a directory listing: invalidated by a concurrent create (phantom)."""
    cmd = f"""{PY} "import os; open('derived/{name}','w').write(str(len([f for f in os.listdir('flags') if f[0]!='.'])))" """
    def model(s):
        s[f"derived/{name}"] = str(sum(1 for k in s if k.startswith("flags/")))
    return cmd, model


def make_round(r, rng):
    a, b, c, d = rng.sample(range(N_ACCT), 4)
    return {
        f"r{r}-skew-a":  guarded_withdraw(r, "a", 150),
        f"r{r}-skew-b":  guarded_withdraw(r, "b", 150),
        f"r{r}-xfer1":   transfer(a, b, rng.randint(1, 40)),
        f"r{r}-xfer2":   transfer(c, d, rng.randint(1, 40)),
        f"r{r}-total":   total(f"total{r}"),
        f"r{r}-weight":  weighted(f"weight{r}"),
        f"r{r}-flag":    flag(f"f{r}"),
        f"r{r}-count":   count_flags(f"count{r}"),
    }


def seed_cmd(rounds):
    lines = ["mkdir -p acct pair flags derived", "touch flags/.keep derived/.keep"]
    lines += [f"echo 100 > acct/{i}" for i in range(N_ACCT)]
    for r in range(rounds):
        lines += [f"echo 100 > pair/{r}a", f"echo 100 > pair/{r}b"]
    return "\n".join(lines)


def initial_model(rounds):
    s = {f"acct/{i}": "100" for i in range(N_ACCT)}
    for r in range(rounds):
        s[f"pair/{r}a"] = s[f"pair/{r}b"] = "100"
    return s


def as_task(cmd):
    def task(txn):
        r = txn.exec(cmd)
        assert r.exit_code == 0, (cmd, r.stderr)
    return task


def run_mode(mode, rounds, seed):
    rng = random.Random(seed)
    a = Store.create(f"occ-iso-{uuid.uuid4().hex[:10]}", check_reads=mode == "occ")
    try:
        a.init(seed_cmd(rounds))
        b = Store.open(a.disk_id, a.prefix, check_reads=mode == "occ")   # a second orchestrator
        model, order = initial_model(rounds), []
        t0 = time.time()
        attempts = commits = 0
        for r in range(rounds):
            ops = make_round(r, rng)
            names = list(ops)
            half = {s: {n: as_task(ops[n][0]) for n in names[i::2]} for i, s in ((0, a), (1, b))}
            outs = {}
            threads = [threading.Thread(target=lambda s=s, t=t: outs.__setitem__(id(s), run_parallel(
                s, t, max_retries=12, on_conflict="rerun"))) for s, t in half.items()]
            [t.start() for t in threads]; [t.join() for t in threads]
            for o in outs[id(a)] + outs[id(b)]:
                attempts += len(o.attempts)
                if o.committed:
                    commits += 1
                    order.append((o.attempts[-1].result.version, o.name, ops[o.name][1]))
        wall = time.time() - t0
        order.sort()
        versions = [v for v, _, _ in order]
        for _, _, fn in order:
            fn(model)                                    # the serial oracle, in commit order
        a.sync()
        raw = a.read_head("find acct pair flags derived -type f ! -name .keep | sort | xargs grep -H .").stdout
        actual = dict(line.split(":", 1) for line in raw.splitlines())
        diff = sorted(k for k in set(model) | set(actual) if model.get(k) != actual.get(k))
        skew = [r for r in range(rounds) if int(actual[f"pair/{r}a"]) + int(actual[f"pair/{r}b"]) < 0]
        return {
            "mode": mode, "rounds": rounds, "seed": seed, "transactions": rounds * 8, "committed": commits,
            "attempts": attempts, "aborts": attempts - commits,
            "versions_unique_and_dense": versions == list(range(1, len(versions) + 1)),
            "paths_differing_from_serial_replay": len(diff), "differing_paths": diff[:40],
            "write_skew_pairs_violated": len(skew),
            "account_total": sum(int(actual[f"acct/{i}"]) for i in range(N_ACCT)),
            "zero_copy_commits": a.stats.fast_commits + b.stats.fast_commits,
            "merge_commits": a.stats.merge_commits + b.stats.merge_commits,
            "wall_s": round(wall, 1), "exec_calls": a.stats.exec_calls + b.stats.exec_calls,
            "serializable": not diff,
        }
    finally:
        archil.get_disk(a.disk_id).delete()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--rounds", type=int, default=12)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--modes", nargs="+", default=["write-only", "occ"])
    args = ap.parse_args()
    results = []
    for mode in args.modes:
        r = run_mode(mode, args.rounds, args.seed)
        results.append(r)
        print(f"{mode:10s} {r['committed']}/{r['transactions']} committed, {r['aborts']} retries, "
              f"write-skew pairs violated {r['write_skew_pairs_violated']}/{r['rounds']}, "
              f"paths differing from serial replay {r['paths_differing_from_serial_replay']}  "
              f"-> {'SERIALIZABLE' if r['serializable'] else 'NOT SERIALIZABLE'}", flush=True)
        if r["differing_paths"]:
            print("           differing:", ", ".join(r["differing_paths"][:12]), flush=True)
    json.dump(results, open(f"evals/results/isolation_seed{args.seed}.json", "w"), indent=1)
