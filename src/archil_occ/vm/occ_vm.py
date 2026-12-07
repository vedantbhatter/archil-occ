#!/usr/bin/env python3
"""Runs INSIDE the Archil exec microVM (stdlib only, Python 3.10+).

  occ_vm.py report <workdir> <mount_root>   strace log -> read-set JSON on stdout
  occ_vm.py apply  <manifest.json> <src_root> <dst_root>   replay a write set

Also imported by the orchestrator's unit tests for parse_trace().
"""
import json
import os
import posixpath
import re
import shutil
import sys

LINE = re.compile(r"^(\d+)\s+(.*)$", re.S)
CALL = re.compile(r"^(\w+)\((.*)\)\s+=\s+(-?\d+|\?)(.*)$", re.S)
RESUMED = re.compile(r"^<\.\.\. (\w+) resumed>(.*)$", re.S)
DIRFD = re.compile(r"^(?:AT_FDCWD|\d+)<([^>]*)>")
QUOTED = re.compile(r'"((?:[^"\\]|\\.)*)"')
STAT_CALLS = {"stat", "lstat", "newfstatat", "statx", "access", "faccessat",
              "faccessat2", "readlink", "readlinkat"}
OPEN_CALLS = {"open", "openat", "openat2"}
FORK_CALLS = {"clone", "clone3", "fork", "vfork"}
MISSING = ("ENOENT", "ENOTDIR")

TRACE_EXPR = ",".join(sorted(STAT_CALLS | OPEN_CALLS | FORK_CALLS
                             | {"execve", "getdents64", "chdir"}))


def _unescape(s):
    try:
        return (s.encode("latin1").decode("unicode_escape")
                 .encode("latin1").decode("utf-8", "surrogateescape"))
    except Exception:
        return s


def parse_trace(text, root):
    """Reduce an `strace -f -y` log to the paths under `root` a command depended on.

    Returns sorted relative paths in four classes:
      read    - file content was read (open for reading, execve)
      stat    - existence/metadata was observed
      absent  - a lookup failed with ENOENT: the command depended on the path NOT existing
      listdir - directory entries were enumerated (depends on the set of children)
    """
    root = posixpath.normpath(root)
    out = {"read": set(), "stat": set(), "absent": set(), "listdir": set()}
    cwd, pending = {}, {}

    def rel(path):
        path = posixpath.normpath(path)
        if path == root:
            return "."
        if path.startswith(root + "/"):
            r = path[len(root) + 1:]
            if r == ".archil" or r.startswith(".archil/"):
                return None
            return r
        return None

    def add(kind, path):
        r = rel(path)
        if r is not None:
            out[kind].add(r)

    for raw in text.splitlines():
        m = LINE.match(raw)
        if not m:
            continue
        pid, body = m.group(1), m.group(2)
        if body.endswith("<unfinished ...>"):
            pending[pid] = body[: -len("<unfinished ...>")]
            continue
        r = RESUMED.match(body)
        if r:
            body = pending.pop(pid, r.group(1) + "(") + r.group(2)
        c = CALL.match(body)
        if not c:
            continue
        name, args, ret, tail = c.group(1), c.group(2), c.group(3), c.group(4)
        ok = ret not in ("?",) and int(ret) >= 0
        missing = any(e in tail for e in MISSING)

        if name in FORK_CALLS:
            if ok and int(ret) > 0:
                cwd[ret] = cwd.get(pid, root)
            continue
        d = DIRFD.match(args)
        if d and args.startswith("AT_FDCWD"):
            cwd[pid] = d.group(1)
        if name == "getdents64":
            if ok and d:
                add("listdir", d.group(1))
            continue
        q = QUOTED.search(args)
        if not q:
            continue
        p = _unescape(q.group(1))
        if p == "":
            continue  # fstat-style call on an fd (AT_EMPTY_PATH)
        if not p.startswith("/"):
            base = d.group(1) if d else cwd.get(pid, root)
            p = posixpath.join(base, p)
        if name == "chdir":
            if ok:
                cwd[pid] = posixpath.normpath(p)
            continue
        if not ok:
            if missing:
                add("absent", p)
            continue
        if name == "execve":
            add("read", p)
        elif name in OPEN_CALLS:
            flags = args[q.end():]
            if "O_DIRECTORY" in flags or "O_WRONLY" in flags:
                continue
            add("read", p)
        elif name in STAT_CALLS:
            add("stat", p)
    out["stat"] -= out["read"]
    return {k: sorted(v) for k, v in out.items()}


