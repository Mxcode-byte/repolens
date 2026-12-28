"""仓库演化指标：提交节律、作者归属、文件构成、变更热点、提交信息与生命周期。"""

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Sequence, Tuple

from . import taxonomy
from .gitdata import Change, Commit, TreeFile

TZ = timezone(timedelta(hours=8))

WEEKDAYS = ("周一", "周二", "周三", "周四", "周五", "周六", "周日")

# 提交信息语义分类规则，按顺序命中
MESSAGE_RULES: Tuple[Tuple[str, Tuple[str, ...]], ...] = (
    ("合并/回滚", ("merge pull request", "merge branch", "merge remote", "revert", "合并", "回滚")),
    ("修复", ("fix", "bug", "修复", "修正", "改正", "patch", "hotfix")),
    ("重构/整理", ("refactor", "rename", "move", "重构", "重命名", "整理", "调整", "reorganiz")),
    ("构建/排版", ("build", "ci ", "make", "编译", "构建", "latex", "pdf", "模板", "template")),
    ("文档", ("doc", "readme", "注释", "文档", "syllabus", "大纲")),
    ("新增内容", ("add", "new", "init", "创建", "添加", "新增", "增加", "补充", "support", "demo")),
    ("更新/杂项", ("update", "misc", "modify", "change", "minor", "更新", "修改", "微调", "upgrade")),
)


def to_local(timestamp: int) -> datetime:
    return datetime.fromtimestamp(timestamp, tz=TZ)


def month_key(timestamp: int) -> str:
    return to_local(timestamp).strftime("%Y-%m")


def _share(part: int, total: int) -> float:
    return round(part / total, 4) if total else 0.0


def _gini(values: Sequence[int]) -> float:
    data = sorted(v for v in values if v > 0)
    if not data:
        return 0.0
    n = len(data)
    total = sum(data)
    cumulative = 0.0
    for i, value in enumerate(data, start=1):
        cumulative += i * value
    return round((2 * cumulative) / (n * total) - (n + 1) / n, 4)


def _entropy(counter: Counter) -> float:
    total = sum(counter.values())
    if total <= 1:
        return 0.0
    acc = 0.0
    for value in counter.values():
        p = value / total
        if p > 0:
            acc -= p * math.log2(p)
    return round(acc, 4)


def overview(commits: Sequence[Commit], changes: Sequence[Change], files: Sequence[TreeFile]) -> Dict[str, object]:
    if not commits:
        return {"commits": 0}
    stamps = [c.timestamp for c in commits]
    first, last = min(stamps), max(stamps)
    months = {month_key(s) for s in stamps}
    source_files = [f for f in files if f.klass == taxonomy.SOURCE]
    span_days = max((last - first) / 86400.0, 1.0)
    writer_pairs = {(c.author_name, c.author_email) for c in commits}
    identities = {c.identity for c in commits}
    return {
        "commits": len(commits),
        "span_days": round(span_days, 1),
        "span_years": round(span_days / 365.25, 2),
        "first_commit": to_local(first).strftime("%Y-%m-%d"),
        "last_commit": to_local(last).strftime("%Y-%m-%d"),
        "active_months": len(months),
        "calendar_months": _calendar_span_months(first, last),
        "commits_per_active_month": round(len(commits) / len(months), 2),
        "files_tracked": len(files),
        "source_files": len(source_files),
        "author_strings": len(writer_pairs),
        "authors_normalized": len(identities),
        "changes": len(changes),
        "insertions": sum(ch.added for ch in changes),
        "deletions": sum(ch.deleted for ch in changes),
    }


def _calendar_span_months(first: int, last: int) -> int:
    a, b = to_local(first), to_local(last)
    return (b.year - a.year) * 12 + b.month - a.month + 1


