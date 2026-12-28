import os

from repolens import gitdata
from repolens.store import Store


def test_store_roundtrip(demo_repo, tmp_path):
    commits = gitdata.read_commits(demo_repo)
    changes = gitdata.read_changes(demo_repo)
    files = gitdata.read_tree(demo_repo)
    db = str(tmp_path / "nested" / "index.sqlite")
    with Store(db) as store:
        store.save(commits, changes, files)
        counts = store.counts()
        assert counts["commits"] == len(commits)
        assert counts["changes"] == len(changes)
        assert counts["files"] == len(files)

        cls = store.class_bytes()
        assert any(row["klass"] == "source" for row in cls)
        touches = store.touches_by_class()
        assert sum(int(row["touches"]) for row in touches) == len(changes)
    assert os.path.isfile(db)


def test_store_clear(demo_repo, tmp_path):
    db = str(tmp_path / "index.sqlite")
    with Store(db) as store:
        store.save(gitdata.read_commits(demo_repo), gitdata.read_changes(demo_repo), gitdata.read_tree(demo_repo))
        store.clear()
        assert store.counts() == {"commits": 0, "changes": 0, "files": 0}
