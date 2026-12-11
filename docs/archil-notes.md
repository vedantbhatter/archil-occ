# Archil behaviour this project relies on

Everything here was measured against the live API in December 2026 (Python SDK
`archil` 0.26.0, region `aws-us-east-1`, CLI 0.10.9 inside the exec VM). The
README's last section has the interpretation; this is the list of facts.

| Question | What I measured |
|---|---|
| Exec VM | Ubuntu 22.04, root, the disk is a FUSE mount under `/mnt/archil/<key>`. `python3`, `git`, `curl` and the `archil` CLI are present. Typical call: 100 to 600 ms end to end. |
| Create a checkpoint | `archil checkpoints create <mount> <name>` inside an exec. Needs no API key in the VM. |
| Create a branch | `disk.create_branch(name, from_checkpoint, from_branch=None)`, about 110 ms. |
| Exec on a branch | Each branch has its own `filesystem_id`, a normal `dsk-...` id that exec accepts. |
| Several filesystems in one exec | Works: a branch, the head and a tools disk can be mounted side by side. This is how write sets are replayed. |
| Write set | `GET /api/disks/{root}/checkpoints/{from}/diff/{to}?branch=NAME`. Reports added, removed, modified, renamed (with `from`), for files, directories and symlinks, with mode and size. |
| Diff scope | Both checkpoints must be on the same branch. A branch cannot be diffed against the checkpoint it was forked from, so every branch gets a `start` checkpoint. |
| Diff readiness | A just-created checkpoint can return 503 `checkpoint_not_flushed` for a moment; retry. |
| Duplicate branch name | Rejected with 409. Of 12 concurrent creates of one name, exactly 1 succeeded. This is the compare-and-swap the commit is built on. |
| Branch-of-branch depth | A chain 25 deep showed no change in fork, exec or read latency. |
| Tracing | `strace -f -y` works in the VM. Installing it with apt costs about 10 s per call, so the binary lives on a shared read-only disk mounted beside the branch. |
| Namespace changes | On a default exec mount, create and write work but rename, unlink, chmod and hard links return a read-only error. They work when the mount is opened with `queue_ms` (exclusive checkout) or `conditional`. Agent mounts here use `queue_ms`. |
| Limits hit | 100 KiB of command text per exec; branches cannot be deleted one at a time. |