def monthly_activity(commits: Sequence[Commit], changes: Sequence[Change]) -> List[Dict[str, object]]:
    """按月统计提交数、增删行数与涉及文件数。"""
    by_month: Dict[str, Dict[str, object]] = {}
    sha_month = {c.sha: month_key(c.timestamp) for c in commits}
    for c in commits:
        key = month_key(c.timestamp)
        row = by_month.setdefault(key, {"month": key, "commits": 0, "added": 0, "deleted": 0, "files": 0, "source_added": 0, "source_deleted": 0, "derived_touches": 0})
        row["commits"] += 1
    for ch in changes:
        key = sha_month.get(ch.sha)
        if key is None:
            continue
        row = by_month[key]
        row["added"] += max(ch.added, 0)
        row["deleted"] += max(ch.deleted, 0)
        if ch.klass == taxonomy.SOURCE:
            row["source_added"] += max(ch.added, 0)
            row["source_deleted"] += max(ch.deleted, 0)
        if ch.klass in (taxonomy.DERIVED, taxonomy.ASSET):
            row["derived_touches"] += 1
    return [by_month[k] for k in sorted(by_month)]


def yearly_activity(commits: Sequence[Commit], changes: Sequence[Change]) -> List[Dict[str, object]]:
    monthly = monthly_activity(commits, changes)
    acc: Dict[str, Dict[str, object]] = {}
    for row in monthly:
        year = str(row["month"])[:4]
        target = acc.setdefault(year, {"year": year, "commits": 0, "added": 0, "deleted": 0, "active_months": 0})
        target["commits"] += int(row["commits"])
        target["added"] += int(row["added"])
        target["deleted"] += int(row["deleted"])
        target["active_months"] += 1
    return [acc[y] for y in sorted(acc)]


def authorship(commits: Sequence[Commit]) -> Dict[str, object]:
    """作者归属：对比原始姓名邮箱串与归一化身份。"""
    per_identity: Dict[str, Dict[str, object]] = {}
    names: Dict[str, Counter] = defaultdict(Counter)
    for c in commits:
        key = c.identity
        row = per_identity.setdefault(key, {"identity": key, "commits": 0, "first": c.timestamp, "last": c.timestamp})
        row["commits"] += 1
        row["first"] = min(int(row["first"]), c.timestamp)
        row["last"] = max(int(row["last"]), c.timestamp)
        names[key][c.author_name] += 1
    rows = sorted(per_identity.values(), key=lambda r: -int(r["commits"]))
    total = len(commits) or 1
    for row in rows:
        row["share"] = _share(int(row["commits"]), total)
        row["names"] = sorted(n for n, _ in names[row["identity"]].most_common())
    counts = [int(r["commits"]) for r in rows]
    bus = 0
    covered = 0
    for cnt in counts:
        bus += 1
        covered += cnt
        if covered >= total / 2:
            break
    return {
        "authors": rows,
        "author_strings": len({(c.author_name, c.author_email) for c in commits}),
        "authors_normalized": len(rows),
        "top_share": _share(int(rows[0]["commits"]), total) if rows else 0.0,
        "bus_factor": bus,
        "gini": _gini(counts),
    }


def classification(changes: Sequence[Change], files: Sequence[TreeFile]) -> Dict[str, object]:
    """文件构成：按类别统计文件数、字节数与变更触碰次数。"""
    file_rows: Dict[str, Dict[str, object]] = {
        k: {"klass": k, "label": taxonomy.CLASS_LABELS[k], "files": 0, "bytes": 0, "touches": 0}
        for k in taxonomy.CLASSES
    }
    for f in files:
        row = file_rows[f.klass]
        row["files"] += 1
        row["bytes"] += f.size
    for ch in changes:
        file_rows[ch.klass]["touches"] += 1
    total_bytes = sum(int(r["bytes"]) for r in file_rows.values()) or 1
    total_touches = len(changes) or 1
    for row in file_rows.values():
        row["byte_share"] = _share(int(row["bytes"]), total_bytes)
        row["touch_share"] = _share(int(row["touches"]), total_touches)
    rows = [file_rows[k] for k in taxonomy.CLASSES if file_rows[k]["files"] or file_rows[k]["touches"]]
    derived = file_rows[taxonomy.DERIVED]
    asset = file_rows[taxonomy.ASSET]
    return {
        "classes": rows,
        "total_bytes": total_bytes,
        "total_touches": total_touches,
        "derived_plus_asset_touch_share": round(
            float(derived["touch_share"]) + float(asset["touch_share"]), 4
        ),
    }


