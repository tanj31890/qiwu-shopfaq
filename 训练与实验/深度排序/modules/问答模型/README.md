# 问答模型

这里按职责组织问答模型，便于从商城操作找到实现。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `approval-model/` | 审批模型。包含 2 个 PY 文件。 |
| `authority-scope/` | 来源范围。包含 6 个 JSON 文件、3 个 PY 文件。 |
| `axes-model/` | 维度模型。包含 2 个 PY 文件。 |
| `conversation-recovery-dev/` | 对话恢复开发集。包含 1 个 JSON 文件、1 个 PY 文件。 |
| `field-model/` | 字段模型。包含 1 个 PY 文件。 |
| `field-ranker/` | 字段排序器。包含 5 个 PY 文件、4 个 JSON 文件。 |
| `intent-model/` | 意图模型。包含 2 个 PY 文件。 |
| `measurement-scope/` | 测量范围。包含 9 个 JSON 文件、4 个 PY 文件。 |
| `order-evidence/` | 订单证据。包含 18 个 PY 文件、2 个 JSONL 文件。 |
| `ranking-maturity/` | 排序综合。包含 1 个 PY 文件、1 个 JSON 文件。 |
| `request-model/` | 请求模型。包含 1 个 PY 文件。 |
| `scope/` | 范围。包含 4 个 JSON 文件、4 个 PY 文件。 |
| `space-model/` | 空间模型。包含 2 个 PY 文件、1 个 JSON 文件。 |
| `space-scope/` | 空间范围。包含 2 个 JSON 文件、2 个 PY 文件。 |

## 配置与使用

从仓库根目录运行 `python reproduce.py ranking` 可对已保存的排序预测复算指标，结果写在 runs/ranking-comparison.json。完整训练的环境和参数见仓库根目录的训练指南.md。
