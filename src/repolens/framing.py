"""用 pandas 把落库结果转成分析表，并导出 CSV 以便二次分析。"""

from __future__ import annotations

import os
from typing import Dict

import pandas as pd

from .store import Store


def load_frames(store: Store) -> Dict[str, pd.DataFrame]:
    commits = pd.read_sql_query("SELECT * FROM commits ORDER BY ts", store.conn)
    changes = pd.read_sql_query("SELECT * FROM changes", store.conn)
    files = pd.read_sql_query("SELECT * FROM files", store.conn)
    if not commits.empty:
        commits["date"] = pd.to_datetime(commits["ts"], unit="s", utc=True).dt.tz_convert("Asia/Shanghai")
        commits["month"] = commits["date"].dt.strftime("%Y-%m")
        commits["year"] = commits["date"].dt.year
        commits["weekday"] = commits["date"].dt.day_of_week
        commits["hour"] = commits["date"].dt.hour
    return {"commits": commits, "changes": changes, "files": files}


def monthly_table(frames: Dict[str, pd.DataFrame]) -> pd.DataFrame:
    """按月聚合：提交数、增删行数、按类别的触碰次数。"""
    commits = frames["commits"]
    changes = frames["changes"]
    if commits.empty:
        return pd.DataFrame()
    merged = changes.merge(commits[["sha", "month"]], on="sha", how="left")
    merged["added"] = merged["added"].clip(lower=0)
    merged["deleted"] = merged["deleted"].clip(lower=0)
    base = merged.groupby("month").agg(added=("added", "sum"), deleted=("deleted", "sum")).reset_index()
    counts = commits.groupby("month").size().rename("commits").reset_index()
    touches = (
        merged.pivot_table(index="month", columns="klass", values="path", aggfunc="count", fill_value=0)
        .reset_index()
    )
    out = counts.merge(base, on="month", how="left").merge(touches, on="month", how="left").fillna(0)
    return out.sort_values("month").reset_index(drop=True)


def export_csv(frames: Dict[str, pd.DataFrame], out_dir: str) -> Dict[str, str]:
    os.makedirs(out_dir, exist_ok=True)
    paths = {}
    for name, frame in frames.items():
        path = os.path.join(out_dir, f"{name}.csv")
        frame.to_csv(path, index=False, encoding="utf-8-sig")
        paths[name] = path
    monthly = monthly_table(frames)
    if not monthly.empty:
        path = os.path.join(out_dir, "monthly.csv")
        monthly.to_csv(path, index=False, encoding="utf-8-sig")
        paths["monthly"] = path
    return paths
