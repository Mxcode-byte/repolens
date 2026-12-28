"""测试夹具：构造一个可控提交历史的临时 git 仓库。"""

from __future__ import annotations

import os
import subprocess

import pytest


def _git(repo: str, *args: str, env: dict | None = None) -> None:
    full = dict(os.environ)
    full.setdefault("GIT_CONFIG_GLOBAL", os.devnull)
    full.setdefault("GIT_CONFIG_SYSTEM", os.devnull)
    full["GIT_AUTHOR_NAME"] = "Test Author"
    full["GIT_AUTHOR_EMAIL"] = "author@example.com"
    full["GIT_COMMITTER_NAME"] = "Test Author"
    full["GIT_COMMITTER_EMAIL"] = "author@example.com"
    if env:
        full.update(env)
    subprocess.run(["git", "-C", repo] + list(args), check=True, capture_output=True, env=full)


def _write(repo: str, rel: str, text: str) -> None:
    path = os.path.join(repo, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True) if os.path.dirname(path) else None
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


@pytest.fixture()
def demo_repo(tmp_path):
    repo = str(tmp_path / "demo")
    os.makedirs(repo, exist_ok=True)
    _git(repo, "init")
    _git(repo, "config", "user.name", "Test Author")
    _git(repo, "config", "user.email", "author@example.com")

    plan = [
        ("2023-09-01T10:00:00+08:00", "init", {"README.md": "# demo\n"}),
        (
            "2023-09-08T11:30:00+08:00",
            "add slides",
            {
                "part1/lecture1/slides.tex": "\\documentclass{beamer}\n\\begin{document}\nhi\n\\end{document}\n",
                "part1/lecture1/slides.aux": "aux content\n",
            },
        ),
        (
            "2023-09-15T09:15:00+08:00",
            "fix bug in slides",
            {"part1/lecture1/slides.tex": "\\documentclass{beamer}\n\\begin{document}\nhello\n\\end{document}\n"},
        ),
        (
            "2024-03-02T20:45:00+08:00",
            "add code",
            {
                "part2/lecture5/tool.py": "import json\n\ndef load(path):\n    try:\n        return json.load(open(path))\n    except:\n        return {}\n",
            },
        ),
        (
            "2024-03-03T21:10:00+08:00",
            "misc",
            {"part2/lecture5/slides.aux": "aux updated\n"},
        ),
    ]
    for date, subject, files in plan:
        for rel, text in files.items():
            _write(repo, rel, text)
        _git(repo, "add", "-A")
        _git(repo, "commit", "-m", subject, env={"GIT_AUTHOR_DATE": date, "GIT_COMMITTER_DATE": date})
    return repo
