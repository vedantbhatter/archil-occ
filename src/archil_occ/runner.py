"""Run tasks as parallel optimistic transactions with retry on conflict."""
from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Callable

from .store import CommitResult, Store, Txn

Task = Callable[[Txn], object]


@dataclass
class Attempt:
    base_version: int
    result: CommitResult
    seconds: float
    info: object = None   # whatever the task returned (e.g. an AgentRun)
    trace_ok: bool = True


@dataclass
class TaskOutcome:
    name: str
    attempts: list[Attempt] = field(default_factory=list)

    @property
    def committed(self) -> bool:
        return bool(self.attempts) and self.attempts[-1].result.committed


def run_task(store: Store, name: str, task: Task, max_retries: int = 3) -> TaskOutcome:
    out = TaskOutcome(name)
    for _ in range(max_retries + 1):
        t0 = time.time()
        txn = store.begin()
        info = task(txn)
        res = store.commit(txn)
        out.attempts.append(Attempt(txn.base_version, res, time.time() - t0, info, txn.trace_ok))
        if res.committed:
            break
    return out


def run_parallel(store: Store, tasks: dict[str, Task], max_retries: int = 3,
                 workers: int | None = None) -> list[TaskOutcome]:
    """First finisher commits first; a conflicting task re-runs on the new head."""
    with ThreadPoolExecutor(max_workers=workers or len(tasks)) as pool:
        futs = [pool.submit(run_task, store, n, t, max_retries) for n, t in tasks.items()]
        return [f.result() for f in futs]
