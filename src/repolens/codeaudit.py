"""Python 代码资产审计：基于标准库 ast 做复杂度度量，基于 libcst 做风格与风险检查。"""

from __future__ import annotations

import ast
import os
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence

import libcst as cst
from libcst.metadata import MetadataWrapper, PositionProvider

STDLIB = {
    "os", "sys", "re", "json", "math", "time", "random", "datetime", "itertools", "functools",
    "collections", "subprocess", "argparse", "sqlite3", "typing", "dataclasses", "pathlib",
    "unittest", "logging", "csv", "hashlib", "socket", "threading", "multiprocessing", "ast",
    "string", "shutil", "glob", "io", "traceback", "pdb", "cProfile", "pstats", "textwrap",
    "types", "turtle", "tkinter", "email", "urllib", "platform", "signal", "gc", "inspect",
    "dis", "warnings", "enum", "abc", "copy", "pickle", "base64", "configparser", "xml",
    "html", "http", "ssl", "ctypes", "decimal", "fractions", "getpass", "heapq", "weakref",
    "builtins", "marshal", "queue", "select", "statistics", "struct", "tarfile", "zipfile",
    "tempfile", "unicodedata", "uuid", "operator", "bisect", "array", "codecs", "pprint",
    "__future__", "asyncio", "contextlib", "contextvars", "importlib", "errno", "code",
    "pkgutil", "site", "sysconfig", "timeit", "doctest", "secrets", "shlex", "difflib",
    "filecmp", "fnmatch", "linecache", "trace", "gzip", "bz2", "lzma", "zlib", "mmap",
    "binascii", "stat", "locale", "getopt", "optparse", "cmd", "atexit", "faulthandler",
    "wsgiref", "cgi", "smtplib", "ftplib", "socketserver", "pydoc", "reprlib", "venv",
    "tomllib", "graphlib", "zoneinfo", "concurrent", "posixpath", "ntpath",
    "readline", "rlcompleter", "sre_compile", "sre_constants", "encodings",
}

_DECISION_NODES = (
    ast.If, ast.For, ast.AsyncFor, ast.While, ast.ExceptHandler,
    ast.With, ast.AsyncWith, ast.Assert, ast.IfExp,
)


@dataclass
class CodeUnit:
    path: str
    loc: int
    blank: int
    functions: int
    classes: int
    max_cc: int
    avg_cc: float
    stdlib_imports: List[str] = field(default_factory=list)
    thirdparty_imports: List[str] = field(default_factory=list)
    smells: Dict[str, int] = field(default_factory=dict)
    docstring_ratio: float = 0.0
    max_cc_function: str = ""

    def to_dict(self) -> Dict[str, object]:
        return {
            "path": self.path,
            "loc": self.loc,
            "blank": self.blank,
            "functions": self.functions,
            "classes": self.classes,
            "max_cc": self.max_cc,
            "avg_cc": self.avg_cc,
            "max_cc_function": self.max_cc_function,
            "stdlib_imports": sorted(set(self.stdlib_imports)),
            "thirdparty_imports": sorted(set(self.thirdparty_imports)),
            "smells": dict(sorted(self.smells.items())),
            "docstring_ratio": self.docstring_ratio,
        }


def cyclomatic_complexity(node: ast.AST) -> int:
    """McCabe 圈复杂度：判定节点数 + 1。"""
    score = 1
    for child in ast.walk(node):
        if isinstance(child, _DECISION_NODES):
            score += 1
        elif isinstance(child, ast.BoolOp):
            score += max(len(child.values) - 1, 1)
        elif isinstance(child, ast.comprehension):
            score += len(child.ifs)
    return score


def function_metrics(tree: ast.AST) -> List[Dict[str, object]]:
    rows = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            rows.append({"name": node.name, "cc": cyclomatic_complexity(node), "lineno": getattr(node, "lineno", 0)})
    return rows


def collect_imports(tree: ast.AST, local: Sequence[str] = ()) -> Dict[str, List[str]]:
    stdlib: List[str] = []
    third: List[str] = []
    local_set = {name.lower() for name in local}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                _bucket(alias.name.split(".")[0], stdlib, third, local_set)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                continue
            if node.module:
                _bucket(node.module.split(".")[0], stdlib, third, local_set)
    return {"stdlib": stdlib, "thirdparty": third}


def _bucket(name: str, stdlib: List[str], third: List[str], local: set) -> None:
    if not name or name.startswith("_"):
        return
    if name.lower() in local:
        return
    if name in STDLIB:
        stdlib.append(name)
    else:
        third.append(name)


class _SmellVisitor(cst.CSTVisitor):
    """检测常见的可维护性风险写法。"""

    def __init__(self) -> None:
        self.counts: Dict[str, int] = {}

    def _hit(self, key: str) -> None:
        self.counts[key] = self.counts.get(key, 0) + 1

    def visit_ExceptHandler(self, node: cst.ExceptHandler) -> Optional[bool]:
        if node.type is None:
            self._hit("bare_except")
        return True

    def visit_ImportFrom(self, node: cst.ImportFrom) -> Optional[bool]:
        if isinstance(node.names, cst.ImportStar):
            self._hit("wildcard_import")
        return True

    def visit_Call(self, node: cst.Call) -> Optional[bool]:
        func = node.func
        name = ""
        if isinstance(func, cst.Name):
            name = func.value
        elif isinstance(func, cst.Attribute):
            name = _attr_name(func)
        if name in ("eval", "exec"):
            self._hit("dynamic_exec")
        if name == "os.system":
            self._hit("shell_call")
        return True

    def visit_FunctionDef(self, node: cst.FunctionDef) -> Optional[bool]:
        for param in node.params.params + node.params.kwonly_params:
            value = param.default
            if value is None:
                continue
            if isinstance(value, (cst.List, cst.Dict, cst.Set)):
                self._hit("mutable_default")
            elif isinstance(value, cst.Call) and isinstance(value.func, cst.Name) and value.func.value in ("list", "dict", "set"):
                self._hit("mutable_default")
        return True


