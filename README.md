# archil-occ

Optimistic transactions for agents sharing one [Archil](https://archil.com) disk.

Several agents work on the same file tree at once, each on its own copy-on-write
branch. A branch is committed back only if nothing it **read or wrote** was
changed by a branch that committed first. When that check fails, the agent's work
is rebased onto the new head and the agent is shown what changed underneath it,
instead of being thrown away.

Built for the Archil Holiday Hackathon (Dec 2026).

**Demo video (2.5 minutes): https://youtu.be/BfPhK2cYS8E**

## Why

Archil's checkpoints and branches diverge and never rejoin. The obvious way to
rejoin them is to copy each branch's changed files back. That is wrong whenever
one agent's output depends on a file another agent changed: the two never write
the same path, so a file-copy merge sees no conflict and commits a result that
no serial order of the agents could have produced.

Three results, all measured on live Archil:

- **Isolation.** A file-copy merge is snapshot isolation. On 288 randomized
  transactions it produced write skew in 36 of 36 pairs built to expose it and
  left 86 paths different from any serial execution. With read-set validation,
  the same 288 transactions matched the serial result exactly, with zero
  differing paths.
- **Atomicity.** A commit is one Archil API call. A commit killed at any of five
  points leaves the head whole, and the next commit succeeds (7 of 7 crash cases).
- **Agents.** With LLM agents, the file-copy merge committed an inconsistent
  result in 45 of 45 trials; validating read sets and resuming on conflict was
  correct in 45 of 45, and 2.3x to 2.9x faster than running the agents one at a
  time when most tasks were independent.

## Quickstart

Needs [uv](https://docs.astral.sh/uv/) and an Archil API key.

```bash
export ARCHIL_API_KEY=...        # never commit this
uv sync && uv run python examples/demo.py
```

That runs five scripted tasks in parallel on a fresh disk (about 25 exec calls,
15 seconds): three disjoint edits merge, one task is caught reading a file
another task changed, and one is caught listing a directory another task added a
file to. Both are re-run and commit.

The main demo uses LLM agents and also needs `OPENROUTER_API_KEY`. It runs the
same seven agents twice, merged by file copy and then as optimistic
transactions, and costs about two cents:

```bash
uv run python examples/showdown.py
```

```
== Run 1: file-copy merge (write sets only) ==
  + 12.7s  roman     COMMIT v6  (base v0)  pkgs/roman/roman.py, test_roman.py
  + 15.5s  index     COMMIT v7  (base v0)  docs/INDEX.md
  FAIL index: docs/INDEX.md, as committed at v7, is missing roman.from_roman
  RESULT: INCONSISTENT (no serial order of these agents produces this tree)

== Run 2: optimistic transactions (read sets + write sets, rebase and resume) ==
  + 12.6s  roman     COMMIT v6  (base v0)  pkgs/roman/roman.py, test_roman.py
  + 12.7s  index     CONFLICT   stale-read: read pkgs/duration/test_duration.py, changed by v1 (+11 more)
                     -> rebase onto the new head, show the agent the diff, resume
  + 23.3s  index     COMMIT v7  (resumed on v6)  docs/INDEX.md
  RESULT: CONSISTENT
```

(Excerpt of one real run.) The rest:

```bash
uv run python examples/agents.py --mode resume     # the high-conflict scenario
uv run python evals/run_eval.py --scenario mono --models anthropic/claude-haiku-5.5 --trials 1
uv run python evals/report.py evals/results/mono-sonnet-5.5.jsonl
uv run pytest -q                                   # offline tests: validator, tracer, runner
```

The two correctness tests need only the Archil key and no LLM:

```bash
uv run python evals/crash_test.py                 # kill a commit at every step
uv run python evals/isolation_test.py --rounds 12 # randomized serializability check
```

## How it uses Archil

| Step | Archil primitive |
|---|---|
| Head version N | a branch named `<prefix>-head-<N>`, created from the checkpoint that holds the tree |
| Fork | `disk.create_branch(name, from_checkpoint)`. Each branch gets its own disk id |
| Run | `archil.exec` on the branch id; every agent command is one exec in a fresh microVM |
| Read set | `strace -f -y` around the command, reduced inside the VM. strace lives on a shared read-only tools disk mounted beside the branch |
| Write set | the checkpoint diff API between a `start` and `end` checkpoint on the branch |
| Rebase | a new branch from the head; one exec mounts the old and new branch and replays the write set |
| Commit | `disk.create_branch("<prefix>-head-<N+1>", ...)`. Archil rejects a duplicate branch name, so this is a compare-and-swap |
| Commit log | the list of head branches; each one's write set is re-read with the diff API |
| Verify | acceptance checks run read-only on the exact branch a task committed |

Everything is disks, branches, checkpoints and exec. There are no sandboxes and no
state outside Archil: the commit log is the set of head branches.

## Design

### Transactions

Version N is a (branch, checkpoint) pair. `store.begin()` forks a branch from the
head's checkpoint. `txn.exec(cmd)` runs a command on the branch under strace.
`store.commit(txn)` checkpoints the branch, fetches its write set from the diff
API, validates, and publishes.

The agent never reports what it read. Its only tool is bash, and every bash call
goes through `txn.exec`, so the read set is recorded underneath it.

### Commit is a compare-and-swap on a branch name

Archil has no merge, no reset and no way to repoint a disk, so an earlier version
of this project copied each write set onto the live root and then checkpointed
it. A crash in the middle left the root half-written.

The commit now never touches anything shared:

1. **Validate** against every version committed since the transaction's base.
2. **Build the new tree off to the side.** If nothing was committed since the
   base, the transaction's own `end` checkpoint already is the new tree and
   nothing is copied. Otherwise fork a scratch branch from the head, replay the
   write set onto it, and checkpoint it.
3. **Publish** with one call: create the branch `<prefix>-head-<N+1>` from that
   checkpoint. Branch names are unique per disk and a duplicate is rejected with
   a 409, so of any number of concurrent committers exactly one creates the
   name. The loser re-reads the log, re-validates and retries.

Measured: 12 threads racing to create one branch name produced 1 success and 11
conflicts. A chain of 25 branches-of-branches showed no slowdown in fork, exec or
read latency.

Consequences:

- **Crash-atomic.** A crash before step 3 leaves unreferenced branches and an
  untouched head. Step 3 is a single request.
- **Durable log.** `Store.open(disk_id, prefix)` rebuilds the commit log by
  listing head branches and diffing each one's `start..end`.
- **No coordinator.** Several orchestrator processes can commit to one disk.
  The in-process lock only saves wasted work; it is not what makes commits safe.

### What counts as a read

The tracer (`src/archil_occ/vm/occ_vm.py`) reduces an strace log to four kinds of
observation, because "read a file" is not the only way to depend on the tree:

| Kind | Syscalls | Invalidated by |
|---|---|---|
| read | `open` for reading, `execve` | the path being modified or removed |
| stat | `stat`, `access`, `readlink` | the path being modified or removed |
| absent | any lookup that failed with `ENOENT` | the path being created |
| listdir | `getdents64` | a child being added or removed |

The last two are phantoms. A task that runs `ls src > MANIFEST` wrote only
`MANIFEST`, read no file's contents, and is still invalidated by someone adding
`src/c.py`.

### Validation

`src/archil_occ/validate.py`. A transaction based on version `s` is checked
against every write set committed after `s` (backward validation):

- **stale-read**: it read or stat'ed a path that was changed or removed, or whose
  ancestor was removed.
- **phantom**: an absent path now exists, or a listed directory gained or lost a
  child.
- **write-write**: both changed the same path, or one removed an ancestor of the
  other's write. Two `mkdir`s of the same directory commute.

Paths matching ignore patterns (`__pycache__`, `node_modules`, ...) are left out
of the checks and are last-writer-wins.

### Rebase and resume

Strict validation alone thrashes. A real agent runs the test suite, which reads
most of the repository, so nearly every commit invalidates everyone else. In the
high-conflict scenario strict mode needed 2.7 attempts per task and left 13 of
125 tasks uncommitted after three retries.

Most of those conflicts are real but not meaningful: the agent that added
`discount()` did read `cart.py` through the test run, but its work does not
depend on it. So on a read-only conflict the store:

1. forks a new branch from the current head,
2. replays the transaction's write set onto it (safe, since there is no
   write-write conflict),
3. computes a diff of what committed transactions changed in the paths this one
   observed,
4. resumes the same agent conversation with that diff and asks it to confirm or
   fix its work,
5. validates and commits again. The old read set carries over, so later commits
   can still invalidate it.

Write-write conflicts still discard the work and re-run.

Resumes run one at a time. Run in parallel they invalidate each other in rounds,
which costs O(n^2) attempts; serialized, n conflicting tasks cost at most n
resumes. First-run commits are not blocked by this.

## Correctness tests

Both run on live Archil with scripted transactions and no LLM.
Raw output: `evals/results/isolation_seed*.json`, `evals/results/crash_test.json`.

### Isolation

`evals/isolation_test.py` runs rounds of eight concurrent transactions, split
across **two independent `Store` objects on one disk** so every commit goes
through the compare-and-swap. The transactions are deterministic functions of
what they read:

| Transaction | Reads | Writes | Exposes |
|---|---|---|---|
| transfer | two accounts | both | lost update |
| guarded withdraw | both halves of a pair | one half | write skew |
| total / weighted sum | all accounts | a new file | stale derived data |
| create flag | nothing | a new file in `flags/` | (the phantom's cause) |
| count flags | the `flags/` listing | a new file | phantom |

Because they are deterministic there is an exact oracle: replay the committed
transactions one at a time, in commit order, on an in-memory model, and compare
the model with the real head. Any differing path is an anomaly.

3 seeds x 12 rounds, 288 transactions per mode:

| Mode | Committed | Aborts and retries | Write-skew pairs violated | Paths differing from serial replay | Runs equal to serial |
|---|---|---|---|---|---|
| write-only (file-copy merge) | 288/288 | 23 | 36 of 36 | 86 | 0 of 3 |
| read + write validation | 288/288 | 166 | 0 of 36 | 0 | 3 of 3 |

The file-copy merge is first-committer-wins on write sets, which is snapshot
isolation: it prevented lost updates (the account total stayed at 400 in every
run) and allowed write skew, stale derived data and phantoms. Read-set validation
removed all three, at the price of 166 retries against 23.

This checks final-state equivalence to the commit order for these workloads. It
is not a general history checker in the sense of Jepsen's Elle, and three runs
finding no anomaly is evidence, not proof.

### Crash safety

`evals/crash_test.py` kills a commit at each step (an exception injected in the
committer; for `mid_replay`, half the write set is copied first). A fresh
`Store.open()` then plays the restarted process.

| Commit path | Crash point | Head after restart | Whole? | Next commit |
|---|---|---|---|---|
| merge | before scratch branch | version before | yes | ok |
| merge | after scratch branch | version before | yes | ok |
| merge | halfway through replay | version before | yes | ok |
| merge | after replay, before publish | version before | yes | ok |
| merge | after publish | version after | yes | ok |
| zero-copy | before publish | version before | yes | ok |
| zero-copy | after publish | version after | yes | ok |

The crash is simulated in the orchestrator, not by killing an Archil exec or
the network mid-request.

## Agent results

Two scenarios, four modes, five trials per model and mode. 180 trials, about
9,300 exec calls. Full per-model table: [evals/RESULTS.md](evals/RESULTS.md).
Raw records: `evals/results/`.

| Mode | What it does |
|---|---|
| serial | one agent at a time on the head (baseline) |
| write-only | parallel, merge on write sets only (a file-copy merge) |
| strict | parallel, read+write validation, re-run on any conflict |
| resume | parallel, read+write validation, rebase and resume |

"Correct" means every task's hidden acceptance check passes and the test suite
passes. The cross-cutting task (write docs for the whole repo) is checked against
the committed state at its own commit version: docs only have to agree with what
was committed before them. Intervals are 95% Wilson intervals.

**shop**: 5 tasks on one small package; every agent runs the full test suite, so
almost everything conflicts. 5 models, 25 trials per mode.

| Mode | Correct | Tasks committed | First-try commits | Speedup vs serial | LLM cost vs serial |
|---|---|---|---|---|---|
| serial | 25/25 [87, 100] | 125/125 | 125/125 | 1x | 1x |
| write-only | 0/25 [0, 13] | 125/125 | 125/125 | 2.8x to 4.2x | 1.0x |
| strict | 12/25 [30, 67] | 112/125 | 25/125 | 0.8x to 1.2x | 2.9x |
| resume | 25/25 [87, 100] | 125/125 | 25/125 | 1.1x to 1.5x | 1.75x |

**mono**: 7 tasks on a monorepo of six independent packages; six tasks touch one
package each, one writes an index of all of them. 4 models, 20 trials per mode.

| Mode | Correct | Tasks committed | First-try commits | Speedup vs serial | LLM cost vs serial |
|---|---|---|---|---|---|
| serial | 20/20 [84, 100] | 140/140 | 140/140 | 1x | 1x |
| write-only | 0/20 [0, 16] | 140/140 | 140/140 | 3.6x to 5.1x | 1.0x |
| strict | 20/20 [84, 100] | 140/140 | 116/140 | 1.6x to 2.5x | 1.25x |
| resume | 20/20 [84, 100] | 140/140 | 118/140 | 2.3x to 2.9x | 1.28x |

Speedup ranges are across models (mean serial wall time over mean mode wall time).

These 180 trials were run on the earlier commit path (replay onto the root, then
checkpoint). Validation and rebase are unchanged; a one-trial pilot of both
scenarios on the new commit path gave the same pattern but the tables were not
re-measured.

Models, via OpenRouter: `anthropic/claude-sonnet-5.5`, `openai/gpt-5.6-terra`,
`qwen/qwen4-35b-a3b`, `deepseek/deepseek-v4.1-flash`, and on shop only
`z-ai/glm-5.3`. The pattern was the same for all of them.

### What the numbers do and do not show

- Write-only's 0% rests on one task per scenario. The other tasks pass their
  checks in write-only mode; the cross-cutting reader is the one that goes stale.
  The claim is "a file-copy merge is wrong whenever such a task exists", not
  "wrong for every task".
- Two small scenarios with five trials per cell. The intervals are wide.
- Wall times were measured with several models' runs sharing the machine and the
  Archil account, and resumes include time spent waiting for their turn.
- After a resume, correctness rests on the model reading the diff properly. It
  did in 45 of 45 trials here, including on the cheapest models, but nothing
  enforces it.

## Limits

- **The root disk is not the head.** Mounting the disk directly shows version 0.
  The current tree is on the newest head branch, which `store.read_head()`
  mounts. Archil cannot repoint a disk at a branch; see the note below.
- **Branches accumulate.** Each transaction, rebase and merge commit creates a
  branch, plus one head branch per version, and branches cannot be deleted
  individually. Reopening a store costs one diff per version.
- **Every version adds a level of branch-of-branch.** No slowdown was visible
  at depth 25; deeper chains were not measured.
- **No content hashes.** Two branches writing identical bytes to one path
  conflict.
- **Symlinks are not resolved** when matching read and write paths.
- **Tracing covers the mount path only**, through syscalls strace sees. An agent
  that remembers a file's contents in its own context and acts on it later is
  covered only by the original read.
- **One exec per agent command**, capped at 5 minutes and 100 KiB of command
  text. Large write sets are replayed in chunks.

## How I think Archil works, and where it pushes back

Observed while building this, with guesses marked as guesses.

- **A branch is a filesystem.** `create_branch` returns a `filesystem_id` that is
  a normal `dsk-...` id, usable anywhere a disk id is: exec, multi-disk exec,
  mounts. That one fact made the design possible. A commit is "mount two
  filesystems in one VM and copy", with no new machinery.
- **Checkpoints are cheap sequence points.** Creation takes tens of
  milliseconds regardless of content, and listings show a per-filesystem
  `nonce` that increases with writes. My guess is a log sequence number over a
  block-level copy-on-write store on object storage (the default mount is named
  `flat-blocks`), with a branch being a new log that starts from a parent's
  sequence number.
- **Diff is per branch.** Both checkpoints must be on the same branch, so a
  branch cannot be diffed against the checkpoint it was forked from. I take a
  `start` checkpoint on every new branch to get around that. If the guess above
  is right, "diff from fork point" should be cheap for Archil to offer.
- **Writers need a delegation for namespace changes.** On a default exec mount,
  creating and writing files works, but rename, unlink, chmod and hard links
  return a read-only error until the mount holds a checkout (`queue_ms`) or is
  mounted `conditional`. Agent mounts here use `queue_ms`, since each branch has
  exactly one writer.
- **Branch names are the only compare-and-swap.** There is no merge, no
  reset-to-checkpoint, no promote-branch and no branch delete, so nothing can
  atomically change what a disk "is". What Archil does guarantee is that a branch
  name is unique per disk, and that turned out to be enough to build an atomic
  commit and a durable log on. The cost is that the head lives on a branch, not
  on the disk people mount. The primitive that would close the gap is small:
  *atomically repoint a disk's root at a checkpoint of one of its branches*,
  ideally conditional on the current root. Then the merged tree is what every
  mount sees, and old branches could be collected.
- **Read sets belong in the file system.** strace in the guest works, but it
  costs a ptrace stop per syscall and a tools disk. Archil's FUSE client already
  sees every lookup, open and readdir on the mount. A per-mount "record the
  paths this session observed" switch would give exact read sets, including
  failed lookups, for close to nothing. With that and the root repoint above,
  exec-as-transaction could be a platform feature rather than a library.

## Layout

```
src/archil_occ/store.py      Store, Txn: fork, traced exec, diff, commit, rebase
src/archil_occ/validate.py   conflict rules
src/archil_occ/vm/occ_vm.py  runs in the microVM: strace reducer, write-set replay
src/archil_occ/agent.py      LLM agent loop with a single traced bash tool
src/archil_occ/runner.py     parallel tasks, retry, rebase-and-resume
evals/                       agent scenarios and harness, isolation test, crash test, results
examples/                    scripted demo, LLM agent demos, seed repos
docs/archil-notes.md         the Archil behaviour this relies on, as measured
```
