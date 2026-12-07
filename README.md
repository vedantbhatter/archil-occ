# archil-occ (working name)

Optimistic transactions for Archil agent branches. N agents each work on a
copy-on-write branch of one disk; a branch commits back only if nothing it
**read or wrote** was changed by a branch that committed first. Conflicting
work is re-run on the new head.

Status (Dec 6): steps 1-4 of the design work end to end on live Archil with
scripted shell tasks. No LLM agents, eval harness or results table yet.

## Run

```bash
export ARCHIL_API_KEY=...            # never commit this
uv sync
uv run pytest -q                     # validator + trace parser, offline
uv run python examples/demo.py       # live: ~30 exec calls, ~20 s
```

The demo runs five tasks in parallel. Three disjoint edits merge. `report`
reads `config.json` and writes only `report.txt`, so it has no write overlap
with `bump-rate`, yet it is aborted as a stale read and re-run. `manifest`
lists `src/` and is aborted as a phantom when another task adds `src/c.py`.

## How it uses Archil

| Step | Archil primitive |
|---|---|
| Head version | `archil checkpoints create` on the root disk, run inside an exec |
| Fork | `disk.create_branch(name, from_checkpoint)`; each branch has its own disk id |
| Run | `archil.exec` on the branch id, mounted with `queue_ms` so rename/unlink work |
| Read set | `strace -f -y` around the command, reduced in the VM by `vm/occ_vm.py`; strace lives on a shared read-only tools disk mounted next to the branch |
| Write set | `GET /api/disks/{id}/checkpoints/start/diff/end?branch=...` |
| Commit | one exec mounting head + branch (read-only), replay the write set, checkpoint |

## Validation rule

`src/archil_occ/validate.py`. For a transaction based on version s, against
every write set committed after s:

- **stale-read**: it read or stat'ed a path that was changed or removed.
- **phantom**: a lookup that failed with ENOENT now succeeds, or a directory it
  listed gained or lost a child.
- **write-write**: both changed the same path, or one removed an ancestor of
  the other's write. Two mkdirs of the same directory commute.

Ignore patterns (e.g. `node_modules`, `__pycache__`) are excluded from checks
and are last-writer-wins.

## Known limits

- Commit is not crash-atomic: if the apply exec dies midway the root holds a
  partial write set and the store refuses to continue. A head pointer to
  (branch, checkpoint) would fix this without needing a rollback API.
- No content hashes: two branches writing identical bytes still conflict.
- Symlinks are not resolved when matching paths.
- The commit log lives in memory; a store cannot be reopened yet.
- Reads through mmap of an already-open fd are covered (open is traced), but
  anything that bypasses the mount path is not.
- Every run creates a disk and branches; Archil cannot delete branches yet.
