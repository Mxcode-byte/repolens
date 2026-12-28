"""文件分类规则：把仓库中的每个路径归入源码、数据、构建产物、媒体资产或其他。

分类结果只依赖路径字符串，便于单元测试和跨仓库复用。
"""

from __future__ import annotations

import os
import re
from typing import Dict, Iterable

SOURCE = "source"
DATA = "data"
DERIVED = "derived"
ASSET = "asset"
OTHER = "other"

CLASSES = (SOURCE, DATA, DERIVED, ASSET, OTHER)

CLASS_LABELS: Dict[str, str] = {
    SOURCE: "源文件",
    DATA: "示例数据",
    DERIVED: "构建产物",
    ASSET: "媒体资产",
    OTHER: "其他",
}

# 先按路径模式判定，命中即返回；模式优先级高于扩展名。
_PATH_RULES: Iterable[tuple[re.Pattern, str]] = (
    (re.compile(r"(^|/)__pycache__/"), DERIVED),
    (re.compile(r"(^|/)htmlcov/"), DERIVED),
    (re.compile(r"(^|/)build/"), DERIVED),
    (re.compile(r"(^|/)\.git(ignore|attributes)$"), SOURCE),
    (re.compile(r"\.py,cover$"), DERIVED),
    (re.compile(r"(^|/)\.coverage$"), DERIVED),
    (re.compile(r"sphx-glr-"), DERIVED),
    (re.compile(r"(^|/)slides[\w]*-?\d*\.pdf$", re.I), DERIVED),
    (re.compile(r"\.dot\.pdf$"), DERIVED),
    (re.compile(r"(^|/)buggy/[ab]$"), DERIVED),
    (re.compile(r"(^|/)buggy/\d+$"), DERIVED),
    (re.compile(r"\.(so|o|obj|bin|a|exe|gcda|gcno)$", re.I), DERIVED),
    (re.compile(r"(^|/)git\.log$"), DATA),
    (re.compile(r"(^|/)logfile\.log$"), DATA),
    (re.compile(r"(^|/)\.(env|flaskenv)(\.[\w]+)?$"), SOURCE),
    (re.compile(r"\.lock$"), DERIVED),
)

_EXT_CLASS: Dict[str, str] = {
    # 人工维护的源文件：代码、文档、配置
    ".tex": SOURCE,
    ".md": SOURCE,
    ".rst": SOURCE,
    ".txt": SOURCE,
    ".py": SOURCE,
    ".c": SOURCE,
    ".cpp": SOURCE,
    ".h": SOURCE,
    ".hpp": SOURCE,
    ".sh": SOURCE,
    ".bib": SOURCE,
    ".puml": SOURCE,
    ".dot": SOURCE,
    ".ipynb": SOURCE,
    ".cmake": SOURCE,
    ".cfg": SOURCE,
    ".toml": SOURCE,
    ".ini": SOURCE,
    ".in": SOURCE,
    ".yml": SOURCE,
    ".yaml": SOURCE,
    ".bat": SOURCE,
    ".typed": SOURCE,
    ".html": SOURCE,
    ".css": SOURCE,
    ".js": SOURCE,
    ".svg": SOURCE,
    # 示例数据与外部资料
    ".csv": DATA,
    ".json": DATA,
    ".db": DATA,
    ".sql": DATA,
    ".cnf": DATA,
    ".xml": DERIVED,
    ".log": DERIVED,
    ".aux": DERIVED,
    ".nav": DERIVED,
    ".out": DERIVED,
    ".toc": DERIVED,
    ".snm": DERIVED,
    ".vrb": DERIVED,
    ".bcf": DERIVED,
    ".blg": DERIVED,
    ".bbl": DERIVED,
    ".fls": DERIVED,
    ".pyc": DERIVED,
    ".cov": DERIVED,
    # 媒体资产
    ".png": ASSET,
    ".jpg": ASSET,
    ".jpeg": ASSET,
    ".gif": ASSET,
    ".pdf": ASSET,
}

# 无扩展名的常见文本文件（变更日志、许可证、构建脚本）
_TEXT_NAMES = frozenset({
    "changes", "changelog", "authors", "contributors", "license", "licence",
    "notice", "copying", "makefile", "readme", "install", "todo",
})

_BINARY_EXTS = frozenset({".pdf", ".png", ".jpg", ".jpeg", ".gif", ".pyc", ".db", ".so", ".o", ".obj", ".bin", ".a", ".exe"})

_RENAME_RE = re.compile(r"\{([^{}]*?)\s=>\s([^{}]*?)\}")


def normalize_path(path: str) -> str:
    """统一分隔符，去掉前导 ./，便于跨平台比较。"""
    p = path.replace("\\", "/")
    while p.startswith("./"):
        p = p[2:]
    return p


def expand_rename(path: str) -> str:
    """把 git 的重命名简写 a/{old => new}/f 展开成新路径。"""
    if "=>" not in path:
        return path
    if "{" in path:
        return _RENAME_RE.sub(lambda m: m.group(2), path)
    parts = [seg.strip() for seg in path.split("=>")]
    return parts[-1]


def classify(path: str) -> str:
    """返回路径所属类别。"""
    p = normalize_path(expand_rename(path))
    for pattern, klass in _PATH_RULES:
        if pattern.search(p):
            return klass
    name = p.rsplit("/", 1)[-1].lower()
    ext = os.path.splitext(name)[1].lower()
    if not ext and name in _TEXT_NAMES:
        return SOURCE
    return _EXT_CLASS.get(ext, OTHER)


def is_binary(path: str) -> bool:
    p = normalize_path(expand_rename(path))
    return os.path.splitext(p)[1].lower() in _BINARY_EXTS


def may_parse_python(path: str) -> bool:
    return normalize_path(expand_rename(path)).lower().endswith(".py")
