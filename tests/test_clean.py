"""Phase 2 清洗规则单元测试（golden sample：手工可算的小样例）。"""
from pathlib import Path

import pandas as pd
import pytest

from scripts.clean_data import (
    RAW_PATH,
    add_event_time,
    dedup_exact,
    dedup_window,
    filter_window,
    read_raw,
    run_cleaning,
    validate,
)


def make_df(rows):
    """rows: list of (user_id, item_id, category_id, behavior, timestamp)"""
    df = pd.DataFrame(rows, columns=["user_id", "item_id", "category_id", "behavior_type", "timestamp"])
    df["datetime"] = pd.to_datetime(df["timestamp"], unit="s", utc=True).dt.tz_convert("Asia/Shanghai").dt.strftime("%Y/%m/%d %H:%M")
    return df


def ts(s: str) -> int:
    return int(pd.Timestamp(s, tz="Asia/Shanghai").timestamp())


# ---------- 1 结构/类型校验 ----------

def test_validate_drops_missing_and_invalid_values():
    df = make_df([
        (1, 10, 100, "pv", ts("2017-11-25 10:00:00")),      # ok
        (1, 10, 100, "click", ts("2017-11-25 10:01:00")),   # 未知行为
        (0, 10, 100, "pv", ts("2017-11-25 10:02:00")),      # 非法 user_id
        (1, -5, 100, "pv", ts("2017-11-25 10:03:00")),      # 非法 item_id
        (1, 10, 100, "pv", 0),                              # 非法 timestamp
        (1, 10, 100, None, ts("2017-11-25 10:04:00")),      # 缺失 behavior
    ])
    valid, counts = validate(df)
    assert len(valid) == 1
    assert counts["invalid_behavior_type"] == 2
    assert counts["invalid_user_id"] == 1
    assert counts["invalid_item_id"] == 1
    assert counts["invalid_timestamp"] == 1


# ---------- 2 时间窗口过滤 ----------

def test_window_filter_boundaries():
    df = make_df([
        (1, 10, 100, "pv", ts("2017-11-24 23:59:59")),  # 窗口前 1 秒 → 剔除
        (1, 10, 100, "pv", ts("2017-11-25 00:00:00")),  # 左闭 → 保留
        (1, 10, 100, "pv", ts("2017-12-03 23:59:59")),  # 右开内 → 保留
        (1, 10, 100, "pv", ts("2017-12-04 00:00:00")),  # 右开边界 → 剔除
    ])
    out, counts = filter_window(df, "2017-11-25 00:00:00", "2017-12-04 00:00:00")
    assert len(out) == 2
    assert counts["out_of_window_before"] == 1
    assert counts["out_of_window_after"] == 1


# ---------- 3 完全重复 ----------

def test_dedup_exact_keeps_first():
    df = make_df([
        (1, 10, 100, "pv", ts("2017-11-25 10:00:00")),
        (1, 10, 100, "pv", ts("2017-11-25 10:00:00")),
        (1, 10, 100, "pv", ts("2017-11-25 10:00:01")),
    ])
    out, n = dedup_exact(df)
    assert n == 1 and len(out) == 2


# ---------- 4 窗口去重（锚点语义 & 300 秒边界） ----------

def test_dedup_window_anchor_and_boundary():
    # 同键事件：0s 保留(锚=0)，200s 丢弃，400s 保留(锚=400)，700s 丢弃(=300 边界)，
    # 701s 保留(301>300)
    rows = [
        (1, 10, 100, "pv", ts("2017-11-25 10:00:00")),
        (1, 10, 100, "pv", ts("2017-11-25 10:03:20")),  # +200
        (1, 10, 100, "pv", ts("2017-11-25 10:06:40")),  # +400
        (1, 10, 100, "pv", ts("2017-11-25 10:11:40")),  # +700 (=400+300)
        (1, 10, 100, "pv", ts("2017-11-25 10:11:41")),  # +701
    ]
    df = make_df(rows)
    df, _ = filter_window(df, "2017-11-25 00:00:00", "2017-12-04 00:00:00")
    out, dropped = dedup_window(df, 300)
    kept_ts = list(out["timestamp"])
    assert dropped == 2
    assert kept_ts == [rows[0][4], rows[2][4], rows[4][4]]


