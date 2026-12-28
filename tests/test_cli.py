import json
import os

from repolens import cli


def test_scan_writes_all_outputs(demo_repo, tmp_path, capsys):
    out = str(tmp_path / "out")
    code = cli.main(["scan", "--repo", demo_repo, "--out", out])
    assert code == 0
    for name in ("metrics.json", "summary.md", "dashboard.html", "repolens.sqlite", "code_audit.json"):
        assert os.path.isfile(os.path.join(out, name)), name

    data = json.load(open(os.path.join(out, "metrics.json"), encoding="utf-8"))
    assert data["overview"]["commits"] == 5
    assert data["overview"]["authors_normalized"] == 1
    assert data["messages"]["mean_length"] > 0
    assert data["code_audit"]["files"] == 1

    figs = os.listdir(os.path.join(out, "figures"))
    assert len(figs) >= 9

    printed = capsys.readouterr().out
    assert "提交 5 条" in printed


def test_scan_rejects_non_repository(tmp_path, capsys):
    plain = tmp_path / "plain"
    plain.mkdir()
    code = cli.main(["scan", "--repo", str(plain), "--out", str(tmp_path / "out")])
    assert code == 2
    assert "不是 git 仓库" in capsys.readouterr().err


def test_scan_skip_charts(demo_repo, tmp_path):
    out = str(tmp_path / "out2")
    assert cli.main(["scan", "--repo", demo_repo, "--out", out, "--skip-charts"]) == 0
    assert not os.path.exists(os.path.join(out, "dashboard.html"))
    assert os.path.isfile(os.path.join(out, "metrics.json"))


def test_audit_command(demo_repo, capsys):
    assert cli.main(["audit", "--repo", demo_repo]) == 0
    printed = capsys.readouterr().out
    assert "tool.py" in printed
    assert "最大圈复杂度" in printed
