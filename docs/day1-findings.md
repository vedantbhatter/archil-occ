# Day-one verification findings (Dec 6, 2026)

## MEASURED against the live API (supersedes the docs-only section below)

Probe disk: `dsk-0000000000271463` ("occ-probe-1", aws-us-east-1), branches b1/b2/b3.
About 20 exec calls used. Scripts are in `probes/`. SDK: npm `disk` 1.19.0;
needs `ARCHIL_REGION=aws-us-east-1` (or `configure({region})`).

| Question | Result |
|---|---|
| Exec VM | Ubuntu 22.04, kernel 6.18, **root with full capabilities**, disk is a FUSE mount (`fuse.archil`). python3, git, curl, apt-get present. ~100-600 ms per call end to end. |
| `archil` CLI in exec VM | **Yes**, `/usr/local/bin/archil` v0.10.9. |
| Create checkpoint | `archil checkpoints create /mnt/archil <name>` **inside an exec** works (no API key needed in the VM). |
| List checkpoints | REST `GET /api/disks/{root}/checkpoints[?branch=NAME]` works (undocumented in the pages read). |
| Create branch | **SDK has it**: `disk.createBranch({name, fromCheckpoint, fromBranch?})` -> `POST /api/disks/{id}/branches`. ~110 ms. Also `listBranches()`, `getBranch()`. |
| Exec on a branch | **Works.** Each branch has its own `filesystem_id` (a normal `dsk-...` id). Pass it to `archil.exec({disks:{w: id}, command})`. `dsk-x.branch` style names are rejected (400). |
| Concurrent branches | Two branches written in parallel execs: isolated, root unchanged. |
| Several branches in one exec | **Works**: `archil.exec({disks:{root, b1, b2}})` mounts all three under `/mnt/archil/<key>`. The commit step can be a plain `cp`/`rsync` inside one exec - no S3 API needed. |
| Diff API | `GET /api/disks/{root}/checkpoints/{from}/diff/{to}?branch=NAME` works; returns modified/added entries with kind (file/directory/symlink), mode, size, symlink target. **Both checkpoints must be on the branch**: diffing root's `base0` against branch `end` gives 404. So take a `start` checkpoint on each branch right after creating it. `archil diff` inside exec fails (needs ARCHIL_API_KEY in the VM) - call REST from the orchestrator. |
| strace | **Works** (`apt-get install strace` ~10 s, then `strace -f -e trace=openat,...`). Paths are logged relative to cwd, so use `-y`/absolute resolution or log cwd. Pre-bake strace into an image or keep a static binary on the disk to avoid the 10 s per call. |
| Credits / plan | Account is on **Developer** plan (not Free): $100 prepaid credit (no expiry field) + $10 monthly credit. Exec is $0.05 per 1,000 calls, so spend is a non-issue. |

### Gotcha: rename/unlink/chmod/hardlink fail with EROFS on a default mount

On a default exec mount, creating and writing files works, but `mv`, `rm`,
`chmod`, `ln` and `os.rename` return "Read-only file system" - on root and on
branches. They work when the mount holds a delegation on the mount root:

- `disks: { w: { disk: id, queueMs: 5000 } }` (checks out the root; exclusive writer), or
- `disks: { w: { disk: id, conditional: true } }` (concurrent writers allowed).

Agent execs must use one of these, or git (index.lock rename), editors and
package managers will break. One agent per branch -> use `queueMs`.
Looks like the delegation model rather than a bug, but the EROFS error is
surprising; worth a mention in the private notes to the Archil team.

### Resulting pipeline (all verified pieces)

1. Exec on root: `archil checkpoints create /mnt/archil base-N`.
2. `disk.createBranch({name: "txn-i", fromCheckpoint: "base-N"})` per agent.
3. Exec on branch: `archil checkpoints create ... start`.
4. Agent turns: exec on branch id with `queueMs`, command wrapped in strace -> read set.
5. Exec on branch: checkpoint `end`. Orchestrator: REST diff start..end -> write set.
6. Validate (reads U writes) against writes committed since base-N.
7. Commit: one exec mounting root + branch, copy the write set, checkpoint root `base-N+1`.

Update after building `occ/`: deletes, renames, symlinks, mkdir and chmod all
show up in the diff (`renamed` carries `from`; a removed directory lists itself
and its children) and replay correctly. A directory whose children changed is
reported as `modified directory`. Still open: exec `timeoutSeconds` vs the
5-minute cap, strace overhead on real workloads.

---

## Docs-only notes from before the probes (kept for reference; several rows are now superseded)

Source: docs.archil.com pages (serverless-execution, branches-and-checkpoints,
archil-cli, s3-api, limits, billing, api-reference/disks/checkpoint-diff,
changelog) and archil.com/post/building-file-system-transactions-for-agents.
Nothing below has been exercised against the live API yet.

## Answers to the "Verify on day one" list

