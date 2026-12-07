from archil_occ.validate import Change, ReadSet, ignored, validate

def C(path, change="modified", kind="file", frm=None):
    return Change(path, change, kind, frm)

def reasons(conf):
    return sorted({c.reason for c in conf})

def test_disjoint_commits():
    assert validate(ReadSet(read={"a.py"}), [C("a.py")], [(1, [C("b.py")])]) == []

def test_stale_read_without_write_overlap():
    # T read config and wrote only report: a file-copy merge would accept this.
    conf = validate(ReadSet(read={"config.json"}), [C("report.txt", "added")], [(1, [C("config.json")])])
    assert reasons(conf) == ["stale-read"] and conf[0].committed_version == 1

def test_write_write():
    assert reasons(validate(ReadSet(), [C("a")], [(1, [C("a")])])) == ["write-write"]

def test_phantom_listdir_on_add_and_remove_not_modify():
    rs = ReadSet(listdir={"src"})
    assert reasons(validate(rs, [], [(1, [C("src/new.py", "added")])])) == ["phantom"]
    assert reasons(validate(rs, [], [(1, [C("src/old.py", "removed")])])) == ["phantom"]
    assert validate(rs, [], [(1, [C("src/a.py", "modified")])]) == []
    assert validate(rs, [], [(1, [C("src/deep/x.py", "added")])]) == []

def test_phantom_root_listing():
    assert reasons(validate(ReadSet(listdir={"."}), [], [(1, [C("top.txt", "added")])])) == ["phantom"]

def test_absent_read_then_created():
    rs = ReadSet(absent={"lock", "pkg/mod.py"})
    assert reasons(validate(rs, [], [(1, [C("lock", "added")])])) == ["phantom"]
    assert reasons(validate(rs, [], [(1, [C("pkg", "added", "directory")])])) == ["phantom"]
    assert validate(rs, [], [(1, [C("lock", "removed")])]) == []

def test_rename_is_remove_plus_add():
    ch = C("new.txt", "renamed", frm="old.txt")
    assert reasons(validate(ReadSet(read={"old.txt"}), [], [(1, [ch])])) == ["stale-read"]
    assert reasons(validate(ReadSet(absent={"new.txt"}), [], [(1, [ch])])) == ["phantom"]

def test_removed_ancestor():
    rm = C("src", "removed", "directory")
    assert reasons(validate(ReadSet(read={"src/a.py"}), [], [(1, [rm])])) == ["stale-read"]
    assert reasons(validate(ReadSet(), [C("src/b.py", "added")], [(1, [rm])])) == ["write-write"]
    assert reasons(validate(ReadSet(), [rm], [(1, [C("src/b.py", "added")])])) == ["write-write"]

def test_two_mkdirs_commute_but_file_vs_dir_does_not():
    d = C("out", "added", "directory")
    assert validate(ReadSet(), [d, C("out/a", "added")], [(1, [d, C("out/b", "added")])]) == []
    assert reasons(validate(ReadSet(), [C("out", "added", "file")], [(1, [d])])) == ["write-write"]

def test_stat_of_directory_ignores_child_churn():
    rs = ReadSet(stat={"src"})
    assert validate(rs, [], [(1, [C("src", "modified", "directory")])]) == []
    assert reasons(validate(rs, [], [(1, [C("src", "removed", "directory")])])) == ["stale-read"]

def test_only_commits_passed_are_checked_and_ignore_patterns():
    assert validate(ReadSet(read={"a"}), [], []) == []
    conf = validate(ReadSet(read={"node_modules/x/i.js", "__pycache__/m.pyc"}),
                    [C("build/o.bin")],
                    [(1, [C("node_modules/x/i.js"), C("build/o.bin"), C("__pycache__/m.pyc")])],
                    ignore=["node_modules", "build", "__pycache__"])
    assert conf == []
    assert ignored("a/b/__pycache__/x.pyc", ["__pycache__"]) and not ignored("src/a.py", ["build"])

def test_directory_opened_for_read_ignores_child_churn():
    rs = ReadSet(read={"shop"})
    assert validate(rs, [], [(1, [C("shop", "modified", "directory")])]) == []
