"""发布渠道核对：用 requests 抓取包索引页面，用 bs4 解析可用版本，与 git 标签交叉验证。

课程第 6 讲（Requests）与第 7 讲（BeautifulSoup）的用法在这里落地：
会话、超时、重试、异常分支用于抓取，CSS 选择与属性取值用于解析。
"""

from __future__ import annotations

import json
import os
import re
from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple

import requests
from bs4 import BeautifulSoup

from .releases import parse_version

DEFAULT_INDEX_URL = "https://pypi.tuna.tsinghua.edu.cn/simple/{project}/"
USER_AGENT = "repolens/1.1 (+https://github.com/)"
_TIMEOUT = 8
_RETRIES = 2

_FILENAME_RE = re.compile(r"^(?P<name>.+?)-(?P<version>\d+(?:\.\d+)*)[-.](?P<rest>.+)$")


def fetch_index(project: str, url_template: str = DEFAULT_INDEX_URL, timeout: int = _TIMEOUT, retries: int = _RETRIES) -> Dict[str, object]:
    """抓取项目的索引页，返回 {status, url, html, error}，不抛异常。"""
    url = url_template.format(project=project)
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT, "Accept": "text/html"})
    last_error = ""
    for attempt in range(retries + 1):
        try:
            resp = session.get(url, timeout=timeout)
            resp.raise_for_status()
            return {"status": "ok", "url": resp.url, "html": resp.text, "error": "", "attempts": attempt + 1}
        except requests.RequestException as exc:  # 网络、超时、HTTP 错误统一降级
            last_error = f"{type(exc).__name__}: {exc}"
    return {"status": "failed", "url": url, "html": "", "error": last_error, "attempts": retries + 1}


def parse_index(html: str, project: str) -> Dict[str, object]:
    """解析索引页：可用版本集合、分发文件类型与最新版本。"""
    soup = BeautifulSoup(html or "", "html.parser")
    versions: Set[Tuple[int, ...]] = set()
    kinds: Dict[str, int] = {}
    files = 0
    requires_python = 0
    for anchor in soup.find_all("a"):
        href = anchor.get("href") or ""
        text = (anchor.get_text() or "").strip() or href.rsplit("/", 1)[-1]
        if anchor.get("data-requires-python"):
            requires_python += 1
        if text.endswith(".whl"):
            kind = "wheel"
        elif text.endswith(".tar.gz"):
            kind = "sdist"
        elif text.endswith(".zip"):
            kind = "zip"
        elif text.endswith(".egg"):
            kind = "egg"
        else:
            kind = "其他"
        m = _FILENAME_RE.match(text)
        if not m:
            continue
        version = parse_version(m.group("version"))
        if version is None:
            continue
        files += 1
        kinds[kind] = kinds.get(kind, 0) + 1
        versions.add(version)
    ordered = sorted(versions)
    return {
        "project": project,
        "files": files,
        "distinct_versions": len(ordered),
        "file_kinds": kinds,
        "requires_python_share": round(requires_python / files, 4) if files else 0.0,
        "versions": [".".join(str(p) for p in v) for v in ordered],
        "latest": ".".join(str(p) for p in ordered[-1]) if ordered else "",
    }


def _norm(values: Iterable[str]) -> Set[str]:
    out: Set[str] = set()
    for value in values:
        parsed = parse_version(value)
        if parsed is None:
            continue
        padded = list(parsed) + [0, 0, 0]
        out.add(".".join(str(p) for p in padded[:3]))
    return out


def crosscheck(tag_names: Sequence[str], index_versions: Sequence[str]) -> Dict[str, object]:
    """git 标签与索引页版本的差集，用于发现“打了标签没发布”或“发布了没标签”。"""
    tags = _norm(tag_names)
    published = _norm(index_versions)
    only_tags = sorted(tags - published)
    only_index = sorted(published - tags)
    both = sorted(tags & published)
    return {
        "matched": len(both),
        "only_in_tags": only_tags,
        "only_in_index": only_index,
        "tag_coverage": round(len(both) / len(tags), 4) if tags else 0.0,
        "index_coverage": round(len(both) / len(published), 4) if published else 0.0,
    }


def collect(
    project: str,
    tag_names: Sequence[str],
    cache_path: Optional[str] = None,
    url_template: str = DEFAULT_INDEX_URL,
    allow_network: bool = True,
    timeout: int = _TIMEOUT,
) -> Dict[str, object]:
    """抓取并解析索引页，失败时退化到本地缓存；返回可直接写入 metrics.json 的字典。"""
    parsed: Optional[Dict[str, object]] = None
    status = "disabled"
    detail = "未启用网络采集"
    url = url_template.format(project=project)

    if allow_network:
        result = fetch_index(project, url_template=url_template, timeout=timeout)
        if result["status"] == "ok":
            parsed = parse_index(str(result["html"]), project)
            status = "ok"
            detail = f"抓取成功，{result['attempts']} 次尝试"
            url = str(result["url"])
            if cache_path:
                os.makedirs(os.path.dirname(cache_path) or ".", exist_ok=True)
                with open(cache_path, "w", encoding="utf-8") as fh:
                    json.dump(parsed, fh, ensure_ascii=False, indent=2)
        else:
            status = "failed"
            detail = str(result["error"])

    if parsed is None and cache_path and os.path.isfile(cache_path):
        with open(cache_path, encoding="utf-8") as fh:
            parsed = json.load(fh)
        status = "cached" if status != "disabled" else "disabled"
        detail = detail + "；使用本地缓存" if status == "cached" else detail

    if parsed is None:
        return {"status": status, "detail": detail, "url": url, "available": False}

    check = crosscheck(tag_names, parsed.get("versions", []))
    return {
        "status": status,
        "detail": detail,
        "url": url,
        "available": True,
        "index": parsed,
        "crosscheck": check,
    }
