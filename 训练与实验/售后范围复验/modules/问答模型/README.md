# 问答模型

这里按职责组织问答模型，便于从商城操作找到实现。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `order-evidence/` | 订单证据。包含 13 个 PY 文件、6 个 JSONL 文件。 |

## 配置与使用

先从仓库根目录运行 `python prepare_models.py`，再进入“训练与实验/售后范围复验”，按 environment.json 配置 CPU 环境。执行 `python after_scope_reproduce.py run --encoder ../../商城系统/models/bge-small-zh-dialogue`，在 reproduction-result.json 中查看盲测指标。
