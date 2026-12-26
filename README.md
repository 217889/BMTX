# 基于大数据的用户行为分析系统

大数据综合实训 · 选题 03。基于脱敏电商用户行为数据集（浏览 / 收藏 / 加购 / 购买），完成数据清洗、用户行为分析、RFM 分群、可视化与实训报告。

## 技术栈

- Python 3.12（虚拟环境 `.venv`）
- 数据处理：pandas 3.1.2、numpy 2.5.5
- 可视化：matplotlib 3.11.2、seaborn 0.13.2
- 建模：scikit-learn 1.10.0
- 交互分析：Jupyter Notebook 7.7.0
- 报告生成：python-docx 1.2.0（Markdown → Word 报告）

## 目录结构

```text
.
├── data/                  # 原始数据与清洗产物（不入库，见 data/README.md）
│   └── processed/         # user_behavior_clean.csv（清洗后数据，不入库）
├── scripts/               # 数据处理脚本
│   ├── extract_dataset.py # 解压 UserBehavior.7z
│   ├── profile_raw_data.py# 原始数据画像
│   ├── clean_data.py      # Phase 2 清洗与质量校验（输出 reports/）
│   ├── analyze.py         # Phase 3 用户行为指标（输出 reports/analysis/）
│   ├── rfm.py             # Phase 4 RFM 分群与 KMeans 建模（输出 reports/rfm/）
│   └── visualize.py       # Phase 5 可视化（输出 reports/figures/ 10 张图 + manifest.json）
│   └── build_report_docx.py # Phase 6 把实训报告 Markdown 转成 Word（按模板格式）
├── notebooks/             # Phase 5 交互探索笔记本（01_交互探索分析.ipynb）
├── tests/                 # pytest 单元测试（test_clean / test_analysis / test_rfm / test_visualize / test_docx_report）
├── experiments/           # 过程实验（ai_model_compare：同任务双模型对比）
├── reports/               # 质量报告（quality_report.json / data_quality_report.md）
│   ├── analysis/          # Phase 3 指标 CSV、overview.json、summary.md
│   ├── rfm/               # Phase 4 RFM 用户表、分群/聚类汇总、overview.json、summary.md
│   ├── figures/           # Phase 5 可视化 PNG（01~10）与 manifest.json
│   ├── 实训报告.md         # 实训报告 Markdown（按模板撰写，含附录 A–D）
│   └── 实训报告.docx       # Phase 6 Word 版报告（由 build_report_docx.py 生成）
├── docs/                  # 方案与设计文档
├── requirements.txt       # 依赖（顶层固定版本）
├── requirements-lock.txt  # 完整依赖锁
└── 参考资料/              # 课程原始资料（不入库）
```

## 快速开始

```powershell
# 1. 安装依赖（虚拟环境已随工作区准备）
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# 2. 解压数据集（把 UserBehavior.7z 放到 data/ 下）
.\.venv\Scripts\python.exe scripts\extract_dataset.py

# 3. 原始数据画像
.\.venv\Scripts\python.exe scripts\profile_raw_data.py

# 4. 数据清洗与质量校验（生成 data/processed/user_behavior_clean.csv 与 reports/）
.\.venv\Scripts\python.exe scripts\clean_data.py

# 5. 用户行为分析（生成 reports/analysis/ 下的 CSV、overview.json、summary.md）
.\.venv\Scripts\python.exe scripts\analyze.py

# 6. RFM 分群与建模（生成 reports/rfm/ 下的用户表、汇总、overview.json、summary.md）
.\.venv\Scripts\python.exe scripts\rfm.py

# 7. 可视化（生成 reports/figures/ 下 10 张 PNG 与 manifest.json）
.\.venv\Scripts\python.exe scripts\visualize.py

# 8. 生成 Word 版实训报告（reports/实训报告.docx）
.\.venv\Scripts\python.exe scripts\build_report_docx.py

# 9. 运行测试（全量 32 项）
.\.venv\Scripts\python.exe -m pytest tests -q
```

