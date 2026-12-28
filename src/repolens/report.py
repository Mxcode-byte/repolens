"""结果呈现：Markdown 摘要与单文件 HTML 仪表盘。"""

from __future__ import annotations

import html
import json
import os
from typing import Dict, List, Sequence

from . import taxonomy


def _pct(value: float) -> str:
    return f"{value * 100:.1f}%"


def _fmt_int(value) -> str:
    try:
        return f"{int(value):,}"
    except (TypeError, ValueError):
        return str(value)


def write_json(data: Dict[str, object], path: str) -> str:
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
    return path


def write_summary(data: Dict[str, object], audit: Dict[str, object], path: str) -> str:
    ov = data["overview"]
    cls = data["classification"]
    auth = data["authorship"]
    msg = data["messages"]
    rhythm = data["rhythm"]
    top = data["top_churn"][:5]
    cad = data.get("releases") or {}
    pypi = data.get("pypi") or {}
    classes = {row["klass"]: row for row in cls["classes"]}
    derived = classes.get(taxonomy.DERIVED, {"byte_share": 0, "touch_share": 0})
    source = classes.get(taxonomy.SOURCE, {"byte_share": 0, "touch_share": 0})

    lines = [
        f"# 仓库分析摘要：{os.path.basename(str(data['repo']))}",
        "",
        "## 关键指标",
        "",
        f"- 提交总数 {_fmt_int(ov['commits'])}，时间跨度 {ov['span_years']} 年（{ov['first_commit']} 至 {ov['last_commit']}）。",
        f"- 有提交的月份 {ov['active_months']} / {ov['calendar_months']}，活跃月均 {ov['commits_per_active_month']} 次提交。",
        f"- 受版本控制的文件 {_fmt_int(ov['files_tracked'])} 个，其中人工维护源文件 {ov['source_files']} 个。",
        f"- 作者原始身份串 {ov['author_strings']} 个，归一化后 {ov['authors_normalized']} 人；头部作者占比 {_pct(auth['top_share'])}，巴士因子 {auth['bus_factor']}。",
        f"- 人工源文件按体积占 {_pct(source['byte_share'])}，按变更触碰占 {_pct(source['touch_share'])}；构建产物按触碰占 {_pct(derived['touch_share'])}。",
        f"- 提交信息平均长度 {msg['mean_length']} 字符，单词型提交占 {_pct(msg['single_word_share'])}，词汇熵 {msg['vocabulary_entropy']} bit。",
        f"- 提交峰值落在{rhythm['peak_weekday']} {rhythm['peak_hour']} 时。",
        "",
        "## 发版节律",
        "",
    ]
    if cad.get("count"):
        lines += [
            f"- 版本标签 {cad['count']} 个，从 {cad['first']['name']}（{cad['first']['date']}）到 {cad['last']['name']}（{cad['last']['date']}）。",
            f"- 每年发版 {cad['releases_per_year']} 次，发版间隔中位数 {cad['median_gap_days']} 天，最长 {cad['max_gap_days']} 天。",
            f"- 主版本 {cad['kinds']['主版本']} 次、次版本 {cad['kinds']['次版本']} 次、修订 {cad['kinds']['修订']} 次；预发布标签 {cad['prereleases']} 个。",
            f"- 最近 12 个月发版 {cad['last_12m']} 次。",
            "",
        ]
    else:
        lines += ["- 该仓库没有可识别的版本标签。", ""]

    lines += ["## 变更热点", "", "| 文件 | 类别 | 触碰次数 | 变更行数 |", "| --- | --- | --- | --- |"]
    for row in top:
        lines.append(
            f"| `{row['path']}` | {taxonomy.CLASS_LABELS.get(row['klass'], row['klass'])} | {row['touches']} | {row['lines']} |"
        )
    lines += [
        "",
        "## 发布渠道核对",
        "",
    ]
    if pypi.get("available"):
        index = pypi["index"]
        check = pypi["crosscheck"]
        lines += [
            f"- 索引页可用版本 {index['distinct_versions']} 个，分发文件 {index['files']} 个，最新 {index['latest']}。",
            f"- 与 git 标签匹配 {check['matched']} 个，仅在标签 {len(check['only_in_tags'])} 个，仅在索引页 {len(check['only_in_index'])} 个。",
            f"- 渠道状态：{pypi['status']}（{pypi['detail']}）。",
            "",
        ]
    else:
        lines += [f"- 未获取到发布渠道数据（状态 {pypi.get('status', 'disabled')}：{pypi.get('detail', '')}）。", ""]

    lines += [
        "## 代码资产",
        "",
        f"- Python 文件 {audit['summary']['files']} 个，共 {audit['summary']['total_loc']} 行，函数 {audit['summary']['functions']} 个。",
        f"- 最大圈复杂度 {audit['summary']['max_cc']}，超过阈值 5 的文件 {audit['summary']['high_complexity_files']} 个。",
        f"- 引用的第三方开源库：{', '.join(audit['summary']['thirdparty_libraries']) or '无'}。",
        "",
    ]
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))
    return path


