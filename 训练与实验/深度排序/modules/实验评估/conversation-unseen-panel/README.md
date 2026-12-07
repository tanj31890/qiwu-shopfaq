# 对话未见商品题组

对话未见商品题组用于复查同一批题目在给定条件下的输出。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `authority-report.json` | 来源报告记录。可查看 `comparisons`、`scores`。 |
| `cpu-decisions.json` | CPU决策记录。可查看 `arms`。 |
| `labels.json` | 标注记录。可查看 `unseen-01-0-full`、`unseen-01-0-missing`、`unseen-02-0-full`、`unseen-02-0-missing`。 |
| `public.json` | 公开记录。可查看 `family`、`fields`、`id`、`menu`。 |
| `seal.json` | 封存记录。 |

## 配置与使用

从仓库根目录运行 `python reproduce.py ranking` 可对已保存的排序预测复算指标，结果写在 runs/ranking-comparison.json。完整训练的环境和参数见仓库根目录的训练指南.md。