## 可视化与报告（Phase 5）

- `scripts/visualize.py` 读取 `reports/analysis/` 与 `reports/rfm/` 的 CSV，生成 `reports/figures/` 下 10 张图（manifest.json 记录清单）：01 行为分布、02 日活跃趋势、03 留存、04 漏斗、05 时段分布、06 Top 类目、07 8 类 RFM 分群、08 分群画像气泡、09 K 值选择、10 KMeans 聚类画像。
- `notebooks/01_交互探索分析.ipynb`：交互核验行为分布与漏斗、分群热力图、R×F 交叉表与 KMeans 画像（已执行，含输出）。
- `reports/实训报告.md`：按模板撰写，含 §4.7 指标表、§4.9 问题与解决、§5 实训小结（≥1500 字）、附录 A–D（E1–E6 过程证据清单、AI 交互记录、里程碑记录、审查测试记录）。

## 交付与复盘（Phase 6）

- **双模型对比实验**：`experiments/ai_model_compare/`（`task.md` 同一提示词、`solutions/` 两模型原样代码、`test_task.py` 8 个隐藏用例、`result.md` 结果）。结论：两者均 8/8 隐藏测试、3/3 自写测试；DeepSeek-V4.1-Flash 的代码更防御，Kimi-K3.1-Pro-A 更精简；模型自写测试需人审。
- **Word 版报告**：`reports/实训报告.docx`，由 `scripts/build_report_docx.py` 从 Markdown 生成——A4、页边距 2cm、正文宋体小四 12pt、1.5 倍行距、表格五号并重复表头、图片居中带题注、页脚页码。
- **过程证据**：`docs/过程证据截图指引.md` 逐项列出 E1–E6 的截图网址、必须入镜内容与命名；截图后按 `E编号-序号-说明.png` 贴入 Word 报告附录 A。
- **版本**：`v1.0.0`（GitHub tag + Releases，最终交付版本）。

## 数据清洗规则（Phase 2）

| 步骤 | 规则 |
|---|---|
| 1 结构/类型校验 | 6 列齐全；ID 与时间戳为正整数；`behavior_type ∈ {pv, fav, cart, buy}` |
| 2 时间窗口 | 仅保留 2017-11-25 00:00:00 ～ 2017-12-03 23:59:59（Asia/Shanghai） |
| 3 完全重复 | 5 个原始字段完全相同只保留首条 |
| 4 窗口去重 | 同 `(user_id, item_id, behavior_type)`，与上一条保留事件间隔 ≤ 300 秒视为重复上报丢弃（可配，支持现场 300→600 秒复测） |

清洗结果：1,048,576 行 → 有效 990,102 行（剔除窗口外 511 行 + 窗口重复 57,963 行），恒等式成立，详见 `reports/data_quality_report.md`。

## 用户行为分析（Phase 3）

基于清洗后 990,102 条有效记录（10,202 用户、9 天）计算，输出在 `reports/analysis/`（`summary.md`、`overview.json` 与 7 张指标 CSV）。

| 指标 | 结果 |
|---|---|
| 行为分布 | pv 881,815（89.1%）/ cart 57,749（5.8%）/ fav 29,353（3.0%）/ buy 21,185（2.1%） |
| DAU | 前 7 日约 7,300–7,600；12-02 与 12-03 升至 10,019 / 10,016（数据边界特征，解读时留意） |
| 新增用户 | 集中在 11-25（7,300 人），此后逐日递减，12-01 起无新增 |
| 留存（首活日 cohort） | 仅 11-25、11-26 两个 cohort 的 7 日留存成熟（98.5% / 97.4%）；次日留存分别为 79.2% / 65.3% |
| 漏斗（用户级累计） | pv 10,169 → 加购 7,636（75.1%）→ 购买 5,513（占加购 72.2%，占浏览 54.2%）；pv → 收藏 4,053（39.9%）→ 购买 2,911（71.8%） |
| 时序漏斗校验 | 首次行为时间满足 pv≤cart≤buy 的 3,300 人；pv≤fav≤buy 的 1,530 人 |
| 时段 | 21:00 高峰（82,558 条事件），19–23 时显著高于白天 |
| Top 类目（按购买事件数） | 2735466、1464116、4145813、2885642、4801426 等 |

