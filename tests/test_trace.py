from archil_occ.vm.occ_vm import parse_trace

R = "/mnt/archil/w"
LOG = r'''929   newfstatat(3</etc/ld.so.cache>, "", {st_mode=S_IFREG|0644, st_size=14460, ...}, AT_EMPTY_PATH) = 0
929   execve("/usr/bin/bash", ["bash", "-c", "x"], 0x7ffd /* 9 vars */) = 0
929   newfstatat(AT_FDCWD</mnt/archil/w>, "/mnt/archil/w", {st_mode=S_IFDIR|0755, st_size=4096, ...}, 0) = 0
929   clone(child_stack=NULL, flags=CLONE_CHILD_CLEARTID|CLONE_CHILD_SETTID|SIGCHLD, child_tidptr=0x7f97f10fca10) = 930
930   openat(AT_FDCWD</mnt/archil/w>, "a.txt", O_RDONLY) = 3</mnt/archil/w/a.txt>
930   newfstatat(3</mnt/archil/w/a.txt>, "", {st_mode=S_IFREG|0644, st_size=8, ...}, AT_EMPTY_PATH) = 0
929   --- SIGCHLD {si_signo=SIGCHLD, si_code=CLD_EXITED, si_pid=930} ---
929   chdir("/mnt/archil/w/sub")        = 0
929   clone(child_stack=NULL, flags=CLONE_CHILD_CLEARTID, child_tidptr=0x7f97f10fca10) = 931
931   openat(AT_FDCWD</mnt/archil/w/sub>, "x.txt", O_RDONLY) = 3</mnt/archil/w/sub/x.txt>
931   openat(AT_FDCWD</mnt/archil/w/sub>, "nope.txt", O_RDONLY) = -1 ENOENT (No such file or directory)
931   access("rel-access.txt", F_OK)     = 0
931   openat(AT_FDCWD</mnt/archil/w/sub>, "out.txt", O_WRONLY|O_CREAT|O_TRUNC, 0666) = 3</mnt/archil/w/sub/out.txt>
932   openat(AT_FDCWD</mnt/archil/w/sub>, ".", O_RDONLY|O_NONBLOCK|O_CLOEXEC|O_DIRECTORY) = 3</mnt/archil/w/sub>
932   getdents64(3</mnt/archil/w/sub>, 0x5614e878c960 /* 4 entries */, 32768) = 112
929   newfstatat(AT_FDCWD</mnt/archil/w/sub>, "../zzz", 0x7fffce970f50, 0) = -1 ENOENT (No such file or directory)
933   openat(AT_FDCWD</mnt/archil/w>, "slow.txt", O_RDONLY <unfinished ...>
934   statx(AT_FDCWD</mnt/archil/w>, "s.txt", AT_STATX_SYNC_AS_STAT, STATX_MODE, {stx_mask=STATX_BASIC_STATS}) = 0
933   <... openat resumed>)             = 3</mnt/archil/w/slow.txt>
934   openat(AT_FDCWD</mnt/archil/w>, ".archil/meta", O_RDONLY) = 3</mnt/archil/w/.archil/meta>
934   openat(AT_FDCWD</mnt/archil/w>, "we\"ird \303\251.txt", O_RDONLY) = 3</x>
'''

def test_parse_trace():
    got = parse_trace(LOG, R)
    assert got["read"] == sorted(["a.txt", "sub/x.txt", "slow.txt", 'we"ird é.txt'])
    assert got["absent"] == ["sub/nope.txt", "zzz"]
    assert got["listdir"] == ["sub"]
    # relative access() resolved through the pid's inherited cwd; out.txt is a write, not a read
    assert got["stat"] == [".", "s.txt", "sub/rel-access.txt"]
