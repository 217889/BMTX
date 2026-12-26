# 基于大数据的用户行为分析系统

大数据综合实训 · 选题 03。基于脱敏电商用户行为数据集（浏览 / 收藏 / 加购 / 购买），完成数据清洗、用户行为分析、RFM 分群、可视化与实训报告。

## 技术栈

- Python 3.12（虚拟环境 `.venv`）
- 数据处理：pandas 3.1.2、numpy 2.5.5
- 可视化：matplotlib 3.11.2、seaborn 0.13.2
- 建模：scikit-learn 1.10.0
- 交互分析：Jupyter Notebook 7.7.0

## 目录结构

```text
.
├── data/                  # 原始数据（不入库，见 data/README.md）
├── scripts/               # 数据处理脚本
│   ├── extract_dataset.py # 解压 UserBehavior.7z
│   └── profile_raw_data.py# 原始数据画像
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
```

## 数据集

- 规模：1,048,576 行 × 6 列，无表头
- 字段：`user_id, item_id, category_id, behavior_type, timestamp, datetime`
- 行为分布：pv 940,047 / cart 57,861 / fav 29,353 / buy 21,315
- 用户 10,202 个，类目 5,859 个；无缺失、无完全重复
- 详见 `data/README.md`

## 进度

- [x] Phase 0/1：环境准备、数据集下载与画像
- [ ] Phase 2：数据清洗与质量校验
- [ ] Phase 3：用户行为分析
- [ ] Phase 4：RFM 分群与建模
- [ ] Phase 5：可视化与报告
- [ ] Phase 6：交付与复盘

## 协作约定

- `main` 分支只保留稳定成果
- 每阶段从 `main` 新建 `dev/*` 分支开发，通过 Pull Request 合并，并保留审查与合并记录
