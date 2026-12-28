"""发布渠道核对：索引页解析、版本核对与降级路径。"""

from __future__ import annotations

import json
import os

from repolens import netdata

INDEX_HTML = """<html><body>
<a href="../../packages/flask-0.1.tar.gz">flask-0.1.tar.gz</a>
<a href="../../packages/flask-3.1.3.tar.gz">flask-3.1.3.tar.gz</a>
<a href="../../packages/flask-3.1.3-py3-none-any.whl" data-requires-python="&gt;=3.9">flask-3.1.3-py3-none-any.whl</a>
<a href="../../packages/Flask-2.0.0.zip">Flask-2.0.0.zip</a>
<a href="#top">回到顶部</a>
</body></html>"""


def test_parse_index_counts_versions_and_kinds():
    parsed = netdata.parse_index(INDEX_HTML, "flask")
    assert parsed["files"] == 4
    assert parsed["distinct_versions"] == 3
    assert parsed["latest"] == "3.1.3"
    assert parsed["file_kinds"]["sdist"] == 2
    assert parsed["file_kinds"]["wheel"] == 1
    assert parsed["file_kinds"]["zip"] == 1
    assert parsed["requires_python_share"] == 0.25
    assert parsed["versions"] == ["0.1", "2.0.0", "3.1.3"]


def test_crosscheck_reports_both_directions():
    check = netdata.crosscheck(["v0.1", "v2.0", "v9.9"], ["0.1", "2.0.0", "3.1.3"])
    assert check["matched"] == 2
    assert check["only_in_tags"] == ["9.9.0"]
    assert check["only_in_index"] == ["3.1.3"]
    assert check["tag_coverage"] == round(2 / 3, 4)


def test_collect_without_network_is_disabled(tmp_path):
    result = netdata.collect("flask", ["v0.1"], allow_network=False)
    assert result["status"] == "disabled"
    assert result["available"] is False
    assert "未启用" in result["detail"]


def test_collect_falls_back_to_cache(tmp_path):
    cache = tmp_path / "pypi_index.json"
    cache.write_text(json.dumps(netdata.parse_index(INDEX_HTML, "flask"), ensure_ascii=False), encoding="utf-8")
    result = netdata.collect("flask", ["v0.1"], cache_path=str(cache), allow_network=False)
    assert result["available"] is True
    assert result["index"]["distinct_versions"] == 3
    assert result["crosscheck"]["matched"] == 1


def test_collect_reports_network_failure(tmp_path):
    result = netdata.collect(
        "flask",
        ["v0.1"],
        cache_path=os.path.join(str(tmp_path), "missing.json"),
        url_template="http://127.0.0.1:9/{project}/",
        allow_network=True,
        timeout=1,
    )
    assert result["status"] == "failed"
    assert result["available"] is False
    assert "Error" in result["detail"] or "错误" in result["detail"]
