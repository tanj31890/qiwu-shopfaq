# 实验评估

这里按职责组织实验评估，便于从商城操作找到实现。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `authority-test/` | 来源测试。包含 3 个 PY 文件。 |
| `axes-review/` | 维度复核。包含 2 个 PY 文件。 |
| `catalogue-review/` | 商品目录复核。包含 5 个 JSON 文件、3 个 PY 文件。 |
| `conversation-advantage-panel/` | 对话比较题组。包含 2 个 JSON 文件。 |
| `conversation-alias-panel/` | 对话别名题组。包含 6 个 JSON 文件。 |
| `conversation-memory-panel/` | 对话记忆题组。包含 6 个 JSON 文件。 |
| `conversation-posttrain/` | 对话续训。包含 10 个 JSON 文件。 |
| `conversation-unseen-panel/` | 对话未见商品题组。包含 5 个 JSON 文件。 |
| `directory-review/` | 目录复核。包含 6 个 JSON 文件、4 个 PY 文件。 |
| `field-selection/` | 字段选择。包含 6 个 JSON 文件。 |
| `packaging-eval/` | 包装评测。包含 2 个 PY 文件、1 个 JSON 文件。 |
| `quantities-independent/` | 数量独立。包含 2 个 JSONL 文件、2 个 JSON 文件。 |
| `quantities-review/` | 数量复核。包含 9 个 PY 文件、1 个 JSON 文件。 |
| `workflow-acceptance/` | 流程验收。包含 3 个 PY 文件、1 个 JSON 文件。 |

## 配置与使用

从仓库根目录运行 `python reproduce.py ranking` 可对已保存的排序预测复算指标，结果写在 runs/ranking-comparison.json。完整训练的环境和参数见仓库根目录的训练指南.md。
