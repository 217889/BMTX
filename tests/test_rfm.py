"""Phase 4 RFM 分群单元测试（golden sample，可手算逐项对账）。"""
import json

import numpy as np
import pandas as pd
import pytest

from scripts.rfm import (
    assign_segments,
    build_features,
    build_rfm,
    cluster_summary,
    cluster_users,
    resolve_cutoff,
    run_rfm,
    score_rfm,
    segment_summary,
    select_k,
    _score_series,
)


def make_df(rows):
    """rows: (user_id, behavior, 'YYYY-MM-DD')"""
    df = pd.DataFrame(rows, columns=["user_id", "behavior_type", "date"])
    df["date"] = df["date"].astype("string")
    return df


@pytest.fixture
def sample():
    """7 行 golden sample（4 个用户，截止日 2017-12-03）：
    u1: pv(12-03), buy(12-03)          → 购买用户：R=0 F=1 M=1+5=6
    u2: pv(12-01), cart(12-01)         → 未购买：R=NaN F=0 M=1+3=4
    u3: buy(11-25) ×2                  → 购买用户：R=8 F=2 M=10
    u4: pv(12-02)                      → 未购买：R=NaN F=0 M=1
    """
    rows = [
        (1, "pv", "2017-12-03"),
        (1, "buy", "2017-12-03"),
        (2, "pv", "2017-12-01"),
        (2, "cart", "2017-12-01"),
        (3, "buy", "2017-11-25"),
        (3, "buy", "2017-11-25"),
        (4, "pv", "2017-12-02"),
    ]
    return make_df(rows)


def test_resolve_cutoff(sample):
    assert str(resolve_cutoff(sample).date()) == "2017-12-03"
    assert str(resolve_cutoff(sample, "2017-12-01").date()) == "2017-12-01"


def test_build_rfm_values(sample):
    rfm = build_rfm(sample)
    d = rfm.set_index("user_id")
    assert set(rfm.columns) >= {
        "user_id", "last_active", "last_buy", "R", "F", "M", "has_buy", "pv", "fav", "cart", "buy",
    }
    assert d.loc[1, "R"] == 0 and d.loc[1, "F"] == 1 and d.loc[1, "M"] == 6 and d.loc[1, "has_buy"]
    assert str(d.loc[1, "last_buy"]) == "2017-12-03"
    assert (pd.isna(d.loc[2, "R"])) and d.loc[2, "F"] == 0 and d.loc[2, "M"] == 4 and not d.loc[2, "has_buy"]
    assert pd.isna(d.loc[2, "last_buy"])
    assert d.loc[3, "R"] == 8 and d.loc[3, "F"] == 2 and d.loc[3, "M"] == 10
    assert str(d.loc[3, "last_buy"]) == "2017-11-25"
    assert pd.isna(d.loc[4, "R"]) and d.loc[4, "F"] == 0 and d.loc[4, "M"] == 1
    assert str(d.loc[4, "last_active"]) == "2017-12-02"


def test_build_rfm_custom_cutoff(sample):
    rfm = build_rfm(sample, "2017-12-01").set_index("user_id")
    assert rfm.loc[1, "R"] == -2  # 截止日早于购买日：仅用于校验参数生效
    assert rfm.loc[3, "R"] == 6
    assert pd.isna(rfm.loc[2, "R"])


def test_score_series_rank_mapping():
    s = pd.Series([0, 1, 2, 3, 4, 5, 6, 7, 8, 9])
    assert _score_series(s).tolist() == [1, 1, 2, 2, 3, 3, 4, 4, 5, 5]
    assert _score_series(s, reverse=True).tolist() == [5, 5, 4, 4, 3, 3, 2, 2, 1, 1]


def test_score_rfm_on_sample_buyers(sample):
    b = build_rfm(sample)
    b = b[b["has_buy"]].reset_index(drop=True)
    s = score_rfm(b).set_index("user_id")
    assert s.loc[1, "r_score"] == 3 and s.loc[1, "f_score"] == 3 and s.loc[1, "m_score"] == 3
    assert s.loc[3, "r_score"] == 1 and s.loc[3, "f_score"] == 5 and s.loc[3, "m_score"] == 5


def test_score_rfm_ordering_and_range():
    rfm = pd.DataFrame({
        "R": [0.0, 1.0, 2.0, 8.0, 8.0, 3.0, 4.0, 5.0, 6.0, 7.0],
        "F": [1, 2, 2, 3, 5, 1, 2, 3, 4, 6],
        "M": [10, 20, 30, 40, 50, 60, 70, 80, 90, 100],
    })
    s = score_rfm(rfm)
    for col in ["r_score", "f_score", "m_score"]:
        assert s[col].between(1, 5).all()
        assert s[col].dtype.kind in "iu"
    # R 越小（越近）分越高；F/M 越大分越高
    assert s.sort_values("R")["r_score"].is_monotonic_decreasing
    assert s.sort_values("F")["f_score"].is_monotonic_increasing
    assert s.sort_values("M")["m_score"].is_monotonic_increasing


def test_assign_segments_all_eight():
    scores = pd.DataFrame({
        "r_score": [4, 4, 2, 2, 4, 4, 2, 2],
        "f_score": [4, 2, 4, 2, 4, 2, 4, 2],
        "m_score": [4, 4, 4, 4, 2, 2, 2, 2],
    })
    expected = [
        "重要价值客户", "重要发展客户", "重要保持客户", "重要挽留客户",
        "一般价值客户", "一般发展客户", "一般保持客户", "一般挽留客户",
    ]
    assert assign_segments(scores).tolist() == expected


