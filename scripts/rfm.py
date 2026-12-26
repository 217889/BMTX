"""Phase 4 用户 RFM 分群与建模（指标计算 + KMeans 聚类）。

输入：data/processed/user_behavior_clean.csv（由 scripts/clean_data.py 生成）
输出（reports/rfm/）：
  user_rfm.csv        user_id, last_active, R, F, M, has_buy, pv/fav/cart/buy, r_score, f_score, m_score, segment, cluster
  segment_summary.csv 8 类客户价值分群汇总
  cluster_summary.csv KMeans 聚类画像
  k_selection.csv     不同 k 的 inertia 与 silhouette
  overview.json       总览指标
  summary.md          文字摘要 + 表格

口径说明（数据无金额字段，M 用行为加权分作为消费价值代理）：
- RFM 分群对象 = 有购买行为（buy）的 7,000 名用户；未购买用户（3,202 人）不参与 RFM，单列为潜在/未转化用户；
- 分析截止日 = 清洗后数据最后一天（2017-12-03）；
- R（Recency）：距截止日最近一次购买（buy）的天数，当天购买 R=0；
- F（Frequency）：购买（buy）事件次数；
- M（Monetary 代理）：行为价值加权分 = pv×1 + fav×2 + cart×3 + buy×5；
- 打分：对 R/F/M 分别按用户分位数 rank(pct)→1~5 分（R 越近分越高）；
- 8 类分群：每维 ≥4 记为「高」、<4 记为「低」，按经典 RFM 四象限 × 价值高/低划分；
- 建模：R、log1p(F)、log1p(M) 标准化后 KMeans（k=2..6，轮廓系数选 k，random_state=42）。
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
CLEAN_PATH = ROOT / "data" / "processed" / "user_behavior_clean.csv"
OUT_DIR = ROOT / "reports" / "rfm"
BEHAVIORS = ["pv", "fav", "cart", "buy"]
WEIGHTS = {"pv": 1, "fav": 2, "cart": 3, "buy": 5}
SEGMENT_RULES = {
    ("高", "高", "高"): "重要价值客户",
    ("高", "低", "高"): "重要发展客户",
    ("低", "高", "高"): "重要保持客户",
    ("低", "低", "高"): "重要挽留客户",
    ("高", "高", "低"): "一般价值客户",
    ("高", "低", "低"): "一般发展客户",
    ("低", "高", "低"): "一般保持客户",
    ("低", "低", "低"): "一般挽留客户",
}
SEGMENT_ORDER = [
    "重要价值客户", "重要保持客户", "重要发展客户", "重要挽留客户",
    "一般价值客户", "一般保持客户", "一般发展客户", "一般挽留客户",
]
K_RANGE = range(2, 7)
RANDOM_STATE = 42
SILHOUETTE_SAMPLE_SIZE = 3000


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


def resolve_cutoff(df: pd.DataFrame, cutoff_date: str | None = None) -> pd.Timestamp:
    if cutoff_date is not None:
        return pd.Timestamp(cutoff_date).normalize()
    return pd.to_datetime(df["date"]).max().normalize()


def build_rfm(df: pd.DataFrame, cutoff_date: str | None = None) -> pd.DataFrame:
    """按用户聚合 R/F/M（以及各行为次数、是否购买）；R 基于最后一次购买，未购买用户 R 为 NaN。"""
    dates = pd.to_datetime(df["date"]).dt.normalize()
    cutoff = resolve_cutoff(df, cutoff_date)
    work = pd.DataFrame({
        "user_id": df["user_id"].to_numpy(),
        "date": dates.to_numpy(),
        "behavior_type": df["behavior_type"].astype(str).to_numpy(),
    })
    counts = work.groupby(["user_id", "behavior_type"]).size().unstack(fill_value=0)
    for b in BEHAVIORS:
        if b not in counts.columns:
            counts[b] = 0
    counts = counts[BEHAVIORS].astype("int64")

    last_active = work.groupby("user_id")["date"].max().reindex(counts.index)
    last_buy = work[work["behavior_type"] == "buy"].groupby("user_id")["date"].max().reindex(counts.index)
    out = pd.DataFrame({
        "user_id": counts.index.to_numpy(),
        "last_active": last_active.dt.strftime("%Y-%m-%d").to_numpy(),
        "last_buy": last_buy.dt.strftime("%Y-%m-%d").to_numpy(),
        "R": (cutoff - last_buy).dt.days.astype("float64").to_numpy(),
    })
    for b in BEHAVIORS:
        out[b] = counts[b].to_numpy()
    out["F"] = out["buy"].astype("int64")
    out["M"] = sum(out[b].astype("int64") * WEIGHTS[b] for b in BEHAVIORS).astype("int64")
    out["has_buy"] = out["F"] > 0
    return out


def _score_series(s: pd.Series, reverse: bool = False) -> pd.Series:
    pct = s.rank(pct=True, method="average")
    score = np.ceil(pct.to_numpy(dtype=float) * 5).clip(1, 5).astype("int64")
    out = pd.Series(score, index=s.index)
    if reverse:
        out = 6 - out
    return out.astype("int64")


def score_rfm(rfm: pd.DataFrame) -> pd.DataFrame:
    """R/F/M 按分位数映射 1~5 分；R 越近（值越小）分越高。"""
    out = rfm.copy()
    out["r_score"] = _score_series(out["R"], reverse=True)
    out["f_score"] = _score_series(out["F"])
    out["m_score"] = _score_series(out["M"])
    return out


def assign_segments(scores: pd.DataFrame) -> pd.Series:
    """按 r_score/f_score/m_score 划分 8 类客户价值分群。"""
    def _level(s: pd.Series) -> pd.Series:
        return pd.Series(np.where(s.to_numpy() >= 4, "高", "低"), index=s.index)

    keys = list(zip(_level(scores["r_score"]), _level(scores["f_score"]), _level(scores["m_score"])))
    return pd.Series([SEGMENT_RULES[k] for k in keys], index=scores.index, name="segment")


def segment_summary(rfm: pd.DataFrame) -> pd.DataFrame:
    g = rfm.groupby("segment", observed=True)
    out = pd.DataFrame({
        "users": g.size(),
        "share": g.size() / len(rfm),
        "avg_R": g["R"].mean(),
        "avg_F": g["F"].mean(),
        "avg_M": g["M"].mean(),
        "total_buy_events": g["F"].sum().astype("int64"),
    })
    out = out.reindex([s for s in SEGMENT_ORDER if s in out.index])
    out.index.name = "segment"
    for col, dec in {"share": 6, "avg_R": 2, "avg_F": 2, "avg_M": 2}.items():
        out[col] = out[col].round(dec)
    return out.reset_index()


def build_features(rfm: pd.DataFrame) -> np.ndarray:
    """聚类特征：R、log1p(F)、log1p(M)，StandardScaler 标准化。"""
    from sklearn.preprocessing import StandardScaler

    x = np.column_stack([
        rfm["R"].to_numpy(dtype=float),
        np.log1p(rfm["F"].to_numpy(dtype=float)),
        np.log1p(rfm["M"].to_numpy(dtype=float)),
    ])
    return StandardScaler().fit_transform(x)


def select_k(
    x: np.ndarray,
    ks: range = K_RANGE,
    sample_size: int = SILHOUETTE_SAMPLE_SIZE,
    random_state: int = RANDOM_STATE,
) -> pd.DataFrame:
    """k=2..6 的 KMeans inertia 与 silhouette（抽样计算轮廓系数）。"""
    from sklearn.cluster import KMeans
    from sklearn.metrics import silhouette_score

    rows = []
    n = len(x)
    for k in ks:
        km = KMeans(n_clusters=int(k), random_state=random_state, n_init=10).fit(x)
        labels = km.labels_
        if len(np.unique(labels)) < 2:
            sil = float("nan")
        else:
            sil = float(silhouette_score(
                x, labels, sample_size=min(int(sample_size), n), random_state=random_state
            ))
        rows.append({"k": int(k), "inertia": round(float(km.inertia_), 2), "silhouette": round(sil, 6)})
    return pd.DataFrame(rows)


def cluster_users(rfm: pd.DataFrame, k: int, random_state: int = RANDOM_STATE) -> pd.Series:
    from sklearn.cluster import KMeans

    x = build_features(rfm)
    km = KMeans(n_clusters=int(k), random_state=random_state, n_init=10).fit(x)
    return pd.Series(km.labels_, index=rfm.index, name="cluster").astype("int64")


def cluster_summary(rfm: pd.DataFrame) -> pd.DataFrame:
    g = rfm.groupby("cluster", observed=True)
    out = pd.DataFrame({
        "users": g.size(),
        "share": g.size() / len(rfm),
        "avg_R": g["R"].mean(),
        "avg_F": g["F"].mean(),
        "avg_M": g["M"].mean(),
        "total_buy_events": g["F"].sum().astype("int64"),
    })
    out = out.sort_values(["avg_R", "total_buy_events"], ascending=[True, False])
    out.index.name = "cluster"
    for col, dec in {"share": 6, "avg_R": 2, "avg_F": 2, "avg_M": 2}.items():
        out[col] = out[col].round(dec)
    return out.reset_index()


def build_overview(
    rfm: pd.DataFrame,
    seg: pd.DataFrame,
    cl: pd.DataFrame,
    ksel: pd.DataFrame,
    best_k: int,
    cutoff: str,
    non_buyers: int,
    window_min: str,
    window_max: str,
    elapsed: float,
) -> dict:
    best_row = ksel.loc[ksel["k"] == best_k].iloc[0]
    top_seg = seg.sort_values("users", ascending=False).iloc[0]
    return {
        "users": int(len(rfm) + non_buyers),
        "buyers": int(len(rfm)),
        "non_buyers": int(non_buyers),
        "date_min": window_min,
        "date_max": window_max,
        "cutoff": cutoff,
        "avg_R": round(float(rfm["R"].mean()), 2),
        "avg_F": round(float(rfm["F"].mean()), 2),
        "avg_M": round(float(rfm["M"].mean()), 2),
        "top_segment": str(top_seg["segment"]),
        "top_segment_users": int(top_seg["users"]),
        "segment_users": {str(r["segment"]): int(r["users"]) for _, r in seg.iterrows()},
        "cluster_k": int(best_k),
        "cluster_silhouette": float(best_row["silhouette"]),
        "k_selection": ksel.to_dict(orient="records"),
        "segments": seg.to_dict(orient="records"),
        "clusters": cl.to_dict(orient="records"),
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


def render_summary(r: dict, seg: pd.DataFrame, cl: pd.DataFrame, ksel: pd.DataFrame) -> str:
    lines = [
        "# 用户 RFM 分群与建模摘要（Phase 4）",
        "",
        f"- 用户总数：{r['users']:,}（RFM 分群对象=有购买行为 {r['buyers']:,} 人；"
        f"未购买 {r['non_buyers']:,} 人不参与 RFM，单列为潜在/未转化用户）",
        f"- 分析窗口：{r['date_min']} ～ {r['date_max']}，截止日（Recency 基准）{r['cutoff']}",
        f"- 均值：R={r['avg_R']} 天，F={r['avg_F']} 次，M={r['avg_M']}；"
        f"人数最多的分群：**{r['top_segment']}**（{r['top_segment_users']:,} 人）",
        "",
        "## 一、RFM 口径",
        "",
        "- R（Recency）：距截止日最近一次购买（buy）的天数，当天购买为 0；",
        "- F（Frequency）：购买（buy）事件次数；",
        "- M（Monetary 代理）：数据无金额字段，用行为价值加权分 = pv×1 + fav×2 + cart×3 + buy×5；",
        "- 打分：R/F/M 按用户分位数 rank(pct)→1~5 分，R 越近分越高；每维 ≥4 记为「高」，否则「低」；",
        "- 分群：按经典 RFM 四象限 × 价值高/低划分为 8 类客户价值分组。",
        "",
        "## 二、8 类客户价值分群",
        "",
        _md_table(seg),
        "",
        "## 三、KMeans 聚类（k 选择）",
        "",
        f"- 轮廓系数最优 k = **{r['cluster_k']}**（silhouette = {r['cluster_silhouette']}）",
        "",
        _md_table(ksel),
        "",
        "## 四、聚类画像（按平均 R 升序）",
        "",
        _md_table(cl),
        "",
        "## 五、说明",
        "",
        "- 建模特征：R、log1p(F)、log1p(M)，StandardScaler 标准化后 KMeans；",
        f"- 轮廓系数在 {SILHOUETTE_SAMPLE_SIZE:,} 个样本上计算"
        f"（全量购买用户 {r['buyers']:,} 人两两距离约 {r['buyers'] * (r['buyers'] - 1) / 2 / 1e4:,.0f} 万对）；",
        f"- 未购买用户（F=0，共 {r['non_buyers']:,} 人）不参与 RFM 打分与聚类，作为潜在/未转化用户池单列；",
        f"- 运行耗时 {r['elapsed_sec']:.2f} 秒。",
    ]
    return "\n".join(lines) + "\n"


def run_rfm(
    clean_path: Path = CLEAN_PATH,
    out_dir: Path = OUT_DIR,
    write: bool = True,
    cutoff_date: str | None = None,
    ks: range = K_RANGE,
    sample_size: int = SILHOUETTE_SAMPLE_SIZE,
    random_state: int = RANDOM_STATE,
) -> dict:
    t0 = time.perf_counter()
    df = load_clean(clean_path)
    cutoff = resolve_cutoff(df, cutoff_date)
    all_rfm = build_rfm(df, cutoff_date)
    buyers = all_rfm[all_rfm["has_buy"]].reset_index(drop=True)
    if buyers.empty:
        raise ValueError("清洗后数据中没有购买行为（buy），无法做 RFM 分群")
    buyers["R"] = buyers["R"].astype("int64")
    rfm = score_rfm(buyers)
    rfm["segment"] = assign_segments(rfm)

    x = build_features(rfm)
    ksel = select_k(x, ks=ks, sample_size=sample_size, random_state=random_state)
    valid = ksel.loc[ksel["silhouette"].notna()]
    best_k = int(valid.loc[valid["silhouette"].idxmax(), "k"]) if len(valid) else int(ksel["k"].iloc[0])
    rfm["cluster"] = cluster_users(rfm, best_k, random_state=random_state)

    seg = segment_summary(rfm)
    cl = cluster_summary(rfm)
    elapsed = time.perf_counter() - t0
    dates = pd.to_datetime(df["date"])
    overview = build_overview(
        rfm, seg, cl, ksel, best_k, str(cutoff.date()),
        int((~all_rfm["has_buy"]).sum()),
        str(dates.min().date()), str(dates.max().date()), elapsed,
    )

    if write:
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        rfm.to_csv(out_dir / "user_rfm.csv", index=False)
        seg.to_csv(out_dir / "segment_summary.csv", index=False)
        cl.to_csv(out_dir / "cluster_summary.csv", index=False)
        ksel.to_csv(out_dir / "k_selection.csv", index=False)
        (out_dir / "overview.json").write_text(
            json.dumps(overview, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        (out_dir / "summary.md").write_text(render_summary(overview, seg, cl, ksel), encoding="utf-8")

    return {
        "overview": overview, "rfm": rfm, "all_users": all_rfm,
        "segments": seg, "clusters": cl, "k_selection": ksel,
    }


def main() -> None:
    r = run_rfm()
    print(json.dumps(r["overview"], ensure_ascii=False))


if __name__ == "__main__":
    main()
