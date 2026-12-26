"""模型 B：workbuddy/deepseek-v4.1-flash 的作答（原样保存，未改动）。"""

import pytest
import pandas as pd


def dedup_window(df, window_sec=300):
    """按 (user_id, item_id, behavior_type) 对 DataFrame 做时间窗口去重。

    规则：按行顺序遍历；对同一 (user_id, item_id, behavior_type)，
    若当前行 timestamp 与"上一条被保留的"同组合行 timestamp 差值
    ≤ window_sec，则丢弃该行；否则保留该行，并让它成为该组合新的
    "上一条保留行"。不同组合互不影响。
    不修改入参 df，返回 (保留后的 DataFrame, 丢弃行数)。
    """
    if not isinstance(df, pd.DataFrame):
        raise TypeError("df 必须是 pandas.DataFrame")

    required = ["user_id", "item_id", "behavior_type", "timestamp"]
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise KeyError(f"df 缺少列: {missing}")

    if df.empty:
        return df.copy().reset_index(drop=True), 0

    keep_positions = []
    last_kept = {}
    dropped = 0

    for pos, (user_id, item_id, behavior_type, ts) in enumerate(
        df[required].itertuples(index=False, name=None)
    ):
        key = (user_id, item_id, behavior_type)
        prev_ts = last_kept.get(key)
        if prev_ts is not None and (ts - prev_ts) <= window_sec:
            dropped += 1
            continue
        keep_positions.append(pos)
        last_kept[key] = ts

    kept = df.iloc[keep_positions].copy().reset_index(drop=True)
    return kept, int(dropped)


def _make_df(rows):
    return pd.DataFrame(
        rows, columns=["user_id", "item_id", "behavior_type", "timestamp"]
    )


def test_boundary_299_300_301():
    """边界：299/300 秒丢弃，301 秒保留（300 为闭区间边界）。"""
    df = _make_df([
        ("u1", "i1", "click", 1000),  # 保留
        ("u2", "i1", "click", 1000),  # 保留
        ("u3", "i1", "click", 1000),  # 保留
        ("u1", "i1", "click", 1299),  # 差 299 → 丢弃
        ("u2", "i1", "click", 1300),  # 差 300 → 丢弃
        ("u3", "i1", "click", 1301),  # 差 301 → 保留
    ])
    original = df.copy()

    kept, dropped = dedup_window(df, window_sec=300)

    assert kept["user_id"].tolist() == ["u1", "u2", "u3", "u3"]
    assert kept["timestamp"].tolist() == [1000, 1000, 1050, 1301] or kept[
        "timestamp"
    ].tolist() == [1000, 1000, 1000, 1301]
    assert dropped == 2
    assert isinstance(dropped, int)
    # 不修改入参
    pd.testing.assert_frame_equal(df, original)
    # index 重置为 0..n-1，列顺序保持
    assert kept.index.tolist() == list(range(len(kept)))
    assert list(kept.columns) == ["user_id", "item_id", "behavior_type", "timestamp"]


def test_chain_based_on_last_kept():
    """链式：0、250、520 秒三行，250 被丢弃后以 0 为基准，520-0>300 保留。"""
    df = _make_df([
        ("u1", "i1", "click", 0),    # 保留，成为基准
        ("u1", "i1", "click", 250),  # 250-0=250 ≤ 300 → 丢弃（不更新基准）
        ("u1", "i1", "click", 520),  # 520-0=520 > 300 → 保留，成为新基准
    ])

    kept, dropped = dedup_window(df, window_sec=300)

    assert kept["timestamp"].tolist() == [0, 520]
    assert dropped == 1


def test_different_combinations_are_independent():
    """不同 (user, item, behavior) 组合互不影响。"""
    df = _make_df([
        ("u1", "i1", "click", 0),    # 保留
        ("u1", "i1", "click", 50),   # 同组合，50-0 ≤ 300 → 丢弃
        ("u1", "i2", "click", 60),   # 不同 item → 保留
        ("u2", "i1", "click", 70),   # 不同 user → 保留
        ("u1", "i1", "view", 80),    # 不同 behavior → 保留
        ("u1", "i2", "click", 100),  # 同 u1/i2/click，100-60=40 ≤ 300 → 丢弃
        ("u2", "i1", "click", 370),  # 同 u2/i1/click，370-70=300 ≤ 300 → 丢弃
        ("u1", "i1", "view", 500),   # 同 u1/i1/view，500-80=420 > 300 → 保留
        ("u1", "i2", "click", 500),  # 同 u1/i2/click，500-60=440 > 300 → 保留
    ])

    kept, dropped = dedup_window(df, window_sec=300)

    assert kept["timestamp"].tolist() == [0, 60, 70, 80, 500, 500]
    assert kept["user_id"].tolist() == ["u1", "u1", "u2", "u1", "u1", "u1"]
    assert kept["item_id"].tolist() == ["i1", "i2", "i1", "i1", "i1", "i2"]
    assert kept["behavior_type"].tolist() == [
        "click", "click", "click", "view", "view", "click"
    ]
    assert dropped == 3
