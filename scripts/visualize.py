r"""Phase 5 可视化：把 Phase 3/4 的指标 CSV 渲染成静态图表。

输入：reports/analysis/*.csv、reports/rfm/*.csv（均已入库，可复现）
输出：reports/figures/*.png（150 dpi）与 manifest.json

图表清单：
  01_behavior_distribution.png  行为分布（事件数与占比）
  02_daily_active.png           DAU 与新增用户趋势
  03_retention.png              首活 cohort 次日/7 日留存
  04_funnel.png                 pv→cart→buy 与 pv→fav→buy 用户级漏斗
  05_hourly_distribution.png    24 小时事件分布
  06_top_categories.png         购买事件 Top10 类目
  07_rfm_segments.png           8 类 RFM 分群人数与占比
  08_segment_profile.png        分群画像（平均 F × 平均 M，点大小=人数）
  09_kmeans_selection.png       KMeans k 选择（inertia + silhouette）
  10_cluster_profile.png        3 个聚类簇画像（平均 R/F/M）

用法：.\.venv\Scripts\python.exe scripts\visualize.py
"""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.figure import Figure

ROOT = Path(__file__).resolve().parent.parent
ANALYSIS_DIR = ROOT / "reports" / "analysis"
RFM_DIR = ROOT / "reports" / "rfm"
OUT_DIR = ROOT / "reports" / "figures"

BEHAVIORS = ["pv", "fav", "cart", "buy"]
BEHAVIOR_NAMES = {"pv": "浏览", "fav": "收藏", "cart": "加购", "buy": "购买"}
SEGMENT_ORDER = [
    "重要价值客户", "重要保持客户", "重要发展客户", "重要挽留客户",
    "一般价值客户", "一般保持客户", "一般发展客户", "一般挽留客户",
]
SEGMENT_SHORT = {
    "重要价值客户": "重价", "重要保持客户": "重保", "重要发展客户": "重发", "重要挽留客户": "重挽",
    "一般价值客户": "一价", "一般保持客户": "一保", "一般发展客户": "一发", "一般挽留客户": "一挽",
}
# 8 个分群在 F×M 平面上有成对相邻（重发/重挽、一发/一挽、一保/一价），
# 用固定偏移把标签错开，避免重叠（单位：point）。
SEGMENT_LABEL_OFFSETS = {
    "重要价值客户": (0, 13),
    "重要保持客户": (0, 13),
    "重要发展客户": (12, 2),
    "重要挽留客户": (-12, 2),
    "一般价值客户": (12, 0),
    "一般保持客户": (-10, 12),
    "一般发展客户": (12, -18),
    "一般挽留客户": (-12, -2),
}
COLORS = ["#2f6fb0", "#3f9c6b", "#d9822b", "#7a4e9e"]
CJK_FONTS = ["Microsoft YaHei", "SimHei", "Noto Sans CJK SC", "WenQuanYi Zen Hei", "PingFang SC", "DejaVu Sans"]


def pct(value: float) -> str:
    """0.133286 -> '13.3%'"""
    return f"{value * 100:.1f}%"


def setup_style() -> None:
    plt.rcParams["font.sans-serif"] = CJK_FONTS
    plt.rcParams["axes.unicode_minus"] = False
    plt.rcParams["figure.dpi"] = 110
    plt.rcParams["axes.spines.top"] = False
    plt.rcParams["axes.spines.right"] = False


def _save(fig: Figure, out_dir: Path, name: str) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / name
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return path


def fig_behavior_distribution(df: pd.DataFrame) -> Figure:
    fig, ax = plt.subplots(figsize=(7.2, 4.2))
    d = df.set_index("behavior").reindex(BEHAVIORS).reset_index()
    labels = [BEHAVIOR_NAMES[b] for b in d["behavior"]]
    bars = ax.bar(labels, d["events"], color=COLORS)
    ax.set_title("行为分布（清洗后有效事件）")
    ax.set_ylabel("事件数（条）")
    for bar, events, share in zip(bars, d["events"], d["event_pct"]):
        ax.annotate(f"{int(events):,}\n({pct(share)})", (bar.get_x() + bar.get_width() / 2, bar.get_height()),
                    ha="center", va="bottom", fontsize=9)
    ax.margins(y=0.18)
    return fig


