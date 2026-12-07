# 维度复核

维度复核用于复查同一批题目在给定条件下的输出。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `probe.py` | 探查的 Python 实现。 可从 `dims`、`card` 读取具体处理过程。 |
| `strict_approval.py` | 严格审批的 Python 实现。 可从 `public_texts`、`hidden_original` 读取具体处理过程。 |

## 配置与使用

从仓库根目录运行 `python reproduce.py ranking` 可对已保存的排序预测复算指标，结果写在 runs/ranking-comparison.json。完整训练的环境和参数见仓库根目录的训练指南.md。
