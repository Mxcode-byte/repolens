"""Flask 看板：模板上下文与路由。"""

from __future__ import annotations

import os

from repolens import cli, webapp


def test_build_context_from_metrics(tmp_path):
    data = {
        "repo": "/tmp/flask",
        "overview": {"commits": 10, "authors_normalized": 2, "span_years": 3.0, "files_tracked": 20, "changes": 30},
        "authorship": {"bus_factor": 1, "top_share": 0.8, "gini": 0.5},
        "messages": {"mean_length": 12.5, "median_length": 10, "single_word_share": 0.25, "vocabulary_entropy": 4.1, "vocabulary_size": 40, "categories": [{"label": "其他", "share": 0.5}]},
        "classification": {"classes": [{"label": "源文件", "files": 5, "bytes": 2048, "byte_share": 0.5, "touches": 7, "touch_share": 0.7, "klass": "source"}]},
        "releases": {
            "count": 2,
            "first": {"name": "v0.1", "date": "2020-01-01"},
            "last": {"name": "v0.2", "date": "2021-01-01"},
            "releases_per_year": 1.0,
            "median_gap_days": 366.0,
            "max_gap_days": 366.0,
            "last_12m": 0,
            "prereleases": 0,
            "kinds": {"主版本": 0, "次版本": 1, "修订": 0},
        },
    }
    ctx = webapp.build_context(data, ["fig01_monthly_activity.png", "fig10_releases.png"])
    assert ctx["repo"] == "flask"
    assert ("提交数", 10) in ctx["cards"]
    assert len(ctx["release_rows"]) == 4
    assert ctx["class_rows"][0]["byte_share"] == "50.0%"
    assert [f[0] for f in ctx["figures"]] == ["fig01_monthly_activity.png", "fig10_releases.png"]


def test_routes_serve_page_json_and_figure(demo_repo, tmp_path):
    out = str(tmp_path / "out")
    assert cli.main(["scan", "--repo", demo_repo, "--out", out]) == 0

    app = webapp.create_app(out)
    client = app.test_client()

    page = client.get("/")
    assert page.status_code == 200
    assert "RepoLens 仓库体检看板" in page.get_data(as_text=True)

    payload = client.get("/api/metrics").get_json()
    assert payload["overview"]["commits"] == 5

    audit = client.get("/api/audit").get_json()
    assert "summary" in audit

    figures = os.listdir(os.path.join(out, "figures"))
    fig = client.get("/figures/" + figures[0])
    assert fig.status_code == 200


def test_missing_metrics_returns_404(tmp_path):
    app = webapp.create_app(str(tmp_path))
    assert app.test_client().get("/").status_code == 404
