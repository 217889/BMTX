"""Phase 2 数据清洗与质量校验。

规则（按执行顺序，每步计数写入 reports/quality_report.json）：
1. 结构/类型校验：6 列齐全；user_id/item_id/category_id/timestamp 为正整数；
   behavior_type ∈ {pv, fav, cart, buy}；缺失或非法的行记为 invalid 并剔除。
2. 时间窗口过滤：timestamp 换算为 Asia/Shanghai 时间，保留 [start, end) 内的记录，
   其余按「早于窗口/晚于窗口」分别计数后剔除。
3. 完全重复行去重：原始 5 个字段（user_id, item_id, category_id, behavior_type, timestamp）
   完全相同只保留第一条。
4. 5 分钟窗口去重：键 = (user_id, item_id, behavior_type)，按时间升序稳定排序（同刻按
   原始文件行序）。以「上一条保留事件」为锚，若与锚的时间差 ≤ window_sec（默认 300 秒）
   视为重复上报丢弃，否则保留并更新锚。该去重可跨日边界。
5. 恒等式：raw = valid + invalid + out_of_window + exact_dup + window_dup。

输出：
- data/processed/user_behavior_clean.csv（不入库）
- reports/quality_report.json
- reports/data_quality_report.md
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RAW_PATH = ROOT / "data" / "UserBehavior.csv"
CLEAN_PATH = ROOT / "data" / "processed" / "user_behavior_clean.csv"
REPORT_DIR = ROOT / "reports"
REPORT_JSON = REPORT_DIR / "quality_report.json"
REPORT_MD = REPORT_DIR / "data_quality_report.md"

COLUMNS = ["user_id", "item_id", "category_id", "behavior_type", "timestamp"]
RAW_COLUMNS = COLUMNS + ["datetime"]
BEHAVIORS = {"pv", "fav", "cart", "buy"}
TZ = "Asia/Shanghai"
DEFAULT_START = "2017-11-25 00:00:00"
DEFAULT_END = "2017-12-04 00:00:00"
DEFAULT_WINDOW_SEC = 300
WINDOW_COLS = ["user_id", "item_id", "behavior_type"]


def _rel(p: Path) -> str:
    """尽量输出相对项目根目录的路径，便于报告可移植。"""
    try:
        return str(Path(p).resolve().relative_to(ROOT))
    except Exception:  # noqa: BLE001
        return str(p)


def read_raw(path: Path) -> pd.DataFrame:
    """读取原始 CSV（无表头），做基础类型转换；读取不改变行数。"""
    df = pd.read_csv(path, header=None, names=RAW_COLUMNS, dtype={"datetime": "string"})
    for col in ["user_id", "item_id", "category_id", "timestamp"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


def add_event_time(df: pd.DataFrame) -> pd.DataFrame:
    """由 timestamp 派生完整秒级事件时间（Asia/Shanghai，去掉时区表示）。"""
    ts = pd.to_datetime(df["timestamp"], unit="s", utc=True, errors="coerce")
    return ts.dt.tz_convert(TZ).dt.tz_localize(None)


def validate(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """步骤 1：结构/类型/枚举校验。返回合法子集与计数。"""
    counts = {
        "missing_values": {c: int(df[c].isna().sum()) for c in COLUMNS},
        "bad_width_rows": int(df["behavior_type"].isna().sum()),
        "invalid_user_id": int(((df["user_id"] <= 0) | df["user_id"].isna()).sum()),
        "invalid_item_id": int(((df["item_id"] <= 0) | df["item_id"].isna()).sum()),
        "invalid_category_id": int(((df["category_id"] <= 0) | df["category_id"].isna()).sum()),
        "invalid_timestamp": int(((df["timestamp"] <= 0) | df["timestamp"].isna()).sum()),
        "invalid_behavior_type": int((~df["behavior_type"].isin(BEHAVIORS)).sum()),
    }
    bad = (
        df[COLUMNS].isna().any(axis=1)
        | (df["user_id"] <= 0)
        | (df["item_id"] <= 0)
        | (df["category_id"] <= 0)
        | (df["timestamp"] <= 0)
        | (~df["behavior_type"].isin(BEHAVIORS))
    )
    return df.loc[~bad].copy(), counts


def filter_window(df: pd.DataFrame, start: str, end: str) -> tuple[pd.DataFrame, dict]:
    """步骤 2：时间窗口过滤。"""
    ev = add_event_time(df)
    start_ts = pd.Timestamp(start)
    end_ts = pd.Timestamp(end)
    before = ev < start_ts
    after = ev >= end_ts
    in_window = ~(before | after)
    counts = {
        "window_start": start,
        "window_end": end,
        "out_of_window_before": int(before.sum()),
        "out_of_window_after": int(after.sum()),
        "out_of_window_total": int((~in_window).sum()),
    }
    out = df.loc[in_window].copy()
    out["_dt"] = ev.loc[in_window].values
    return out, counts


def dedup_exact(df: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    """步骤 3：完全重复行去重（保留首条）。"""
    dup = df.duplicated(subset=COLUMNS, keep="first")
    return df.loc[~dup].copy(), int(dup.sum())


def dedup_window(df: pd.DataFrame, window_sec: int = DEFAULT_WINDOW_SEC,
                 key_cols: list[str] | None = None) -> tuple[pd.DataFrame, int]:
    """步骤 4：同键滑动窗口去重（与上一条保留事件比较）。

    需要 df 带 `_dt`（时间戳类型）。返回去重后的 DataFrame（保持原始文件顺序）
    与被丢弃行数。
    """
    key_cols = key_cols or WINDOW_COLS
    d = df.copy()
    if "_dt" not in d.columns:
        d["_dt"] = add_event_time(d).values
    d["_row_id"] = np.arange(len(d))
    d = d.sort_values(key_cols + ["_dt", "_row_id"], kind="stable").reset_index(drop=True)

    ts = d["_dt"].to_numpy(dtype="datetime64[ns]").astype("int64") // 10**9
    new_group = np.empty(len(d), dtype=bool)
    new_group[0] = True
    if len(d) > 1:
        diff_key = d[key_cols].ne(d[key_cols].shift()).any(axis=1).to_numpy()
        new_group[1:] = diff_key[1:]

    n = len(d)
    keep = np.empty(n, dtype=bool)
    kept = 0
    anchor = 0
    for i in range(n):
        if new_group[i]:
            keep[i] = True
            anchor = ts[i]
            kept += 1
        elif ts[i] - anchor <= window_sec:
            keep[i] = False
        else:
            keep[i] = True
            anchor = ts[i]
            kept += 1

    out = d.loc[keep].sort_values("_row_id").reset_index(drop=True)
    dropped = n - kept
    out = out.drop(columns=["_row_id"])
    return out, int(dropped)


def build_clean(df: pd.DataFrame) -> pd.DataFrame:
    """输出列：原始 5 字段 + 完整 datetime + date + hour。"""
    out = df[COLUMNS].copy()
    out["datetime"] = df["_dt"].dt.strftime("%Y-%m-%d %H:%M:%S")
    out["date"] = df["_dt"].dt.strftime("%Y-%m-%d")
    out["hour"] = df["_dt"].dt.hour.astype("int8")
    out["behavior_type"] = out["behavior_type"].astype("category")
    for col in ["user_id", "item_id", "category_id"]:
        out[col] = out[col].astype("int64")
    out["timestamp"] = out["timestamp"].astype("int64")
    return out


def run_cleaning(raw_path: Path = RAW_PATH, clean_path: Path = CLEAN_PATH,
                 report_json: Path = REPORT_JSON, report_md: Path = REPORT_MD,
                 start: str = DEFAULT_START, end: str = DEFAULT_END,
                 window_sec: int = DEFAULT_WINDOW_SEC, write: bool = True) -> dict:
    t0 = time.perf_counter()
    df_raw = read_raw(raw_path)
    raw_rows = len(df_raw)
    t_read = time.perf_counter()

    valid_df, invalid_counts = validate(df_raw)
    invalid_rows = raw_rows - len(valid_df)
    t_valid = time.perf_counter()

    win_df, window_counts = filter_window(valid_df, start, end)
    t_window = time.perf_counter()

    exact_df, exact_dup = dedup_exact(win_df)
    t_exact = time.perf_counter()

    dedup_df, window_dup = dedup_window(exact_df, window_sec)
    t_dedup = time.perf_counter()

    # 敏感性预览：同一批数据在 600 秒窗口下的去重结果（为现场改条件复测做准备）
    _, window_dup_600 = dedup_window(exact_df, 600)

    clean = build_clean(dedup_df)
    t_build = time.perf_counter()

    valid_rows = len(clean)
    identity_ok = raw_rows == (
        valid_rows + invalid_rows + window_counts["out_of_window_total"]
        + exact_dup + window_dup
    )

    report = {
        "source_file": _rel(raw_path),
        "raw_rows": raw_rows,
        "raw_columns": RAW_COLUMNS,
        "checks": {
            **invalid_counts,
            **window_counts,
            "exact_duplicate_rows": exact_dup,
            "window_dedup_window_sec": window_sec,
            "window_dedup_key": WINDOW_COLS,
            "window_duplicate_rows": window_dup,
        },
        "removed": {
            "invalid_rows": invalid_rows,
            "out_of_window_rows": window_counts["out_of_window_total"],
            "exact_duplicate_rows": exact_dup,
            "window_duplicate_rows": window_dup,
        },
        "valid_rows": valid_rows,
        "identity_ok": bool(identity_ok),
        "identity_equation": "raw_rows = valid_rows + invalid_rows + out_of_window_rows + exact_duplicate_rows + window_duplicate_rows",
        "after_cleaning": {
            "rows": valid_rows,
            "users": int(clean["user_id"].nunique()),
            "items": int(clean["item_id"].nunique()),
            "categories": int(clean["category_id"].nunique()),
            "date_min": str(clean["date"].min()),
            "date_max": str(clean["date"].max()),
            "days": int(clean["date"].nunique()),
            "behavior_counts": clean["behavior_type"].value_counts().to_dict(),
        },
        "sensitivity": {
            "window_sec_600": {
                "window_duplicate_rows": window_dup_600,
                "valid_rows_if_600": int(
                    raw_rows - invalid_rows - window_counts["out_of_window_total"]
                    - exact_dup - window_dup_600
                ),
            }
        },
        "timings_sec": {
            "read": round(t_read - t0, 3),
            "validate": round(t_valid - t_read, 3),
            "window_filter": round(t_window - t_valid, 3),
            "dedup_exact": round(t_exact - t_window, 3),
            "dedup_window": round(t_dedup - t_exact, 3),
            "build": round(t_build - t_dedup, 3),
            "total": round(time.perf_counter() - t0, 3),
        },
        "versions": {
            "python": __import__("sys").version.split()[0],
            "pandas": pd.__version__,
            "numpy": np.__version__,
        },
    }

    if write:
        clean_path.parent.mkdir(parents=True, exist_ok=True)
        clean.to_csv(clean_path, index=False)
        report_dir = report_json.parent
        report_dir.mkdir(parents=True, exist_ok=True)
        report_json.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        report_md.write_text(render_markdown(report), encoding="utf-8")

    return report


def render_markdown(r: dict) -> str:
    c = r["checks"]
    a = r["after_cleaning"]
    s = r["sensitivity"]["window_sec_600"]
    beh = a["behavior_counts"]
    lines = [
        "# 数据清洗质量报告",
        "",
        f"- 数据源：`{Path(r['source_file']).name}`",
        f"- 原始行数：{r['raw_rows']:,}",
        f"- 有效行数：{r['valid_rows']:,}",
        f"- 行数恒等式成立：{'是' if r['identity_ok'] else '否'}",
        "",
        "## 一、清洗计数（按执行顺序）",
        "",
        "| 步骤 | 规则 | 剔除行数 |",
        "|---|---|---:|",
        f"| 1 结构/类型校验 | 缺失、非正 ID/时间戳、未知行为类型 | {r['removed']['invalid_rows']:,} |",
        f"| 2 时间窗口 | 仅保留 [{c['window_start']}, {c['window_end']})（Asia/Shanghai） | {c['out_of_window_total']:,} |",
        f"| 3 完全重复 | 5 个原始字段完全相同，保留首条 | {c['exact_duplicate_rows']:,} |",
        f"| 4 窗口去重 | 同 `user_id+item_id+behavior_type`，≤{c['window_dedup_window_sec']} 秒视为重复上报 | {c['window_duplicate_rows']:,} |",
        "",
        f"恒等式：{r['raw_rows']:,} = {r['valid_rows']:,} + {r['removed']['invalid_rows']:,} + "
        f"{r['removed']['out_of_window_rows']:,} + {r['removed']['exact_duplicate_rows']:,} + "
        f"{r['removed']['window_duplicate_rows']:,}",
        "",
        "### 窗口外记录明细",
        "",
        f"- 早于窗口：{c['out_of_window_before']:,} 行；晚于窗口：{c['out_of_window_after']:,} 行",
        "",
        "## 二、清洗后数据画像",
        "",
        "| 指标 | 数值 |",
        "|---|---|",
        f"| 行数 | {a['rows']:,} |",
        f"| 用户数 | {a['users']:,} |",
        f"| 商品数 | {a['items']:,} |",
        f"| 类目数 | {a['categories']:,} |",
        f"| 时间范围 | {a['date_min']} ～ {a['date_max']}（{a['days']} 天） |",
        f"| pv / fav / cart / buy | {beh.get('pv', 0):,} / {beh.get('fav', 0):,} / {beh.get('cart', 0):,} / {beh.get('buy', 0):,} |",
        "",
        "## 三、去重窗口敏感性（现场改条件预案）",
        "",
        f"- 窗口 300 秒：剔除 {c['window_duplicate_rows']:,} 行，有效 {r['valid_rows']:,} 行",
        f"- 窗口 600 秒：剔除 {s['window_duplicate_rows']:,} 行，有效 {s['valid_rows_if_600']:,} 行",
        "",
        "## 四、耗时与运行环境",
        "",
        f"- 总耗时 {r['timings_sec']['total']:.2f} 秒",
        f"- Python {r['versions']['python']} / pandas {r['versions']['pandas']} / numpy {r['versions']['numpy']}",
    ]
    return "\n".join(lines) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(description="Phase 2 数据清洗与质量校验")
    ap.add_argument("--window-sec", type=int, default=DEFAULT_WINDOW_SEC)
    ap.add_argument("--start", default=DEFAULT_START)
    ap.add_argument("--end", default=DEFAULT_END)
    ap.add_argument("--raw", type=Path, default=RAW_PATH)
    ap.add_argument("--clean", type=Path, default=CLEAN_PATH)
    args = ap.parse_args()
    r = run_cleaning(raw_path=args.raw, clean_path=args.clean, start=args.start,
                     end=args.end, window_sec=args.window_sec)
    print(json.dumps({
        "raw_rows": r["raw_rows"], "valid_rows": r["valid_rows"],
        "removed": r["removed"], "identity_ok": r["identity_ok"],
        "total_sec": r["timings_sec"]["total"],
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
