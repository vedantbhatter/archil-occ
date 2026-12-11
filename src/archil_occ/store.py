"""Optimistic transactions over an Archil disk.

The head is not the root disk's live state. Version N is a (branch, checkpoint)
pair, and it becomes the head when a branch named `<prefix>-head-<N>` is created
from that checkpoint. Archil rejects a duplicate branch name, so creating that
branch is a compare-and-swap: it is the whole commit, it is atomic, and the list
of head branches is a durable commit log that any process can read back.

A transaction is a copy-on-write branch forked from a head checkpoint. Its read
set comes from strace inside each exec; its write set comes from Archil's
checkpoint diff between its `start` and `end` checkpoints.
"""
from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import shlex
import tarfile
import threading
import time
import uuid
from dataclasses import dataclass, field
from importlib import resources

import archil
import httpx
from archil._regions import resolve_base_url

from .validate import Change, Conflict, ReadSet, validate

W = "/mnt/archil/w"
TOOLS = "/mnt/archil/tools"
TOOLS_DISK_NAME = "occ-tools"
TOOLS_VERSION = "3"
DEFAULT_IGNORE = [".archil"]
MAX_CMD = 90_000  # Archil caps exec command input at 100 KiB


class OccError(RuntimeError):
    pass


class RebaseImpossible(OccError):
    """The transaction now has a write-write conflict with the head; its work must be redone."""


class NameTaken(OccError):
    """A branch with this name already exists (someone else won the compare-and-swap)."""


class SimulatedCrash(BaseException):
    """Raised by the fault-injection hook; a BaseException so nothing swallows it."""


@dataclass
class Stats:
    exec_calls: int = 0
    api_calls: int = 0
    exec_ms: int = 0
    fast_commits: int = 0   # zero-copy: the txn's own checkpoint became the head
    merge_commits: int = 0  # write set replayed onto a scratch branch of the head
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def add_exec(self, ms: int) -> None:
        with self._lock:
            self.exec_calls += 1
            self.exec_ms += ms

    def add_api(self) -> None:
        with self._lock:
            self.api_calls += 1

    def add_commit(self, fast: bool) -> None:
        with self._lock:
            if fast:
                self.fast_commits += 1
            else:
                self.merge_commits += 1


@dataclass
class ExecOutput:
    exit_code: int
    stdout: str
    stderr: str


@dataclass
class CommitResult:
    committed: bool
    version: int | None
    conflicts: list[Conflict]
    writes: list[Change]
    n_reads: int


def _b64(s: str) -> str:
    return base64.b64encode(s.encode()).decode()


@dataclass(frozen=True)
class Head:
    """Committed version N: the tree at `checkpoint` on `branch` (None = the root disk)."""
    version: int
    branch: str | None
    fs_id: str
    checkpoint: str