def test_dedup_window_key_includes_item():
    # 同一用户同一行为、不同商品，300 秒内都应保留（不能误去重）
    df = make_df([
        (1, 10, 100, "pv", ts("2017-11-25 10:00:00")),
        (1, 11, 100, "pv", ts("2017-11-25 10:00:10")),
    ])
    out, dropped = dedup_window(df, 300)
    assert dropped == 0 and len(out) == 2


def test_dedup_window_cross_day():
    # 跨日边界：23:58:00 与次日 00:01:00 相差 180 秒 → 第二条丢弃
    df = make_df([
        (1, 10, 100, "pv", ts("2017-11-25 23:58:00")),
        (1, 10, 100, "pv", ts("2017-11-26 00:01:00")),
        (1, 10, 100, "pv", ts("2017-11-26 00:10:00")),  # 距锚 720 秒 → 保留
    ])
    out, dropped = dedup_window(df, 300)
    assert dropped == 1
    assert list(out["timestamp"]) == [df["timestamp"][0], df["timestamp"][2]]


# ---------- 5 端到端恒等式（小样例） ----------

def test_identity_equation_small_sample(tmp_path: Path):
    rows = [
        (1, 10, 100, "pv", ts("2017-11-25 10:00:00")),    # 保留
        (1, 10, 100, "pv", ts("2017-11-25 10:01:00")),    # 窗口重复（60s）→ 丢弃
        (1, 10, 100, "pv", ts("2017-11-25 10:05:00")),    # 距锚 300s → 丢弃
        (2, 20, 200, "pv", ts("2017-11-25 10:00:00")),    # 保留
        (2, 20, 200, "pv", ts("2017-11-25 10:00:00")),    # 完全重复 → 丢弃
        (2, 20, 200, "buy", ts("2017-11-25 10:00:00")),   # 不同行为 → 保留
        (3, 30, 300, "pv", ts("2017-11-24 23:59:59")),    # 窗口前 → 丢弃
        (3, 30, 300, "pv", ts("2017-11-25 00:00:00")),    # 保留
        (4, 40, 400, "click", ts("2017-11-25 10:00:00")), # 未知行为 → 丢弃
        (5, 50, 500, "pv", ts("2017-12-04 00:00:00")),    # 窗口后 → 丢弃
        (6, 60, 600, "fv", ts("2017-11-25 10:00:00")),    # 未知行为 → 丢弃
        (6, 60, 600, "pv", ts("2017-11-25 10:00:00")),    # 保留
    ]
    df = make_df(rows)
    raw = tmp_path / "raw.csv"
    df.to_csv(raw, header=False, index=False)

    r = run_cleaning(raw_path=raw, write=False, start="2017-11-25 00:00:00", end="2017-12-04 00:00:00", window_sec=300)
    assert r["raw_rows"] == 12
    assert r["removed"] == {
        "invalid_rows": 2, "out_of_window_rows": 2,
        "exact_duplicate_rows": 1, "window_duplicate_rows": 2,
    }
    assert r["valid_rows"] == 5
    assert r["identity_ok"] is True


# ---------- 6 真实数据回归（数据存在时） ----------

@pytest.mark.skipif(not RAW_PATH.exists(), reason="真实数据文件不存在")
def test_real_dataset_identity_and_window_change():
    r300 = run_cleaning(write=False, window_sec=300)
    assert r300["raw_rows"] == 1_048_576
    assert r300["identity_ok"] is True
    assert r300["removed"]["invalid_rows"] == 0
    assert r300["removed"]["out_of_window_rows"] == 511
    assert r300["removed"]["exact_duplicate_rows"] == 0
    assert r300["valid_rows"] == 990_102
    r600 = run_cleaning(write=False, window_sec=600)
    assert r600["identity_ok"] is True
    assert r600["valid_rows"] == r300["valid_rows"] - 16_991  # 600 秒窗口多合并 16,991 行
