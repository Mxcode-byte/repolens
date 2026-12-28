"""git 仓库数据采集：提交元数据、逐文件变更统计与工作区文件清单。"""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from typing import Dict, List, Optional

from . import taxonomy

_FS = "\x1f"
_RS = "\x1e"


@dataclass(frozen=True)
class Commit:
    sha: str
    author_name: str
    author_email: str
    timestamp: int
    subject: str
    body: str = ""

    @property
    def message(self) -> str:
        return (self.subject + "\n" + self.body).strip()

    @property
    def identity(self) -> str:
        return identity_key(self.author_name, self.author_email)


@dataclass(frozen=True)
class Change:
    sha: str
    path: str
    added: int
    deleted: int
    is_binary: bool

    @property
    def churn(self) -> int:
        if self.is_binary:
            return 0
        return max(self.added, 0) + max(self.deleted, 0)

    @property
    def klass(self) -> str:
        return taxonomy.classify(self.path)


@dataclass(frozen=True)
class TreeFile:
    path: str
    size: int

    @property
    def klass(self) -> str:
        return taxonomy.classify(self.path)


class GitError(RuntimeError):
    pass


def identity_key(name: str, email: str) -> str:
    """将作者身份归一化为邮箱小写形式。

    同一个人的姓名拼写常有差异，邮箱更稳定；因此以邮箱作为主键。
    """
    mail = (email or "").strip().lower()
    if mail:
        return mail
    return (name or "").strip().lower()


def _run(repo: str, args: List[str]) -> str:
    cmd = ["git", "-c", "core.quotepath=false", "-C", repo] + args
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        raise GitError(proc.stderr.strip() or "git 执行失败")
    return proc.stdout


def is_repository(path: str) -> bool:
    if not os.path.isdir(path):
        return False
    try:
        return _run(path, ["rev-parse", "--is-inside-work-tree"]).strip() == "true"
    except GitError:
        return False


def read_commits(repo: str) -> List[Commit]:
    """按时间正序读取全部提交。"""
    fmt = "%H%x1f%an%x1f%ae%x1f%at%x1f%s%x1f%b%x1e"
    out = _run(repo, ["log", "--reverse", "--pretty=format:" + fmt])
    commits: List[Commit] = []
    for record in out.split(_RS):
        record = record.strip("\n")
        if not record:
            continue
        parts = record.split(_FS)
        if len(parts) < 6:
            continue
        sha, name, email, ts, subject = parts[0], parts[1], parts[2], parts[3], parts[4]
        body = _FS.join(parts[5:])
        try:
            stamp = int(ts)
        except ValueError:
            continue
        commits.append(
            Commit(
                sha=sha.strip(),
                author_name=name.strip(),
                author_email=email.strip(),
                timestamp=stamp,
                subject=subject.strip(),
                body=body.strip(),
            )
        )
    return commits


def read_changes(repo: str) -> List[Change]:
    """读取每个提交的逐文件增删行数，二进制文件的增删行数记为 0。"""
    marker = "@@@COMMIT@@@"
    out = _run(repo, ["log", "--reverse", "--numstat", "--pretty=format:" + marker + "%H"])
    changes: List[Change] = []
    sha: Optional[str] = None
    for line in out.split("\n"):
        if line.startswith(marker):
            sha = line[len(marker):].strip()
            continue
        if not line.strip() or sha is None:
            continue
        parts = line.split("\t")
        if len(parts) != 3:
            continue
        added_s, deleted_s, path = parts
        binary = added_s == "-" or deleted_s == "-"
        path = taxonomy.expand_rename(path).strip()
        if not path:
            continue
        added = 0 if binary else _to_int(added_s)
        deleted = 0 if binary else _to_int(deleted_s)
        changes.append(Change(sha=sha, path=path, added=added, deleted=deleted, is_binary=binary))
    return changes


def read_tree(repo: str) -> List[TreeFile]:
    """读取 HEAD 中的文件与字节数。"""
    out = _run(repo, ["ls-tree", "-r", "-l", "-z", "HEAD"])
    files: List[TreeFile] = []
    for entry in out.split("\x00"):
        if not entry.strip():
            continue
        meta, _, path = entry.partition("\t")
        cols = meta.split()
        if len(cols) < 4:
            continue
        try:
            size = int(cols[3])
        except ValueError:
            size = 0
        files.append(TreeFile(path=path.strip(), size=size))
    return files


def read_blob(repo: str, path: str, rev: str = "HEAD") -> Optional[str]:
    """读取某次提交下的文本文件内容，二进制或不可读时返回 None。"""
    try:
        return _run(repo, ["show", f"{rev}:{path}"])
    except GitError:
        return None


def _to_int(value: str) -> int:
    try:
        return int(value)
    except ValueError:
        return 0


def profile_repository(repo: str) -> Dict[str, object]:
    """采集一个仓库并给出概要，供 CLI 打印。"""
    commits = read_commits(repo)
    changes = read_changes(repo)
    files = read_tree(repo)
    return {
        "repo": os.path.abspath(repo),
        "commits": len(commits),
        "changes": len(changes),
        "files": len(files),
    }
