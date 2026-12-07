# 维度模型

维度模型用于定位顾客问题对应的资料、订单或对话记录。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `combined/` | 联合。包含 1 个 JSON 文件、1 个 JSONL 文件。 |
| `query_axes.py` | Extract only explicit contrastive measurement cues from the current request. |
| `route.py` | Use explicit measurement cues only to guide choices from a trusted catalogue. |

## 配置与使用

从仓库根目录运行 `python reproduce.py ranking` 可对已保存的排序预测复算指标，结果写在 runs/ranking-comparison.json。完整训练的环境和参数见仓库根目录的训练指南.md。
