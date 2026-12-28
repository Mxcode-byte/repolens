"""图表生成：matplotlib 输出统一风格的 PNG，供报告与网页引用。"""

from __future__ import annotations

import os
from typing import Dict, List, Sequence

import matplotlib

matplotlib.use("Agg")

import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib import font_manager  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

from . import taxonomy  # noqa: E402

CLASS_COLORS = {
    taxonomy.SOURCE: "#2f6f9f",
    taxonomy.DATA: "#6b8e23",
    taxonomy.DERIVED: "#c0504d",
    taxonomy.ASSET: "#e0a458",
    taxonomy.OTHER: "#9aa0a6",
}

SMELL_LABELS = {
    "bare_except": "裸 except",
    "wildcard_import": "通配符导入",
    "mutable_default": "可变默认参数",
    "dynamic_exec": "eval/exec",
    "shell_call": "shell 调用",
    "todo_comment": "TODO 注释",
    "syntax_error": "语法错误",
    "parse_error": "解析失败",
}

_FONT_CANDIDATES = ("Microsoft YaHei", "SimHei", "Noto Sans CJK SC", "Source Han Sans SC", "PingFang SC")


def configure_style() -> None:
    available = {f.name for f in font_manager.fontManager.ttflist}
    for name in _FONT_CANDIDATES:
        if name in available:
            plt.rcParams["font.sans-serif"] = [name]
            break
    plt.rcParams.update(
        {
            "axes.unicode_minus": False,
            "figure.dpi": 150,
            "savefig.dpi": 150,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.titlesize": 12,
            "axes.labelsize": 10,
            "axes.edgecolor": "#4a4a4a",
            "text.color": "#222222",
            "axes.labelcolor": "#222222",
            "xtick.color": "#333333",
            "ytick.color": "#333333",
            "grid.color": "#d9d9d9",
            "figure.facecolor": "white",
        }
    )


