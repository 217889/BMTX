# 双模型同任务对比实验

## 目的

按任务书要求，对"同任务在不同大模型上的表现"做一次真实、可复现的对比，为实训报告 §4.4、§5（三）与附录 B 提供数据。

## 实验设计

- **任务**：实现 `dedup_window(df, window_sec=300)`——按 `(user_id, item_id, behavior_type)` 组合、与上一条**保留**记录的 `timestamp` 相差 ≤ `window_sec` 判定为重复并丢弃，返回 `(保留后的 DataFrame（原列顺序、index 重置）, 丢弃行数)`，不修改入参；并写 3 个 pytest 测试（299/300/301 秒边界、链式比较、不同组合互不影响）。
- **约束**：两个模型收到的提示词**逐字相同**（见下"任务提示词"），都要求"不使用工具、不读写文件，只输出一个 Python 代码块"。
- **模型**：
  - 模型 A：`teleagent/kimi-k3.1-pro-a`（当前会话模型，作为"模型 A"）
  - 模型 B：`workbuddy/deepseek-v4.1-flash`（通过子智能体调用，作为"模型 B"）
- **评价方式**：
  1. 同一套**隐藏测试** `test_task.py`（由人工事先写好，两个模型都没见过）分别跑在各自的 `dedup_window` 上：通过数 / 总数；
  2. 模型自写的 3 个 pytest 测试是否能直接跑通（`test_solution.py` 收集该文件自带的测试）；
  3. 计时（从收到提示到输出最终代码的墙钟时间，近似值）；
  4. 人工阅读：代码是否易读、是否存在多余假设或隐患。

## 任务提示词（两模型逐字相同）

> 你是一名 Python 数据分析工程师。请**不要使用任何工具、不要读写任何文件**，只根据下面的任务描述，直接在最终回答中输出一个 Python 代码块（不要任何解释文字、不要 Markdown 标题）。代码块里只有一个模块：包含 `dedup_window` 函数和 3 个 pytest 测试函数（`import pytest`、`import pandas as pd` 自己写全，测试函数名自定）。
>
> 实现去重窗口函数
>
> def dedup_window(df, window_sec=300):
>     """df 的列：user_id, item_id, behavior_type, timestamp（整数秒），已按时间升序。
>     规则：按行顺序遍历；对同一 (user_id, item_id, behavior_type)，
>     若当前行 timestamp 与"上一条被保留的"同组合行 timestamp 差值 ≤ window_sec，则丢弃该行；
>     否则保留该行，并让它成为该组合新的"上一条保留行"。不同组合互不影响。
>     返回 (保留后的 DataFrame（保持原列顺序、index 重置为 0..n-1）, 丢弃行数 int)。
>     不修改入参 df。"""
>
> 要求：用 pandas 实现；写 3 个 pytest 测试函数，分别覆盖：边界 299/300 秒与 301 秒；丢弃后以"最近一次保留行"为基准的链式情况（例如 0、250、520 秒三行应保留 0 与 520）；不同 (user, item, behavior) 组合互不影响。

## 结果

见 [result.md](result.md)。
