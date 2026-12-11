"""Run tasks as parallel optimistic transactions with retry on conflict."""
from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Callable

from .store import CommitResult, RebaseImpossible, Store, Txn

Task = Callable[[Txn], object]


@dataclass
class Attempt:
    base_version: int
    result: CommitResult
    seconds: float
    info: object = None   # whatever the task returned (e.g. an AgentRun)
    trace_ok: bool = True
    kind: str = "run"   # run | resume


@dataclass
class TaskOutcome:
    name: str
    attempts: list[Attempt] = field(default_factory=list)

    @property
    def committed(self) -> bool:
        return bool(self.attempts) and self.attempts[-1].result.committed


def run_task(store: Store, name: str, task: Task, max_retries: int = 3,
             on_conflict: str = "resume") -> TaskOutcome:
    """Run one task to commit.

    on_conflict="rerun":  every conflict discards the work and re-runs the task on the new head.
    on_conflict="resume": a read-only conflict (stale read / phantom) keeps the work: the
        transaction is rebased onto the new head and the task's `resume(txn, info, delta)` is
        asked to re-check it against what changed. Resumes are serialized so they cannot
        invalidate each other. Write-write conflicts, and tasks without a
        `resume` method, still re-run.
    """
    out = TaskOutcome(name)
    txn = info = None
    conflicts: list = []
    for _ in range(max_retries + 1):
        t0 = time.time()
        can_resume = (on_conflict == "resume" and txn is not None and hasattr(task, "resume")
                      and not any(c.reason == "write-write" for c in conflicts))
        if can_resume:
            # Resumers go one at a time. Each rebases onto a head that already contains every
            # earlier resumer's commit, so N conflicting tasks cost at most N resumes instead of
            # invalidating each other in rounds. First-run commits are not blocked by this lock.
            with store.resume_lock:
                try:
                    txn, delta = store.rebase(txn)
                except RebaseImpossible:
                    txn = None
                else:
                    info, kind = task.resume(txn, info, delta), "resume"
                    res = store.commit(txn)
        if txn is None or not can_resume:
            txn = store.begin()
            info, kind = task(txn), "run"
            res = store.commit(txn)
        out.attempts.append(Attempt(txn.base_version, res, time.time() - t0, info, txn.trace_ok, kind))
        if getattr(store, "on_attempt", None):
            store.on_attempt(name, out.attempts[-1])
        conflicts = res.conflicts
        if res.committed:
            break
    return out


def run_parallel(store: Store, tasks: dict[str, Task], max_retries: int = 3,
                 workers: int | None = None, on_conflict: str = "resume") -> list[TaskOutcome]:
    """First finisher commits first; a conflicting task re-runs on the new head."""
    with ThreadPoolExecutor(max_workers=workers or len(tasks)) as pool:
        futs = [pool.submit(run_task, store, n, t, max_retries, on_conflict) for n, t in tasks.items()]
        return [f.result() for f in futs]