def class_share_over_time(commits: Sequence[Commit], changes: Sequence[Change], bucket: str = "year") -> List[Dict[str, object]]:
    """按年（或季度）统计各类别变更触碰占比，用于观察产物污染的变化。"""
    sha_ts = {c.sha: c.timestamp for c in commits}
    acc: Dict[str, Counter] = defaultdict(Counter)
    for ch in changes:
        ts = sha_ts.get(ch.sha)
        if ts is None:
            continue
        dt = to_local(ts)
        key = str(dt.year) if bucket == "year" else f"{dt.year}Q{(dt.month - 1) // 3 + 1}"
        acc[key][ch.klass] += 1
    rows = []
    for key in sorted(acc):
        counter = acc[key]
        total = sum(counter.values()) or 1
        row = {"bucket": key, "total": sum(counter.values())}
        for klass in taxonomy.CLASSES:
            row[klass] = _share(counter[klass], total)
        rows.append(row)
    return rows


def top_churn(changes: Sequence[Change], limit: int = 15) -> List[Dict[str, object]]:
    """变更最频繁的文件。"""
    touches: Counter = Counter()
    lines: Counter = Counter()
    for ch in changes:
        touches[ch.path] += 1
        lines[ch.path] += ch.churn
    rows = []
    for path, count in touches.most_common(limit):
        rows.append(
            {
                "path": path,
                "touches": count,
                "lines": lines[path],
                "klass": taxonomy.classify(path),
            }
        )
    return rows


def rhythm(commits: Sequence[Commit]) -> Dict[str, object]:
    """提交的时间节律：星期×小时矩阵、月份分布、学年分布。"""
    matrix: List[List[int]] = [[0] * 24 for _ in range(7)]
    weekdays: Counter = Counter()
    hours: Counter = Counter()
    months: Counter = Counter()
    for c in commits:
        dt = to_local(c.timestamp)
        matrix[dt.weekday()][dt.hour] += 1
        weekdays[dt.weekday()] += 1
        hours[dt.hour] += 1
        months[dt.month] += 1
    peak_day, peak_hour = 0, 0
    best = -1
    for d in range(7):
        for h in range(24):
            if matrix[d][h] > best:
                best = matrix[d][h]
                peak_day, peak_hour = d, h
    return {
        "matrix": matrix,
        "weekday_counts": [weekdays.get(d, 0) for d in range(7)],
        "hour_counts": [hours.get(h, 0) for h in range(24)],
        "month_counts": [months.get(m, 0) for m in range(1, 13)],
        "peak": {"weekday": WEEKDAYS[peak_day], "hour": peak_hour, "count": max(best, 0)},
        "peak_weekday": WEEKDAYS[peak_day],
        "peak_hour": peak_hour,
    }


def classify_message(subject: str) -> str:
    text = (subject or "").lower()
    for label, keywords in MESSAGE_RULES:
        for kw in keywords:
            if kw in text:
                return label
    return "其他"