def _save(fig, out_dir: str, name: str) -> str:
    path = os.path.join(out_dir, name)
    fig.savefig(path, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return path


def _month_index(keys: Sequence[str]) -> List[float]:
    return [mdates.datestr2num(k + "-01") for k in keys]


def plot_monthly_activity(data: Dict[str, object], out_dir: str) -> str:
    monthly = data["monthly"]
    keys = [row["month"] for row in monthly]
    commits = [row["commits"] for row in monthly]
    xs = _month_index(keys)
    cumulative = []
    acc = 0
    for row in monthly:
        acc += int(row["source_added"]) - int(row["source_deleted"])
        cumulative.append(acc)

    fig, ax = plt.subplots(figsize=(9.6, 4.2))
    ax.bar(xs, commits, width=24, color="#2f6f9f", alpha=0.85, label="月度提交数")
    ax.set_ylabel("提交数")
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    ax.xaxis.set_major_locator(mdates.YearLocator())
    ax.grid(axis="y", linestyle=":", alpha=0.7)

    ax2 = ax.twinx()
    ax2.plot(xs, cumulative, color="#c0504d", linewidth=1.8, marker="o", markersize=3, label="累计净增源码行")
    ax2.set_ylabel("累计净增源码行")
    ax2.spines["top"].set_visible(False)

    handles = [Patch(color="#2f6f9f", alpha=0.85, label="月度提交数"), plt.Line2D([], [], color="#c0504d", marker="o", label="累计净增源码行")]
    ax.legend(handles=handles, loc="upper left", frameon=False)
    ax.set_title("提交活动与源码规模增长")
    return _save(fig, out_dir, "fig01_monthly_activity.png")


def plot_class_composition(data: Dict[str, object], out_dir: str) -> str:
    rows = [r for r in data["classification"]["classes"] if int(r["files"]) > 0]
    labels = [r["label"] for r in rows]
    totals = {
        "files": sum(int(r["files"]) for r in rows) or 1,
        "bytes": sum(int(r["bytes"]) for r in rows) or 1,
        "touches": sum(int(r["touches"]) for r in rows) or 1,
    }
    series = {
        "files": ([int(r["files"]) for r in rows], "文件数占比 / %（HEAD 快照）"),
        "bytes": ([int(r["bytes"]) for r in rows], "体积占比 / %（HEAD 快照）"),
        "touches": ([int(r["touches"]) for r in rows], "变更触碰占比 / %（全历史路径）"),
    }
    colors = [CLASS_COLORS[r["klass"]] for r in rows]

    def _fmt(key: str, value: int) -> str:
        if key == "bytes":
            return f"{value / 1024 / 1024:.2f} MB" if value >= 1024 * 1024 else f"{value / 1024:.0f} KB"
        return str(value)

    fig, axes = plt.subplots(1, 3, figsize=(10.8, 3.7), sharey=True)
    for ax, key in zip(axes, ("files", "bytes", "touches")):
        raw, title = series[key]
        values = [v / totals[key] * 100 for v in raw]
        ax.barh(labels, values, color=colors, height=0.62)
        ax.set_title(title, fontsize=10.5)
        ax.set_xlim(0, 128)
        ax.set_xticks(range(0, 101, 25))
        ax.grid(axis="x", linestyle=":", alpha=0.7)
        for i, (v, r) in enumerate(zip(values, raw)):
            ax.text(v + 1.5, i, f"{_fmt(key, r)}｜{v:.1f}%", va="center", fontsize=8.5)
    axes[0].invert_yaxis()
    fig.suptitle("仓库文件构成：文件数、体积与变更触碰三类基线下的占比对比", y=1.03)
    return _save(fig, out_dir, "fig02_class_composition.png")


def plot_class_over_time(data: Dict[str, object], out_dir: str) -> str:
    rows = data["class_over_time"]
    buckets = [r["bucket"] for r in rows]
    values = [float(r[taxonomy.SOURCE]) * 100 for r in rows]
    fig, ax = plt.subplots(figsize=(9.6, 3.6))
    ax.plot(buckets, values, color=CLASS_COLORS[taxonomy.SOURCE], linewidth=2, marker="o", markersize=4,
            label="源文件触碰占比")
    ax.axhline(100, color="#9aa0a6", linestyle="--", linewidth=1)
    ax.set_ylabel("源文件变更触碰占比 / %")
    ax.set_ylim(88, 101)
    ax.grid(axis="y", linestyle=":", alpha=0.6)
    for idx in (0, len(rows) - 2, len(rows) - 1):
        if 0 <= idx < len(rows):
            ax.annotate(
                f"{values[idx]:.1f}%",
                xy=(idx, values[idx]),
                xytext=(0, -16),
                textcoords="offset points",
                ha="center",
                fontsize=8,
                color="#444444",
            )
    ax.legend(frameon=False, fontsize=9, loc="lower left")
    ax.set_title("逐年源文件变更触碰占比（差额为构建产物、资产与其他类别）")
    return _save(fig, out_dir, "fig03_class_over_time.png")


def plot_rhythm(data: Dict[str, object], out_dir: str) -> str:
    rhythm = data["rhythm"]
    matrix = np.array(rhythm["matrix"])
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.2, 3.6), gridspec_kw={"width_ratios": [1.5, 1]})
    im = ax1.imshow(matrix, cmap="YlGnBu", aspect="auto")
    ax1.set_yticks(range(7))
    ax1.set_yticklabels(["周一", "周二", "周三", "周四", "周五", "周六", "周日"])
    ax1.set_xticks(range(0, 24, 3))
    ax1.set_xticklabels([f"{h}:00" for h in range(0, 24, 3)])
    ax1.set_title("提交时段分布（星期 × 小时，色深表示提交数）")
    for d in range(7):
        for h in range(24):
            if matrix[d][h]:
                ax1.text(h, d, str(matrix[d][h]), ha="center", va="center", fontsize=6.5, color="#1a1a1a")
    cbar = fig.colorbar(im, ax=ax1, fraction=0.035, pad=0.02)
    cbar.ax.tick_params(labelsize=7)

    months = rhythm["month_counts"]
    ax2.bar(range(1, 13), months, color="#2f6f9f")
    ax2.set_xticks(range(1, 13))
    ax2.set_xticklabels([f"{m}月" for m in range(1, 13)], fontsize=7)
    ax2.set_xlabel("月份（按东八区本地时间归组）", fontsize=9)
    ax2.set_title("按月份分布")
    top_month = int(np.argmax(months)) + 1
    ax2.annotate(f"峰值 {max(months)}", xy=(top_month, max(months)), xytext=(0, 4),
                 textcoords="offset points", ha="center", fontsize=8, color="#c0504d")
    ax2.grid(axis="y", linestyle=":", alpha=0.6)
    return _save(fig, out_dir, "fig04_rhythm.png")


