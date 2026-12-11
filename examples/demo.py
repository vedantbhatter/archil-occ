"""Five scripted 'agents' on one disk: three disjoint edits, one stale read, one phantom.

    ARCHIL_API_KEY=... uv run python examples/demo.py
"""
import time

from archil_occ import Store, run_parallel

SEED = r"""
mkdir -p src
echo '{"rate": 5}' > config.json
printf 'def a():\n    return 1\n' > src/a.py
printf 'def b():\n    return 2\n' > src/b.py
"""

def sh(cmd):
    def task(txn):
        r = txn.exec(cmd)
        assert r.exit_code == 0, (cmd, r.stdout, r.stderr)
    return task

TASKS = {
    # disjoint writers: all three should merge
    "edit-a":    sh("sed -i 's/return 1/return 10/' src/a.py"),
    "edit-b":    sh("sed -i 's/return 2/return 20/' src/b.py && printf 'def c():\\n    return 3\\n' > src/c.py"),
    "bump-rate": sh("""sed -i 's/"rate": 5/"rate": 7/' config.json"""),
    # reads config.json, writes only report.txt -> no write overlap with bump-rate, but a stale read
    "report":    sh("""sleep 4; rate=$(grep -o '[0-9]\\+' config.json); echo "total=$((rate * 100))" > report.txt"""),
    # lists src/, writes only MANIFEST -> invalidated by edit-b adding src/c.py (phantom)
    "manifest":  sh("sleep 4; ls src > MANIFEST.txt"),
}

t0 = time.time()
store = Store.create(f"occ-demo-{int(t0)}")
store.init(SEED)
print(f"disk {store.disk_id}  prefix {store.prefix}  setup {time.time() - t0:.1f}s")

t1 = time.time()
outcomes = run_parallel(store, TASKS)
wall = time.time() - t1

for o in outcomes:
    for i, a in enumerate(o.attempts):
        r = a.result
        status = f"COMMIT v{r.version}" if r.committed else "ABORT"
        print(f"{o.name:10s} try {i + 1} base v{a.base_version} {status:10s} "
              f"reads={r.n_reads:3d} writes={[f'{w.change[0].upper()} {w.path}' for w in r.writes]} {a.seconds:.1f}s")
        for c in r.conflicts:
            print(f"{'':14s}-> {c}")

print(f"\nwall {wall:.1f}s  exec calls {store.stats.exec_calls}  api calls {store.stats.api_calls}  "
      f"zero-copy commits {store.stats.fast_commits}  merge commits {store.stats.merge_commits}")
print(store.read_head("grep -H . config.json report.txt MANIFEST.txt src/*.py").stdout)
