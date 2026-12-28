"""绘制报告用的系统总体架构图。

运行：python scripts/draw_architecture.py docs/figures/fig00_architecture.png
"""

from __future__ import annotations

import os
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

INK = "#1f2933"
LINE = "#4a5568"
LAYER_FILL = "#eef2f7"
BOX_FILL = "#ffffff"
ACCENT = "#2f6f9f"


def _font() -> None:
    available = {f.name for f in font_manager.fontManager.ttflist}
    for name in ("Microsoft YaHei", "SimHei", "Noto Sans CJK SC", "PingFang SC"):
        if name in available:
            plt.rcParams["font.sans-serif"] = [name]
            break
    plt.rcParams["axes.unicode_minus"] = False


def box(ax, x, y, w, h, text, fill=BOX_FILL, edge=LINE, size=8.6, bold=False):
    ax.add_patch(
        FancyBboxPatch(
            (x, y), w, h,
            boxstyle="round,pad=0.012,rounding_size=0.02",
            linewidth=1.0, edgecolor=edge, facecolor=fill,
        )
    )
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=size,
            color=INK, fontweight="bold" if bold else "normal", linespacing=1.6)


def band(ax, x, y, w, h, label, color=LAYER_FILL):
    ax.add_patch(
        FancyBboxPatch(
            (x, y), w, h,
            boxstyle="round,pad=0.0,rounding_size=0.02",
            linewidth=0.8, edgecolor="#c8d2dc", facecolor=color, alpha=0.75,
        )
    )
    ax.text(x + 0.008, y + h / 2, label, ha="left", va="center", fontsize=9,
            color="#5a6b7d", rotation=90)


def arrow(ax, xy_from, xy_to):
    ax.add_patch(
        FancyArrowPatch(xy_from, xy_to, arrowstyle="-|>", mutation_scale=12,
                        linewidth=1.2, color=ACCENT, shrinkA=2, shrinkB=2)
    )


def main(out_path: str) -> int:
    _font()
    fig, ax = plt.subplots(figsize=(9.8, 6.8))
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    # 输入层
    band(ax, 0.02, 0.855, 0.96, 0.112, "输入")
    box(ax, 0.115, 0.875, 0.33, 0.075, "本地 git 仓库\npallets/flask（5566 次提交）", size=8.8)
    box(ax, 0.505, 0.875, 0.33, 0.075, "软件源索引页\nPyPI 镜像 simple 索引", size=8.8)

    # 采集层
    band(ax, 0.02, 0.672, 0.96, 0.14, "采集")
    xs = [0.055, 0.2375, 0.42, 0.6025, 0.785]
    w = 0.17
    items = [
        "提交元数据\ngit log 作者/时间/信息",
        "逐文件变更\n--numstat 增删行数",
        "HEAD 清单\nls-tree 路径与字节",
        "版本标签\nfor-each-ref refs/tags",
        "分发文件\nrequests + bs4 解析",
    ]
    for x, text in zip(xs, items):
        box(ax, x, 0.695, w, 0.093, text, size=8.0)

    # 存储层
    band(ax, 0.02, 0.478, 0.96, 0.138, "存储")
    box(ax, 0.062, 0.502, 0.265, 0.09, "SQLite 三表\ncommits / changes / files", size=8.4)
    box(ax, 0.372, 0.502, 0.265, 0.09, "pandas 汇总表\nCSV 明细导出", size=8.4)
    box(ax, 0.682, 0.502, 0.265, 0.09, "索引页缓存\npypi_index.json", size=8.4)

    # 分析层
    band(ax, 0.02, 0.258, 0.96, 0.175, "分析")
    xs4 = [0.055, 0.2833, 0.5117, 0.740]
    items4 = [
        "演化指标 metrics\n活动 / 作者 / 分类\n节律 / 生命周期",
        "发版节律 releases\n版本号分级 / 发版间隔\n预发布识别",
        "代码审计 codeaudit\nast 圈复杂度\nlibcst 风险写法",
        "渠道核对 netdata\n标签与索引双向差集\n失败降级缓存",
    ]
    for x, text in zip(xs4, items4):
        box(ax, x, 0.283, 0.21, 0.128, text, size=8.0)

    # 呈现层
    band(ax, 0.02, 0.028, 0.96, 0.168, "呈现")
    items5 = ["10 张图表\nmatplotlib", "Flask 看板\nwebapp", "摘要与指标\nMarkdown + JSON", "课程报告\nWord"]
    for x, text in zip(xs4, items5):
        box(ax, x, 0.052, 0.21, 0.12, text, size=8.2)

    # 层间数据流
    arrow(ax, (0.28, 0.855), (0.28, 0.813))
    arrow(ax, (0.67, 0.855), (0.67, 0.813))
    arrow(ax, (0.19, 0.672), (0.19, 0.617))
    arrow(ax, (0.51, 0.672), (0.51, 0.617))
    arrow(ax, (0.81, 0.672), (0.81, 0.617))
    arrow(ax, (0.19, 0.478), (0.19, 0.436))
    arrow(ax, (0.50, 0.478), (0.50, 0.436))
    arrow(ax, (0.81, 0.478), (0.81, 0.436))
    arrow(ax, (0.16, 0.258), (0.16, 0.223))
    arrow(ax, (0.388, 0.258), (0.388, 0.223))
    arrow(ax, (0.617, 0.258), (0.617, 0.223))
    arrow(ax, (0.845, 0.258), (0.845, 0.223))

    ax.text(0.5, 0.982, "RepoLens 总体架构：五层单向依赖，一次命令行调用完成全流程",
            ha="center", va="center", fontsize=11.5, color=INK)

    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    fig.savefig(out_path, dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(out_path)
    return 0


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else "docs/figures/fig00_architecture.png"
    raise SystemExit(main(target))