def fig_daily_active(df: pd.DataFrame) -> Figure:
    fig, ax = plt.subplots(figsize=(8.4, 4.2))
    x = range(len(df))
    ax.plot(x, df["dau"], marker="o", label="DAU（活跃用户数）", color=COLORS[0])
    ax.plot(x, df["new_users"], marker="s", label="新增用户数", color=COLORS[2])
    ax.set_xticks(list(x))
    ax.set_xticklabels([d[5:] for d in df["date"]], rotation=30)
    ax.set_title("DAU 与新增用户趋势")
    ax.set_ylabel("用户数")
    ax.legend(frameon=False)
    ax.annotate(f"12-03 DAU={int(df['dau'].iloc[-1]):,}", (len(df) - 1, df["dau"].iloc[-1]),
                textcoords="offset points", xytext=(-70, 10), fontsize=8)
    return fig


def fig_retention(df: pd.DataFrame) -> Figure:
    fig, ax = plt.subplots(figsize=(8.0, 4.0))
    x = range(len(df))
    w = 0.38
    d1 = df["d1_rate"].astype(float)
    d7 = pd.to_numeric(df["d7_rate"], errors="coerce")
    ax.bar([i - w / 2 for i in x], d1 * 100, width=w, label="次日留存", color=COLORS[0])
    ax.bar([i + w / 2 for i in x], d7.fillna(0) * 100, width=w, label="7 日留存（仅成熟 cohort）", color=COLORS[1])
    for i, (rate, mature) in enumerate(zip(d1 * 100, df["d1_mature"].astype(bool))):
        if mature:
            ax.text(i - w / 2, rate + 1, f"{rate:.1f}%", ha="center", fontsize=8)
    immature = df.loc[~df["d7_mature"].astype(bool), "cohort_date"].tolist()
    if immature:
        ax.text(0.01, 0.97, f"d7 未成熟 cohort（{len(immature)} 个）：" + "、".join(d[5:] for d in immature),
                transform=ax.transAxes, ha="left", va="top", fontsize=8, color="#666")
    ax.set_xticks(list(x))
    ax.set_xticklabels([d[5:] for d in df["cohort_date"]], rotation=30)
    ax.set_ylabel("留存率（%）")
    ax.set_title("首活 cohort 留存率")
    ax.set_ylim(0, 115)
    ax.legend(frameon=False, loc="lower right")
    return fig


def fig_funnel(df: pd.DataFrame) -> Figure:
    fig, axes = plt.subplots(1, 2, figsize=(9.6, 3.8))
    names = {"pv": "浏览", "fav": "收藏", "cart": "加购", "buy": "购买"}
    for ax, key, title in [(axes[0], "pv_cart_buy", "浏览 → 加购 → 购买"),
                           (axes[1], "pv_fav_buy", "浏览 → 收藏 → 购买")]:
        d = df[df["funnel"] == key].sort_values("step")
        y = list(range(len(d)))[::-1]
        ax.barh(y, d["users"], color=COLORS[: len(d)])
        ax.set_yticks(y)
        ax.set_yticklabels([f"{int(s)} {names.get(n, n)}" for s, n in zip(d["step"], d["step_name"])])
        for yy, users, total in zip(y, d["users"], d["total_rate"]):
            ax.text(users, yy, f" {int(users):,}（占浏览 {total * 100:.1f}%）", va="center", fontsize=8)
        ax.set_title(title)
        ax.set_xlim(0, d["users"].max() * 1.55)
    fig.suptitle("用户级累计漏斗（去重用户数）", y=1.02)
    return fig