口径：漏斗为「用户级累计漏斗」（同时完成前 k 步行为的去重用户数，因原始数据无 session_id），另用「首次行为时间顺序」做时序校验；DAU / WAU / 留存均基于清洗后数据；cohort 的 c+1 或 c+7 超出数据范围时标记 immature 并留空。

## 客户 RFM 分群与建模（Phase 4）

RFM 分群对象为有购买行为的 **7,000 名用户**（未购买 3,202 人不参与 RFM，单列为潜在/未转化用户池）。输出在 `reports/rfm/`（`user_rfm.csv` 7,000 行、`segment_summary.csv`、`cluster_summary.csv`、`k_selection.csv`、`overview.json`、`summary.md`）。

口径：

- R = 距截止日（2017-12-03）最近一次购买的天数，当天购买为 0；
- F = 购买事件次数；
- M = 行为价值加权分 `pv×1 + fav×2 + cart×3 + buy×5`（数据无金额字段，作为消费价值代理）；
- 打分：R/F/M 按用户分位数 `rank(pct)` 映射 1~5 分（R 越近分越高）；每维 ≥4 记「高」、<4 记「低」，按经典 RFM 四象限 × 价值高低分 8 类；
- 建模：`R、log1p(F)、log1p(M)` 标准化后 KMeans（k=2..6，轮廓系数选 k，random_state=42）。

8 类客户价值分群（占购买用户比例）：

| 分群 | 用户数 | 占比 | 平均 R（天） | 平均 F（次） | 平均 M |
|---|---|---|---|---|---|
| 重要价值客户 | 933 | 13.3% | 0.33 | 6.79 | 242.84 |
| 重要保持客户 | 702 | 10.0% | 3.60 | 5.03 | 236.55 |
| 重要发展客户 | 346 | 4.9% | 0.46 | 1.59 | 221.02 |
| 重要挽留客户 | 810 | 11.6% | 4.56 | 1.42 | 218.70 |
| 一般价值客户 | 811 | 11.6% | 0.43 | 4.41 | 81.19 |
| 一般保持客户 | 531 | 7.6% | 3.51 | 3.90 | 85.91 |
| 一般发展客户 | 1,102 | 15.7% | 0.48 | 1.50 | 61.82 |
| 一般挽留客户 | 1,765 | 25.2% | 4.62 | 1.32 | 66.31 |

KMeans 最优 k=3（silhouette = 0.3194），3 个聚类画像：高频高价值簇 2,394 人（平均 R=1.23、F=5.51、M=207.18）、近期低购簇 2,520 人（R=1.23、F=1.81、M=69.47）、较久未购簇 2,086 人（R=5.53、F=1.65、M=130.31）。

## 数据集

- 规模：1,048,576 行 × 6 列，无表头
- 字段：`user_id, item_id, category_id, behavior_type, timestamp, datetime`
- 行为分布：pv 940,047 / cart 57,861 / fav 29,353 / buy 21,315
- 用户 10,202 个，类目 5,859 个；无缺失、无完全重复
- 详见 `data/README.md`

## 进度

- [x] Phase 0/1：环境准备、数据集下载与画像
- [x] Phase 2：数据清洗与质量校验
- [x] Phase 3：用户行为分析
- [x] Phase 4：RFM 分群与建模
- [x] Phase 5：可视化与报告
- [x] Phase 6：交付与复盘（双模型对比、Word 报告、v1.0.0）

## 协作约定

- `main` 分支只保留稳定成果
- 每阶段从 `main` 新建 `dev/*` 分支开发，通过 Pull Request 合并，并保留审查与合并记录