def plot_messages(data: Dict[str, object], subjects: Sequence[str], out_dir: str) -> str:
    msg = data["messages"]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.4, 3.6), gridspec_kw={"width_ratios": [1, 1.15]})
    lengths = [len(s) for s in subjects if s.strip()]
    bins = range(0, max(lengths + [12]) + 2, 2)
    ax1.hist(lengths, bins=bins, color="#2f6f9f", edgecolor="white")
    ax1.axvline(msg["mean_length"], color="#c0504d", linestyle="--", linewidth=1.4, label=f"均值 {msg['mean_length']:.1f} 字符")
    ax1.set_xlabel("提交信息长度 / 字符")
    ax1.set_ylabel("提交数")
    ax1.set_title("提交信息长度分布")
    ax1.legend(frameon=False, fontsize=9)
    ax1.grid(axis="y", linestyle=":", alpha=0.6)

    cats = msg["categories"]
    labels = [c["label"] for c in cats]
    values = [c["count"] for c in cats]
    ax2.barh(labels, values, color="#6b8e23")
    for i, v in enumerate(values):
        ax2.text(v, i, f" {v}", va="center", fontsize=9)
    ax2.invert_yaxis()
    ax2.set_xlabel("提交数")
    ax2.set_title("提交信息语义类别（按关键词规则判定）")
    ax2.grid(axis="x", linestyle=":", alpha=0.6)
    return _save(fig, out_dir, "fig05_message_quality.png")


def plot_churn(data: Dict[str, object], out_dir: str) -> str:
    rows = data["top_churn"]
    rows = list(reversed(rows))
    labels = [r["path"] for r in rows]
    values = [r["touches"] for r in rows]
    colors = [CLASS_COLORS.get(r["klass"], "#9aa0a6") for r in rows]
    fig, ax = plt.subplots(figsize=(8.6, 4.4))
    ax.barh(labels, values, color=colors)
    for i, v in enumerate(values):
        ax.text(v, i, f" {v}", va="center", fontsize=8)
    ax.set_xlabel("变更次数")
    ax.set_title("变更最频繁的文件（颜色表示文件类别）")
    ax.grid(axis="x", linestyle=":", alpha=0.6)
    legend = [Patch(color=CLASS_COLORS[k], label=taxonomy.CLASS_LABELS[k]) for k in (taxonomy.SOURCE, taxonomy.DERIVED, taxonomy.ASSET, taxonomy.DATA)]
    ax.legend(handles=legend, loc="lower right", frameon=False, fontsize=8)
    ax.tick_params(axis="y", labelsize=8)
    return _save(fig, out_dir, "fig06_top_churn.png")


