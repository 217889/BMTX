"""隐藏测试：同一套用例分别跑在两个模型提交的 dedup_window 上。

用法（PowerShell）：
    $env:SOLUTION = "solutions\\solution_xxx.py"
    .\.venv\Scripts\python.exe -m pytest experiments\ai_model_compare\test_task.py -q
"""

import importlib.util
import os

import pandas as pd
import pytest

SOLUTION = os.environ.get("SOLUTION")
if not SOLUTION:
    pytest.skip("SOLUTION 环境变量未设置", allow_module_level=True)

_spec = importlib.util.spec_from_file_location("solution", SOLUTION)
_module = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_module)
dedup_window = getattr(_module, "dedup_window")

COLS = ["user_id", "item_id", "behavior_type", "timestamp"]


def _df(rows):
    return pd.DataFrame(rows, columns=COLS)


def test_basic_return_shape():
    df = _df([(1, 1, "pv", 0), (1, 2, "pv", 10), (1, 1, "pv", 200)])
    kept, dropped = dedup_window(df)
    assert isinstance(kept, pd.DataFrame)
    assert isinstance(dropped, int)
    assert list(kept.columns) == COLS
    assert kept.index.tolist() == list(range(len(kept)))
    assert list(kept["timestamp"]) == [0, 10]
    assert dropped == 1


def test_boundary_299_300_301():
    df = _df([(1, 1, "pv", 0), (1, 1, "pv", 299), (1, 1, "pv", 300), (1, 1, "pv", 301)])
    kept, dropped = dedup_window(df)
    assert list(kept["timestamp"]) == [0, 301]
    assert dropped == 2


def test_chain_compares_with_last_kept():
    df = _df([(1, 1, "pv", 0), (1, 1, "pv", 250), (1, 1, "pv", 520),
              (1, 1, "pv", 800), (1, 1, "pv", 1100), (1, 1, "pv", 1150)])
    kept, dropped = dedup_window(df)
    assert list(kept["timestamp"]) == [0, 520, 1100]
    assert dropped == 3


def test_keys_independent():
    df = _df([
        (1, 1, "pv", 1000),
        (1, 1, "cart", 1001),
        (1, 1, "fav", 1002),
        (1, 2, "pv", 1050),
        (2, 1, "pv", 1060),
        (1, 1, "pv", 1200),
        (1, 1, "cart", 1250),
        (1, 2, "pv", 1400),
        (2, 1, "pv", 1500),
    ])
    kept, dropped = dedup_window(df)
    assert list(kept["timestamp"]) == [1000, 1001, 1002, 1050, 1060, 1400, 1500]
    assert dropped == 2


def test_window_zero():
    df = _df([(1, 1, "pv", 100), (1, 1, "pv", 100), (1, 1, "pv", 101)])
    kept, dropped = dedup_window(df, window_sec=0)
    assert list(kept["timestamp"]) == [100, 101]
    assert dropped == 1


def test_custom_window():
    df = _df([(1, 1, "pv", 0), (1, 1, "pv", 500), (1, 1, "pv", 600), (1, 1, "pv", 1500)])
    kept, dropped = dedup_window(df, window_sec=600)
    assert list(kept["timestamp"]) == [0, 1500]
    assert dropped == 2


def test_no_mutation_and_column_order():
    df = _df([(5, 9, "buy", 10), (5, 9, "buy", 10), (5, 9, "buy", 400)])
    df = df[["timestamp", "behavior_type", "item_id", "user_id"]]
    before = df.copy(deep=True)
    kept, dropped = dedup_window(df)
    assert df.equals(before)            # 入参未被修改
    assert list(kept.columns) == ["timestamp", "behavior_type", "item_id", "user_id"]
    assert list(kept["timestamp"]) == [10, 400]
    assert dropped == 1


def test_empty_and_single():
    empty = _df([])
    kept, dropped = dedup_window(empty)
    assert len(kept) == 0 and dropped == 0

    one = _df([(1, 1, "pv", 5)])
    kept, dropped = dedup_window(one)
    assert list(kept["timestamp"]) == [5] and dropped == 0