class Store:
    FAULT_POINTS = ("before_scratch", "after_scratch", "mid_replay", "after_replay", "after_cas")

    def __init__(self, disk_id: str, tools_disk_id: str, *, region: str | None = None,
                 ignore: list[str] | None = None, prefix: str | None = None, trace: bool = True,
                 check_reads: bool = True):
        self.region = region or os.environ.get("ARCHIL_REGION") or "aws-us-east-1"
        archil.configure(region=self.region)
        self.disk_id = disk_id
        self.tools_disk_id = tools_disk_id
        self.disk = archil.get_disk(disk_id)
        self.ignore = DEFAULT_IGNORE + list(ignore or [])
        self.prefix = prefix or "occ" + uuid.uuid4().hex[:6]
        self.trace = trace
        self.check_reads = check_reads  # False = write-set-only merge (baseline)
        self.version = -1
        self.heads: dict[int, Head] = {}
        self.log: list[tuple[int, list[Change]]] = []
        self.stats = Stats()
        self.on_attempt = None  # optional callback(task_name, Attempt) for live progress
        self.fault: str | None = None  # test hook: raise SimulatedCrash at this point of a commit
        # In-process only: saves wasted work when threads commit together. Correctness across
        # processes comes from the branch-name compare-and-swap, not from this lock.
        self._commit_lock = threading.Lock()
        self.resume_lock = threading.Lock()  # one rebase-and-resume at a time (see runner)
        self._http = httpx.Client(base_url=resolve_base_url(self.region), timeout=60,
                                  headers={"Authorization": f"Bearer {os.environ['ARCHIL_API_KEY']}"})

    # ---- setup -------------------------------------------------------------

    @classmethod
    def create(cls, name: str, **kw) -> "Store":
        """Create a fresh disk and start versioning it."""
        region = kw.get("region") or os.environ.get("ARCHIL_REGION") or "aws-us-east-1"
        archil.configure(region=region)
        tools = ensure_tools_disk(region)  # before creating the disk, so a failure here leaks nothing
        disk = archil.create_disk(name=name).disk
        return cls(disk.id, tools, **kw)

    @classmethod
    def open(cls, disk_id: str, prefix: str, **kw) -> "Store":
        """Attach to a disk another process (or an earlier run) is versioning under `prefix`.
        The commit log is rebuilt from the head branches stored in Archil."""
        region = kw.get("region") or os.environ.get("ARCHIL_REGION") or "aws-us-east-1"
        store = cls(disk_id, ensure_tools_disk(region), prefix=prefix, **kw)
        store.heads[0] = Head(0, None, disk_id, store._seed)
        store.version = 0
        try:
            store.disk.get_branch(store._head_name(0))
        except archil.ArchilApiError as e:
            raise OccError(f"no store with prefix {prefix!r} on {disk_id}: {e}") from e
        store.sync()
        return store

    @property
    def _seed(self) -> str:
        return f"{self.prefix}-seed"

    def _head_name(self, version: int) -> str:
        return f"{self.prefix}-head-{version}"

    @property
    def head(self) -> Head:
        return self.heads[self.version]

    def init(self, seed_command: str | None = None, seed_dir: str | None = None) -> None:
        """Optionally seed the root (a shell command or a local directory), then publish version 0."""
        cmd = f"cd {W} && archil checkpoints create {W} {self._seed}"
        if seed_dir:
            buf = io.BytesIO()
            with tarfile.open(fileobj=buf, mode="w:gz") as tar:
                tar.add(seed_dir, arcname=".", filter=lambda ti: None if "__pycache__" in ti.name else ti)
            seed_command = f"echo {base64.b64encode(buf.getvalue()).decode()} | base64 -d | tar xz --no-same-owner"
        if seed_command:
            cmd = f"cd {W} && ( {seed_command}\n) && archil checkpoints create {W} {self._seed}"
        r = self._exec(self.disk_id, cmd)
        if r.exit_code != 0:
            raise OccError(f"init failed: {r.stdout}\n{r.stderr}")
        self._create_branch(self._head_name(0), self._seed, None)
        self.heads[0] = Head(0, None, self.disk_id, self._seed)
        self.version = 0

    # ---- low-level ---------------------------------------------------------

    def _exec(self, disk_id: str, command: str, *, extra: dict | None = None, tools: bool = False):
        if len(command.encode()) > 100 * 1024:
            raise OccError("command exceeds Archil's 100 KiB exec input limit")
        disks = {"w": archil.ExecMountSpec(disk=disk_id, queue_ms=10_000)}
        if tools:
            disks["tools"] = archil.ExecMountSpec(disk=self.tools_disk_id, read_only=True)
        disks.update(extra or {})
        r = archil.exec(disks=disks, command=command)
        self.stats.add_exec(r.timing.total_ms)
        return r

    def _api(self, path: str, params: dict | None = None, *, retries: int = 30) -> dict:
        for attempt in range(retries):
            self.stats.add_api()
            resp = self._http.get(path, params=params)
            if resp.status_code == 503:  # checkpoint_not_flushed
                time.sleep(min(0.25 * (attempt + 1), 2.0))
                continue
            if resp.status_code >= 400:
                raise OccError(f"GET {path} -> {resp.status_code} {resp.text[:300]}")
            return resp.json()["data"]
        raise OccError(f"GET {path} still not ready after {retries} tries")

    def diff(self, branch: str, frm: str, to: str) -> list[Change]:
        out, token = [], None
        while True:
            params = {"branch": branch, "max-keys": 1000}
            if token:
                params["continuation-token"] = token
            data = self._api(f"/api/disks/{self.disk_id}/checkpoints/{frm}/diff/{to}", params)
            out += [Change.from_diff(e) for e in data.get("entries", [])]
            token = data.get("next")
            if not token:
                return out

    def _create_branch(self, name: str, checkpoint: str, from_branch: str | None):
        """Create a branch. Raises NameTaken if the name exists; waits out a checkpoint that
        is not committed yet."""
        last = None
        for attempt in range(25):
            try:
                self.stats.add_api()
                return self.disk.create_branch(name, checkpoint, from_branch=from_branch)
            except archil.ArchilApiError as e:
                last = e
                if getattr(e, "status", None) != 409:
                    raise
                if "already exists" in str(e):
                    raise NameTaken(name) from e
                time.sleep(0.2 * (attempt + 1))
        raise OccError(f"could not branch {name} from {checkpoint}: {last}")

    def sync(self) -> int:
        """Pull commits made by anyone (this process or another) from Archil into the local log.
        Returns the number of new versions."""
        self.stats.add_api()
        branches = self.disk.list_branches()
        by_name = {b.branch_name: b for b in branches}
        by_fs = {b.filesystem_id: b.branch_name for b in branches}
        n = 0
        while (hb := by_name.get(self._head_name(self.version + 1))) is not None:
            v = self.version + 1
            src = by_fs[hb.from_checkpoint_filesystem_id]
            writes = self.diff(src, "start", hb.from_checkpoint_name)
            self.heads[v] = Head(v, src, hb.from_checkpoint_filesystem_id, hb.from_checkpoint_name)
            self.log.append((v, writes))
            self.version = v
            n += 1
        return n

    def _crash(self, point: str) -> None:
        if self.fault == point:
            raise SimulatedCrash(point)

    # ---- transactions ------------------------------------------------------

    def begin(self, base: int | None = None) -> "Txn":
        base = self.version if base is None else base
        if base < 0:
            raise OccError("call init() first")
        h = self.heads[base]
        name = f"{self.prefix}-t{base}-{uuid.uuid4().hex[:8]}"
        b = self._create_branch(name, h.checkpoint, h.branch)
        txn = Txn(self, name, b.filesystem_id, base)
        r = self._exec(txn.fs_id, f"archil checkpoints create {W} start")
        if r.exit_code != 0:
            raise OccError(f"start checkpoint failed: {r.stdout} {r.stderr}")
        return txn

    def commit(self, txn: "Txn") -> CommitResult:
        """Validate against everything committed since the txn's base, then publish.

        Publishing is one call: create the branch `<prefix>-head-<N+1>` from the checkpoint
        that holds the new tree. Nothing shared is modified before that call, so a crash at
        any earlier point leaves only unreferenced branches, and the head is intact.

        If nothing was committed since the txn's base, its own `end` checkpoint already is
        the new tree and the commit copies nothing. Otherwise the write set is replayed onto
        a scratch branch of the head first.
        """
        writes = txn.seal()
        reads = txn.reads if self.check_reads else ReadSet()
        with self._commit_lock:
            for _ in range(50):
                self.sync()
                since = [(v, ws) for v, ws in self.log if v > txn.base_version]
                conflicts = validate(reads, writes, since, self.ignore)
                if conflicts:
                    txn.state = "aborted"
                    return CommitResult(False, None, conflicts, writes, len(txn.reads))
                n = self.version
                if txn.base_version == n:
                    src_branch, src_fs, fast = txn.branch, txn.fs_id, True
                else:
                    self._crash("before_scratch")
                    h = self.heads[n]
                    src_branch = f"{self.prefix}-m{n + 1}-{uuid.uuid4().hex[:8]}"
                    src_fs = self._create_branch(src_branch, h.checkpoint, h.branch).filesystem_id
                    self._crash("after_scratch")
                    if self.fault == "mid_replay":  # half the write set, no end checkpoint
                        self._replay(txn.fs_id, src_fs, writes[: max(1, len(writes) // 2)],
                                     f"archil checkpoints create {W} start", "true", "replay")
                        raise SimulatedCrash("mid_replay")
                    self._replay(txn.fs_id, src_fs, writes, f"archil checkpoints create {W} start",
                                 f"archil checkpoints create {W} end", f"replay for v{n + 1}")
                    fast = False
                self._crash("after_replay")
                try:
                    self._create_branch(self._head_name(n + 1), "end", src_branch)  # the commit
                except NameTaken:
                    continue  # another committer published n+1 first: sync, re-validate, retry
                self._crash("after_cas")
                self.heads[n + 1] = Head(n + 1, src_branch, src_fs, "end")
                self.log.append((n + 1, writes))
                self.version = n + 1
                self.stats.add_commit(fast)
                txn.state = "committed"
                return CommitResult(True, n + 1, [], writes, len(txn.reads))
        raise OccError("commit lost the race 50 times in a row")

    @staticmethod
    def _manifest_chunks(writes: list[Change]) -> list[list[dict]]:
        manifest: list[dict] = []
        for c in writes:
            if c.change == "renamed" and c.from_path:
                manifest.append({"op": "remove", "path": c.from_path})
            if c.change == "removed":
                manifest.append({"op": "remove", "path": c.path})
            elif c.kind == "directory":
                manifest.append({"op": "mkdir", "path": c.path, "mode": c.mode})
            else:
                manifest.append({"op": "put", "path": c.path})
        chunks, cur, size = [], [], 0
        for e in manifest:
            n = len(json.dumps(e)) * 4 // 3 + 8
            if cur and size + n > MAX_CMD:
                chunks.append(cur)
                cur, size = [], 0
            cur.append(e)
            size += n
        chunks.append(cur)
        return chunks

    def _replay(self, src_fs: str, dst_fs: str, writes: list[Change], before: str, then: str,
                what: str) -> str:
        """Copy a write set from one branch onto another. `before` runs first in the first
        exec and `then` runs last in the last exec."""
        src = {"src": archil.ExecMountSpec(disk=src_fs, read_only=True)}
        chunks = self._manifest_chunks(writes)
        out = ""
        for i, chunk in enumerate(chunks):
            cmd = "set -e\n" + (before + "\n" if i == 0 else "")
            cmd += (f"echo {_b64(json.dumps(chunk))} | base64 -d > /tmp/manifest.json; "
                    f"python3 {TOOLS}/occ_vm.py apply /tmp/manifest.json /mnt/archil/src {W} >/dev/null")
            if i == len(chunks) - 1:
                cmd += f"\n{then}"
            r = self._exec(dst_fs, cmd, extra=src, tools=True)
            if r.exit_code != 0:
                raise OccError(f"{what} failed: {r.stdout}\n{r.stderr}")
            out = r.stdout
        return out

    def rebase(self, txn: "Txn") -> tuple["Txn", str]:
        """Move an aborted transaction onto the current head instead of discarding it.

        Forks a new branch from the head, replays the old write set onto it, and
        returns the new transaction plus a unified diff of what the committed
        transactions changed in the paths this one had observed. Only valid when
        there is no write-write conflict, so the replay cannot clobber anything.

        The old read set carries over: paths that did not change between the two
        bases are still valid observations, and the caller is expected to show
        the returned diff to whoever produced the writes, which re-reads the rest.
        """
        # Conflicts are recomputed against everything committed up to the new base: more may
        # have landed since the failed commit, and the caller must be shown all of it.
        with self._commit_lock:
            self.sync()
            base = self.version
            since = [(v, ws) for v, ws in self.log if txn.base_version < v <= base]
        conflicts = validate(txn.reads if self.check_reads else ReadSet(), txn.seal(), since, self.ignore)
        if any(c.reason == "write-write" for c in conflicts):
            raise RebaseImpossible("write-write conflict with the head")
        new = self.begin(base)
        paths = sorted({c.other_path for c in conflicts})
        diffs = []
        for p in paths:
            q = shlex.quote(p)
            diffs.append(f"diff -ruN --exclude=__pycache__ /mnt/archil/src/{q} {W}/{q} 2>&1 "
                         f"| sed -e 's#/mnt/archil/src/#a/#' -e 's#{W}/#b/#' | head -c 4000; echo")
        delta = self._replay(txn.fs_id, new.fs_id, txn.seal(), "true",
                             "set +e\n" + "\n".join(diffs), "rebase")
        new.reads = txn.reads
        new.rebased_from = txn.base_version
        return new, delta[:24_000]

    def read_at(self, version: int, command: str) -> ExecOutput:
        """Run an untraced, read-only command against the committed tree at `version`.
        A published branch is never written again, so its live state is that tree."""
        r = archil.exec(disks={"w": archil.ExecMountSpec(disk=self.heads[version].fs_id, read_only=True)},
                        command=f"cd {W} && {command}")
        self.stats.add_exec(r.timing.total_ms)
        return ExecOutput(r.exit_code, r.stdout, r.stderr)

    def read_head(self, command: str) -> ExecOutput:
        """Run an untraced, read-only command against the current head."""
        self.sync()
        return self.read_at(self.version, command)


class Txn:
    def __init__(self, store: Store, branch: str, fs_id: str, base_version: int):
        self.store, self.branch, self.fs_id, self.base_version = store, branch, fs_id, base_version
        self.reads = ReadSet()
        self.state = "open"
        self.trace_ok = True
        self.rebased_from: int | None = None
        self._writes: list[Change] | None = None

    def exec(self, command: str) -> ExecOutput:
        """Run a shell command on this transaction's branch, recording what it reads."""
        if self.state != "open":
            raise OccError(f"transaction is {self.state}")
        s = self.store
        if not s.trace:
            r = s._exec(self.fs_id, f"cd {W}\n{command}")
            return ExecOutput(r.exit_code, r.stdout, r.stderr)
        wrapped = (
            f"mkdir -p /tmp/occ && cd {W} && echo {_b64(command)} | base64 -d > /tmp/occ/cmd.sh\n"
            f"E=$(python3 {TOOLS}/occ_vm.py trace-expr)\n"
            f"LD_LIBRARY_PATH={TOOLS}/lib {TOOLS}/bin/strace -E LD_LIBRARY_PATH -f -y -qq "
            f"-o /tmp/occ/trace.log -e trace=$E bash /tmp/occ/cmd.sh >/tmp/occ/out 2>/tmp/occ/err\n"
            f"echo $? > /tmp/occ/rc\n"
            f"python3 {TOOLS}/occ_vm.py report /tmp/occ {W}")
        r = s._exec(self.fs_id, wrapped, tools=True)
        try:
            rep = json.loads(r.stdout)
        except json.JSONDecodeError:
            raise OccError(f"tracer produced no report (exit {r.exit_code}): {r.stdout[-500:]} {r.stderr[-500:]}")
        self.trace_ok = self.trace_ok and rep["trace_ok"]
        self.reads.merge(rep["reads"])
        return ExecOutput(rep["exit_code"], rep["stdout"], rep["stderr"])

    def seal(self) -> list[Change]:
        """Checkpoint the branch and fetch its write set. Idempotent."""
        if self._writes is None:
            r = self.store._exec(self.fs_id, f"archil checkpoints create {W} end")
            if r.exit_code != 0:
                raise OccError(f"end checkpoint failed: {r.stdout} {r.stderr}")
            self._writes = self.store.diff(self.branch, "start", "end")
            self.state = "sealed"
        return self._writes


def ensure_tools_disk(region: str | None = None, force: bool = False) -> str:
    """Find or build the shared read-only disk holding strace and the in-VM helper."""
    archil.configure(region=region or os.environ.get("ARCHIL_REGION") or "aws-us-east-1")
    disk = next((d for d in archil.list_disks() if d.name == TOOLS_DISK_NAME), None)
    if disk is None:
        disk = archil.create_disk(name=TOOLS_DISK_NAME).disk
    helper = resources.files("archil_occ").joinpath("vm/occ_vm.py").read_text()
    stamp = TOOLS_VERSION + "-" + hashlib.sha256(helper.encode()).hexdigest()[:12]
    if not force:
        # Fast path on a read-only mount: a write mount takes an exclusive checkout of the disk,
        # so concurrent processes starting together would otherwise fail each other's exec.
        r = archil.exec(disks={"t": archil.ExecMountSpec(disk=disk.id, read_only=True)},
                        command="cat /mnt/archil/t/VERSION 2>/dev/null")
        if r.stdout.strip() == stamp:
            return disk.id
    cmd = f"""set -e
cd /mnt/archil/t
if [ "$(cat VERSION 2>/dev/null)" = "{stamp}" ] && [ -z "{'1' if force else ''}" ]; then echo up-to-date; exit 0; fi
(apt-get update -qq && apt-get install -y -qq strace) >/dev/null 2>&1
mkdir -p bin lib
cp /usr/bin/strace bin/strace.new && mv -f bin/strace.new bin/strace && chmod 755 bin/strace
for l in $(ldd /usr/bin/strace | awk '/unwind/{{print $3}}'); do cp -L $l lib/; done
echo {_b64(helper)} | base64 -d > occ_vm.py
echo {stamp} > VERSION
LD_LIBRARY_PATH=$PWD/lib bin/strace -V | head -1
"""
    r = archil.exec(disks={"t": archil.ExecMountSpec(disk=disk.id, queue_ms=10_000)}, command=cmd)
    if r.exit_code != 0:
        raise OccError(f"tools disk setup failed: {r.stdout}\n{r.stderr}")
    return disk.id