def plot_lifecycle(data: Dict[str, object], out_dir: str) -> str:
    rows = sorted(data["lifecycle"], key=lambda r: -int(r["commits"]))[:15]
    rows = sorted(rows, key=lambda r: int(r["first_ts"]))
    fig, ax = plt.subplots(figsize=(10.0, 5.0))
    if rows:
        left = min(mdates.datestr2num(r["first"]) for r in rows)
        right = max(mdates.datestr2num(r["last"]) for r in rows)
    else:
        left, right = 0.0, 1.0
    span = max(right - left, 1.0)
    for i, row in enumerate(rows):
        start = mdates.datestr2num(row["first"])
        end = mdates.datestr2num(row["last"])
        ax.plot([start, end], [i, i], color="#2f6f9f", linewidth=3.4, solid_capstyle="round", alpha=0.85)
        ax.plot([start, start], [i, i], marker="|", color="#222222", markersize=6)
        ax.plot([end, end], [i, i], marker="o", color="#e0a458", markersize=4.5)
    ax.set_yticks(range(len(rows)))
    ax.set_yticklabels([f"{r['unit']}（{r['commits']}）" for r in rows], fontsize=8)
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    ax.xaxis.set_major_locator(mdates.YearLocator())
    ax.set_xlim(left - span * 0.03, right + span * 0.05)
    ax.set_title("模块与目录生命周期（括号内为提交数）：竖线为首次提交，圆点为最近修改")
    ax.grid(axis="x", linestyle=":", alpha=0.6)
    ax.invert_yaxis()
    return _save(fig, out_dir, "fig07_lifecycle.png")


def plot_code_audit(audit: Dict[str, object], out_dir: str) -> str:
    units = audit["units"]
    top = sorted(units, key=lambda u: (-u["max_cc"], -u["loc"]))[:12]
    top = list(reversed(top))
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.2, 4.2), gridspec_kw={"width_ratios": [1.25, 1]})
    labels = [u["path"] for u in top]
    values = [u["max_cc"] for u in top]
    ax1.barh(labels, values, color="#2f6f9f")
    for i, v in enumerate(values):
        ax1.text(v, i, f" {v}", va="center", fontsize=8)
    ax1.axvline(5, color="#c0504d", linestyle="--", linewidth=1.2)
    ax1.set_xlabel("最大圈复杂度（虚线为阈值 5）")
    ax1.set_title("各文件最大函数圈复杂度（前 12）")
    ax1.tick_params(axis="y", labelsize=7.5)
    ax1.grid(axis="x", linestyle=":", alpha=0.6)

    smells = audit["summary"]["smells"]
    labels2 = [SMELL_LABELS.get(k, k) for k in smells]
    values2 = list(smells.values())
    if labels2:
        ax2.barh(labels2, values2, color="#e0a458", height=0.45)
        for i, v in enumerate(values2):
            ax2.text(v, i, f" {v}", va="center", fontsize=8)
        ax2.set_xlim(0, max(values2) * 1.35 + 0.5)
        ax2.set_ylim(-0.6, len(labels2) - 0.4)
        ax2.invert_yaxis()
    else:
        ax2.text(0.5, 0.5, "未检出风险写法", ha="center", va="center", transform=ax2.transAxes)
    ax2.set_title("风险写法检出数")
    ax2.tick_params(axis="y", labelsize=8.5)
    ax2.grid(axis="x", linestyle=":", alpha=0.6)
    return _save(fig, out_dir, "fig08_code_audit.png")


