"""Backward validation for optimistic transactions over a file tree.

A transaction T forked from committed version s may commit iff nothing it
observed or wrote was changed by a transaction that committed after s.
"Observed" is wider than "read a file": a failed lookup observes absence and a
directory listing observes the set of children, so both can be invalidated by
someone else's create or delete (phantoms).
"""
from __future__ import annotations

import fnmatch
import posixpath
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Change:
    """One entry of a write set, as reported by Archil's checkpoint diff."""
    path: str
    change: str            # added | removed | modified | renamed | copied
    kind: str = "file"     # file | directory | symlink | other
    from_path: str | None = None
    mode: int | None = None
    data_changed: bool = True

    @classmethod
    def from_diff(cls, e: dict) -> "Change":
        changed = e.get("changed")
        return cls(path=e["path"], change=e["change"], kind=e.get("kind", "file"),
                   from_path=e.get("from"), mode=(e.get("new") or {}).get("mode"),
                   data_changed=(changed is None or "data" in changed))

    def effects(self) -> list[tuple[str, str, str]]:
        """Decompose into (path, added|removed|modified, kind); a rename is remove + add."""
        if self.change == "renamed":
            return [(self.from_path or self.path, "removed", self.kind), (self.path, "added", self.kind)]
        if self.change == "copied":
            return [(self.path, "added", self.kind)]
        return [(self.path, self.change, self.kind)]


@dataclass
class ReadSet:
    read: set[str] = field(default_factory=set)
    stat: set[str] = field(default_factory=set)
    absent: set[str] = field(default_factory=set)
    listdir: set[str] = field(default_factory=set)

    def merge(self, d: dict) -> None:
        for k in ("read", "stat", "absent", "listdir"):
            getattr(self, k).update(d.get(k, ()))

    def __len__(self) -> int:
        return len(self.read) + len(self.stat) + len(self.absent) + len(self.listdir)


@dataclass(frozen=True)
class Conflict:
    reason: str        # stale-read | phantom | write-write
    path: str          # what this transaction observed or wrote
    other_path: str    # what the committed transaction changed
    other_change: str
    committed_version: int

    def __str__(self) -> str:
        return (f"{self.reason}: {self.path!r} vs v{self.committed_version} "
                f"{self.other_change} {self.other_path!r}")


def _is_ancestor(a: str, b: str) -> bool:
    return a == "." or b.startswith(a + "/")


def _parent(p: str) -> str:
    return posixpath.dirname(p) or "."


def ignored(path: str, patterns: list[str]) -> bool:
    """True if the path or any ancestor matches a pattern (fnmatch on the relative path or a name)."""
    parts = path.split("/")
    for i in range(1, len(parts) + 1):
        prefix = "/".join(parts[:i])
        for pat in patterns:
            if fnmatch.fnmatchcase(prefix, pat) or fnmatch.fnmatchcase(parts[i - 1], pat):
                return True
    return False


def validate(reads: ReadSet, writes: list[Change],
             committed: list[tuple[int, list[Change]]],
             ignore: list[str] | None = None) -> list[Conflict]:
    """Return the conflicts between a transaction and the write sets committed since its base.

    `committed` is [(version, write_set)] for every version > the transaction's base version.
    An empty result means the transaction is serializable after all of them.
    """
    ignore = ignore or []
    keep = lambda p: not ignored(p, ignore)
    my_effects = [e for w in writes for e in w.effects() if keep(e[0])]
    out: list[Conflict] = []
    seen = set()

    def hit(reason, path, q, ch, ver):
        key = (reason, path, q, ver)
        if key not in seen:
            seen.add(key)
            out.append(Conflict(reason, path, q, ch, ver))

    for ver, wset in committed:
        for c in wset:
            for q, ch, kind in c.effects():
                if not keep(q):
                    continue
                membership = ch in ("added", "removed")
                dir_touch = kind == "directory" and ch == "modified"
                for p in reads.read:
                    # a directory opened for reading (grep -r, fdopendir) is covered by its listdir entry
                    if keep(p) and not dir_touch and (p == q or (ch == "removed" and _is_ancestor(q, p))):
                        hit("stale-read", p, q, ch, ver)
                for p in reads.stat:
                    if keep(p) and not dir_touch and (p == q or (ch == "removed" and _is_ancestor(q, p))):
                        hit("stale-read", p, q, ch, ver)
                for p in reads.absent:
                    if keep(p) and ch != "removed" and (p == q or (ch == "added" and _is_ancestor(q, p))):
                        hit("phantom", p, q, ch, ver)
                if membership:
                    for d in reads.listdir:
                        if keep(d) and _parent(q) == d:
                            hit("phantom", d + "/", q, ch, ver)
                for p, mych, mykind in my_effects:
                    if p == q:
                        both_dirs = kind == "directory" and mykind == "directory"
                        if both_dirs and ch != "removed" and mych != "removed":
                            continue  # two mkdirs of the same directory commute
                        hit("write-write", p, q, ch, ver)
                    elif ch == "removed" and _is_ancestor(q, p):
                        hit("write-write", p, q, ch, ver)
                    elif mych == "removed" and _is_ancestor(p, q):
                        hit("write-write", p, q, ch, ver)
    return out