def fig_hourly_distribution(df: pd.DataFrame) -> Figure:
    fig, ax = plt.subplots(figsize=(8.8, 4.0))
    peak = df.loc[df["events"].idxmax()]
    colors = [COLORS[2] if h == peak["hour"] else COLORS[0] for h in df["hour"]]
    ax.bar(df["hour"], df["events"], color=colors)
    ax.set_xticks(range(0, 24, 2))
    ax.set_xlabel("小时（0–23）")
    ax.set_ylabel("事件数（条）")
    ax.set_title("24 小时事件分布")
    ax.annotate(f"高峰 {int(peak['hour'])}:00 —— {int(peak['events']):,} 条", (peak["hour"], peak["events"]),
                xytext=(-90, 12), textcoords="offset points", fontsize=9)
    return fig


def fig_top_categories(df: pd.DataFrame) -> Figure:
    fig, ax = plt.subplots(figsize=(7.6, 4.4))
    d = df.sort_values("buy_events", ascending=False).head(10).iloc[::-1]
    ax.barh(d["category_id"].astype(str), d["buy_events"], color=COLORS[3])
    ax.set_xlabel("购买事件数（条）")
    ax.set_title("购买事件 Top10 类目")
    for i, (_, row) in enumerate(d.iterrows()):
        ax.text(row["buy_events"], i, f" {int(row['buy_events'])}（购买用户 {int(row['buy_users'])}）",
                va="center", fontsize=8)
    ax.set_xlim(0, d["buy_events"].max() * 1.5)
    return fig


def fig_rfm_segments(df: pd.DataFrame) -> Figure:
    fig, ax = plt.subplots(figsize=(8.4, 4.6))
    d = df.set_index("segment").reindex(SEGMENT_ORDER).reset_index()
    y = list(range(len(d)))[::-1]
    ax.barh(y, d["users"], color=COLORS[0])
    ax.set_yticks(y)
    ax.set_yticklabels(d["segment"])
    for yy, users, share in zip(y, d["users"], d["share"]):
        ax.text(users, yy, f" {int(users):,}（{pct(share)}）", va="center", fontsize=8)
    ax.set_xlabel("用户数（有购买用户 7,000 人）")
    ax.set_title("RFM 8 类客户分群规模")
    ax.set_xlim(0, d["users"].max() * 1.45)
    return fig


def fig_segment_profile(df: pd.DataFrame) -> Figure:
    fig, ax = plt.subplots(figsize=(8.4, 5.0))
    d = df.set_index("segment").reindex(SEGMENT_ORDER).reset_index()
    sizes = d["users"] / d["users"].max() * 420 + 30
    ax.scatter(d["avg_F"], d["avg_M"], s=sizes, color=COLORS[0], alpha=0.45, edgecolors=COLORS[0], linewidths=1.5)
    for _, row in d.iterrows():
        offset = SEGMENT_LABEL_OFFSETS.get(row["segment"], (0, 12))
        ax.annotate(f"{SEGMENT_SHORT[row['segment']]}（{int(row['users'])}）", (row["avg_F"], row["avg_M"]),
                    textcoords="offset points", xytext=offset,
                    ha="left" if offset[0] > 0 else ("right" if offset[0] < 0 else "center"), fontsize=9)
    ax.set_xlabel("平均 F（购买次数）")
    ax.set_ylabel("平均 M（行为价值加权分）")
    ax.set_title("RFM 分群画像：平均 F × 平均 M（气泡大小 = 用户数）")
    ax.margins(x=0.12, y=0.15)
    return fig


