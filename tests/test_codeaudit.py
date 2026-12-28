import ast

import pytest

from repolens import codeaudit

SAMPLE = '''
import json
import requests


def load(path, cache={}):
    try:
        with open(path) as fh:
            return json.load(fh)
    except:
        return {}


def classify(x):
    if x > 10:
        return "big"
    for i in range(x):
        if i % 2:
            continue
    return "small"
'''

WILDCARD = "from os import *\n"
EXEC = "def run(code):\n    eval(code)\n"


def test_cyclomatic_simple():
    tree = ast.parse("def f():\n    return 1\n")
    func = tree.body[0]
    assert codeaudit.cyclomatic_complexity(func) == 1


def test_cyclomatic_decision_points():
    tree = ast.parse("def f(x):\n    if x:\n        return 1\n    return 0\n")
    assert codeaudit.cyclomatic_complexity(tree.body[0]) == 2


def test_function_metrics_returns_rows():
    tree = ast.parse(SAMPLE)
    rows = codeaudit.function_metrics(tree)
    names = {r["name"] for r in rows}
    assert names == {"load", "classify"}
    classify_cc = next(r["cc"] for r in rows if r["name"] == "classify")
    assert classify_cc >= 3


def test_imports_split_stdlib_and_thirdparty():
    tree = ast.parse(SAMPLE)
    imports = codeaudit.collect_imports(tree)
    assert "json" in imports["stdlib"]
    assert "requests" in imports["thirdparty"]


def test_smells_detect_bare_except_and_mutable_default():
    smells = codeaudit.libcst_smells(SAMPLE)
    assert smells.get("bare_except") == 1
    assert smells.get("mutable_default") == 1


def test_smells_detect_wildcard_and_dynamic_exec():
    assert codeaudit.libcst_smells(WILDCARD).get("wildcard_import") == 1
    assert codeaudit.libcst_smells(EXEC).get("dynamic_exec") == 1


def test_audit_source_summarizes_file():
    unit = codeaudit.audit_source("pkg/tool.py", SAMPLE)
    assert unit.loc >= 15
    assert unit.functions == 2
    assert unit.smells.get("bare_except") == 1
    assert unit.avg_cc >= 1


def test_audit_source_handles_syntax_error():
    unit = codeaudit.audit_source("bad.py", "def broken(:\n")
    assert unit.smells == {"syntax_error": 1}
    assert unit.functions == 0


def test_summarize_aggregates():
    units = [
        codeaudit.audit_source("a.py", SAMPLE),
        codeaudit.audit_source("b.py", EXEC),
    ]
    summary = codeaudit.summarize(units)
    assert summary["files"] == 2
    assert summary["functions"] == 3
    assert summary["smells"].get("bare_except") == 1
    assert "requests" in summary["thirdparty_libraries"]


def test_code_blocks_in_tex():
    tex = "\\begin{lstlisting}\nx=1\n\\end{lstlisting}\n\\begin{verbatim}\ny\n\\end{verbatim}\n"
    assert codeaudit.code_blocks_in_tex(tex) == 2


def test_audit_repository_reads_files(demo_repo):
    units = codeaudit.audit_repository(demo_repo, ["part2/lecture5/tool.py"])
    assert len(units) == 1
    assert units[0].smells.get("bare_except") == 1
