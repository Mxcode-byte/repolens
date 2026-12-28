"""Web 看板：用 Flask 把扫描结果渲染成可交互的页面，并提供 JSON 接口。

对应课程第 12 讲（Flask：路由、模板渲染、访问请求数据）。
"""

from __future__ import annotations

import json
import os
from typing import Dict, List, Optional

from flask import Flask, abort, jsonify, render_template_string, send_from_directory

PAGE = """<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>{{ title }}</title>
<style>
:root { color-scheme: light; }
body { margin: 0; font-family: "Microsoft YaHei", "PingFang SC", system-ui, sans-serif; color: #222; background: #f6f7f9; }
header { background: #2f6f9f; color: #fff; padding: 22px 32px 18px; }
header h1 { margin: 0 0 6px; font-size: 22px; font-weight: 600; }
header p { margin: 0; font-size: 13px; opacity: .86; }
main { max-width: 1080px; margin: 0 auto; padding: 24px 20px 48px; }
.cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 12px; margin-bottom: 22px; }
.card { background: #fff; border: 1px solid #e3e6ea; border-radius: 8px; padding: 14px 16px; }
.card .k { font-size: 12px; color: #6b7280; margin-bottom: 6px; }
.card .v { font-size: 20px; font-weight: 600; color: #1f2937; }
h2 { font-size: 16px; margin: 26px 0 10px; padding-left: 9px; border-left: 3px solid #2f6f9f; }
table { width: 100%; border-collapse: collapse; background: #fff; font-size: 13px; }
th, td { text-align: left; padding: 7px 10px; border-bottom: 1px solid #eceff3; }
th { color: #4b5563; font-weight: 600; background: #fafbfc; }
.figs { display: grid; grid-template-columns: 1fr; gap: 16px; }
.figs figure { margin: 0; background: #fff; border: 1px solid #e3e6ea; border-radius: 8px; padding: 10px; }
.figs img { width: 100%; display: block; }
.figs figcaption { font-size: 12px; color: #6b7280; margin-top: 6px; }
footer { text-align: center; color: #9aa0a6; font-size: 12px; padding: 18px 0 30px; }
.muted { color: #9aa0a6; }
</style>
</head>
<body>
<header>
  <h1>RepoLens 仓库体检看板</h1>
  <p>{{ repo }} · 生成于 {{ generated_at }} · 工具版本 {{ tool_version }}</p>
</header>
<main>
  <div class="cards">
  {% for key, value in cards %}
    <div class="card"><div class="k">{{ key }}</div><div class="v">{{ value }}</div></div>
  {% endfor %}
  </div>

  <h2>发版节律</h2>
  {% if release_rows %}
  <table>
    <tr><th>项目</th><th>数值</th><th>项目</th><th>数值</th></tr>
    {% for left, right in release_rows %}
    <tr><td>{{ left[0] }}</td><td>{{ left[1] }}</td><td>{{ right[0] }}</td><td>{{ right[1] }}</td></tr>
    {% endfor %}
  </table>
  {% else %}<p class="muted">该仓库没有版本标签。</p>{% endif %}

  <h2>文件构成</h2>
  <table>
    <tr><th>类别</th><th>文件数</th><th>体积 / MB</th><th>体积占比</th><th>变更触碰</th><th>触碰占比</th></tr>
    {% for row in class_rows %}
    <tr><td>{{ row.label }}</td><td>{{ row.files }}</td><td>{{ row.mb }}</td><td>{{ row.byte_share }}</td><td>{{ row.touches }}</td><td>{{ row.touch_share }}</td></tr>
    {% endfor %}
  </table>

  <h2>提交信息与作者</h2>
  <table>
    <tr><th>指标</th><th>数值</th></tr>
    {% for k, v in message_rows %}<tr><td>{{ k }}</td><td>{{ v }}</td></tr>{% endfor %}
  </table>

  <h2>图表</h2>
  <div class="figs">
  {% for name, caption in figures %}
    <figure><img src="/figures/{{ name }}" alt="{{ caption }}"><figcaption>{{ caption }}</figcaption></figure>
  {% endfor %}
  </div>
</main>
<footer>数据来自 git 对象库；页面由 Flask 渲染，指标与图表由 RepoLens 生成。</footer>
</body>
</html>
"""

CAPTIONS = {
    "fig01_monthly_activity.png": "月度提交数与累计净增源码行",
    "fig02_class_composition.png": "文件构成的三个视角",
    "fig03_class_over_time.png": "逐年变更构成",
    "fig04_rhythm.png": "提交时段与月份分布",
    "fig05_message_quality.png": "提交信息质量",
    "fig06_top_churn.png": "变更最频繁的文件",
    "fig07_lifecycle.png": "模块生命周期",
    "fig08_code_audit.png": "代码审计结果",
    "fig09_growth.png": "源文件规模增长",
    "fig10_releases.png": "发版节律",
}


