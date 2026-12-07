# 开放回归

目录复核用于复查同一批题目在给定条件下的输出。本层保存开放回归材料。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `bound.json` | 限定记录。可查看 `files`。 |
| `grade.json` | 评分记录。可查看 `all_displayed_buttons`、`arms`、`both_arms_correct_pairs`、`evaluation_kind`。 |
| `receipt.json` | 数据处理回执。可查看 `buttons`、`labels_read_for_prediction`、`rows`。 |

## 配置与使用

从仓库根目录运行 `python reproduce.py ranking` 可对已保存的排序预测复算指标，结果写在 runs/ranking-comparison.json。完整训练的环境和参数见仓库根目录的训练指南.md。
