# 联合

维度模型用于定位顾客问题对应的资料、订单或对话记录。本层保存联合材料。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `cases.jsonl` | 用例记录。可查看 `category`、`family`、`fields`、`id`。 |
| `scores.json` | 数据记录。可查看 `input_pins`、`scores`。 |

## 配置与使用

从仓库根目录运行 `python reproduce.py ranking` 可对已保存的排序预测复算指标，结果写在 runs/ranking-comparison.json。完整训练的环境和参数见仓库根目录的训练指南.md。