def _read_json(path: str, default: Optional[Dict[str, object]] = None) -> Dict[str, object]:
    if not os.path.isfile(path):
        return default or {}
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _pct(value: object) -> str:
    try:
        return f"{float(value) * 100:.1f}%"
    except (TypeError, ValueError):
        return "-"


def build_context(data: Dict[str, object], figure_names: List[str]) -> Dict[str, object]:
    """把 metrics.json 转成模板需要的上下文，集中在一处便于测试。"""
    ov = data.get("overview", {})
    auth = data.get("authorship", {})
    msg = data.get("messages", {})
    cad = data.get("releases", {})
    cards = [
        ("提交数", ov.get("commits", 0)),
        ("作者（归一化）", ov.get("authors_normalized", 0)),
        ("时间跨度 / 年", ov.get("span_years", 0)),
        ("受控文件", ov.get("files_tracked", 0)),
        ("变更记录", ov.get("changes", 0)),
        ("版本标签", cad.get("count", 0)),
        ("巴士因子", auth.get("bus_factor", 0)),
        ("信息熵 / bit", msg.get("vocabulary_entropy", 0)),
    ]

    release_rows = []
    if cad.get("count"):
        pairs = [
            ("首个版本", f"{cad['first']['name']}（{cad['first']['date']}）"),
            ("最新版本", f"{cad['last']['name']}（{cad['last']['date']}）"),
            ("每年发版", cad.get("releases_per_year", 0)),
            ("发版间隔中位数 / 天", cad.get("median_gap_days", 0)),
            ("最长间隔 / 天", cad.get("max_gap_days", 0)),
            ("近 12 个月发版", cad.get("last_12m", 0)),
            ("预发布标签", cad.get("prereleases", 0)),
            ("主/次/修订版本", "/".join(str(cad["kinds"].get(k, 0)) for k in ("主版本", "次版本", "修订"))),
        ]
        release_rows = [[pairs[i], pairs[i + 1]] for i in range(0, len(pairs), 2)]

    class_rows = []
    for row in data.get("classification", {}).get("classes", []):
        class_rows.append(
            {
                "label": row.get("label", ""),
                "files": row.get("files", 0),
                "mb": round(int(row.get("bytes", 0)) / 1024 / 1024, 2),
                "byte_share": _pct(row.get("byte_share")),
                "touches": row.get("touches", 0),
                "touch_share": _pct(row.get("touch_share")),
            }
        )

    other_share = next((c.get("share", 0) for c in msg.get("categories", []) if c.get("label") == "其他"), 0)
    message_rows = [
        ("提交信息均长 / 字符", msg.get("mean_length", 0)),
        ("中位长度 / 字符", msg.get("median_length", 0)),
        ("单词型比例", _pct(msg.get("single_word_share"))),
        ("可判定语义的比例", _pct(1 - other_share)),
        ("合并提交比例", _pct(msg.get("merge_share"))),
        ("词汇熵 / bit", msg.get("vocabulary_entropy", 0)),
        ("词表规模", msg.get("vocabulary_size", 0)),
        ("头部作者占比", _pct(auth.get("top_share"))),
        ("基尼系数", auth.get("gini", 0)),
    ]

    figures = [(name, CAPTIONS.get(name, name)) for name in figure_names]
    return {
        "title": "RepoLens 仓库体检看板",
        "repo": os.path.basename(str(data.get("repo", ""))),
        "generated_at": data.get("generated_at", ""),
        "tool_version": data.get("tool_version", ""),
        "cards": cards,
        "release_rows": release_rows,
        "class_rows": class_rows,
        "message_rows": message_rows,
        "figures": figures,
    }


def create_app(out_dir: str) -> Flask:
    """以输出目录为数据源创建 Flask 应用。"""
    out_dir = os.path.abspath(out_dir)
    app = Flask(__name__)
    fig_dir = os.path.join(out_dir, "figures")

    @app.route("/")
    def index():  # pragma: no cover - 由测试通过 test_client 覆盖
        data = _read_json(os.path.join(out_dir, "metrics.json"))
        if not data:
            abort(404, "metrics.json 不存在，请先运行 repolens scan")
        names = sorted(os.listdir(fig_dir)) if os.path.isdir(fig_dir) else []
        names = [n for n in names if n.lower().endswith(".png")]
        return render_template_string(PAGE, **build_context(data, names))

    @app.route("/api/metrics")
    def api_metrics():
        return jsonify(_read_json(os.path.join(out_dir, "metrics.json")))

    @app.route("/api/audit")
    def api_audit():
        return jsonify(_read_json(os.path.join(out_dir, "code_audit.json")))

    @app.route("/figures/<path:name>")
    def figure(name: str):
        return send_from_directory(fig_dir, name)

    return app


def serve(out_dir: str, host: str = "127.0.0.1", port: int = 5000) -> None:
    create_app(out_dir).run(host=host, port=port, debug=False)