| Question | Answer | Confidence |
|---|---|---|
| Create checkpoint | `archil checkpoints create <mountpoint> <name>` — **CLI only, on a mounted disk**. No SDK/REST method found. ~13 ms p50. | docs |
| List checkpoints | `archil checkpoints list <disk-id> --region R --branch B --json` (CLI only) | docs |
| Create branch | `archil branches --region R create <disk-id> <name> --from-checkpoint C [--from-branch B]` (CLI only). ~33 ms p50. | docs |
| Exec against a branch | **NOT DOCUMENTED.** `disk.exec`, `archil.exec({disks})` and `POST /api/disks/{id}/exec` take a disk id only. | gap — test first |
| Branch at arbitrary path | `sudo archil mount <disk> /mnt/x --branch B` (read/write). Two branches can be mounted on separate VMs at once. | docs |
| Diff API | **Exists.** `GET /api/disks/{id}/checkpoints/{from}/diff/{to}?branch=B` and `archil diff ... --name-status`. Entries: change (added/removed/modified/renamed/copied), kind (file/dir/symlink), path, from, old/new {mode,size,target}. No contents. Both checkpoints must be on the same branch. Misses empty dirs, owner/timestamp/xattr changes. | docs |
| Read file at a checkpoint | S3 `GetObject` with `versionId=<checkpoint>` on bucket `<disk>.<branch>` | docs |
| Write back to base | S3 API on bucket `<disk-id>` (Put/Delete/Copy; Copy can't cross branches). Writes to a *branch* bucket not explicitly confirmed. No merge/promote/reset API. | docs + gap |
| strace/ptrace in exec | **NOT DOCUMENTED.** Sandboxes run as root with own kernel; exec root-ness unknown. | gap — test first |
| Free caps vs credit | Free = 1,000 exec calls + 1 h sandbox/month, hard caps, default size only. Docs don't say whether the $100 promo credit lifts Free caps. Paid exec rate is $0.05 / 1,000 calls, so $100 is plenty if it applies. | gap — check billing summary after redeeming |

## What this changes in the design

1. **Write sets come free from the diff API.** No need to trace writes:
   checkpoint each branch at the end of an agent's turn, diff against the base
   checkpoint. Tracing is only needed for **read sets**.
2. **The orchestrator needs the `archil` CLI**, not just the SDK, because
   checkpoints/branches have no SDK method. Simplest: run the CLI inside an
   exec or a sandbox that has the disk mounted, or on a small Linux host.
3. **Biggest risk: running exec against a branch.** Candidate routes, in order:
   a. Undocumented branch selector on exec (e.g. disk id `dsk-x.branch` as in S3) — test.
   b. Persistent sandboxes: `sandbox.fork()` *is* checkpoint+branch of the root
      disk. One base sandbox, fork N, each agent runs in its fork. Then diff
      fork branches vs. the base checkpoint. Costs sandbox-hours, not exec calls.
   c. A sandbox per agent that runs `archil mount --branch <b>` itself.
4. **Commit path:** fetch each accepted file from `<disk>.<branch>` at the
   branch's end checkpoint (S3 GetObject+versionId), PutObject/DeleteObject onto
   the base bucket, then `archil checkpoints create` on base. Renames from the
   diff become delete+put.
5. **Validation rule stays as briefed:** conflict iff (reads ∪ writes) of a
   branch ∩ writes committed since its base checkpoint ≠ ∅. Committed writes
   come from diffing base checkpoints, so the validator only needs the tracer
   for reads. Fallback if strace is unavailable: declared read sets (agent tool
   wrapper logs every `cat`/`read_file` path) — weaker but honest; say so in the README.

## Blog post takeaways (for README framing)

- Author proposes the task/goal/turn as the unit of atomicity; exec calls as
  transactions accepted "depending on concurrent conflicts".
- Post gives **no** conflict-detection mechanism and no API — read-set
  validation is genuinely new ground, which is the pitch.
- Merging is explicitly named as the missing piece.

## Local environment

- `ARCHIL_API_KEY`: **not set**.
- Node v24.4.1 (OK for `disk` SDK, needs 22.19+). Python 3.9.6 system — use
  `uv` (installed) for a 3.12+ env. Go not installed. strace not on macOS (only
  matters inside the microVM).

## First probes once a key is available (≈10 exec calls)

1. `createDisk`, `exec("id; uname -a; cat /proc/self/status | grep Cap")` — root? caps?
2. `exec("apt-get install -y strace && strace -f -e trace=openat -o /tmp/t ls /mnt/archil && head /tmp/t", {baseImage:"debian:12"})` — does ptrace work?
3. `exec("which archil; archil --version")` — is the CLI inside exec VMs?
4. Install CLI locally (or in exec), create checkpoint + branch, then try exec
   with `dsk-x.branch` as disk id; try S3 PutObject to the branch bucket.
5. `GET /api/billing/summary` after redeeming the promo — confirm credit and caps.
