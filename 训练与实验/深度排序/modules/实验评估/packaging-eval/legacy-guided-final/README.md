# 兼容引导下的最终

包装评测用于复查同一批题目在给定条件下的输出。本层保存兼容引导下的最终材料。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `report.json` | 报告记录。可查看 `cases_total`、`cases_passed`、`claims_total`、`claims_passed`。 |

## 配置与使用

从仓库根目录运行 `python reproduce.py ranking` 可对已保存的排序预测复算指标，结果写在 runs/ranking-comparison.json。完整训练的环境和参数见仓库根目录的训练指南.md。
