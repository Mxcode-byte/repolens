"""命令行入口。"""

from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime
from typing import Dict, List

from . import __version__, charts, codeaudit, framing, gitdata, metrics, netdata, releases, report, webapp
from .store import Store

TZ_LABEL = datetime.now().astimezone().strftime("%Y-%m-%dT%H:%M:%S%z")


def _prepare_out(out: str) -> Dict[str, str]:
    out = os.path.abspath(out)
    fig_dir = os.path.join(out, "figures")
    os.makedirs(fig_dir, exist_ok=True)
    return {
        "root": out,
        "figures": fig_dir,
        "json": os.path.join(out, "metrics.json"),
        "summary": os.path.join(out, "summary.md"),
        "dashboard": os.path.join(out, "dashboard.html"),
        "db": os.path.join(out, "repolens.sqlite"),
    }


def cmd_scan(args: argparse.Namespace) -> int:
    repo = os.path.abspath(args.repo)
    if not gitdata.is_repository(repo):
        print(f"错误：{repo} 不是 git 仓库", file=sys.stderr)
        return 2
    paths = _prepare_out(args.out)

    commits = gitdata.read_commits(repo)
    changes = gitdata.read_changes(repo)
    files = gitdata.read_tree(repo)
    if not commits:
        print("错误：仓库没有任何提交", file=sys.stderr)
        return 2

    with Store(paths["db"]) as store:
        store.save(commits, changes, files)
        counts = store.counts()
        frames = framing.load_frames(store)
        csv_paths = [] if args.no_csv else list(framing.export_csv(frames, os.path.join(paths["root"], "data")).values())

    data = metrics.build_report_data(repo, commits, changes, files)
    data["generated_at"] = TZ_LABEL
    data["tool_version"] = __version__

    tags = releases.read_tags(repo)
    data["releases"] = releases.cadence(tags)
    project = _project_name(args.pypi, repo)
    data["pypi"] = netdata.collect(
        project,
        [t.name for t in tags],
        cache_path=os.path.join(paths["root"], "pypi_index.json"),
        allow_network=bool(args.pypi),
    )

    units = codeaudit.audit_repository(repo, [f.path for f in files], history=sorted({ch.path for ch in changes}))
    audit = {
        "summary": codeaudit.summarize(units),
        "units": [u.to_dict() for u in units],
    }
    data["code_audit"] = audit["summary"]

    figure_paths: List[str] = []
    if not args.skip_charts:
        figure_paths = charts.render_all(data, audit, [c.subject for c in commits], paths["figures"])

    report.write_json(data, paths["json"])
    report.write_json(audit, os.path.join(paths["root"], "code_audit.json"))
    report.write_summary(data, audit, paths["summary"])
    if figure_paths:
        report.write_dashboard(data, audit, figure_paths, paths["dashboard"])

    ov = data["overview"]
    print(f"仓库：{repo}")
    print(f"提交 {counts['commits']} 条，变更记录 {counts['changes']} 条，文件 {counts['files']} 个")
    print(f"时间跨度 {ov['first_commit']} 至 {ov['last_commit']}，活跃 {ov['active_months']}/{ov['calendar_months']} 个月")
    print(f"作者：原始身份串 {ov['author_strings']}，归一化 {ov['authors_normalized']}")
    derived = next((r for r in data["classification"]["classes"] if r["klass"] == "derived"), {"touch_share": 0})
    print(f"构建产物变更占比 {derived['touch_share'] * 100:.1f}%")
    cad = data["releases"]
    if cad.get("count"):
        print(f"版本标签 {cad['count']} 个，发版间隔中位数 {cad['median_gap_days']} 天，每年 {cad['releases_per_year']} 次")
    pypi = data["pypi"]
    print(f"发布渠道核对：{pypi['status']}（{pypi['detail']}）")
    print(f"输出目录：{paths['root']}")
    if csv_paths:
        print(f"CSV 明细：{len(csv_paths)} 个文件，位于 {os.path.join(paths['root'], 'data')}")
    return 0


def cmd_audit(args: argparse.Namespace) -> int:
    repo = os.path.abspath(args.repo)
    if not os.path.isdir(repo):
        print(f"错误：目录不存在 {repo}", file=sys.stderr)
        return 2
    files = [f.path for f in gitdata.read_tree(repo)] if gitdata.is_repository(repo) else _walk(repo)
    units = codeaudit.audit_repository(repo, files)
    summary = codeaudit.summarize(units)
    for u in sorted(units, key=lambda x: -x.max_cc):
        print(f"{u.max_cc:>3}  {u.loc:>4} 行  {u.path}")
    print(f"\n合计 {summary['files']} 个文件，{summary['total_loc']} 行，最大圈复杂度 {summary['max_cc']}")
    print(f"风险写法：{summary['smells']}")
    print(f"第三方库：{', '.join(summary['thirdparty_libraries']) or '无'}")
    return 0


def _project_name(flag: str | None, repo: str) -> str:
    """--pypi 未给具体项目名时，取仓库目录名作为包名。"""
    if flag and flag != "auto":
        return flag
    return os.path.basename(repo.rstrip("\\/")) or "unknown"


def cmd_serve(args: argparse.Namespace) -> int:
    out = os.path.abspath(args.out)
    if not os.path.isfile(os.path.join(out, "metrics.json")):
        print(f"错误：{out} 下没有 metrics.json，请先运行 scan", file=sys.stderr)
        return 2
    print(f"启动看板：http://{args.host}:{args.port}/　数据目录 {out}")
    webapp.serve(out, host=args.host, port=args.port)
    return 0


def _walk(root: str) -> List[str]:
    out = []
    for dirpath, _dirnames, filenames in os.walk(root):
        for name in filenames:
            if name.endswith(".py"):
                rel = os.path.relpath(os.path.join(dirpath, name), root)
                out.append(rel.replace(os.sep, "/"))
    return out


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="repolens", description="开源软件仓库演化与工程质量审计工具")
    parser.add_argument("--version", action="version", version=f"repolens {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    scan = sub.add_parser("scan", help="采集仓库并生成指标、图表与报告")
    scan.add_argument("--repo", required=True, help="本地 git 仓库路径")
    scan.add_argument("--out", default="repolens_out", help="输出目录")
    scan.add_argument("--skip-charts", action="store_true", help="不生成图表，只输出指标")
    scan.add_argument("--no-csv", action="store_true", help="不导出 CSV 明细")
    scan.add_argument(
        "--pypi",
        nargs="?",
        const="auto",
        default=None,
        metavar="PROJECT",
        help="启用发布渠道核对，抓取 PyPI 索引页（不给项目名则取仓库目录名）",
    )
    scan.set_defaults(func=cmd_scan)

    serve = sub.add_parser("serve", help="启动 Flask 看板，浏览指标与图表")
    serve.add_argument("--out", default="repolens_out", help="scan 的输出目录")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=5000)
    serve.set_defaults(func=cmd_serve)

    audit = sub.add_parser("audit", help="仅对 Python 代码做静态审计")
    audit.add_argument("--repo", required=True, help="仓库或代码目录路径")
    audit.set_defaults(func=cmd_audit)
    return parser


def main(argv: List[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
