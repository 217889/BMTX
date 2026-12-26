# 双模型同任务对比实验 · 结果

- 实验日期：2026-12-26（Asia/Shanghai）
- 任务提示词：见 [task.md](task.md)，两个模型逐字相同
- 环境：Windows，Python 3.12.14，pandas 3.1.2，pytest 9.2.0，`.venv`
- 隐藏测试：`test_task.py`（8 个用例，两个模型事先均不可见）

## 一、结果总表

| 指标 | 模型 A：teleagent/kimi-k3.1-pro-a | 模型 B：workbuddy/deepseek-v4.1-flash |
|---|---|---|
| `dedup_window` 函数行数（含 docstring） | 16 行 | 34 行 |
| 隐藏测试通过 | **8 / 8** | **8 / 8** |
| 自写 3 个 pytest 直接跑通 | **3 / 3** | **3 / 3** |
| 首次作答即通过（未返工） | 是 | 是 |
| 作答墙钟时间（近似） | 约 18 秒 | 约 32 秒（经子智能体调用，含启动/调度开销） |
| 输入校验 | 无（假定列存在且类型正确） | 有：`TypeError` / `KeyError` 缺列检查、空表处理 |
| 迭代方式 | `df.iterrows()` | `df[required].itertuples(index=False, name=None)`（更快） |
| 返回值细节 | 仅保证列顺序 + 重置 index | 同样保证，且 `int(dropped)` 显式转换 |
| 自写测试严谨性 | 断言精确（边界 299/300/301、链式、跨组合） | 断言基本精确，但边界测试中有一处 `<或>` 备选值错误：`== [...1050...] or == [...1000...]`，其中 1050 不可能出现、1000 才是正确值（因 `or` 恒真而通过，未能真正锁定期望） |
| 总体观感 | 简洁、够用，适合脚本类任务 | 防御性更强、更接近工程代码；自写测试存在"水过"的小瑕疵 |

## 二、复现方式

```powershell
# 隐藏测试（分别跑两个模型）
$env:SOLUTION = (Resolve-Path "experiments\ai_model_compare\solutions\solution_kimi_k3_1_pro_a.py").Path
.\.venv\Scripts\python.exe -m pytest experiments\ai_model_compare\test_task.py -q

$env:SOLUTION = (Resolve-Path "experiments\ai_model_compare\solutions\solution_deepseek_v4_1_flash.py").Path
.\.venv\Scripts\python.exe -m pytest experiments\ai_model_compare\test_task.py -q

# 各模型自写的 3 个测试
.\.venv\Scripts\python.exe -m pytest experiments\ai_model_compare\solutions\solution_kimi_k3_1_pro_a.py -q
.\.venv\Scripts\python.exe -m pytest experiments\ai_model_compare\solutions\solution_deepseek_v4_1_flash.py -q
```

实测输出：隐藏测试两个模型均为 `8 passed`；自写测试均为 `3 passed`。

## 三、过程记录（诚实记录，含评测过程中的修正）

1. 先写好隐藏测试 `test_task.py`，再让两个模型作答（模型 A 在会话内直接作答；模型 B 通过子智能体调用 `workbuddy/deepseek-v4.1-flash`，提示词末要求"不使用工具、只输出代码块"）。
2. 第一轮隐藏测试两个模型都"失败 2 项"。检查发现是**测试本身**写错了两处：
   - `test_basic_return_shape` 的样例时间戳未按升序构造，期望值错误；
   - `test_window_zero` 调用时漏传 `window_sec=0`（走默认 300 秒）。
   两个模型失败模式完全一致，提示问题在测试而非模型；修正测试后两者均 8/8 通过。教训：评测出问题时先检查测试本身，不能把测试错误算到模型头上。
3. 人工阅读代码与自写测试后记录差异（见上表最后三行）。模型 B 的边界测试中 `or` 备选值属于"看起来严格、实际放水"的断言，人工审查才能发现。

## 四、选型结论

- 在本任务上，两个模型都能**一次写对核心逻辑**，均通过隐藏测试与自写测试，均足以承担本项目的脚本编写任务；
- 模型 B（DeepSeek-V4.1-Flash）在代码健壮性（输入校验、空表处理、`itertuples` 性能）上更适合作为日常编码主力，本项目 Phase 1–5 的实际编码、测试、文档与 GitHub 流程均由它完成；
- 模型 A（Kimi-K3.1-Pro-A）作答更快、代码更精简，并在本次 Phase 6 中承担交付与复盘工作；
- 选型不能只看"是否通过测试"：模型 B 自写测试里的放水断言和模型 A 缺少输入校验，都需要人按场景审查；对需要严格防御的正式模块，倾向 B 并加强人工审查；对一次性脚本，A 的精简更省事。