def _tail(path, limit):
    try:
        with open(path, "rb") as f:
            data = f.read()
    except OSError:
        return "", False
    cut = len(data) > limit
    return data[-limit:].decode("utf-8", "replace"), cut


def cmd_report(workdir, root):
    try:
        with open(os.path.join(workdir, "trace.log"), errors="surrogateescape") as f:
            reads = parse_trace(f.read(), root)
        trace_ok = True
    except OSError:
        reads, trace_ok = {"read": [], "stat": [], "absent": [], "listdir": []}, False
    out, out_cut = _tail(os.path.join(workdir, "out"), 400_000)
    err, err_cut = _tail(os.path.join(workdir, "err"), 200_000)
    try:
        rc = int(open(os.path.join(workdir, "rc")).read().strip())
    except Exception:
        rc = -1
    json.dump({"exit_code": rc, "stdout": out, "stderr": err, "truncated": out_cut or err_cut,
               "trace_ok": trace_ok, "reads": reads}, sys.stdout)


def cmd_apply(manifest_path, src_root, dst_root):
    """Replay a write set from a branch mount onto the head mount.

    Order: removals (deepest first), directories (shallowest first), then files and symlinks.
    Idempotent, so a failed commit exec can be retried.
    """
    with open(manifest_path) as f:
        entries = json.load(f)
    removes = sorted((e for e in entries if e["op"] == "remove"),
                     key=lambda e: -e["path"].count("/"))
    dirs = sorted((e for e in entries if e["op"] == "mkdir"), key=lambda e: e["path"].count("/"))
    puts = [e for e in entries if e["op"] == "put"]
    n = 0
    for e in removes:
        dst = os.path.join(dst_root, e["path"])
        if os.path.islink(dst) or os.path.isfile(dst):
            os.unlink(dst)
        elif os.path.isdir(dst):
            shutil.rmtree(dst)
        n += 1
    for e in dirs:
        dst = os.path.join(dst_root, e["path"])
        if os.path.lexists(dst) and not os.path.isdir(dst):
            os.unlink(dst)
        os.makedirs(dst, exist_ok=True)
        if e.get("mode") is not None:
            os.chmod(dst, e["mode"] & 0o7777)
        n += 1
    for e in puts:
        src = os.path.join(src_root, e["path"])
        dst = os.path.join(dst_root, e["path"])
        os.makedirs(os.path.dirname(dst) or dst_root, exist_ok=True)
        if os.path.islink(src):
            if os.path.lexists(dst):
                if os.path.isdir(dst) and not os.path.islink(dst):
                    shutil.rmtree(dst)
                else:
                    os.unlink(dst)
            os.symlink(os.readlink(src), dst)
        else:
            if os.path.isdir(dst) and not os.path.islink(dst):
                shutil.rmtree(dst)
            tmp = dst + ".occ-tmp"
            shutil.copyfile(src, tmp)
            os.chmod(tmp, os.stat(src).st_mode & 0o7777)
            os.replace(tmp, dst)
        n += 1
    print("applied %d entries" % n)


if __name__ == "__main__":
    if sys.argv[1] == "report":
        cmd_report(sys.argv[2], sys.argv[3])
    elif sys.argv[1] == "apply":
        cmd_apply(sys.argv[2], sys.argv[3], sys.argv[4])
    elif sys.argv[1] == "trace-expr":
        print(TRACE_EXPR)
    else:
        sys.exit("unknown command")