def _kpi_card(label: str, value: str, hint: str) -> str:
    return (
        f'<div class="card"><div class="kpi-label">{html.escape(label)}</div>'
        f'<div class="kpi-value">{html.escape(value)}</div>'
        f'<div class="kpi-hint">{html.escape(hint)}</div></div>'
    )


def _table(headers: Sequence[str], rows: Sequence[Sequence[object]]) -> str:
    head = "".join(f"<th>{html.escape(str(h))}</th>" for h in headers)
    body = "".join(
        "<tr>" + "".join(f"<td>{html.escape(str(c))}</td>" for c in row) + "</tr>" for row in rows
    )
    return f'<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>'


def write_dashboard(data: Dict[str, object], audit: Dict[str, object], figures: Sequence[str], path: str) -> str:
    ov = data["overview"]
    cls = data["classification"]
    auth = data["authorship"]
    msg = data["messages"]
    rhythm = data["rhythm"]
    classes = {row["klass"]: row for row in cls["classes"]}
    derived = classes.get(taxonomy.DERIVED, {"touch_share": 0})

    cards = "".join(
        [
            _kpi_card("提交总数", _fmt_int(ov["commits"]), f"{ov['first_commit']} → {ov['last_commit']}"),
            _kpi_card("时间跨度", f"{ov['span_years']} 年", f"活跃 {ov['active_months']} / {ov['calendar_months']} 个月"),
            _kpi_card("源文件", _fmt_int(ov["source_files"]), f"共 {_fmt_int(ov['files_tracked'])} 个受控文件"),
            _kpi_card("构建产物变更占比", _pct(float(derived["touch_share"])), "按变更触碰次数"),
            _kpi_card("作者数（归一化）", str(ov["authors_normalized"]), f"原始身份串 {ov['author_strings']} 个"),
            _kpi_card("提交信息均长", f"{msg['mean_length']} 字符", f"单词型 {_pct(msg['single_word_share'])}"),
        ]
    )

    fig_html = "".join(
        f'<figure><img src="{os.path.relpath(fig, os.path.dirname(path)).replace(os.sep, "/")}" alt="{os.path.basename(fig)}">'
        f"<figcaption>{html.escape(os.path.basename(fig))}</figcaption></figure>"
        for fig in figures
    )

    class_rows = [
        (row["label"], row["files"], f"{int(row['bytes']) / 1024 / 1024:.2f} MB", row["touches"], _pct(float(row["byte_share"])), _pct(float(row["touch_share"])))
        for row in cls["classes"]
    ]
    author_rows = [(a["identity"], "、".join(a["names"]), a["commits"], _pct(a["share"])) for a in auth["authors"]]
    churn_rows = [(r["path"], taxonomy.CLASS_LABELS.get(r["klass"], r["klass"]), r["touches"], r["lines"]) for r in data["top_churn"]]
    code_rows = [(u["path"], u["loc"], u["functions"], u["max_cc"], ", ".join(u["thirdparty_imports"]) or "-") for u in sorted(audit["units"], key=lambda x: -x["max_cc"])[:12]]

    cad = data.get("releases") or {}
    fig_map = {os.path.basename(f): os.path.relpath(f, os.path.dirname(path)).replace(os.sep, "/") for f in figures}

    def fig_tag(name: str) -> str:
        src = fig_map.get(name)
        return f'<figure><img src="{src}"></figure>' if src else ""

    if cad.get("count"):
        release_rows = [
            ("版本标签", cad["count"], "每年发版", cad["releases_per_year"]),
            ("首个版本", f"{cad['first']['name']}（{cad['first']['date']}）", "最新版本", f"{cad['last']['name']}（{cad['last']['date']}）"),
            ("发版间隔中位数 / 天", cad["median_gap_days"], "最长间隔 / 天", cad["max_gap_days"]),
            ("主/次/修订版本", "/".join(str(cad["kinds"].get(k, 0)) for k in ("主版本", "次版本", "修订")), "近 12 个月发版", cad["last_12m"]),
        ]
        release_html = _table(["项目", "数值", "项目", "数值"], release_rows)
    else:
        release_html = '<p class="sub">该仓库没有可识别的版本标签。</p>'

    doc = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>RepoLens 仓库分析仪表盘</title>
