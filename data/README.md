# 数据集说明

## 来源

- 文件名：`UserBehavior.7z` → 解压为 `UserBehavior.csv`
- 来源：GitHub 公开镜像 `zq2599/blog_download_files` 中的 `files/UserBehavior.7z`
- 原始数据集：阿里巴巴公开脱敏淘宝用户行为数据集（用户行为子集）

## 字段（无表头）

| 列 | 含义 | 类型 |
|---|---|---|
| user_id | 用户 ID | int |
| item_id | 商品 ID | int |
| category_id | 类目 ID | int |
| behavior_type | 行为类型：pv 浏览 / fav 收藏 / cart 加购 / buy 购买 | str |
| timestamp | Unix 时间戳（秒） | int |
| datetime | 换算后的日期时间字符串 | str |

## 画像结果（原始数据，未清洗）

- 行数：1,048,576，6 列，无缺失值，无完全重复行
- 行为分布：pv 940,047 / cart 57,861 / fav 29,353 / buy 21,315
- 用户数：10,202；类目数：5,859
- 时间范围：2017-09-11 16:16:39 ～ 2018-08-28 18:27:12
- 注意：主体集中在 2017-11-25 ～ 12-03，另有约 500 行落在离群日期
  （2017-11-24 约 405 行，以及 2017-11 月中上旬、12-04、2018-08-28），
  清洗阶段需处理并在报告中说明。

## 使用方式

原始数据文件体积较大，不纳入 Git 版本库：

```powershell
# 将 UserBehavior.7z 放入 data/ 后：
.\.venv\Scripts\python.exe scripts\extract_dataset.py
.\.venv\Scripts\python.exe scripts\profile_raw_data.py
```
