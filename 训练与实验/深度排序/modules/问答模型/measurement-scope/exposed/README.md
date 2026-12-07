# 开放

测量范围用于定位顾客问题对应的资料、订单或对话记录。本层保存开放材料。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `grade.json` | 评分记录。可查看 `all_displayed_buttons`、`arms`、`both_arms_correct_pairs`、`evaluation_kind`。 |

## 配置与使用

从仓库根目录运行 `python reproduce.py ranking` 可对已保存的排序预测复算指标，结果写在 runs/ranking-comparison.json。完整训练的环境和参数见仓库根目录的训练指南.md。
