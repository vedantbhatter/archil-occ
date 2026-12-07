import threading

from archil_occ.runner import run_task
from archil_occ.store import CommitResult
from archil_occ.validate import Conflict


class FakeTxn:
    def __init__(self, base):
        self.base_version, self.trace_ok = base, True


class FakeStore:
    """Commit results are scripted; records the order of calls."""
    def __init__(self, results):
        self.results, self.calls, self.version = list(results), [], 0
        self.resume_lock = threading.Lock()

    def begin(self):
        self.calls.append("begin")
        return FakeTxn(self.version)

    def rebase(self, txn):
        assert self.resume_lock.locked()
        self.calls.append("rebase")
        return FakeTxn(self.version), "DELTA"

    def commit(self, txn):
        conflicts = self.results.pop(0)
        self.calls.append("commit")
        return CommitResult(not conflicts, None if conflicts else 1, conflicts, [], 0)


class Resumable:
    def __init__(self):
        self.seen = []

    def __call__(self, txn):
        return {"runs": 1}

    def resume(self, txn, info, delta):
        self.seen.append(delta)
        return info


STALE = [Conflict("stale-read", "a", "a", "modified", 1)]
WW = [Conflict("write-write", "a", "a", "modified", 1)]


def test_stale_read_resumes_instead_of_rerunning():
    store, task = FakeStore([STALE, []]), Resumable()
    out = run_task(store, "t", task)
    assert [a.kind for a in out.attempts] == ["run", "resume"] and out.committed
    assert store.calls == ["begin", "commit", "rebase", "commit"] and task.seen == ["DELTA"]


def test_write_write_and_plain_tasks_rerun():
    store = FakeStore([WW, []])
    assert [a.kind for a in run_task(store, "t", Resumable()).attempts] == ["run", "run"]
    store = FakeStore([STALE, []])
    assert [a.kind for a in run_task(store, "t", lambda txn: None).attempts] == ["run", "run"]
    store = FakeStore([STALE, []])
    assert [a.kind for a in run_task(store, "t", Resumable(), on_conflict="rerun").attempts] == ["run", "run"]


def test_gives_up_after_max_retries():
    out = run_task(FakeStore([STALE] * 3), "t", Resumable(), max_retries=2)
    assert len(out.attempts) == 3 and not out.committed


def test_rebase_impossible_falls_back_to_rerun():
    from archil_occ.store import RebaseImpossible
    store = FakeStore([STALE, []])
    def boom(txn):
        raise RebaseImpossible("ww")
    store.rebase = boom
    out = run_task(store, "t", Resumable())
    assert [a.kind for a in out.attempts] == ["run", "run"] and out.committed
