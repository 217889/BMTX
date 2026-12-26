"""Phase 3 指标函数单元测试（golden sample，可手算逐项对账）。"""
from pathlib import Path

import pandas as pd
import pytest

from scripts.analyze import (
    behavior_distribution,
    daily_active,
    daily_behavior_trend,
    funnel,
    funnel_ordered,
    hourly_distribution,
    retention,
    run_analysis,
    top_categories,
)


def make_df(rows):
    """rows: (user_id, item_id, category_id, behavior, 'YYYY-MM-DD HH:MM:SS')"""
    df = pd.DataFrame(rows, columns=["user_id", "item_id", "category_id", "behavior_type", "datetime"])
    ts = pd.to_datetime(df["datetime"]).dt.tz_localize("Asia/Shanghai")
    df["timestamp"] = (ts.astype("int64") // 10**9).astype("int64")
    df["date"] = ts.dt.strftime("%Y-%m-%d")
    df["hour"] = ts.dt.hour.astype("int8")
    df["behavior_type"] = df["behavior_type"].astype("category")
    return df


@pytest.fixture
def sample():
    """11 行 golden sample：
    u1: pv(25 10h) → cart(25 11h) → buy(26 9h)
    u2: pv(26 10h) → fav(26 11h)
    u3: pv(25 20h)
    u4: buy(25 12h)   （无 pv，只有购买）
    u5: pv(26 8h) → cart(26 9h) → buy(26 10h)
    u6: pv(27 10h)
    """
    rows = [
        (1, 10, 100, "pv", "2017-11-25 10:00:00"),
        (1, 10, 100, "cart", "2017-11-25 11:00:00"),
        (1, 10, 100, "buy", "2017-11-26 09:00:00"),
        (2, 20, 200, "pv", "2017-11-26 10:00:00"),
        (2, 20, 200, "fav", "2017-11-26 11:00:00"),
        (3, 30, 300, "pv", "2017-11-25 20:00:00"),
        (4, 40, 400, "buy", "2017-11-25 12:00:00"),
        (5, 50, 500, "pv", "2017-11-26 08:00:00"),
        (5, 50, 500, "cart", "2017-11-26 09:00:00"),
        (5, 50, 500, "buy", "2017-11-26 10:00:00"),
        (6, 60, 600, "pv", "2017-11-27 10:00:00"),
    ]
    return make_df(rows)


def test_behavior_distribution(sample):
    d = behavior_distribution(sample).set_index("behavior")
    assert d.loc["pv", "events"] == 5
    assert d.loc["pv", "users"] == 5
    assert d.loc["fav", "events"] == 1 and d.loc["fav", "users"] == 1
    assert d.loc["cart", "events"] == 2 and d.loc["cart", "users"] == 2
    assert d.loc["buy", "events"] == 3 and d.loc["buy", "users"] == 3
    assert d.loc["pv", "event_pct"] == pytest.approx(5 / 11, abs=1e-6)


def test_daily_active_hand_counted(sample):
    d = daily_active(sample).set_index("date")
    # 11-25: events 4（u1 pv/cart, u3 pv, u4 buy），dau {u1,u3,u4}=3，new 3，wau 3
    assert d.loc["2017-11-25", "events"] == 4
    assert d.loc["2017-11-25", "dau"] == 3
    assert d.loc["2017-11-25", "new_users"] == 3
    assert d.loc["2017-11-25", "wau"] == 3
    # 11-26: events 6，dau {u1,u2,u5}=3，new 2，wau union(25,26)=5
    assert d.loc["2017-11-26", "events"] == 6
    assert d.loc["2017-11-26", "dau"] == 3
    assert d.loc["2017-11-26", "new_users"] == 2
    assert d.loc["2017-11-26", "wau"] == 5
    # 11-27: events 1，dau 1，new 1，wau 6
    assert d.loc["2017-11-27", "dau"] == 1
    assert d.loc["2017-11-27", "new_users"] == 1
    assert d.loc["2017-11-27", "wau"] == 6


def test_retention_cohorts(sample):
    r = retention(sample).set_index("cohort_date")
    # cohort 11-25: {u1,u3,u4} size 3; 11-26 活跃交集 {u1} → 1/3；d7 未成熟
    assert r.loc["2017-11-25", "cohort_size"] == 3
    assert r.loc["2017-11-25", "d1_users"] == 1
    assert r.loc["2017-11-25", "d1_rate"] == pytest.approx(1 / 3, abs=1e-6)
    assert bool(r.loc["2017-11-25", "d7_mature"]) is False
    assert pd.isna(r.loc["2017-11-25", "d7_rate"])
    # cohort 11-26: {u2,u5} size 2；11-27 只有 u6 → d1 = 0
    assert r.loc["2017-11-26", "cohort_size"] == 2
    assert r.loc["2017-11-26", "d1_users"] == 0
    assert r.loc["2017-11-26", "d1_rate"] == 0.0
    # cohort 11-27: {u6} size 1；11-28 超出范围 → d1 未成熟
    assert r.loc["2017-11-27", "cohort_size"] == 1
    assert bool(r.loc["2017-11-27", "d1_mature"]) is False
    assert pd.isna(r.loc["2017-11-27", "d1_rate"])


def test_funnel_cumulative(sample):
    f = funnel(sample).set_index(["funnel", "step"])
    # pv→cart→buy：pv 用户 5；pv&cart {u1,u5}=2；pv&cart&buy {u1,u5}=2
    assert f.loc[("pv_cart_buy", 1), "users"] == 5
    assert f.loc[("pv_cart_buy", 2), "users"] == 2
    assert f.loc[("pv_cart_buy", 3), "users"] == 2
    assert f.loc[("pv_cart_buy", 2), "step_rate"] == pytest.approx(2 / 5, abs=1e-6)
    assert f.loc[("pv_cart_buy", 3), "step_rate"] == 1.0
    # pv→fav→buy：pv&fav {u2}=1；无购买 → 0
    assert f.loc[("pv_fav_buy", 2), "users"] == 1
    assert f.loc[("pv_fav_buy", 3), "users"] == 0
    assert f.loc[("pv_fav_buy", 3), "step_rate"] == 0.0


def test_funnel_ordered(sample):
    o = funnel_ordered(sample)
    # u1、u5 三步齐全且时间递增；u2 无 buy、u4 无 pv
    assert o["pv_cart_buy"]["users_with_all_steps"] == 2
    assert o["pv_cart_buy"]["ordered_users"] == 2
    assert o["pv_fav_buy"]["users_with_all_steps"] == 0
    assert o["pv_fav_buy"]["ordered_users"] == 0


def test_hourly_distribution(sample):
    h = hourly_distribution(sample).set_index("hour")
    assert len(h) == 24
    assert h.loc[9, "events"] == 2          # u1 buy + u5 cart
    assert h.loc[9, "users"] == 2
    assert h.loc[10, "events"] == 4         # u1 pv(25 10h), u2 pv, u5 buy(26 10h), u6 pv(27 10h)
    assert h.loc[10, "users"] == 4
    assert h.loc[10, "pv"] == 3 and h.loc[10, "buy"] == 1
    assert h.loc[11, "events"] == 2         # u1 cart, u2 fav
    assert int(h["events"].sum()) == 11


def test_daily_behavior_trend(sample):
    t = daily_behavior_trend(sample).set_index("date")
    assert int(t.loc["2017-11-25", "pv"]) == 2
    assert int(t.loc["2017-11-25", "cart"]) == 1
    assert int(t.loc["2017-11-25", "buy"]) == 1
    assert int(t.loc["2017-11-25", "total"]) == 4
    assert int(t.loc["2017-11-26", "total"]) == 6
    assert int(t["total"].sum()) == 11


def test_top_categories(sample):
    t = top_categories(sample, top_n=3)
    assert len(t) == 3
    assert list(t.columns) == ["category_id", "events", "users", "pv_users", "buy_users",
                              "buy_events", "buy_user_rate"]
    assert int(t["buy_events"].sum()) == 3
    c100 = t[t["category_id"] == 100].iloc[0]
    assert c100["pv_users"] == 1 and c100["buy_users"] == 1 and c100["buy_events"] == 1
    assert c100["buy_user_rate"] == 1.0


def test_run_analysis_end_to_end(sample, tmp_path: Path):
    csv = tmp_path / "clean.csv"
    sample.to_csv(csv, index=False)
    r = run_analysis(clean_path=csv, write=False)
    ov = r["overview"]
    assert ov["events"] == 11
    assert ov["users"] == 6
    assert ov["items"] == 6
    assert ov["categories"] == 6
    assert ov["days"] == 3
    assert ov["funnel_pv_cart_buy"]["pv_users"] == 5
    assert ov["funnel_pv_cart_buy"]["pv_cart_users"] == 2
    assert ov["funnel_pv_cart_buy"]["pv_cart_buy_users"] == 2
    assert ov["funnel_pv_cart_buy"]["pv_to_cart_rate"] == pytest.approx(2 / 5, abs=1e-6)
    assert ov["funnel_pv_cart_buy"]["cart_to_buy_rate"] == 1.0
    assert ov["funnel_pv_cart_buy"]["pv_to_buy_rate"] == pytest.approx(2 / 5, abs=1e-6)
    assert ov["peak_hour"] == 10
    assert ov["peak_hour_events"] == 4