<style>
:root {{ --ink:#1f2933; --muted:#616e7c; --line:#e4e7eb; --accent:#2f6f9f; --bg:#f7f9fb; }}
* {{ box-sizing: border-box; }}
body {{ margin:0; background:var(--bg); color:var(--ink); font-family:"Microsoft YaHei","PingFang SC",system-ui,sans-serif; line-height:1.65; }}
header {{ padding:32px 40px 20px; background:white; border-bottom:1px solid var(--line); }}
h1 {{ margin:0 0 6px; font-size:24px; }}
.sub {{ color:var(--muted); font-size:13px; }}
main {{ padding:24px 40px 60px; max-width:1180px; margin:0 auto; }}
.cards {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(180px,1fr)); gap:14px; margin:20px 0 28px; }}
.card {{ background:white; border:1px solid var(--line); border-radius:10px; padding:16px 18px; }}
.kpi-label {{ font-size:12px; color:var(--muted); }}
.kpi-value {{ font-size:24px; font-weight:600; margin:6px 0 2px; color:var(--accent); }}
.kpi-hint {{ font-size:11px; color:var(--muted); }}
section {{ background:white; border:1px solid var(--line); border-radius:10px; padding:20px 22px; margin-bottom:20px; }}
h2 {{ font-size:16px; margin:0 0 14px; padding-bottom:8px; border-bottom:1px solid var(--line); }}
table {{ width:100%; border-collapse:collapse; font-size:13px; }}
th, td {{ text-align:left; padding:7px 10px; border-bottom:1px solid var(--line); }}
th {{ background:#f2f5f8; font-weight:600; color:var(--muted); }}
figure {{ margin:0 0 18px; }}
figure img {{ width:100%; border:1px solid var(--line); border-radius:8px; }}
figcaption {{ font-size:12px; color:var(--muted); margin-top:6px; }}
.grid2 {{ display:grid; grid-template-columns:1fr 1fr; gap:18px; }}
@media (max-width:900px) {{ .grid2 {{ grid-template-columns:1fr; }} main, header {{ padding-left:18px; padding-right:18px; }} }}
footer {{ color:var(--muted); font-size:12px; text-align:center; padding:20px; }}
</style>
</head>
<body>
<header>
  <h1>RepoLens 仓库演化与工程质量审计</h1>
  <div class="sub">分析对象：{html.escape(str(data['repo']))}　生成时间：{html.escape(str(data.get('generated_at', '')))}</div>
</header>
<main>
  <div class="cards">{cards}</div>
  <section>
    <h2>提交活动与源码规模</h2>
    {fig_tag("fig01_monthly_activity.png")}
  </section>
  <section>
    <h2>文件构成与逐年变更构成</h2>
    {fig_tag("fig02_class_composition.png")}
    {fig_tag("fig03_class_over_time.png")}
    {_table(["类别", "文件数", "体积", "触碰次数", "体积占比", "触碰占比"], class_rows)}
  </section>
  <section>
    <h2>发版节律</h2>
    {release_html}
    {fig_tag("fig10_releases.png")}
  </section>
  <section>
    <h2>提交节律</h2>
    {fig_tag("fig04_rhythm.png")}
  </section>
  <div class="grid2">
    <section>
      <h2>提交信息质量</h2>
      {fig_tag("fig05_message_quality.png")}
      {_table(["语义类别", "提交数", "占比"], [(c["label"], c["count"], _pct(c["share"])) for c in msg["categories"]])}
    </section>
    <section>
      <h2>作者归属</h2>
      {_table(["归一化身份", "出现过的姓名", "提交数", "占比"], author_rows)}
      <p class="sub">巴士因子 {auth['bus_factor']}，基尼系数 {auth['gini']}。</p>
    </section>
  </div>
  <section>
    <h2>变更热点</h2>
    {fig_tag("fig06_top_churn.png")}
    {_table(["文件", "类别", "触碰次数", "变更行数"], churn_rows)}
  </section>
  <section>
    <h2>模块生命周期（按提交数取前 15 个单元）</h2>
    {fig_tag("fig07_lifecycle.png")}
  </section>
  <section>
    <h2>代码资产审计</h2>
    {fig_tag("fig08_code_audit.png")}
    {_table(["文件", "行数", "函数数", "最大圈复杂度", "第三方库"], code_rows)}
  </section>
  <section>
    <h2>源码规模增长</h2>
    {fig_tag("fig09_growth.png")}
  </section>
  <footer>由 RepoLens 自动生成　·　图表 {len(figures)} 张</footer>
</main>
</body>
</html>
"""
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(doc)
    return path
