"""模型 A：teleagent/kimi-k3.1-pro-a 的作答（原样保存）。"""

import pandas as pd
import pytest


def dedup_window(df, window_sec=300):
    cols = list(df.columns)
    keep = []
    last = {}
    for idx, row in df.iterrows():
        key = (row["user_id"], row["item_id"], row["behavior_type"])
        t = int(row["timestamp"])
        prev = last.get(key)
        if prev is not None and t - prev <= window_sec:
            continue
        keep.append(idx)
        last[key] = t
    out = df.loc[keep].reset_index(drop=True)
    out = out[cols]
    return out, len(df) - len(keep)


def test_boundary_299_300_301():
    df = pd.DataFrame(
        {
            "user_id": [1, 1, 1, 1],
            "item_id": [1, 1, 1, 1],
            "behavior_type": ["pv"] * 4,
            "timestamp": [1000, 1299, 1300, 1301],
        }
    )
    kept, dropped = dedup_window(df)
    assert list(kept["timestamp"]) == [1000, 1301]
    assert dropped == 2


def test_chain_compares_with_last_kept():
    df = pd.DataFrame(
        {
            "user_id": [1, 1, 1],
            "item_id": [1, 1, 1],
            "behavior_type": ["pv"] * 3,
            "timestamp": [0, 250, 520],
        }
    )
    kept, dropped = dedup_window(df)
    assert list(kept["timestamp"]) == [0, 520]
    assert dropped == 1


def test_different_keys_are_independent():
    df = pd.DataFrame(
        {
            "user_id": [1, 1, 1, 1, 1, 1, 1],
            "item_id": [1, 1, 1, 2, 1, 1, 2],
            "behavior_type": ["pv", "cart", "fav", "pv", "pv", "cart", "pv"],
            "timestamp": [1000, 1001, 1002, 1050, 1200, 1250, 1400],
        }
    )
    kept, dropped = dedup_window(df)
    assert list(kept["timestamp"]) == [1000, 1001, 1002, 1050, 1400]
    assert dropped == 2