def plot_growth(data: Dict[str, object], out_dir: str) -> str:
    rows = data["growth"]
    keys = [r["month"] for r in rows]
    xs = _month_index(keys)
    lines = [r["cumulative_lines"] for r in rows]
    files = [r["source_files"] for r in rows]
    fig, ax = plt.subplots(figsize=(9.6, 3.8))
    ax.plot(xs, lines, color="#2f6f9f", linewidth=2, label="累计净增源码行")
    ax.set_ylabel("累计净增源码行")
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    ax.xaxis.set_major_locator(mdates.YearLocator())
    ax.grid(axis="y", linestyle=":", alpha=0.6)
    ax2 = ax.twinx()
    ax2.plot(xs, files, color="#c0504d", linewidth=1.6, linestyle="--", label="累计源文件数")
    ax2.set_ylabel("累计源文件数")
    ax2.spines["top"].set_visible(False)
    handles = [plt.Line2D([], [], color="#2f6f9f", linewidth=2, label="累计净增源码行"), plt.Line2D([], [], color="#c0504d", linestyle="--", label="累计源文件数")]
    ax.legend(handles=handles, loc="upper left", frameon=False, fontsize=9)
    ax.set_title("源文件规模随时间的增长")
    return _save(fig, out_dir, "fig09_growth.png")


def plot_releases(data: Dict[str, object], out_dir: str) -> str:
    """发版节律：每年发版数与两次发版之间的间隔。"""
    cad = data.get("releases") or {}
    intervals = cad.get("intervals") or []
    if not cad.get("count") or not intervals:
        return ""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.6, 3.8), gridspec_kw={"width_ratios": [1, 1.35]})
    years = [row["year"] for row in cad["per_year"]]
    counts = [row["count"] for row in cad["per_year"]]
    ax1.bar(years, counts, color="#2f6f9f")
    for i, v in enumerate(counts):
        ax1.text(i, v, str(v), ha="center", va="bottom", fontsize=8)
    ax1.set_ylabel("发版数")
    ax1.set_title("每年发版数")
    ax1.tick_params(axis="x", labelrotation=45, labelsize=8)
    ax1.grid(axis="y", linestyle=":", alpha=0.6)

    tail = intervals[1:]
    gaps = [float(row["gap_days"]) for row in tail]
    pairs = [(intervals[i]["name"], intervals[i + 1]["name"], float(intervals[i + 1]["gap_days"]))
             for i in range(len(tail))]
    longest = sorted(pairs, key=lambda p: -p[2])[:10]
    longest = list(reversed(longest))
    labels2 = [f"{prev}→{cur}" for prev, cur, _ in longest]
    values2 = [days for _, _, days in longest]
    ax2.barh(labels2, values2, color="#c0504d", height=0.6)
    for i, v in enumerate(values2):
        ax2.text(v, i, f" {v:.0f} 天", va="center", fontsize=8)
    ax2.set_xlabel("距上一次发版 / 天")
    ax2.set_xlim(0, max(values2) * 1.28 + 1 if values2 else 1)
    ax2.set_title("发版间隔最长的 10 次（相邻标签）")
    ax2.tick_params(axis="y", labelsize=8)
    ax2.grid(axis="x", linestyle=":", alpha=0.6)
    if gaps:
        median = float(cad["median_gap_days"])
        ax2.axvline(median, color="#2f6f9f", linestyle="--", linewidth=1.2)
        ax2.annotate(f"中位间隔 {median:.0f} 天", xy=(median, len(labels2) - 0.4), xytext=(4, 0),
                     textcoords="offset points", fontsize=8, color="#2f6f9f", va="center")
    fig.suptitle("发版节律：每年发版数与发版间隔分布", y=1.03)
    return _save(fig, out_dir, "fig10_releases.png")


def render_all(data: Dict[str, object], audit: Dict[str, object], subjects: Sequence[str], out_dir: str) -> List[str]:
    configure_style()
    os.makedirs(out_dir, exist_ok=True)
    paths = [
        plot_monthly_activity(data, out_dir),
        plot_class_composition(data, out_dir),
        plot_class_over_time(data, out_dir),
        plot_rhythm(data, out_dir),
        plot_messages(data, subjects, out_dir),
        plot_churn(data, out_dir),
        plot_lifecycle(data, out_dir),
        plot_code_audit(audit, out_dir),
        plot_growth(data, out_dir),
        plot_releases(data, out_dir),
    ]
    return [p for p in paths if p]
