# 包装评测

包装评测用于复查同一批题目在给定条件下的输出。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `legacy-guided-final/` | 兼容引导下的最终。包含 1 个 JSON 文件。 |
| `acceptance.py` | Fresh public fixture cases for guided combinations in the simulated shop. |
| `cases.json` | 用例记录。可查看 `name`、`catalogue`、`jobs`、`expected`。 |
| `replay_authority.py` | 回放来源的 Python 实现。 可从 `values`、`group` 读取具体处理过程。 |

## 配置与使用

从仓库根目录运行 `python reproduce.py ranking` 可对已保存的排序预测复算指标，结果写在 runs/ranking-comparison.json。完整训练的环境和参数见仓库根目录的训练指南.md。
