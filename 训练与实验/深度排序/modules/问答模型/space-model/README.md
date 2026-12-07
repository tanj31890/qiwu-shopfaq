# 空间模型

空间模型用于定位顾客问题对应的资料、订单或对话记录。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `check_quality.py` | Exercise the published grade path with two independently constructed synthetic panels. |
| `quality_gate.py` | Require retained useful answers on each sealed model panel. |
| `verification.json` | 验证记录。可查看 `baseline_correct_clicks`、`cases`、`protocol`、`release_labels_read`。 |

## 配置与使用

从仓库根目录运行 `python reproduce.py ranking` 可对已保存的排序预测复算指标，结果写在 runs/ranking-comparison.json。完整训练的环境和参数见仓库根目录的训练指南.md。
