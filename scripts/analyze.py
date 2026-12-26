"""Phase 3 用户行为分析（指标计算）。

输入：data/processed/user_behavior_clean.csv（由 scripts/clean_data.py 生成）
输出（reports/analysis/）：
  overview.json              总览指标
  behavior_distribution.csv  各行为的事件数/用户数/占比
  daily_active.csv           date, events, dau, new_users, wau
  retention.csv              cohort_date, cohort_size, d1_*/d7_*（含成熟标记）
  funnel.csv                 funnel, step, step_name, users, step_rate, total_rate
  hourly_distribution.csv    hour, events, users, pv, fav, cart, buy
  daily_behavior_trend.csv   date, pv, fav, cart, buy, total
  top_categories.csv         category_id, events, users, pv_users, buy_users, buy_events, buy_user_rate
  summary.md                 文字摘要 + 表格

口径说明：
- DAU = 当日有效事件去重用户数；新增用户 = 首次活跃日期恰为当日的用户数；
  WAU = 以当日结尾的 7 个自然日内去重用户数（数据未覆盖的日期自然跳过）。
- 漏斗为「用户级累计漏斗」：第 k 步 = 同时完成第 1..k 步行为的去重用户数；
  另给出口径二：首次行为时间满足 pv≤cart≤buy（或 pv≤fav≤buy）的时序漏斗。
- 留存为「首活日 cohort」：cohort_size 为首活日恰为 c 的用户数，d1/d7 为 c+1/c+7 日
  仍活跃人数；若 c+1 或 c+7 超出数据范围则标记 immature（输出留空）。
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
CLEAN_PATH = ROOT / "data" / "processed" / "user_behavior_clean.csv"
OUT_DIR = ROOT / "reports" / "analysis"
BEHAVIORS = ["pv", "fav", "cart", "buy"]
FUNNELS = {
    "pv_cart_buy": ("pv", "cart", "buy"),
    "pv_fav_buy": ("pv", "fav", "buy"),
}
STEP_NAMES = {"pv": "浏览", "cart": "加购", "buy": "购买", "fav": "收藏"}


def load_clean(path: Path = CLEAN_PATH) -> pd.DataFrame:
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(
            f"清洗后数据不存在：{path}；请先运行 scripts/clean_data.py 生成 data/processed/user_behavior_clean.csv"
        )
    return pd.read_csv(
        path,
        dtype={
            "user_id": "int32", "item_id": "int32", "category_id": "int32",
            "behavior_type": "category", "timestamp": "int64",
            "datetime": "string", "date": "string", "hour": "int8",
        },
    )


def behavior_distribution(df: pd.DataFrame) -> pd.DataFrame:
    n = len(df)
    n_users = df["user_id"].nunique()
    ev = df["behavior_type"].value_counts().to_dict()
    us = df.groupby("behavior_type", observed=True)["user_id"].nunique().to_dict()
    rows = []
    for b in BEHAVIORS:
        e, u = int(ev.get(b, 0)), int(us.get(b, 0))
        rows.append({
            "behavior": b,
            "events": e,
            "event_pct": round(e / n, 6) if n else 0.0,
            "users": u,
            "user_pct": round(u / n_users, 6) if n_users else 0.0,
        })
    return pd.DataFrame(rows)


def daily_active(df: pd.DataFrame) -> pd.DataFrame:
    dates = sorted(df["date"].unique())
    day_sets = {d: set(g["user_id"].to_numpy()) for d, g in df.groupby("date")}
    day_events = df.groupby("date").size().to_dict()
    first = df.groupby("user_id")["date"].min()
    new_users = first.value_counts().to_dict()
    rows = []
    for d in dates:
        dt = pd.Timestamp(d)
        wau_users: set = set()
        for k in range(7):
            w = (dt - pd.Timedelta(days=k)).strftime("%Y-%m-%d")
            s = day_sets.get(w)
            if s:
                wau_users.update(s)
        rows.append({
            "date": d,
            "events": int(day_events.get(d, 0)),
            "dau": len(day_sets[d]),
            "new_users": int(new_users.get(d, 0)),
            "wau": len(wau_users),
        })
    return pd.DataFrame(rows)


def retention(df: pd.DataFrame) -> pd.DataFrame:
    dates = sorted(df["date"].unique())
    max_date = pd.Timestamp(dates[-1])
    day_sets = {d: set(g["user_id"].to_numpy()) for d, g in df.groupby("date")}
    first = df.groupby("user_id")["date"].min()
    rows = []
    for c in dates:
        cohort = set(first[first == c].index.to_numpy())
        n = len(cohort)
        c_ts = pd.Timestamp(c)
        d1 = (c_ts + pd.Timedelta(days=1)).strftime("%Y-%m-%d")
        d7 = (c_ts + pd.Timedelta(days=7)).strftime("%Y-%m-%d")
        d1_mature = pd.Timestamp(d1) <= max_date
        d7_mature = pd.Timestamp(d7) <= max_date
        d1_users = len(cohort & day_sets.get(d1, set())) if d1_mature else None
        d7_users = len(cohort & day_sets.get(d7, set())) if d7_mature else None
        rows.append({
            "cohort_date": c,
            "cohort_size": n,
            "d1_users": d1_users,
            "d1_rate": round(d1_users / n, 6) if (d1_mature and n) else None,
            "d1_mature": bool(d1_mature),
            "d7_users": d7_users,
            "d7_rate": round(d7_users / n, 6) if (d7_mature and n) else None,
            "d7_mature": bool(d7_mature),
        })
    return pd.DataFrame(rows)


def user_behavior_has(df: pd.DataFrame) -> pd.DataFrame:
    """用户 × 行为 的布尔矩阵。"""
    beh = df.groupby(["user_id", "behavior_type"], observed=True).size().unstack(fill_value=0)
    for b in BEHAVIORS:
        if b not in beh.columns:
            beh[b] = 0
    return beh[BEHAVIORS] > 0


def funnel(df: pd.DataFrame) -> pd.DataFrame:
    """用户级累计漏斗。"""
    has = user_behavior_has(df)
    rows = []
    for fname, steps in FUNNELS.items():
        cur = pd.Series(True, index=has.index)
        first_n = prev_n = None
        for i, b in enumerate(steps, start=1):
            cur = cur & has[b]
            n = int(cur.sum())
            if i == 1:
                first_n = n
                step_rate = 1.0
                total_rate = 1.0 if n else 0.0
            else:
                step_rate = round(n / prev_n, 6) if prev_n else 0.0
                total_rate = round(n / first_n, 6) if first_n else 0.0
            rows.append({
                "funnel": fname,
                "step": i,
                "step_name": b,
                "users": n,
                "step_rate": step_rate,
                "total_rate": total_rate,
            })
            prev_n = n
    return pd.DataFrame(rows)


def funnel_ordered(df: pd.DataFrame) -> dict:
    """时序漏斗：首次行为时间满足 pv <= cart <= buy（或 pv <= fav <= buy）。"""
    first_t = df.groupby(["user_id", "behavior_type"], observed=True)["timestamp"].min().unstack()
    for b in BEHAVIORS:
        if b not in first_t.columns:
            first_t[b] = np.nan
    out = {}
    for fname, steps in FUNNELS.items():
        sub = first_t[list(steps)]
        have_all = sub.notna().all(axis=1)
        ordered = (
            have_all
            & (sub[steps[0]] <= sub[steps[1]])
            & (sub[steps[1]] <= sub[steps[2]])
        )
        out[fname] = {
            "users_with_all_steps": int(have_all.sum()),
            "ordered_users": int(ordered.sum()),
        }
    return out


def hourly_distribution(df: pd.DataFrame) -> pd.DataFrame:
    counts = (
        df.groupby(["hour", "behavior_type"], observed=True)
        .size().unstack(fill_value=0).reindex(range(24), fill_value=0)
    )
    for b in BEHAVIORS:
        if b not in counts.columns:
            counts[b] = 0
    users = df.groupby("hour")["user_id"].nunique().reindex(range(24), fill_value=0)
    out = pd.DataFrame({"hour": list(range(24))})
    out["events"] = counts[BEHAVIORS].sum(axis=1).to_numpy()
    out["users"] = users.to_numpy()
    for b in BEHAVIORS:
        out[b] = counts[b].to_numpy()
    return out


def daily_behavior_trend(df: pd.DataFrame) -> pd.DataFrame:
    counts = (
        df.groupby(["date", "behavior_type"], observed=True)
        .size().unstack(fill_value=0)
    )
    for b in BEHAVIORS:
        if b not in counts.columns:
            counts[b] = 0
    out = counts[BEHAVIORS].reset_index()
    out["total"] = out[BEHAVIORS].sum(axis=1)
    return out


def top_categories(df: pd.DataFrame, top_n: int = 10) -> pd.DataFrame:
    g = df.groupby("category_id")
    out = pd.DataFrame({"events": g.size(), "users": g["user_id"].nunique()})
    pv = df[df["behavior_type"] == "pv"]
    buy = df[df["behavior_type"] == "buy"]
    out["pv_users"] = pv.groupby("category_id")["user_id"].nunique()
    out["buy_users"] = buy.groupby("category_id")["user_id"].nunique()
    out["buy_events"] = buy.groupby("category_id").size()
    out = out.fillna(0)
    out["buy_user_rate"] = np.where(out["pv_users"] > 0, out["buy_users"] / out["pv_users"], 0.0)
    out = out.sort_values(["buy_events", "buy_users", "events"], ascending=False).head(top_n)
    out = out.reset_index()[
        ["category_id", "events", "users", "pv_users", "buy_users", "buy_events", "buy_user_rate"]
    ]
    out["buy_user_rate"] = out["buy_user_rate"].round(6)
    return out


def build_overview(df: pd.DataFrame, tables: dict, ordered: dict, elapsed: float) -> dict:
    dates = sorted(df["date"].unique())
    users = df["user_id"].nunique()
    f = tables["funnel"].set_index(["funnel", "step"])
    cust = f.loc[("pv_cart_buy", 1), "users"]
    cart = f.loc[("pv_cart_buy", 2), "users"]
    buy = f.loc[("pv_cart_buy", 3), "users"]
    fav_step2 = f.loc[("pv_fav_buy", 2), "users"]
    fav_buy = f.loc[("pv_fav_buy", 3), "users"]
    beh_users = tables["behavior_distribution"].set_index("behavior")["users"].to_dict()
    hourly = tables["hourly_distribution"]
    peak_hour = int(hourly.loc[hourly["events"].idxmax(), "hour"])
    return {
        "events": int(len(df)),
        "users": int(users),
        "items": int(df["item_id"].nunique()),
        "categories": int(df["category_id"].nunique()),
        "date_min": dates[0],
        "date_max": dates[-1],
        "days": len(dates),
        "behavior_users": {b: int(beh_users.get(b, 0)) for b in BEHAVIORS},
        "funnel_pv_cart_buy": {
            "pv_users": int(cust),
            "pv_cart_users": int(cart),
            "pv_cart_buy_users": int(buy),
            "pv_to_cart_rate": round(cart / cust, 6) if cust else 0.0,
            "cart_to_buy_rate": round(buy / cart, 6) if cart else 0.0,
            "pv_to_buy_rate": round(buy / cust, 6) if cust else 0.0,
            "ordered_ratio": (
                round(ordered["pv_cart_buy"]["ordered_users"] / ordered["pv_cart_buy"]["users_with_all_steps"], 6)
                if ordered["pv_cart_buy"]["users_with_all_steps"] else 0.0
            ),
        },
        "funnel_pv_fav_buy": {
            "pv_users": int(cust),
            "pv_fav_users": int(fav_step2),
            "pv_fav_buy_users": int(fav_buy),
            "pv_to_fav_rate": round(fav_step2 / cust, 6) if cust else 0.0,
            "fav_to_buy_rate": round(fav_buy / fav_step2, 6) if fav_step2 else 0.0,
            "pv_to_buy_rate": round(fav_buy / cust, 6) if cust else 0.0,
        },
        "ordered_funnel": ordered,
        "peak_hour": peak_hour,
        "peak_hour_events": int(hourly.loc[hourly["hour"] == peak_hour, "events"].iloc[0]),
        "elapsed_sec": round(elapsed, 3),
    }


def _fmt(v) -> str:
    if v is None:
        return ""
    try:
        if pd.isna(v):
            return ""
    except (TypeError, ValueError):
        pass
    if isinstance(v, (bool, np.bool_)):
        return "是" if bool(v) else "否"
    if isinstance(v, (float, np.floating)):
        if float(v).is_integer():
            return str(int(v))
        return f"{v:.4f}"
    return str(v)


def _md_table(df: pd.DataFrame, cols: list[str] | None = None) -> str:
    cols = cols or list(df.columns)
    lines = ["| " + " | ".join(cols) + " |", "|" + "|".join(["---"] * len(cols)) + "|"]
    for _, row in df.iterrows():
        lines.append("| " + " | ".join(_fmt(row[c]) for c in cols) + " |")
    return "\n".join(lines)


def render_summary(r: dict, tables: dict) -> str:
    lines = [
        "# 用户行为分析摘要（Phase 3）",
        "",
        f"- 分析数据：清洗后有效记录 {r['events']:,} 条，用户 {r['users']:,} 个，"
        f"商品 {r['items']:,} 个，类目 {r['categories']:,} 个，日期 {r['date_min']} ～ {r['date_max']}（{r['days']} 天）",
        "",
        "## 一、行为分布",
        "",
        _md_table(tables["behavior_distribution"]),
        "",
        "## 二、日活 / 新增 / WAU",
        "",
        _md_table(tables["daily_active"]),
        "",
        "## 三、首活日留存（次日 / 7 日）",
        "",
        _md_table(tables["retention"]),
        "",
        "说明：`d1_mature`/`d7_mature` 为「否」表示对应的 c+1 或 c+7 日超出数据范围，留存留空。",
        "",
        "## 四、核心漏斗（用户级累计口径）",
        "",
        _md_table(tables["funnel"]),
        "",
        f"时序漏斗（首次行为时间满足 pv≤cart≤buy 或 pv≤fav≤buy）："
        f"pv→cart→buy 达标 {r['ordered_funnel']['pv_cart_buy']['ordered_users']:,} 人"
        f"（三步齐全 {r['ordered_funnel']['pv_cart_buy']['users_with_all_steps']:,} 人）；"
        f"pv→fav→buy 达标 {r['ordered_funnel']['pv_fav_buy']['ordered_users']:,} 人"
        f"（三步齐全 {r['ordered_funnel']['pv_fav_buy']['users_with_all_steps']:,} 人）。",
        "",
        "## 五、时段分布（24 小时）",
        "",
        f"- 高峰时段：**{r['peak_hour']:02d}:00**，事件数 {r['peak_hour_events']:,}",
        "",
        _md_table(tables["hourly_distribution"]),
        "",
        "## 六、Top 10 类目（按购买事件数排序）",
        "",
        _md_table(tables["top_categories"]),
        "",
        "## 七、口径说明",
        "",
        "- 漏斗使用「用户级累计漏斗」（同时完成前 k 步行为的去重用户数），因原始数据无 session_id，"
        "另用「首次行为时间顺序」做时序校验。",
        "- DAU/WAU/留存均基于清洗后（时间窗口 + 5 分钟窗口去重）数据。",
        f"- 运行耗时 {r['elapsed_sec']:.2f} 秒。",
    ]
    return "\n".join(lines) + "\n"


def run_analysis(clean_path: Path = CLEAN_PATH, out_dir: Path = OUT_DIR, write: bool = True) -> dict:
    t0 = time.perf_counter()
    df = load_clean(clean_path)
    tables = {
        "behavior_distribution": behavior_distribution(df),
        "daily_active": daily_active(df),
        "retention": retention(df),
        "funnel": funnel(df),
        "hourly_distribution": hourly_distribution(df),
        "daily_behavior_trend": daily_behavior_trend(df),
        "top_categories": top_categories(df),
    }
    ordered = funnel_ordered(df)
    elapsed = time.perf_counter() - t0
    overview = build_overview(df, tables, ordered, elapsed)

    if write:
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        for name, tbl in tables.items():
            tbl.to_csv(out_dir / f"{name}.csv", index=False)
        (out_dir / "overview.json").write_text(
            json.dumps(overview, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        (out_dir / "summary.md").write_text(render_summary(overview, tables), encoding="utf-8")

    return {"overview": overview, "tables": tables}


def main() -> None:
    r = run_analysis()
    print(json.dumps(r["overview"], ensure_ascii=False))


if __name__ == "__main__":
    main()