def messages(commits: Sequence[Commit]) -> Dict[str, object]:
    """提交信息质量：长度、单词型比例、语义类别与词汇熵。"""
    subjects = [c.subject.strip() for c in commits if c.subject.strip()]
    if not subjects:
        return {"count": 0}
    lengths = sorted(len(s) for s in subjects)
    single_word = [s for s in subjects if len(s.split()) == 1]
    categories: Counter = Counter(classify_message(s) for s in subjects)
    tokens: Counter = Counter()
    for s in subjects:
        for tok in re.findall(r"[A-Za-z]+|[\u4e00-\u9fff]{1,2}", s.lower()):
            tokens[tok] += 1
    total = len(subjects)
    merge = [s for s in subjects if s.lower().startswith(("merge ", "revert "))]
    return {
        "count": total,
        "mean_length": round(sum(lengths) / total, 2),
        "median_length": lengths[total // 2],
        "max_length": lengths[-1],
        "single_word_count": len(single_word),
        "single_word_share": _share(len(single_word), total),
        "short_share": _share(sum(1 for s in subjects if len(s) <= 6), total),
        "merge_commits": len(merge),
        "merge_share": _share(len(merge), total),
        "categories": [{"label": k, "count": v, "share": _share(v, total)} for k, v in categories.most_common()],
        "vocabulary_entropy": _entropy(tokens),
        "vocabulary_size": len(tokens),
    }


_CODE_SUFFIX = {
    ".py", ".c", ".h", ".cc", ".cpp", ".hpp", ".js", ".ts", ".go", ".rs",
    ".java", ".sh", ".rb", ".php", ".m", ".sql",
}


def unit_of(path: str, depth: int = 2) -> str:
    """把文件路径映射到“维护单元”。

    代码文件以“所在目录 + 文件名主干”为单元（同一模块的多次修改归并在一起）；
    其余文件以路径前若干级目录为单元（文档、示例、配置各自成组）。
    """
    parts = [p for p in path.split("/") if p]
    if not parts:
        return "根目录"
    name = parts[-1]
    stem, dot, suffix = name.partition(".")
    suffix = ("." + suffix.lower()) if dot else ""
    if suffix in _CODE_SUFFIX:
        parent = parts[-2] if len(parts) >= 2 else ""
        return f"{parent}/{stem}" if parent else stem
    if len(parts) == 1:
        return stem or name
    if len(parts) > depth:
        return "/".join(parts[:depth])
    return "/".join(parts[:-1]) or parts[0]


def lifecycle(commits: Sequence[Commit], changes: Sequence[Change], depth: int = 2) -> List[Dict[str, object]]:
    """维护单元生命周期：首次提交、最近修改、提交数与涉及文件数。"""
    sha_ts = {c.sha: c.timestamp for c in commits}
    rows: Dict[str, Dict[str, object]] = {}
    for ch in changes:
        unit = unit_of(ch.path, depth)
        if not unit:
            continue
        ts = sha_ts.get(ch.sha)
        if ts is None:
            continue
        row = rows.setdefault(
            unit,
            {"unit": unit, "first": ts, "last": ts, "commits": set(), "files": set()},
        )
        row["first"] = min(int(row["first"]), ts)
        row["last"] = max(int(row["last"]), ts)
        row["commits"].add(ch.sha)
        row["files"].add(ch.path)
    out = []
    for key in sorted(rows, key=lambda k: (rows[k]["first"])):
        row = rows[key]
        out.append(
            {
                "unit": key,
                "first": to_local(int(row["first"])).strftime("%Y-%m-%d"),
                "last": to_local(int(row["last"])).strftime("%Y-%m-%d"),
                "first_ts": int(row["first"]),
                "last_ts": int(row["last"]),
                "commits": len(row["commits"]),
                "files": len(row["files"]),
                "span_days": round((int(row["last"]) - int(row["first"])) / 86400.0, 1),
            }
        )
    return out


def growth_curve(commits: Sequence[Commit], changes: Sequence[Change]) -> List[Dict[str, object]]:
    """源文件规模的累计增长：净增行数与已出现源文件数。"""
    sha_month = {c.sha: month_key(c.timestamp) for c in commits}
    order = {c.sha: i for i, c in enumerate(commits)}
    net: Dict[str, int] = defaultdict(int)
    seen: Dict[str, set] = defaultdict(set)
    for ch in changes:
        if ch.klass != taxonomy.SOURCE:
            continue
        key = sha_month.get(ch.sha)
        if key is None:
            continue
        net[key] += ch.added - ch.deleted
        seen[key].add(ch.path)
    rows = []
    cumulative = 0
    rolling_files: set = set()
    for key in sorted(net):
        cumulative += net[key]
        rolling_files |= seen[key]
        rows.append({"month": key, "net_lines": net[key], "cumulative_lines": cumulative, "source_files": len(rolling_files)})
    return rows


def build_report_data(
    repo: str,
    commits: Sequence[Commit],
    changes: Sequence[Change],
    files: Sequence[TreeFile],
) -> Dict[str, object]:
    """汇总全部指标，供图表与文档使用。"""
    return {
        "repo": repo,
        "overview": overview(commits, changes, files),
        "monthly": monthly_activity(commits, changes),
        "yearly": yearly_activity(commits, changes),
        "authorship": authorship(commits),
        "classification": classification(changes, files),
        "class_over_time": class_share_over_time(commits, changes),
        "top_churn": top_churn(changes),
        "rhythm": rhythm(commits),
        "messages": messages(commits),
        "lifecycle": lifecycle(commits, changes),
        "growth": growth_curve(commits, changes),
    }