def fig_kmeans_selection(df: pd.DataFrame) -> Figure:
    fig, ax = plt.subplots(figsize=(7.2, 4.2))
    ax.plot(df["k"], df["inertia"], marker="o", color=COLORS[0], label="inertia（簇内平方和）")
    ax.set_xlabel("k（簇数）")
    ax.set_ylabel("inertia", color=COLORS[0])
    ax2 = ax.twinx()
    ax2.plot(df["k"], df["silhouette"], marker="s", color=COLORS[2], label="silhouette（轮廓系数）")
    ax2.set_ylabel("silhouette", color=COLORS[2])
    best = df.loc[df["silhouette"].idxmax()]
    ax2.annotate(f"最优 k={int(best['k'])}\n轮廓系数 {best['silhouette']:.3f}",
                 (best["k"], best["silhouette"]), textcoords="offset points", xytext=(-70, -34), fontsize=8)
    ax.set_xticks(df["k"])
    ax.set_title("KMeans k 选择：inertia 与轮廓系数")
    return fig


def fig_cluster_profile(df: pd.DataFrame) -> Figure:
    fig, axes = plt.subplots(1, 3, figsize=(10.0, 3.6))
    d = df.sort_values("cluster").reset_index(drop=True)
    labels = [f"簇 {int(c)}" for c in d["cluster"]]
    for ax, col, title in [(axes[0], "avg_R", "平均 R（天）"), (axes[1], "avg_F", "平均 F（次）"),
                           (axes[2], "avg_M", "平均 M（加权分）")]:
        ax.bar(labels, d[col], color=COLORS)
        ax.set_title(title)
        for i, v in enumerate(d[col]):
            ax.text(i, v, f"{v:.2f}", ha="center", va="bottom", fontsize=8)
        ax.margins(y=0.15)
    fig.suptitle(f"KMeans 聚类画像（k={len(d)}）", y=1.02)
    return fig


def render_all(analysis_dir: Path = ANALYSIS_DIR, rfm_dir: Path = RFM_DIR, out_dir: Path = OUT_DIR) -> list[Path]:
    """渲染全部图表，返回生成的文件路径。"""
    analysis_dir, rfm_dir, out_dir = Path(analysis_dir), Path(rfm_dir), Path(out_dir)
    setup_style()
    behavior = pd.read_csv(analysis_dir / "behavior_distribution.csv")
    daily = pd.read_csv(analysis_dir / "daily_active.csv")
    retention = pd.read_csv(analysis_dir / "retention.csv")
    funnel = pd.read_csv(analysis_dir / "funnel.csv")
    hourly = pd.read_csv(analysis_dir / "hourly_distribution.csv")
    top_cat = pd.read_csv(analysis_dir / "top_categories.csv")
    segments = pd.read_csv(rfm_dir / "segment_summary.csv")
    clusters = pd.read_csv(rfm_dir / "cluster_summary.csv")
    ksel = pd.read_csv(rfm_dir / "k_selection.csv")

    jobs = [
        ("01_behavior_distribution.png", "行为分布", fig_behavior_distribution, behavior),
        ("02_daily_active.png", "DAU 与新增用户趋势", fig_daily_active, daily),
        ("03_retention.png", "首活 cohort 留存", fig_retention, retention),
        ("04_funnel.png", "用户级漏斗", fig_funnel, funnel),
        ("05_hourly_distribution.png", "24 小时事件分布", fig_hourly_distribution, hourly),
        ("06_top_categories.png", "购买 Top10 类目", fig_top_categories, top_cat),
        ("07_rfm_segments.png", "RFM 8 类分群规模", fig_rfm_segments, segments),
        ("08_segment_profile.png", "RFM 分群画像", fig_segment_profile, segments),
        ("09_kmeans_selection.png", "KMeans k 选择", fig_kmeans_selection, ksel),
        ("10_cluster_profile.png", "KMeans 聚类画像", fig_cluster_profile, clusters),
    ]
    paths, manifest = [], []
    for name, title, func, df in jobs:
        path = _save(func(df), out_dir, name)
        paths.append(path)
        manifest.append({"file": name, "title": title})
    (out_dir / "manifest.json").write_text(
        json.dumps({"figures": manifest}, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return paths


def main() -> None:
    paths = render_all()
    print(f"生成 {len(paths)} 张图表：{OUT_DIR}")
    for p in paths:
        print(" -", p.name)


if __name__ == "__main__":
    main()