def test_segment_summary():
    rfm = pd.DataFrame({
        "R": [0.0, 0.0, 8.0, 1.0, 1.0],
        "F": [5, 5, 2, 2, 1],
        "M": [50, 50, 10, 4, 1],
        "segment": ["重要价值客户", "重要价值客户", "重要保持客户", "一般挽留客户", "一般挽留客户"],
    })
    seg = segment_summary(rfm)
    assert seg["segment"].tolist() == ["重要价值客户", "重要保持客户", "一般挽留客户"]
    assert seg["users"].tolist() == [2, 1, 2]
    assert abs(seg["share"].sum() - 1.0) < 1e-9
    by = seg.set_index("segment")
    assert by.loc["重要价值客户", "avg_F"] == 5 and by.loc["重要价值客户", "total_buy_events"] == 10
    assert by.loc["重要保持客户", "avg_R"] == 8
    assert by.loc["一般挽留客户", "avg_R"] == 1 and by.loc["一般挽留客户", "avg_M"] == 2.5
    assert by.loc["一般挽留客户", "total_buy_events"] == 3


def test_build_features():
    rfm = pd.DataFrame({"R": [0.0, 1.0, 8.0, 2.0], "F": [1, 2, 3, 0], "M": [10, 20, 30, 4]})
    x = build_features(rfm)
    assert x.shape == (4, 3)
    assert np.allclose(np.abs(x.mean(axis=0)), 0, atol=1e-9)
    assert np.allclose(x.std(axis=0), 1, atol=1e-9)


def test_select_k_and_cluster():
    rfm = pd.DataFrame({
        "R": [0.0, 1.0, 2.0, 8.0, 7.0, 6.0, 0.0, 1.0, 3.0, 9.0, 8.0, 7.0],
        "F": [5, 4, 3, 1, 1, 1, 6, 5, 2, 1, 1, 1],
        "M": [50, 40, 30, 2, 3, 4, 60, 55, 25, 1, 2, 3],
    })
    rfm["has_buy"] = rfm["F"] > 0
    x = build_features(rfm)
    ksel = select_k(x, ks=range(2, 5))
    assert ksel["k"].tolist() == [2, 3, 4]
    assert (ksel["inertia"].diff().iloc[1:] <= 0).all()  # inertia 随 k 增大不增
    assert ksel["silhouette"].between(-1, 1).all()
    assert ksel["silhouette"].notna().any()

    labels = cluster_users(rfm, 2)
    assert len(labels) == 12 and labels.between(0, 1).all()
    rfm["cluster"] = labels
    cl = cluster_summary(rfm)
    assert cl["users"].sum() == 12
    assert abs(cl["share"].sum() - 1.0) < 1e-9
    assert cl["avg_R"].is_monotonic_increasing


def test_run_rfm_end_to_end(tmp_path):
    rows = [
        (1, "pv", "2017-12-03"), (1, "buy", "2017-12-03"),
        (2, "pv", "2017-12-01"), (2, "cart", "2017-12-01"),
        (3, "buy", "2017-11-25"), (3, "buy", "2017-11-25"),
        (4, "pv", "2017-12-02"),
        (5, "pv", "2017-11-25"), (5, "buy", "2017-11-29"), (5, "buy", "2017-11-29"), (5, "buy", "2017-11-29"),
        (6, "pv", "2017-12-02"), (6, "buy", "2017-12-02"), (6, "buy", "2017-12-02"),
        (6, "buy", "2017-12-02"), (6, "buy", "2017-12-02"),
        (7, "pv", "2017-11-27"), (7, "buy", "2017-11-27"),
        (8, "pv", "2017-12-01"), (8, "buy", "2017-12-01"), (8, "buy", "2017-12-01"),
        (8, "buy", "2017-12-01"), (8, "buy", "2017-12-01"), (8, "buy", "2017-12-01"),
    ]
    df = make_df(rows)
    df["item_id"] = 10
    df["category_id"] = 100
    df["datetime"] = pd.to_datetime(df["date"]).dt.strftime("%Y-%m-%d 12:00:00")
    df["hour"] = 12
    df["timestamp"] = 0
    df = df[["user_id", "item_id", "category_id", "behavior_type", "timestamp", "datetime", "date", "hour"]]
    df["behavior_type"] = df["behavior_type"].astype("category")

    clean = tmp_path / "clean.csv"
    df.to_csv(clean, index=False)
    out = tmp_path / "rfm"
    r = run_rfm(clean_path=clean, out_dir=out, ks=range(2, 4))

    overview = r["overview"]
    assert overview["users"] == 8
    assert overview["buyers"] == 6 and overview["non_buyers"] == 2
    assert overview["cutoff"] == "2017-12-03"
    assert overview["date_min"] == "2017-11-25" and overview["date_max"] == "2017-12-03"
    assert overview["cluster_k"] in (2, 3)

    for name in [
        "user_rfm.csv", "segment_summary.csv", "cluster_summary.csv",
        "k_selection.csv", "overview.json", "summary.md",
    ]:
        assert (out / name).exists(), name

    ur = pd.read_csv(out / "user_rfm.csv")
    assert len(ur) == 6
    assert set(ur.columns) >= {
        "user_id", "last_buy", "R", "F", "M", "has_buy",
        "r_score", "f_score", "m_score", "segment", "cluster",
    }
    assert set(ur["segment"]).issubset({
        "重要价值客户", "重要保持客户", "重要发展客户", "重要挽留客户",
        "一般价值客户", "一般保持客户", "一般发展客户", "一般挽留客户",
    })
    assert (ur["F"] >= 1).all()

    summary = (out / "summary.md").read_text(encoding="utf-8")
    assert "Phase 4" in summary and "KMeans" in summary and "未购买" in summary
    saved = json.loads((out / "overview.json").read_text(encoding="utf-8"))
    assert saved["buyers"] == 6 and saved["non_buyers"] == 2
