"""发版节律：版本号解析与标签时间线。"""

from __future__ import annotations

import os
import subprocess

from repolens import releases


def _tag(repo: str, name: str, date: str, message: str = "release") -> None:
    env = dict(os.environ)
    env.update(
        {
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_SYSTEM": os.devnull,
            "GIT_COMMITTER_NAME": "Test Author",
            "GIT_COMMITTER_EMAIL": "author@example.com",
            "GIT_COMMITTER_DATE": date,
            "GIT_AUTHOR_DATE": date,
        }
    )
    subprocess.run(
        ["git", "-C", repo, "tag", "-a", name, "-m", message],
        check=True,
        capture_output=True,
        env=env,
    )


def test_parse_version_variants():
    assert releases.parse_version("v1.2.3") == (1, 2, 3)
    assert releases.parse_version("2.0") == (2, 0)
    assert releases.parse_version("0.12.2") == (0, 12, 2)
    assert releases.parse_version("v3.1.0-rc1") == (3, 1, 0)
    assert releases.parse_version("release-notes") is None
    assert releases.parse_version("") is None


def test_read_tags_and_cadence(demo_repo):
    _tag(demo_repo, "v0.1", "2023-09-01T10:00:00+08:00")
    _tag(demo_repo, "v0.2", "2023-12-01T10:00:00+08:00")
    _tag(demo_repo, "v1.0", "2024-06-01T10:00:00+08:00")
    tags = releases.read_tags(demo_repo)
    assert [t.name for t in tags] == ["v0.1", "v0.2", "v1.0"]
    assert tags[0].normalized == "0.1"
    assert tags[-1].date == "2024-06-01"

    cad = releases.cadence(tags)
    assert cad["count"] == 3
    assert cad["first"]["name"] == "v0.1"
    assert cad["last"]["name"] == "v1.0"
    assert cad["kinds"] == {"主版本": 1, "次版本": 1, "修订": 0}
    assert cad["median_gap_days"] == 137.0
    assert cad["gaps_over_365d"] == 0
    assert [row["year"] for row in cad["per_year"]] == ["2023", "2024"]
    assert cad["intervals"][0]["gap_days"] == 0.0
    assert cad["recent"][-1]["name"] == "v1.0"


def test_cadence_without_tags(demo_repo):
    assert releases.cadence([]) == {"count": 0}
