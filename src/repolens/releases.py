"""版本发布节律：从 git 标签重建发版时间线，度量发版频率与版本号纪律。"""

from __future__ import annotations

import re
import statistics
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Sequence, Tuple

from . import gitdata

TZ = timezone(timedelta(hours=8))

_VERSION_RE = re.compile(r"^[vV]?(\d+(?:\.\d+)*)(?:[-+~].*)?$")
_PRERELEASE_RE = re.compile(r"(a|b|rc|alpha|beta|dev|pre)[.\-]?\d*$", re.IGNORECASE)


@dataclass(frozen=True)
class Tag:
    """一个版本标签。"""

    name: str
    version: Tuple[int, ...]
    timestamp: int

    @property
    def date(self) -> str:
        return datetime.fromtimestamp(self.timestamp, tz=TZ).strftime("%Y-%m-%d")

    @property
    def normalized(self) -> str:
        return ".".join(str(p) for p in self.version)

    @property
    def is_prerelease(self) -> bool:
        return bool(_PRERELEASE_RE.search(self.name))


def parse_version(text: str) -> Optional[Tuple[int, ...]]:
    """把 v1.2.3 / 1.2 / 2.0-rc1 之类解析成数字元组，无法识别时返回 None。"""
    m = _VERSION_RE.match((text or "").strip())
    if not m:
        return None
    parts = [int(p) for p in m.group(1).split(".") if p != ""]
    return tuple(parts) if parts else None


def read_tags(repo: str) -> List[Tag]:
    """读取全部标签及其创建时间（按时间正序）。"""
    out = gitdata._run(repo, ["for-each-ref", "refs/tags", "--format=%(refname:short)\x1f%(creatordate:unix)"])
    tags: List[Tag] = []
    for line in out.split("\n"):
        if not line.strip():
            continue
        name, _, stamp = line.partition("\x1f")
        version = parse_version(name)
        if version is None:
            continue
        try:
            ts = int(stamp.strip())
        except ValueError:
            continue
        tags.append(Tag(name=name.strip(), version=version, timestamp=ts))
    return sorted(tags, key=lambda t: (t.timestamp, t.version))


def _padded(version: Tuple[int, ...], width: int = 3) -> Tuple[int, ...]:
    return tuple(list(version) + [0] * (width - len(version)))[:width]


def _kind(prev: Tuple[int, ...], cur: Tuple[int, ...]) -> str:
    a, b = _padded(prev), _padded(cur)
    if b[0] != a[0]:
        return "主版本"
    if b[1] != a[1]:
        return "次版本"
    return "修订"


def cadence(tags: Sequence[Tag]) -> Dict[str, object]:
    """发版节律：发版数、间隔分布、年度频率、版本号纪律。"""
    if not tags:
        return {"count": 0}
    ordered = sorted(tags, key=lambda t: (t.timestamp, t.version))
    gaps: List[Tuple[str, str, float]] = []
    for prev, cur in zip(ordered, ordered[1:]):
        days = round((cur.timestamp - prev.timestamp) / 86400.0, 1)
        gaps.append((prev.name, cur.name, days))
    gap_values = [g[2] for g in gaps]
    per_year: Dict[str, int] = {}
    for tag in ordered:
        year = tag.date[:4]
        per_year[year] = per_year.get(year, 0) + 1
    span_years = max((ordered[-1].timestamp - ordered[0].timestamp) / 86400.0 / 365.25, 1e-9)
    kinds: Dict[str, int] = {"主版本": 0, "次版本": 0, "修订": 0}
    for prev, cur in zip(ordered, ordered[1:]):
        kinds[_kind(prev.version, cur.version)] += 1
    last_ts = ordered[-1].timestamp
    recent = [t for t in ordered if last_ts - t.timestamp <= 365 * 86400]
    longest = sorted(gaps, key=lambda g: -g[2])[:3]
    intervals = []
    prev_ts: Optional[int] = None
    for tag in ordered:
        gap = round((tag.timestamp - prev_ts) / 86400.0, 1) if prev_ts else 0.0
        intervals.append({"name": tag.name, "date": tag.date, "gap_days": gap})
        prev_ts = tag.timestamp
    return {
        "count": len(ordered),
        "first": {"name": ordered[0].name, "date": ordered[0].date},
        "last": {"name": ordered[-1].name, "date": ordered[-1].date},
        "span_years": round(span_years, 2),
        "releases_per_year": round(len(ordered) / span_years, 2),
        "median_gap_days": round(statistics.median(gap_values), 1) if gap_values else 0.0,
        "mean_gap_days": round(statistics.fmean(gap_values), 1) if gap_values else 0.0,
        "max_gap_days": round(max(gap_values), 1) if gap_values else 0.0,
        "min_gap_days": round(min(gap_values), 1) if gap_values else 0.0,
        "gaps_under_7d": sum(1 for v in gap_values if v < 7),
        "gaps_over_365d": sum(1 for v in gap_values if v > 365),
        "per_year": [{"year": y, "count": per_year[y]} for y in sorted(per_year)],
        "kinds": kinds,
        "prereleases": sum(1 for t in ordered if t.is_prerelease),
        "last_12m": len(recent),
        "longest_gaps": [{"from": a, "to": b, "days": d} for a, b, d in longest],
        "intervals": intervals,
        "recent": [{"name": t.name, "date": t.date} for t in ordered[-8:]],
    }
