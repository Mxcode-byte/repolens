from datetime import datetime, timezone, timedelta

import pytest

from repolens import gitdata, metrics, taxonomy
from repolens.gitdata import Change, Commit, TreeFile

TZ = timezone(timedelta(hours=8))


def make_ts(text: str) -> int:
    return int(datetime.strptime(text, "%Y-%m-%d %H:%M").replace(tzinfo=TZ).timestamp())


def commit(sha: str, name: str, email: str, ts: str, subject: str) -> Commit:
    return Commit(sha=sha, author_name=name, author_email=email, timestamp=make_ts(ts), subject=subject)


def test_read_commits_and_changes(demo_repo):
    commits = gitdata.read_commits(demo_repo)
    changes = gitdata.read_changes(demo_repo)
    files = gitdata.read_tree(demo_repo)
    assert len(commits) == 5
    assert commits[0].subject == "init"
    assert commits[-1].subject == "misc"
    assert all(c.identity == "author@example.com" for c in commits)
    assert len(changes) >= 6
    assert any(ch.path == "part1/lecture1/slides.tex" for ch in changes)
    assert {f.path for f in files} >= {"README.md", "part2/lecture5/tool.py"}


def test_identity_key_merges_alias_emails():
    assert gitdata.identity_key("Zhilei Ren", "ZREN@dlut.edu.cn") == gitdata.identity_key("zhilei", "zren@dlut.edu.cn")
    assert gitdata.identity_key("A", "a@x.com") != gitdata.identity_key("A", "b@x.com")


def test_authorship_normalizes_and_counts_bus_factor():
    commits = [
        commit("1", "Zhilei Ren", "zren@dlut.edu.cn", "2023-09-01 10:00", "init"),
        commit("2", "zhilei", "zren@dlut.edu.cn", "2023-09-02 10:00", "update"),
        commit("3", "ren", "zren@dlut.edu.cn", "2023-09-03 10:00", "misc"),
        commit("4", "Guest", "guest@example.com", "2023-09-04 10:00", "add slides"),
    ]
    auth = metrics.authorship(commits)
    assert auth["author_strings"] == 4
    assert auth["authors_normalized"] == 2
    assert auth["top_share"] == 0.75
    assert auth["bus_factor"] == 1
    assert auth["authors"][0]["names"] == ["Zhilei Ren", "ren", "zhilei"]


def test_monthly_activity_and_classification():
    commits = [
        commit("1", "A", "a@x.com", "2023-09-01 10:00", "init"),
        commit("2", "A", "a@x.com", "2023-10-02 10:00", "update"),
    ]
    changes = [
        Change("1", "part1/lecture1/slides.tex", 10, 0, False),
        Change("1", "part1/lecture1/slides.aux", 5, 0, False),
        Change("2", "part1/lecture1/slides.png", 0, 0, True),
    ]
    files = [TreeFile("part1/lecture1/slides.tex", 1000), TreeFile("part1/lecture1/slides.png", 9000)]
    monthly = metrics.monthly_activity(commits, changes)
    assert [row["month"] for row in monthly] == ["2023-09", "2023-10"]
    assert monthly[0]["commits"] == 1
    assert monthly[0]["source_added"] == 10

    cls = metrics.classification(changes, files)
    by = {row["klass"]: row for row in cls["classes"]}
    assert by[taxonomy.SOURCE]["touches"] == 1
    assert by[taxonomy.DERIVED]["touches"] == 1
    assert by[taxonomy.ASSET]["files"] == 1
    assert cls["derived_plus_asset_touch_share"] == pytest.approx(2 / 3, abs=1e-3)


def test_messages_and_rhythm():
    commits = [
        commit("1", "A", "a@x.com", "2023-09-01 10:00", "init"),
        commit("2", "A", "a@x.com", "2023-09-02 11:00", "fix bug in slides"),
        commit("3", "A", "a@x.com", "2023-09-03 12:00", "misc"),
    ]
    msg = metrics.messages(commits)
    assert msg["count"] == 3
    assert msg["single_word_count"] == 2
    categories = {c["label"]: c["count"] for c in msg["categories"]}
    assert categories.get("修复") == 1
    assert categories.get("更新/杂项") == 1

    rhythm = metrics.rhythm(commits)
    assert sum(rhythm["weekday_counts"]) == 3
    assert rhythm["month_counts"][8] == 3


def test_rhythm_rules_for_message_classification():
    assert metrics.classify_message("fix typo") == "修复"
    assert metrics.classify_message("refactor parser") == "重构/整理"
    assert metrics.classify_message("add demo") == "新增内容"
    assert metrics.classify_message("update") == "更新/杂项"
    assert metrics.classify_message("zzz") == "其他"


def test_lifecycle_and_growth():
    commits = [
        commit("1", "A", "a@x.com", "2023-09-01 10:00", "init"),
        commit("2", "A", "a@x.com", "2023-10-01 10:00", "update"),
    ]
    changes = [
        Change("1", "part1/lecture1/slides.tex", 100, 0, False),
        Change("2", "part1/lecture1/slides.tex", 10, 30, False),
        Change("2", "README.md", 5, 0, False),
    ]
    life = metrics.lifecycle(commits, changes)
    by_unit = {row["unit"]: row for row in life}
    assert by_unit["part1/lecture1"]["commits"] == 2
    assert by_unit["part1/lecture1"]["files"] == 1
    assert by_unit["README"]["files"] == 1

    growth = metrics.growth_curve(commits, changes)
    assert growth[0]["cumulative_lines"] == 100
    assert growth[1]["cumulative_lines"] == 85
    assert growth[1]["source_files"] == 2


def test_unit_of_rules():
    assert metrics.unit_of("src/flask/app.py") == "flask/app"
    assert metrics.unit_of("tests/test_basic.py") == "tests/test_basic"
    assert metrics.unit_of("docs/api.rst") == "docs"
    assert metrics.unit_of("CHANGES.rst") == "CHANGES"
    assert metrics.unit_of("part3/lecture11/triangle.py") == "lecture11/triangle"
    assert metrics.unit_of("") == "根目录"


def test_gini_bounds():
    assert metrics._gini([10, 10, 10]) == 0.0
    assert metrics._gini([0]) == 0.0
    assert 0.0 < metrics._gini([100, 1]) < 1.0