def _attr_name(node: cst.Attribute) -> str:
    parts = []
    current: cst.BaseExpression = node
    while isinstance(current, cst.Attribute):
        parts.append(current.attr.value)
        current = current.value
    if isinstance(current, cst.Name):
        parts.append(current.value)
    return ".".join(reversed(parts))


def libcst_smells(source: str) -> Dict[str, int]:
    try:
        module = cst.parse_module(source)
    except Exception:  # noqa: BLE001 - 语法不兼容时放弃细粒度检查
        return {"parse_error": 1}
    visitor = _SmellVisitor()
    MetadataWrapper(module).visit(visitor)
    return visitor.counts


_TODO_RE = re.compile(r"(TODO|FIXME|XXX)", re.I)


def audit_source(path: str, source: str, local_modules: Sequence[str] = ()) -> CodeUnit:
    lines = source.splitlines()
    loc = len(lines)
    blank = sum(1 for line in lines if not line.strip())
    path_key = path.replace("\\", "/")
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return CodeUnit(
            path=path_key, loc=loc, blank=blank, functions=0, classes=0,
            max_cc=0, avg_cc=0.0, smells={"syntax_error": 1},
        )
    funcs = function_metrics(tree)
    classes = [n for n in ast.walk(tree) if isinstance(n, ast.ClassDef)]
    imports = collect_imports(tree, local_modules)
    smells = libcst_smells(source)
    todos = len(_TODO_RE.findall(source))
    if todos:
        smells["todo_comment"] = todos
    max_row = max(funcs, key=lambda r: int(r["cc"]), default={"name": "", "cc": 0})
    avg_cc = round(sum(int(f["cc"]) for f in funcs) / len(funcs), 2) if funcs else 0.0
    docstrings = sum(1 for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Module)) and ast.get_docstring(n))
    targets = sum(1 for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))) + 1
    return CodeUnit(
        path=path_key,
        loc=loc,
        blank=blank,
        functions=len(funcs),
        classes=len(classes),
        max_cc=int(max_row["cc"]),
        avg_cc=avg_cc,
        stdlib_imports=imports["stdlib"],
        thirdparty_imports=imports["thirdparty"],
        smells=smells,
        docstring_ratio=round(docstrings / max(targets, 1), 4),
        max_cc_function=str(max_row["name"]),
    )


def audit_repository(repo: str, files: Sequence[str], history: Sequence[str] = ()) -> List[CodeUnit]:
    """审计仓库内的 Python 文件；history 用于把已删除的历史路径也算作本地模块。"""
    units = []
    local = _local_modules(list(files) + list(history))
    for rel in files:
        if not rel.lower().endswith(".py"):
            continue
        full = os.path.join(repo, rel.replace("/", os.sep))
        if not os.path.isfile(full):
            continue
        with open(full, "r", encoding="utf-8", errors="replace") as fh:
            units.append(audit_source(rel, fh.read(), local))
    return units


def _local_modules(files: Sequence[str]) -> List[str]:
    """仓库内的模块与包名：文件名主干 + 所有目录名。

    示例代码常用 ``import flaskr`` 之类导入同仓库包，若不做这层过滤，
    会被统计成第三方依赖。
    """
    names = set()
    for rel in files:
        parts = [p for p in rel.replace("\\", "/").split("/") if p]
        if not parts:
            continue
        stem = os.path.splitext(parts[-1])[0]
        names.add(stem.lower())
        for part in parts[:-1]:
            names.add(part.lower())
    return sorted(names)


def summarize(units: Sequence[CodeUnit]) -> Dict[str, object]:
    total_loc = sum(u.loc for u in units)
    smell_totals: Dict[str, int] = {}
    for u in units:
        for key, value in u.smells.items():
            smell_totals[key] = smell_totals.get(key, 0) + value
    third = sorted({lib for u in units for lib in u.thirdparty_imports})
    top = sorted(units, key=lambda u: (-u.max_cc, -u.loc))[:5]
    return {
        "files": len(units),
        "total_loc": total_loc,
        "avg_loc": round(total_loc / len(units), 1) if units else 0,
        "functions": sum(u.functions for u in units),
        "classes": sum(u.classes for u in units),
        "high_complexity_files": sum(1 for u in units if u.max_cc > 5),
        "max_cc": max((u.max_cc for u in units), default=0),
        "smells": dict(sorted(smell_totals.items())),
        "thirdparty_libraries": third,
        "thirdparty_file_coverage": round(
            sum(1 for u in units if u.thirdparty_imports) / len(units), 4
        ) if units else 0.0,
        "top_complex": [{"path": u.path, "max_cc": u.max_cc, "function": u.max_cc_function, "loc": u.loc} for u in top],
    }


_TEX_BLOCK_RE = re.compile(r"\\begin\{(lstlisting|verbatim|minted|pycode)\}")


def code_blocks_in_tex(source: str) -> int:
    return len(_TEX_BLOCK_RE.findall(source))
