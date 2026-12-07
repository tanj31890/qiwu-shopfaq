# 意图模型

意图模型用于定位顾客问题对应的资料、订单或对话记录。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `guard.py` | Apply current-request constraints before the existing catalogue gate. |
| `intent.py` | Separate a customer's explicit field correction from superseded intent text. |

## 配置与使用

从仓库根目录运行 `python reproduce.py ranking` 可对已保存的排序预测复算指标，结果写在 runs/ranking-comparison.json。完整训练的环境和参数见仓库根目录的训练指南.md。
